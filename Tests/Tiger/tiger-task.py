#!/usr/bin/env python3
"""Run pinned original Tiger replays before changing native controls."""
import argparse
import errno
from hashlib import sha256
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / '.build/tiger'
REFERENCE = PRIVATE / 'reference'
EVIDENCE = REFERENCE / '.aqua-tab-input'
TASKS = {
    'ordinary-push-button-intel': 'ordinary-push-button-intel/verify.py',
    'ordinary-push-button-reference': 'ordinary-push-button-reference/verify.py',
    'ordinary-push-button-layout': 'ordinary-push-button-reference/layout.py',
    'ordinary-push-button-hit-geometry': 'ordinary-push-button-reference/hit_geometry.py',
    'ordinary-push-button-services-reference': 'ordinary-push-button-services/replay.py',
    'shared-appkit-small-button-layout': 'shared-general-caption/small_button_layout.py',
    'default-button-intel-timing': 'default-button-intel-qa/gate.py',
    'shared-caption-scale': 'shared-caption-scale/verify.py',
    'regular-checkbox-appkit': 'checkbox-draw-trace/appkit.py',
    'regular-checkbox-input': 'stock-checkbox/input-reference.py',
    'regular-checkbox-services': 'stock-checkbox/services.py',
    'regular-radio-intel-reference': 'radio-intel-reference/verify.py',
    'stock-radio-size-reference': 'radio-intel-reference/sizes.py',
    'stock-radio-action-reference': 'radio-intel-reference/action-reentry.py',
    'stock-radio-caption-reference': 'radio-intel-reference/captions.py',
    'stock-radio-constrained-caption-reference': 'radio-intel-reference/constrained-caption.py',
    'stock-radio-grid-reference': 'radio-intel-reference/grid.py',
    'stock-radio-horizontal-reference': 'radio-intel-reference/horizontal.py',
    'stock-radio-navigation-reference': 'radio-intel-reference/navigation.py',
    'regular-field-intel-reference': 'field-intel-reference/verify.py',
    'regular-area-intel-reference': 'area-intel-reference/verify.py',
    'regular-scroller-intel-reference': 'scroller-intel-reference/verify.py',
    'regular-segment-intel-reference': 'segment-intel-reference/verify.py',
    'regular-slider-intel-reference': 'slider-intel-reference/gate.py',
    'regular-popup-intel-reference': 'popup-choice-intel-reference/verify.py',
    'closed-popup-caption-reference': 'closed-popup-caption/verify.py',
    'closed-popup-state-reference': 'closed-popup-state-reference/verify.py',
    'stock-closed-popup-reference': 'stock-closed-popup/original.py',
    'stock-popup-focus-reference': 'stock-popup-focus/original.py',
    'popup-native-dismissal-reference': 'popup-native-dismissal/verify.py',
    'popup-native-work-area-reference': 'popup-native-work-area/verify.py',
    'open-menu-caption-reference': 'menu-caption-reference/verify.py',
    'popup-viewport-reference': 'popup-viewport-intel/verify.py',
}
VERDICT = 'Tiger trace verified'
INPUTS = ROOT / 'docs/tiger/reference-inputs.json'


def verify_pin(name):
    entry = json.loads(INPUTS.read_text())['inputs'][name]
    path = REFERENCE / name
    actual = sha256(path.read_bytes()).hexdigest()
    if actual != entry['sha256']:
        raise RuntimeError(f'Original verifier changed: {name}')
    if entry.get('tracked') and sha256((ROOT / entry['tracked']).read_bytes()).hexdigest() != actual:
        raise RuntimeError(f'Relocated verifier differs from the pinned input: {name}')


def probe_read_only():
    try:
        fd = os.open(__file__, os.O_WRONLY)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return
        raise
    os.close(fd)
    raise RuntimeError('Reference verifier has write access to source')


def run_sandbox(command):
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='replay-', dir=PRIVATE) as temporary:
        scratch = Path(temporary).resolve()
        profile = ('(version 1) (allow default) (deny file-write*) (deny network*) '
                   f'(deny file-read* (subpath {json.dumps(str(ROOT.parent / "aquaos"))})) '
                   f'(allow file-write* (subpath {json.dumps(str(scratch))})) '
                   '(allow file-write-data (literal "/dev/null"))')
        env = {**os.environ, 'TMPDIR': str(scratch), 'XDG_CACHE_HOME': str(scratch),
               'PYTHONDONTWRITEBYTECODE': '1'}
        env.pop('PYTHONOPTIMIZE', None)
        result = subprocess.run(['/usr/bin/sandbox-exec', '-p', profile, *command],
                                cwd=REFERENCE if REFERENCE.is_dir() else ROOT, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=300)
    print(result.stdout, end='', flush=True)
    if result.returncode or result.stdout.splitlines()[-1:] != [VERDICT]:
        print('Tiger verification failed.', file=sys.stderr)
        return 1
    return 0


def verify(name):
    probe_read_only()
    if name == '--probe':
        with tempfile.TemporaryFile() as scratch:
            scratch.write(b'reference scratch probe')
    elif name in ('stock-controls-coverage', 'stock-controls-milestone'):
        check = 'coverage' if name.endswith('coverage') else 'milestone'
        subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'Tests/Tiger/stock-controls.py'), check], check=True)
    elif name in ("default-button-intel-timing", "regular-slider-intel-reference"):
        verify_pin(".aqua-tab-input/" + TASKS[name])
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"]() is not True:
            raise RuntimeError("Original control replay did not pass")
    elif name == "open-menu-caption-reference":
        verify_pin(".aqua-tab-input/" + TASKS[name])
        if runpy.run_path(str(EVIDENCE / TASKS[name]))["verify"](Path(os.environ["TMPDIR"])) is not True:
            raise RuntimeError("Original menu caption replay did not pass")
    else:
        verify_pin(".aqua-tab-input/" + TASKS[name])
        script = EVIDENCE / TASKS[name]
        subprocess.run([sys.executable, '-I', '-B', str(script)], check=True)
    print(VERDICT)


def command(*args):
    return [sys.executable, '-I', '-B', str(Path(__file__).resolve()), *args]


def self_test():
    if run_sandbox(command('--verify', '--probe')):
        raise RuntimeError('Read-only verifier isolation failed')
    for failure in (['/usr/bin/true'], command('--verify', 'missing-original')):
        if not run_sandbox(failure):
            raise RuntimeError('Accepted a missing verification verdict')
    print('Read-only and missing-verdict checks passed.')


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--verify':
        verify(sys.argv[2])
        return 0
    if sys.argv[1:] == ['--self-test']:
        self_test()
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=[*TASKS, 'stock-controls-coverage', 'stock-controls-milestone'])
    options = parser.parse_args()
    return run_sandbox(command('--verify', options.task))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
