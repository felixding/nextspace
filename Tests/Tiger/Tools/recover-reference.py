#!/usr/bin/env python3
"""Reconstitute and verify the pinned private Tiger replay inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / '.build/tiger/reference'
MANIFEST = ROOT / 'docs/tiger/reference-inputs.json'


def digest(path):
    result = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            result.update(block)
    return result.hexdigest()


def verify(path, entry):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != entry['size'] or digest(path) != entry['sha256']:
        raise ValueError(f'Reference input is missing or changed: {path}')


def materialize(source, name, entry):
    destination = PRIVATE / name
    if not destination.resolve().is_relative_to(PRIVATE.resolve()):
        raise ValueError(f'Unsafe reference path: {name}')
    tracked = entry.get('tracked')
    if tracked:
        donor = ROOT / tracked
    elif source and not entry.get('revision'):
        donor = source / entry.get('source',name)
    else:
        donor = None
    if donor:
        verify(donor, entry)
    if destination.exists():
        verify(destination, entry)
        return
    if not donor and not (source and entry.get('revision')):
        raise ValueError(f'Private input required: {name}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if donor:
        # On APFS the DVD can be cloned without allocating a second 5GB copy.
        clone = subprocess.run(['cp','-c','-p',str(donor),str(destination)], capture_output=True)
        if clone.returncode:
            shutil.copy2(donor,destination)
    else:
        data = subprocess.check_output(['git','-C',str(source),'show',f"{entry['revision']}:{name}"])
        if sha256(data).hexdigest() != entry['sha256']:
            raise ValueError(f'Historical source mismatch: {name}')
        destination.write_bytes(data)
    verify(destination, entry)
    if donor:
        verify(donor, entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Read-only AquaOS checkout for the initial private input recovery')
    options = parser.parse_args()
    entries = json.loads(MANIFEST.read_text())['inputs']
    for name, entry in entries.items():
        materialize(options.source.resolve() if options.source else None, name, entry)
    print(f'Verified {len(entries)} pinned reference inputs.')


if __name__ == '__main__':
    main()
