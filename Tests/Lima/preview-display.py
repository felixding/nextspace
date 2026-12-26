"""Report the virtual GPU's active mode alongside the preview session output."""

import ctypes as c
import json
import os
from pathlib import Path
import runpy
import sys
import threading


class Resources(c.Structure):
    _fields_ = [('count_fbs', c.c_int), ('fbs', c.POINTER(c.c_uint32)),
                ('count_crtcs', c.c_int), ('crtcs', c.POINTER(c.c_uint32))]


class Crtc(c.Structure):
    _fields_ = [(name, c.c_uint32) for name in ('id', 'buffer', 'x', 'y', 'width', 'height')]
    _fields_ += [('mode_valid', c.c_int)]


def wait_for_desktop(stop, runs, existing):
    # Wait until the initial desktop layout has applied the requested scale.
    while not stop.is_set():
        for run in runs.glob('macbook-preview-*'):
            if run in existing or not (run / 'initial-window-layout.json').is_file():
                continue
            try:
                owner = json.loads((run / 'owner.json').read_text())
                if owner['pid'] == os.getpid():
                    return True
            except (OSError, KeyError, ValueError):
                continue
        stop.wait(.25)
    return False


def watch(stop, runs, existing):
    if not wait_for_desktop(stop, runs, existing):
        return
    drm = c.CDLL('libdrm.so.2')
    drm.drmModeGetResources.argtypes = [c.c_int]
    drm.drmModeGetResources.restype = c.POINTER(Resources)
    drm.drmModeFreeResources.argtypes = [c.POINTER(Resources)]
    drm.drmModeFreeResources.restype = None
    drm.drmModeGetCrtc.argtypes = [c.c_int, c.c_uint32]
    drm.drmModeGetCrtc.restype = c.POINTER(Crtc)
    drm.drmModeFreeCrtc.argtypes = [c.POINTER(Crtc)]
    drm.drmModeFreeCrtc.restype = None

    with open('/dev/dri/card0', 'rb', buffering=0) as display:
        fd = display.fileno()
        resources = drm.drmModeGetResources(fd)
        if not resources:
            return
        ids = resources.contents.crtcs[:resources.contents.count_crtcs]
        drm.drmModeFreeResources(resources)
        previous = None
        while not stop.is_set():
            for ident in ids:
                crtc = drm.drmModeGetCrtc(fd, ident)
                if not crtc:
                    continue
                state = crtc.contents
                mode = (state.width, state.height) if state.mode_valid else None
                drm.drmModeFreeCrtc(crtc)
                if mode:
                    if mode != previous:
                        os.write(1, f'NEXTSPACE_PREVIEW_MODE {mode[0]} {mode[1]}\n'.encode())
                        previous = mode
                    break
            stop.wait(.25)


def main():
    stop = threading.Event()
    runs = Path('/var/tmp/nextspace-native-ui')
    existing = set(runs.glob('macbook-preview-*'))
    worker = threading.Thread(target=watch, args=(stop, runs, existing), daemon=True)
    worker.start()
    try:
        sys.argv = sys.argv[1:]
        runpy.run_path(sys.argv[0], run_name='__main__')
    finally:
        stop.set()
        worker.join(1)


if __name__ == '__main__':
    main()
