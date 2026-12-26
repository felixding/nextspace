"""Measure original 32-bit AppKit shared-image primitives during fitting.

The original bitmap and registry remain in the private reference harness.
Only the common fitter's independently modelled optical parameters can be
exported. A framebuffer capture may additionally verify the original replay.
"""

from functools import lru_cache
from hashlib import sha256
from struct import iter_unpack, unpack_from
import sys

import numpy as np

from .sprite_reference import over, screenshot


@lru_cache(maxsize=2)
def atlas(task):
    for path in ('.aqua-tab-input/pane-caption-proof/trace.py',
                 '.aqua-tab-input/brushed-metal/unfocused-shadow/inspect-macho.py',
                 'preview/tiger_iso.py'):
        task.verify_pin(path)
    sys.path[:0] = [str(task.EVIDENCE / path) for path in
                   ('pane-caption-proof', 'brushed-metal/unfocused-shadow/packages')]
    from trace import c_string, dvd_inputs, parse_image
    image = parse_image(dvd_inputs('AppKit')['AppKit'])
    if sha256(image.data).hexdigest() != '163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8':
        raise ValueError('Original Intel 8H1619 AppKit has changed')

    # _checkBuiltInIcons entries identify named rectangles, while
    # _initWithSharedBitmap:rect: supplies the pixel offset and orientation.
    entries = {}
    base = image.symbols['_builtInIcons']
    for pointer, x, y, width, height, surface, _, _ in iter_unpack('<I4HBBH', image.bytes_at(base, 0x183 * 16)):
        if pointer and surface == 7:
            name = c_string(image, pointer)
            if name in entries:
                raise ValueError(f'Ambiguous original image name {name}')
            entries[name] = (x, y, width, height)
    address, length, *_ = image.sections[b'__IMAGE', b'__fullcolor_alph']
    data = image.bytes_at(address, length)
    width, height, samples, bits, pixel_bits, has_alpha, stride = unpack_from('>HH4BI', data)
    if (samples, bits, pixel_bits, has_alpha, stride) != (4, 8, 32, 1, width * 4):
        raise ValueError('Unexpected original full-color alpha atlas format')
    pixels = np.frombuffer(data, np.uint8, offset=12, count=stride*height).reshape(height, width, 4)
    if np.any(pixels[:, :, :3] > pixels[:, :, 3:]):
        raise ValueError('Expected original premultiplied pixels')
    return entries, pixels


def material(task, name):
    entries, pixels = atlas(task)
    x, y, width, height = entries[name]
    top = pixels.shape[0] - y - height
    if not (0 <= top < top + height <= pixels.shape[0] and 0 <= x < x + width <= pixels.shape[1]):
        raise ValueError('Original AppKit image exceeds the shared surface')
    return np.ascontiguousarray(pixels[top:top+height, x:x+width])


def prepare_reference(case, task):
    reference = case['reference']
    optical = material(task, reference['image_name'])
    width, height = case['cell_size']
    if optical.shape != (height, width, 4):
        raise ValueError('Named AppKit image differs from the registered geometry')
    background = np.empty((height, width, 3), np.uint8)
    background[:] = reference.get('background', [255, 255, 255])
    expected = over(background, optical)
    if 'path' in reference:
        measured = screenshot(task, reference['path'], reference['crop'])
        if not np.array_equal(measured, expected):
            raise ValueError('Original AppKit image replay differs from the native framebuffer')
        expected = measured
    result = {'reference': expected, 'backdrop': background}
    if case.get('layers'):
        result[case['layers'][0]['profile']] = optical
    return result
