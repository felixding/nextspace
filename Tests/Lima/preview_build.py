"""Build the requested commit in the existing Mac mini's Linux builder."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from xml.etree import ElementTree

from preview_runtime import BROWSER_ADAPTERS


ARCHIVE_ROOT = 'nextspace-browser-controls-update'
RUNTIME = '.build/native-ui/runtime-update'
ICON_THEME_PACKAGES = ('kf6-breeze-icon-theme', 'mate-icon-theme')


def git(repo, *arguments):
    return subprocess.check_output(['git', '-C', str(repo), *arguments], text=True).strip()


def docker_command():
    search = os.pathsep.join((os.environ.get('PATH', ''), '/usr/local/bin', '/opt/homebrew/bin'))
    docker = shutil.which('docker', path=search)
    if docker is None:
        raise RuntimeError('The Mac mini’s Docker builder is unavailable.')
    host = None if os.environ.get('DOCKER_CONTEXT') else os.environ.get('DOCKER_HOST')
    if not host:
        host = subprocess.check_output([docker, 'context', 'inspect', '--format',
                                        '{{.Endpoints.docker.Host}}'], text=True).strip()
    if not host.startswith('unix://'):
        raise RuntimeError('The preview builder requires the Mac mini’s local Docker socket.')
    return docker


def linux_image(repo, revision, context, docker):
    # Reuse the Linux dependencies from the desktop package build. Its
    # Dockerfiles copy the context, so supply only the recipe at this step.
    base = git(repo, 'show', revision + ':Tests/Wayland/Dockerfile')
    native = git(repo, 'show', revision + ':Tests/Wayland/Dockerfile.native-stack')
    parent, body = native.split('\n', 1)
    if parent != 'FROM nextspace-wayland-test':
        raise ValueError('The desktop builder changed its Linux base image.')
    # The private preview uses the GTK adapters and ships the distribution's icon packages.
    themes = ' '.join(ICON_THEME_PACKAGES)
    adapters = ('RUN apt-get -qq update && apt-get install -y --no-install-recommends '
                'libdbusmenu-glib-dev libdbusmenu-gtk3-dev '
                f'&& (cd /tmp && apt-get -qq download {themes}) '
                f'&& for theme in {themes}; do mv /tmp/"$theme"_*_all.deb "/$theme.deb" || exit; done '
                '&& rm -rf /var/lib/apt/lists/*\n')
    recipe = (base + '\n' + body + '\n' + adapters).encode()
    image = 'nextspace-review:' + hashlib.sha256(recipe).hexdigest()[:16]
    if subprocess.run([docker, 'image', 'inspect', image], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode:
        context.mkdir()
        (context / 'Dockerfile').write_bytes(recipe)
        print('Preparing the Linux build environment…', flush=True)
        logged([docker, 'build', '--platform=linux/arm64', '-t', image, str(context)], context.parent / 'image.log')
    return image


def build_archive(repo, revision, base_revision, base_archive, directory):
    source = directory / 'source.tar'
    subprocess.run(['git', '-C', str(repo), 'archive', '--format=tar', '-o', str(source), revision], check=True)
    changed = subprocess.check_output(['git', '-C', str(repo), 'diff', '--no-renames', '--name-only',
                                       '-z', base_revision, revision])
    (directory / 'changed-paths').write_bytes(changed)

    docker = docker_command()
    image = linux_image(repo, revision, directory / 'image', docker)
    tools = Path(__file__).resolve().parent
    subprocess.run([docker, 'run', '--rm', '--init', '--platform=linux/arm64',
                    '--mount', f'type=bind,source={tools},target=/review-tools,readonly',
                    '--mount', f'type=bind,source={directory},target=/review',
                    '--mount', f'type=bind,source={base_archive},target=/base.tar.gz,readonly',
                    '--mount', 'type=volume,source=nextspace-review-wlroots,target=/review-sdk',
                    image, '/usr/bin/python3', '-B', '/review-tools/preview_build.py', revision], check=True)
    return directory / 'preview.tar.gz'


def logged(command, log, **kwargs):
    with log.open('w') as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, **kwargs)
    if result.returncode:
        print('\n'.join(log.read_text(errors='replace').splitlines()[-50:]), file=sys.stderr)
        result.check_returncode()


def build_components(changed):
    compositor_only = ('Applications/Compositor/', 'Applications/Session/')
    compositor = any(path.startswith(compositor_only + ('Protocols/', 'Libraries/gnustep/',
                     'Applications/Artwork/', 'Libraries/NativeUI/Host/Activation.h'))
                     or path in ('Frameworks/SystemKit/Linux/OSEDesktopIcon.h',
                                 'Tests/Wayland/capture-probe.c') for path in changed)
    desktop = any(path.startswith(('Applications/', 'Frameworks/', 'Libraries/', 'OS/Linux/',
                                   'Packaging/Sources/', 'Protocols/'))
                  and not path.startswith(compositor_only)
                  and path != 'Libraries/NativeUI/Bridge/browser_platform.py'
                  for path in changed)
    return compositor, desktop


def replace(source, destination, *, copy_links=True):
    if destination.is_symlink() or destination.is_file():
        destination.unlink()
    elif destination.is_dir():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, destination, symlinks=copy_links)
    elif source.is_symlink():
        destination.symlink_to(os.readlink(source))
    else:
        shutil.copy2(source, destination)


def compositor_build(source, work, runtime, logs):
    print('Building the compositor and session…', flush=True)
    sdk = Path('/review-sdk')
    logged([sys.executable, str(source / 'Applications/Compositor/build-wlroots.py'),
            str(source), str(sdk)], logs / 'wlroots.log')
    dependencies = json.loads((sdk / 'wlroots-build.json').read_text())
    env = dict(os.environ, PKG_CONFIG_PATH=dependencies['pkgconfig'])
    build = work / 'compositor'
    logged(['meson', 'setup', str(build), str(source / 'Applications/Compositor'),
            '--wrap-mode=nodownload'], logs / 'compositor-setup.log', env=env)
    programs = ('nextspace-compositor', 'nextspace-session', 'capture-probe')
    logged(['meson', 'compile', '-C', str(build), '-j', '4', *programs],
           logs / 'compositor-build.log', env=env)
    for name in programs:
        destination = runtime / name
        replace(build / name, destination)
        if name != 'nextspace-session':
            subprocess.run(['patchelf', '--force-rpath', '--set-rpath', '$ORIGIN/compositor-libs',
                            str(destination)], check=True)
    libraries = runtime / 'compositor-libs'
    shutil.rmtree(libraries)
    libraries.mkdir()
    for name, path in dependencies['runtime'].items():
        shutil.copy2(path, libraries / name)


def shared_libraries(source, destination, pattern='*.so*'):
    for library in sorted(source.glob(pattern)):
        if library.is_file():
            replace(library.resolve(), destination / library.name)


def desktop_build(source, work, runtime, logs):
    print('Building the NEXTSPACE toolkit and applications…', flush=True)
    build = work / 'desktop'
    logged(['sh', str(source / 'Packaging/Sources/build-native-runtime.sh'), str(build)], logs / 'desktop.log')
    stage = build / 'stage'
    apps = runtime / 'Applications'
    replace(stage / 'Applications', apps, copy_links=False)
    system_apps = stage / 'usr/NextSpace/Apps'
    replace(system_apps / 'Workspace.app', runtime / 'Workspace.app', copy_links=False)
    replace(system_apps / 'Login.app', runtime / 'Login.app', copy_links=False)
    # These older preview overlays are now supplied by the complete app bundle.
    for name in ('Keyboard.preferences', 'Network.preferences'):
        bundle = runtime / name
        if bundle.is_dir() and not bundle.is_symlink():
            shutil.rmtree(bundle)
    native = runtime / 'native-ui'
    for library in ('usr/NextSpace/lib', 'Library/Libraries'):
        shared_libraries(stage / library, native)
    wayland = build / 'stage-wayland/Library'
    replace(wayland / 'Bundles/libgnustep-wayland-032.bundle', native / 'libgnustep-wayland-032.bundle', copy_links=False)
    replace(wayland / 'bin/gpbs-wayland', native / 'gpbs-wayland')
    replace(stage / 'Library/Themes/NextSpace.theme', native / 'NextSpace.theme', copy_links=False)
    for category, name in (('KeyBindings', 'DefaultKeyBindings.dict'), ('ColorPickers', 'StandardPicker.bundle')):
        resource = stage / 'Library' / category / name
        if resource.exists():
            replace(resource, native / name, copy_links=False)
    (runtime / 'complete-applications').touch()
    build_adapters(source, work, runtime, logs)


def build_adapters(source, work, runtime, logs):
    print('Building the preview’s native UI and toolkit adapters…', flush=True)
    build = work / 'adapters'
    env = dict(os.environ, LD_LIBRARY_PATH='/usr/NextSpace/lib:/Library/Libraries')
    logged(['cmake', '-GNinja', '-S', str(source / 'Libraries/ForeignScrollers'), '-B', str(build),
            '-DCMAKE_OBJC_COMPILER=clang', '-DNXS_BUILD_WAYLAND_GEOMETRY=ON'],
           logs / 'adapters-setup.log', env=env)
    targets = ('nextspace-native-scroller', 'nextspace-gtk-bootstrap', 'nextspace-gtk3-scrollbars',
               'nextspace-gtk4-scrollbars', 'nextspace-qt-scrollbars', 'nextspace-gtk3-geometry')
    logged(['cmake', '--build', str(build), '-j', '4', '--target', *targets], logs / 'adapters-build.log', env=env)
    shared_libraries(build, runtime, 'libnextspace-native-scroller.so*')
    shared_libraries(build / 'native-ui', runtime / 'native-ui')
    shared_libraries(build / 'native-ui/Bridge', runtime / 'native-ui')
    shared_libraries(build, runtime / 'toolkit-ui', 'libnextspace-gtk*.so')
    replace(build / 'qt6/generic/libnextspace-qt-scrollbars.so',
            runtime / 'toolkit-ui/qt6/generic/libnextspace-qt-scrollbars.so')


def update_sources(source, project, changed):
    source_roots = ('Tests/Lima/', 'Tests/Wayland/', 'Libraries/NativeUI/', 'Libraries/ForeignScrollers/',
                    'Experiments/DBusMenus/', 'Experiments/ChromiumScrollers/', 'OS/Linux/')
    for name in changed:
        original, target = source / name, project / name
        if original.is_file() or original.is_symlink():
            if target.is_file() or target.is_symlink() or name.startswith(source_roots):
                if not target.resolve().is_relative_to(project):
                    raise ValueError(f'Preview source is outside the package: {name}')
                replace(original, target)
        elif target.is_file() or target.is_symlink():
            if not target.parent.resolve().is_relative_to(project):
                raise ValueError(f'Preview source is outside the package: {name}')
            target.unlink()


def build_engine_adapters(source, runtime, changed, logs):
    for directory, name in BROWSER_ADAPTERS.values():
        build = directory + '/build.py'
        inputs = (directory + '/', 'Libraries/NativeUI/Bridge/')
        if not (runtime / name).is_file() or any(
            path in (build, 'Libraries/NativeUI/NativeUI.h') or
            (path.startswith(inputs) and Path(path).suffix in ('.c', '.h', '.inc')) for path in changed
        ):
            logged([sys.executable, str(source / build), '--output', str(runtime / name)],
                   logs / (name + '.log'))


def stage_icons(source, project, work):
    runtime = project / RUNTIME
    icon = Path('icons/hicolor/scalable/apps/texdoctk.svg')
    artwork = source / 'OS/Linux/usr/share' / icon
    installed = runtime / 'toolkit-ui/share' / icon
    if artwork.is_file():
        replace(artwork, installed)
    else:
        installed.unlink(missing_ok=True)

    preferences = source / 'Applications/Preferences'
    icons = runtime / 'Applications/Preferences.app/Resources/PaneIcons'
    if not icons.is_dir():
        return
    artwork = preferences / 'Artwork.svg'
    reconstructed = set()
    if artwork.is_file():
        for symbol in ElementTree.parse(artwork).iter():
            if symbol.get('data-reconstructed') == 'true':
                reconstructed.add(symbol.get('data-file'))
                reconstructed.update(symbol.get('data-files', '').split())
    for png in (preferences / 'PaneIcons').glob('*.png'):
        tiff = png.with_suffix('.tiff')
        # Remove stale TIFFs so they cannot shadow the tracked PNGs.
        if not tiff.exists() and f'PaneIcons/{tiff.name}' not in reconstructed:
            (icons / tiff.name).unlink(missing_ok=True)

    pack_path = 'Applications/Artwork/NeXTSpirit'
    pack = source / pack_path
    if pack.is_dir():
        # Regenerate the mapped pane artwork even when reusing a desktop build.
        generated = work / 'preferences-artwork'
        subprocess.run([sys.executable, '-B', str(source / 'Packaging/Sources/build-nextspirit-images.py'),
                        '--pack', str(pack), '--component', 'preferences', '--output', str(generated),
                        '--source-copy', str(project / pack_path)], check=True)
        for icon in (generated / 'PaneIcons').glob('*.tiff'):
            replace(icon, icons / icon.name)


def manifest_entries(directory):
    files, links = {}, {}
    for path in sorted(directory.rglob('*')):
        name = path.relative_to(directory).as_posix()
        if path.is_symlink():
            links[name] = os.readlink(path)
        elif path.is_file():
            with path.open('rb') as stream:
                files[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return files, links


def stage_archive(revision):
    output = Path('/review')
    changed = [os.fsdecode(path) for path in (output / 'changed-paths').read_bytes().split(b'\0') if path]
    compositor, desktop = build_components(changed)
    with tempfile.TemporaryDirectory(prefix='nextspace-build-') as directory:
        work = Path(directory)
        source = work / 'source'
        source.mkdir()
        with tarfile.open(output / 'source.tar') as archive:
            archive.extractall(source, filter='data')
        with tarfile.open('/base.tar.gz') as archive:
            archive.extractall(work, filter='data')
        package = work / ARCHIVE_ROOT
        project = package / 'project'
        runtime = project / RUNTIME
        update_sources(source, project, changed)
        if compositor:
            compositor_build(source, work, runtime, output)
        if desktop:
            desktop_build(source, work, runtime, output)
            loader = 'Tests/Lima/preview_runtime.py'
            if loader not in changed:
                replace(Path(__file__).with_name('preview_runtime.py'), project / loader)
        build_engine_adapters(source, runtime, changed, output)
        stage_icons(source, project, work)
        for name in ICON_THEME_PACKAGES:
            deb = Path(f'/{name}.deb')
            replace(deb, runtime / 'toolkit-ui' / deb.name)
        runtime_files, runtime_links = manifest_entries(runtime)
        runtime_files.pop('manifest.json')
        records = [{'path': path, 'sha256': checksum} for path, checksum in runtime_files.items()]
        records.extend({'path': path, 'link': target} for path, target in runtime_links.items())
        (runtime / 'manifest.json').write_text(json.dumps(records, indent=2) + '\n')
        (package / 'REVIEW-COMMIT').write_text(revision + '\n')
        _, links = manifest_entries(package)
        (package / 'MANIFEST.links.json').write_text(json.dumps(links, indent=2) + '\n')
        files, _ = manifest_entries(package)
        files.pop('MANIFEST.sha256')
        (package / 'MANIFEST.sha256').write_text(''.join(f'{value}  {key}\n' for key, value in files.items()))
        with tarfile.open(output / 'preview.tar.gz', 'w:gz', compresslevel=6) as archive:
            archive.add(package, arcname=ARCHIVE_ROOT)


if __name__ == '__main__':
    stage_archive(sys.argv[1])
