#!/usr/bin/env python3
"""Prepare or publish the review archive for a local commit."""

import argparse
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile

from preview_build import build_archive, build_preview_lima, git
from preview_runtime import manifest_records


ROOT = 'nextspace-browser-controls-update'
ARCHIVE = ROOT + '.tar.gz'
CHECKSUM = ARCHIVE + '.sha256'
FILES = 'MANIFEST.sha256'
LINKS = 'MANIFEST.links.json'
REVISION = 'REVIEW-COMMIT'
RUNTIME = 'project/.build/native-ui/runtime-update/'


def digest(stream):
    checksum = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        checksum.update(block)
    return checksum.hexdigest()


def verify_archive(path):
    files, links, metadata = {}, {}, {}
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            relative = PurePosixPath(member.name)
            if not relative.parts or relative.parts[0] != ROOT or '..' in relative.parts:
                raise ValueError(f'Unexpected preview archive path: {member.name}')
            if member.isdir():
                continue
            name = relative.relative_to(ROOT).as_posix()
            if name in files or name in links or name in metadata:
                raise ValueError(f'Duplicate preview archive entry: {name}')
            if member.issym():
                links[name] = member.linkname
            elif member.isfile():
                stream = archive.extractfile(member)
                if name in (FILES, LINKS, REVISION, RUNTIME + 'manifest.json'):
                    metadata[name] = stream.read()
                    if name != FILES:
                        files[name] = hashlib.sha256(metadata[name]).hexdigest()
                else:
                    files[name] = digest(stream)
            else:
                raise ValueError(f'Unsupported preview archive entry: {name}')

    expected_files = {}
    for line in metadata[FILES].decode().splitlines():
        checksum, name = line.split('  ', 1)
        expected_files[name] = checksum
    if files != expected_files or links != json.loads(metadata[LINKS]):
        raise ValueError('Preview archive contents differ from the package manifests.')
    runtime = manifest_records(metadata[RUNTIME + 'manifest.json'])
    expected_runtime = {RUNTIME + 'manifest.json'}
    for row in runtime:
        name = RUNTIME + row['path']
        expected_runtime.add(name)
        if 'link' in row:
            matches = links.get(name) == row['link']
        else:
            matches = files.get(name) == row['sha256']
        if not matches:
            raise ValueError(f'Preview runtime differs from its manifest: {name}')
    if expected_runtime != {name for name in files.keys() | links.keys() if name.startswith(RUNTIME)}:
        raise ValueError('Preview runtime contains entries outside its manifest.')
    return files, metadata.get(REVISION)


def write_archive(source, destination, updater, revision, lima=None):
    files, declared_revision = verify_archive(source)
    revision_bytes = (revision + '\n').encode()
    if declared_revision is not None and declared_revision != revision_bytes:
        raise ValueError('The candidate was prepared for a different commit.')
    replacements = {'Update.command': updater.read_bytes(), REVISION: revision_bytes}
    if lima is not None:
        replacements['limactl'] = lima.read_bytes()
    for name, content in replacements.items():
        files[name] = hashlib.sha256(content).hexdigest()
    replacements[FILES] = ''.join(f'{value}  {name}\n' for name, value in sorted(files.items())).encode()

    with tarfile.open(source, 'r|gz') as original, tarfile.open(destination, 'w:gz', compresslevel=6) as package:
        for member in original:
            name = PurePosixPath(member.name).relative_to(ROOT).as_posix()
            if name not in replacements:
                package.addfile(member, original.extractfile(member) if member.isfile() else None)
        for name, content in replacements.items():
            member = tarfile.TarInfo(f'{ROOT}/{name}')
            member.size = len(content)
            member.mode = 0o755 if name in ('Update.command', 'limactl') else 0o644
            package.addfile(member, io.BytesIO(content))
    if verify_archive(destination) != (files, revision_bytes):
        raise ValueError('The prepared package failed read-back verification.')


def check_revision(repo, revision):
    if not re.fullmatch(r'[0-9a-f]{40}', revision) or git(repo, 'cat-file', '-t', revision) != 'commit':
        raise ValueError('Pass a full commit ID from this checkout.')


def publish(repo, candidate, revision, source_dir):
    check_revision(repo, revision)
    asset_check = repo / 'Tests/Tiger/check-assets.py'
    if asset_check.is_file():
        subprocess.run(['python3', '-B', str(asset_check), '--package', str(candidate)], check=True)
    cache = source_dir / 'review-packages' / revision
    if not cache.resolve().is_relative_to(repo):
        raise ValueError('Preview packages must remain inside the project.')
    with tempfile.TemporaryDirectory(prefix='publish-review-', dir=source_dir) as directory:
        pending = Path(directory)
        lima = build_preview_lima(repo, revision, source_dir)
        write_archive(candidate, pending / ARCHIVE, Path(__file__).with_name('Update.command'), revision, lima)
        with (pending / ARCHIVE).open('rb') as stream:
            checksum = digest(stream)
        (pending / CHECKSUM).write_text(f'{checksum}  {ARCHIVE}\n')
        tools = Path(__file__).resolve().parent
        builder = source_dir / 'review-builder'
        if not builder.resolve().is_relative_to(repo):
            raise ValueError('Review tools must remain inside the project.')
        if tools != builder.resolve():
            builder.mkdir(parents=True, exist_ok=True)
            for name in ('preview_build.py', 'preview_runtime.py', 'Update.command', 'publish-preview.py'):
                shutil.copy2(tools / name, pending / name)
                os.replace(pending / name, builder / name)
        cache.mkdir(parents=True, exist_ok=True)
        for name in (ARCHIVE, CHECKSUM):
            os.replace(pending / name, cache / name)
        if git(repo, 'rev-parse', '--verify', 'HEAD') == revision:
            for name in (ARCHIVE, CHECKSUM):
                os.link(cache / name, pending / name)
                os.replace(pending / name, source_dir / name)
    print(f'Published preview {revision[:8]} ({checksum}).')


def cached_archive(directory, revision):
    archive = directory / ARCHIVE
    try:
        checksum = (directory / CHECKSUM).read_text().split()
        with archive.open('rb') as stream:
            if checksum != [digest(stream), ARCHIVE]:
                return None
        _, marker = verify_archive(archive)
    except (OSError, ValueError, KeyError, tarfile.TarError):
        return None
    return archive if marker == (revision + '\n').encode() else None


def nearest_preview(repo, revision, cache):
    candidates = []
    for directory in cache.iterdir():
        commit = directory.name
        if commit == revision or not re.fullmatch(r'[0-9a-f]{40}', commit) or not directory.is_dir():
            continue
        distance = subprocess.run(['git', '-C', str(repo), 'rev-list', '--count', f'{commit}...{revision}'],
                                  capture_output=True, text=True)
        if distance.returncode == 0:
            candidates.append((int(distance.stdout), commit, directory))
    for _, commit, directory in sorted(candidates):
        archive = cached_archive(directory, commit)
        if archive is not None:
            return commit, archive
    raise ValueError('No verified preview is available to supply the private VM resources.')


def ensure_preview(repo, revision, source_dir):
    check_revision(repo, revision)
    if not source_dir.resolve().is_relative_to(repo):
        raise ValueError('Preview builds must remain inside the project.')
    cache = source_dir / 'review-packages'
    cache.mkdir(parents=True, exist_ok=True)
    with (source_dir / '.review-build.lock').open('a') as lock:
        # Concurrent launchers share the finished package for the same commit.
        fcntl.flock(lock, fcntl.LOCK_EX)
        if cached_archive(cache / revision, revision) is not None:
            return
        base_revision, base_archive = nearest_preview(repo, revision, cache)
        print(f'Preparing preview {revision[:8]}…', flush=True)
        with tempfile.TemporaryDirectory(prefix='build-review-', dir=source_dir) as temporary:
            archive = build_archive(repo, revision, base_revision, base_archive, Path(temporary))
            publish(repo, archive, revision, source_dir)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('archive', nargs='?', type=Path, help='already qualified archive to publish')
    action.add_argument('--build', action='store_true', help='build and cache the commit if needed')
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--revision', required=True, help='full commit ID used for the preview')
    args = parser.parse_args()
    repo = args.repo.resolve()
    source_dir = repo / '.build/native-ui'
    if args.build:
        ensure_preview(repo, args.revision, source_dir)
    else:
        publish(repo, args.archive, args.revision, source_dir)
