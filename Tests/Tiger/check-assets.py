#!/usr/bin/env python3
"""Check staged changes, incoming commits and preview archives for private Tiger assets."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import io
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HASHES = json.loads(Path(__file__).with_name('reference-asset-hashes.json').read_text())
MIGRATION = ('Tests/Tiger/', 'docs/tiger/', 'Libraries/NativeUI/Tiger/', 'Libraries/gnustep/tiger-theme/',
             'Libraries/NativeUI/Aqua/', 'Libraries/gnustep/aqua-theme/')
TEXT_EXTENSIONS = {'.c', '.h', '.m', '.mm', '.cpp', '.inc', '.py', '.sh', '.md', '.json', '.plist', '.patch', '.txt', '.sha256'}
PRIVATE_PARTS = {'.aqua-tab-input', 'isos'}
RAW_SUFFIXES = {'.rgba', '.argb', '.a8', '.dfont', '.rsrc', '.iso', '.dmg'}
EMBEDDED = re.compile(rb'(?:[A-Za-z0-9+/]{256,}={0,2}|(?:0x[0-9a-fA-F]{2}\s*,\s*){64,})')
FONT_SOURCE = 'Libraries/gnustep/tiger-theme/Resources/'
FONT_RUNTIME = 'native-ui/Tiger.theme/Resources/'
FONT_SOURCES = (FONT_SOURCE, 'Libraries/gnustep/aqua-theme/Resources/')
FONT_RUNTIMES = (FONT_RUNTIME, 'native-ui/Aqua.theme/Resources/')
GO_RESOURCES = {
    'Go-Medium.ttf': 'e687b22d748d54f9fa10dbae599d08ae31f0b305f8bea52fb2d3639c1565ae78',
    'Go-Regular.ttf': '197d9f3703b4c00af609178876a8d73e396f64fe438b2c871778566632374be3',
    'Go-Fonts-LICENSE.txt': 'dc588a7ba9130043b67c2380cc03cc6644ed3557f6d5e8589b96acba1c64e343',
}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def private_path(name):
    parts = PurePosixPath(name).parts
    return bool(PRIVATE_PARTS.intersection(parts) or 'src/tiger/' in name or
                '.build/tiger/' in name or PurePosixPath(name).suffix.lower() in RAW_SUFFIXES)


def check(name, data, *, source=True):
    if private_path(name):
        raise ValueError(f'Private reference path: {name}')
    digest = sha256(data).hexdigest()
    if digest in HASHES:
        raise ValueError(f'Private Tiger asset {HASHES[digest]} at {name}')
    for prefix in (*FONT_SOURCES, *FONT_RUNTIMES):
        if name.startswith(prefix):
            expected = GO_RESOURCES.get(name.removeprefix(prefix))
            if expected:
                if digest != expected:
                    raise ValueError(f'Unexpected Go font resource content: {name}')
                return
    if source and name.startswith(MIGRATION):
        path = PurePosixPath(name)
        if path.suffix not in TEXT_EXTENSIONS and path.name != 'GNUmakefile':
            raise ValueError(f'Unreviewed resource in migration: {name}')
        try:
            data.decode('utf-8')
        except UnicodeDecodeError as error:
            raise ValueError(f'Binary resource in migration: {name}') from error
        if b'\0' in data or EMBEDDED.search(data):
            raise ValueError(f'Possible embedded reference data: {name}')


def changed_files(revision):
    if revision == ':':
        args = ('diff', '--cached')
    else:
        args = ('diff-tree', '--root', '-m', '--no-commit-id', '-r', revision)
    return set(git(*args, '--name-only', '--diff-filter=ACMRT', '-z').decode().split('\0')) - {''}


def check_revision(revision):
    for name in sorted(changed_files(revision)):
        spec = f':{name}' if revision == ':' else f'{revision}:{name}'
        if name.startswith(MIGRATION):
            mode = git('ls-files', '--stage', '--', name) if revision == ':' else git('ls-tree', revision, '--', name)
            if not mode.startswith(b'100'):
                raise ValueError(f'Migration source must be a regular file: {name}')
        check(name, git('show', spec))


def check_package(path):
    runtime_fonts = set()
    with tarfile.open(path, 'r:*') as archive:
        for member in archive:
            name = member.name.removeprefix('./')
            if private_path(name) or ((member.issym() or member.islnk()) and private_path(member.linkname)):
                raise ValueError(f'Private reference in package: {name}')
            parts = PurePosixPath(name).parts
            source_name = PurePosixPath(*parts[2:]).as_posix() if len(parts) > 2 and parts[1] == 'project' else name
            if source_name.startswith(MIGRATION) and not member.isdir():
                if not member.isfile():
                    raise ValueError(f'Migration source must be a regular file: {name}')
                check(source_name, archive.extractfile(member).read())
                continue
            runtime_prefix = next((prefix for prefix in FONT_RUNTIMES if prefix in name), None)
            if runtime_prefix and not member.isdir():
                resource_name = name.split(runtime_prefix, 1)[1]
                if resource_name in GO_RESOURCES or PurePosixPath(resource_name).suffix.lower() in {'.ttf', '.otf', '.ttc'}:
                    if resource_name not in GO_RESOURCES or not member.isfile():
                        raise ValueError(f'Unreviewed theme font resource: {name}')
                    check(runtime_prefix + resource_name, archive.extractfile(member).read(), source=False)
                    runtime_fonts.add(resource_name)
                    continue
            if member.isfile():
                stream = archive.extractfile(member)
                digest = sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
                if digest.hexdigest() in HASHES:
                    raise ValueError(f'Private Tiger asset in package: {name}')
    if runtime_fonts and runtime_fonts != set(GO_RESOURCES):
        raise ValueError('Incomplete Go font distribution in Tiger theme')


def self_test():
    check('Libraries/NativeUI/Tiger/Draw.c', b'/* original drawing */')
    for name in GO_RESOURCES:
        data = (ROOT / FONT_SOURCE / name).read_bytes()
        check(FONT_SOURCE + name, data)
        check(FONT_RUNTIME + name, data, source=False)
    for name, data in (
        ('.build/tiger/secret.txt', b'private'),
        ('src/tiger/button.rgba', b'private'),
        ('Tests/Tiger/capture.png', b'private'),
        ('Libraries/NativeUI/Tiger/Draw.c', b'\x00'),
        ('Libraries/NativeUI/Tiger/Draw.c', b'0x12, ' * 100),
        (FONT_SOURCE + 'Go-Medium.ttf', b'modified font'),
        (FONT_RUNTIME + 'Go-Regular.ttf', b'modified font'),
    ):
        try:
            check(name, data)
        except ValueError:
            continue
        raise AssertionError(f'Accepted prohibited fixture: {name}')
    sample = b'Tiger private fixture bytes'
    synthetic_hash = sha256(sample).hexdigest()
    HASHES[synthetic_hash] = 'synthetic reference'
    try:
        try:
            check('unrelated/file.dat', sample)
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted a renamed private reference')
        scratch = ROOT / '.build/tiger'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            package = Path(folder) / 'candidate.tar.gz'
            with tarfile.open(package, 'w:gz') as archive:
                member = tarfile.TarInfo('Library/Themes/Tiger.theme/renamed.dat')
                member.size = len(sample)
                archive.addfile(member, io.BytesIO(sample))
            try:
                check_package(package)
            except ValueError:
                pass
            else:
                raise AssertionError('Accepted a private reference in a package')

            for corrupt in (False, True):
                with tarfile.open(package, 'w:gz') as archive:
                    for name in GO_RESOURCES:
                        data = (ROOT / FONT_SOURCE / name).read_bytes()
                        if corrupt and name == 'Go-Regular.ttf':
                            data += b'modified'
                        member = tarfile.TarInfo('preview/' + FONT_RUNTIME + name)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
                try:
                    check_package(package)
                except ValueError:
                    if not corrupt:
                        raise
                else:
                    if corrupt:
                        raise AssertionError('Accepted a modified runtime Go font')
    finally:
        del HASHES[synthetic_hash]
    print('Synthetic asset checks passed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--staged', action='store_true')
    group.add_argument('--commits', nargs=2, metavar=('BASE', 'HEAD'))
    group.add_argument('--package', type=Path)
    group.add_argument('--self-test', action='store_true')
    options = parser.parse_args()
    try:
        if options.self_test:
            self_test()
        elif options.package:
            check_package(options.package)
        elif options.staged:
            check_revision(':')
        else:
            base, head = options.commits
            if not base.strip('0'):
                raise ValueError('A valid base is required to check incoming commits')
            for revision in git('rev-list', f'{base}..{head}').decode().splitlines():
                check_revision(revision)
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f'{error}\n')
    print('Tiger asset policy passed.')


if __name__ == '__main__':
    main()
