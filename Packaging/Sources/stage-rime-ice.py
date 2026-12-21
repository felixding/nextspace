#!/usr/bin/env python3
"""Stage the pinned upstream Rime Ice release, including its GPL license."""
import hashlib
from pathlib import Path
import subprocess
import sys

VERSION = '2026.06.30'
SHA256 = '675d23b070be00e1b800f9a6db033ef98f4493cd5b568ed8aa3b3541769c46ac'


def stage(destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == SHA256:
        return
    pending = destination.with_suffix('.download')
    try:
        subprocess.run(['curl', '-fLsS', '--max-time', '180',
                        f'https://github.com/iDvel/rime-ice/releases/download/{VERSION}/full.zip',
                        '-o', str(pending)], check=True)
        if hashlib.sha256(pending.read_bytes()).hexdigest() != SHA256:
            raise ValueError('Rime Ice release checksum mismatch')
        pending.replace(destination)
    finally:
        pending.unlink(missing_ok=True)


if __name__ == '__main__':
    stage(sys.argv[1])
