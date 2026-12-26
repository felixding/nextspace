"""Original Intel search-cell optical and framebuffer measurements.

The resources and Quartz replay are private evaluation inputs. The common
cap-composition fitter independently reconstructs each optical field.
"""
from functools import lru_cache
from gzip import decompress
from io import BytesIO
import runpy
import sys
from struct import iter_unpack

import numpy as np

from .sprite_reference import compose, theme_frame


@lru_cache(maxsize=1)
def original(root):
    evidence = root / '.aqua-tab-input'
    replay = runpy.run_path(str(evidence / 'stock-search-field/replay.py'))
    native = replay['SearchMachine'](replay['dvd_inputs']('AppKit', 'Foundation', 'CoreGraphics'))
    start = native.app.symbols['_gThemeResourceTable']
    end = min(addr for addr in native.app.symbols.values() if addr > start)
    table = {key: (resource, frame) for key, resource, frame in
             iter_unpack('<IHH', native.cpu.mem_read(start, end - start)) if resource}
    return replay, native, table


def image(task, key):
    _, _, table = original(task.REFERENCE)
    resource, frame = table[key]
    return theme_frame(task, resource, frame)


def bezel_parts(task, part, dim):
    key = part << 19 | (4 if dim else 0)
    return tuple(image(task, key + offset) for offset in (0, 0x2000, 0x1000))


def expanded_bezel(task, part, width, dim=False):
    left, fill, right = bezel_parts(task, part, dim)
    extent = width - left.shape[1] - right.shape[1]
    if extent < 0:
        raise ValueError('Registered search width cannot contain both complete caps')
    center = np.tile(fill, (1, (extent + fill.shape[1] - 1) // fill.shape[1], 1))[:, :extent]
    return np.concatenate((left, center, right), axis=1)


@lru_cache(maxsize=1)
def ring_replay(root):
    replay = runpy.run_path(str(root / '.aqua-tab-input/stock-field-focus/replay.py'))
    ring = replay['Ring']()
    quartz = ring.quartz
    def mask():
        quartz.cpu.mem_write(quartz.buffer, ring.search_mask)
    quartz.hook_at(quartz.rip.symbols['_rips_f_DrawRing'], mask)
    return ring, replay['BLIT'], replay['Image']


@lru_cache(maxsize=32)
def focus_plane(task, part, width, tint):
    face = expanded_bezel(task, part, width)
    height = face.shape[0]
    # The original ring harness takes a thirteen-point larger destination.
    # Preserve the actual mask origin, then retain every pixel of the ring
    # in the symmetric four-point exterior used by the installed renderer.
    mask = np.zeros((height + 13, width + 13), np.uint8)
    mask[4:4 + height, 5:5 + width] = face[:, :, 3]
    ring, blit, Image = ring_replay(task.REFERENCE)
    ring.calls.clear()
    ring.search_mask = mask.tobytes()
    rendered = np.array(ring.quartz.composite(Image.new('RGBA', (width + 13, height + 13)),
                        ring.original.styles[tint], (5, 4, width, height)))
    if tuple(ring.calls) != blit or np.any(rendered[height + 8:]) or np.any(rendered[:, :1]) or np.any(rendered[:, width + 9:]):
        raise ValueError('Original ring exceeds the measured exterior or changed the compositor')
    return rendered[:height + 8, 1:width + 9].copy()


@lru_cache(maxsize=1)
def disabled_blend(root):
    replay, native, _ = original(root)
    return replay['disabled_icon_compositor'](native.images['CoreGraphics'].data)


def disabled_button(task, raw):
    # Recover premultiplied coverage by replaying the disabled transparency
    # layer over two opaque destinations with the original Quartz kernel.
    blend = disabled_blend(task.REFERENCE)
    values = [tuple(int(v) for v in pixel) for pixel in raw.reshape(-1, 4)]
    results = {value: (blend(value, (0, 0, 0)), blend(value, (255, 255, 255))) for value in set(values)}
    black, white = (np.asarray([results[value][i] for value in values], dtype=np.int16) for i in range(2))
    alpha = 255 - (white - black)
    if np.any(alpha != alpha[:, :1]) or np.any(black > alpha):
        raise ValueError('Original disabled icon cannot be composited from its measured optical layer')
    return np.concatenate((black, alpha[:, :1]), axis=1).astype(np.uint8).reshape(raw.shape)


def material(task, spec, widths):
    kind = spec['kind']
    if kind == 'bezel':
        parts = bezel_parts(task, spec['part'], spec['dim'])
        # Collapse a truly uniform center to a single logical column. A
        # textured fill retains its original period and phase instead.
        left, tile, right = widths
        l, c, r = parts
        if tile != c.shape[1]:
            if tile != 1 or np.any(c != c[:, :1]):
                raise ValueError('Nonuniform search-bezel fill cannot collapse to one column')
            c = c[:, :1]
        if (left, right) != (l.shape[1], r.shape[1]):
            raise ValueError('Original cap widths changed')
        return np.concatenate((l, c, r), axis=1)
    if kind == 'button':
        raw = image(task, spec['key'])
        return disabled_button(task, raw) if spec.get('disabled') else raw
    if kind == 'focus':
        plane = focus_plane(task, spec['part'], 120, spec['tint'])
        l, tile, r = widths
        middle = plane[:, l:-r]
        if tile != 1 or np.any(middle != middle[:, :1]):
            raise ValueError('Original focus material is not a cap and uniform fill')
        return np.concatenate((plane[:, :l], middle[:, :1], plane[:, -r:]), axis=1)
    if kind == 'paper':
        return np.full((spec['height'], 1, 4), 255, np.uint8)
    raise ValueError(f'Unknown search optical layer {kind}')


def captured(task, spec):
    sys.path.insert(0, str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    task.verify_pin(spec['path'])
    path = task.REFERENCE / spec['path']
    data = BytesIO(decompress(path.read_bytes())) if path.suffix == '.gz' else path
    with Image.open(data) as image:
        x, y, w, h = spec['crop']
        if x < 0 or y < 0 or x + w > image.width or y + h > image.height:
            raise ValueError('Search screenshot crop exceeds the original framebuffer')
        return np.array(image.convert('RGB').crop((x, y, x + w, y + h)), np.uint8)


def prepare_reference(case, task):
    task.verify_pin('.aqua-tab-input/stock-search-field/replay.py')
    task.verify_pin('.aqua-tab-input/stock-field-focus/replay.py')
    task.verify_pin('preview/extract-artwork.py')
    ref = case['reference']
    w, h = case['cell_size']
    backdrop = np.empty((h, w, 3), np.uint8)
    backdrop[:] = ref['background']
    if 'background_rows' in ref:
        pattern=np.array(ref['background_rows'],np.uint8)
        backdrop[:]=pattern[np.arange(h)%len(pattern),None,:]
    materials = {layer['profile']: material(task, case['materials'][layer['profile']], layer['cap_widths'])
                 for layer in case['layers']}
    expected = compose(backdrop, case['layers'], materials)
    if ref.get('focused'):
        # Independently replay the complete mask at this allocation before
        # accepting its reusable fitted cap geometry.
        focus_layer = next(layer for layer in case['layers'] if layer['profile'].startswith('focus_'))
        spec = case['materials'][focus_layer['profile']]
        actual = focus_plane(task, spec['part'], ref['width'], spec['tint'])
        l, _, r = focus_layer['cap_widths']
        primitive = materials[focus_layer['profile']]
        reflow = np.concatenate((primitive[:, :l], np.repeat(primitive[:, l:l + 1], w - l - r, axis=1), primitive[:, -r:]), axis=1)
        if not np.array_equal(actual, reflow):
            raise ValueError('Original focused search field does not share the registered caps')
    for capture in ([ref] if 'path' in ref else []) + ref.get('backdrop_captures', []):
        paper = backdrop.copy()
        if capture is not ref and 'background' in capture:paper[:]=capture['background']
        actual = captured(task, capture)
        target = compose(paper, case['layers'], materials)
        if not np.array_equal(actual, target):
            changed = int(np.any(actual != target, axis=2).sum())
            raise ValueError(f"Original search framebuffer differs from the replay in {changed} pixels ({case['name']})")
        if capture is ref:
            expected = actual
    return {'reference': expected, 'backdrop': backdrop, **materials}
