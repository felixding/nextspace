#!/usr/bin/env python3
"""Compare an installed 1× native button capture to Intel Tiger's replay."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('tiger_task', HERE / 'tiger-task.py')
task = importlib.util.module_from_spec(spec)
spec.loader.exec_module(task)


def compare(options):
    task.probe_read_only()
    task.verify_pin('.aqua-tab-input/ordinary-push-button-intel/render_1x.py')
    sys.path.insert(0, str(task.EVIDENCE / 'ordinary-push-button-intel'))
    from render_1x import Image, MARGIN, Replay, ROLES

    _, _, width, height, _ = ROLES[options.role]
    x, y = options.x, options.y
    image = Image.open(options.capture).convert('RGB')
    box = (x-MARGIN, y-MARGIN, x+width+MARGIN, y+height+MARGIN)
    if box[0] < 1 or box[1] < 0 or box[2] >= image.width or box[3] > image.height:
        raise ValueError('Expected the complete 1× control and surrounding backing.')
    rows = range(box[1], box[3])
    paper = [image.getpixel((box[0]-1, row)) for row in rows]
    if paper != [image.getpixel((box[2], row)) for row in rows]:
        raise ValueError('Backing differs at the two sides of the sampled control.')
    with tempfile.TemporaryDirectory() as directory:
        reference, *_ = Replay(Path(directory)).render(
            options.role, 1, options.state, options.focused, paper,
            phase=options.phase, disabled_ink=(.500023,.500023,.500023,1.) if options.state == 'disabled' else None)
    observed = image.crop(box)
    differences = [max(abs(a-b) for a,b in zip(actual,expected))
                   for actual,expected in zip(observed.getdata(),reference.getdata())]
    print(json.dumps({
        'capture_sha256': sha256(options.capture.read_bytes()).hexdigest(),
        'package_sha256': options.package,
        'role': options.role, 'state': options.state, 'focused': options.focused,
        'phase': options.phase, 'frame': [x,y,width,height],
        'scope': 'control and 3-pixel surroundings on matched backing at 1×',
        'total_pixels': len(differences),
        'differing_pixels': sum(error != 0 for error in differences),
        'maximum_channel_error': max(differences),
    }, indent=2), flush=True)
    print(task.VERDICT)
    return int(any(differences))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=lambda path: Path(path).resolve())
    parser.add_argument('role', choices=['regular-cancel','regular-save','small-cancel','small-ok'])
    parser.add_argument('x', type=int, help='left edge of the allocated cell at 1×')
    parser.add_argument('y', type=int, help='top edge of the allocated cell at 1×')
    parser.add_argument('--package', required=True, help='manifest-verified preview archive SHA-256')
    parser.add_argument('--state', choices=['idle','held','disabled','inactive','low','high','paused','held-paused','pulse'], default='idle')
    parser.add_argument('--focused', action='store_true')
    parser.add_argument('--phase', type=float)
    parser.add_argument('--sandboxed', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args()
    if len(options.package) != 64 or any(c not in '0123456789abcdef' for c in options.package):
        parser.error('Pass the complete package SHA-256.')
    if options.state == 'pulse' and (options.phase is None or not 0 <= options.phase <= 1):
        parser.error('Specify the measured pulse phase from 0 to 1.')
    if not options.sandboxed:
        argv = [sys.executable, '-IB', str(Path(__file__).resolve()), str(options.capture),
                options.role, str(options.x), str(options.y), '--package', options.package,
                '--state', options.state, '--sandboxed']
        if options.focused:
            argv.append('--focused')
        if options.phase is not None:
            argv.extend(['--phase', str(options.phase)])
        return task.run_sandbox(argv)
    return compare(options)


if __name__ == '__main__':
    sys.exit(main())
