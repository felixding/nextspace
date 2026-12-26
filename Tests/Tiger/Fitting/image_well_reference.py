"""Original image-well optical measurements for the common control fitter."""

import math
import sys

import numpy as np

from . import framebuffer_reference, sprite_reference


def compose_caller_image(observation, metadata, frame):
    """Enclose a declared solid caller image on the native backing grid."""
    ref = observation['reference']
    width, height = ref['width'], ref['height']
    l, b, r, t = ((0,0,0,0), (1,2,2,1), (8,8,8,8), (2,2,2,2), (2,2,2,2))[ref['style']]
    cw, ch = width-l-r, height-b-t
    iw, ih = observation['image_size']
    scaling, alignment = ref['scaling'], ref['alignment']
    if scaling == 1:
        iw, ih = cw, ch
    elif scaling == 0 or scaling == 3:
        ratio = min(cw/iw, ch/ih)
        if scaling == 0: ratio = min(1, ratio)
        iw, ih = iw*ratio, ih*ratio

    def nearest(pixel):
        return math.floor(pixel+.5)

    fx = 0 if alignment in (2,4,6) else 1 if alignment in (3,7,8) else .5
    fy = 1 if alignment in (1,2,3) else 0 if alignment in (5,6,7) else .5
    x = nearest(l+(cw-iw)*fx)
    y = nearest(t+(ch-ih)*(1-fy)+ih)-ih if ref['flipped'] else height-nearest(b+(ch-ih)*fy)-ih

    # The native compositor independently aligns the window and its control
    # allocation. Derive the image's remaining subpixel phase from that
    # observed geometry, then intersect the enclosure with the stock clip.
    scale = metadata['scale']/120
    window = metadata['window']
    ax = (metadata['rect'][0]-window['x'])*scale
    ay = (metadata['rect'][1]-window['y'])*scale
    dx, dy = ax-nearest(ax), ay-nearest(ay)
    if metadata['bottom_origin']:
        extent = metadata['rect'][3]*scale
        dy += math.ceil(extent)-nearest(extent)

    def enclosure(start, end, offset, clip_start, clip_end, limit):
        tolerance = 1/4096
        lower = max(0, nearest(clip_start*scale+offset), math.floor(start*scale+offset+tolerance))
        upper = min(limit, nearest(clip_end*scale+offset), math.ceil(end*scale+offset-tolerance))
        return lower, upper

    left, right = enclosure(x, x+iw, dx, l, width-r, frame.shape[1])
    top, bottom = enclosure(y, y+ih, dy, t, height-b, frame.shape[0])
    expected = frame.copy()
    expected[top:bottom, left:right] = observation['image_color']
    return expected


def strips(task, state):
    # The original four-part replay selects these materials and divides the
    # corners at x=9 and y=13. The middle is an eight-row vertical period.
    corners, horizontal, vertical, center = (
        sprite_reference.theme_frame(task, resource, state)
        for resource in (2047, 2048, 2049, 2050))
    if (corners.shape, horizontal.shape, vertical.shape, center.shape) != (
            (21, 18, 4), (21, 8, 4), (8, 18, 4), (32, 32, 4)):
        raise ValueError('Original four-part image-well geometry changed')
    if not np.all(center == center[0, 0]):
        raise ValueError('Original image-well center is not a uniform optical field')
    cap = np.concatenate((corners[:, :9], horizontal, corners[:, 9:]), axis=1)
    middle = np.concatenate((vertical[:, :9], center[:8, :1], vertical[:, 9:]), axis=1)
    return cap[:13].copy(), middle, cap[13:].copy()


def focus_material(task, graphite, face=None):
    """Exercise the same original AppKit focus style and RIP window overlay."""
    for name in ('checkbox-draw-trace/appkit.py', 'checkbox-focus-exact/quartz_probe.py',
                 'checkbox-focus-transition/verify.py'):
        task.verify_pin('.aqua-tab-input/'+name)
    sys.path[:0] = [str(task.EVIDENCE / name) for name in
                    ('checkbox-draw-trace', 'checkbox-focus-exact')]
    import quartz_probe
    from appkit import Button, dvd_inputs, switch_cells

    if face is None:
        top, _, bottom = strips(task, 0)
        face = np.concatenate((top, bottom))
    height, width = face.shape[:2]
    pad = 3
    quartz_probe.IMAGE_BOUNDS = (20, 20, width, height)
    quartz_probe.RING_BOUNDS = (20-pad, 20-pad, width+2*pad, height+2*pad)
    inputs = dvd_inputs()
    button = Button(inputs)
    _, _, checkbox = switch_cells(inputs['find'])[0]
    button.configure(checkbox, tint=6 if graphite else 1)
    # The image-cell replay proved the same style selector and arguments.
    button.call('__NSSetFocusRingStyle', button.view, 2, 8)
    _, style, color = next(op for op in button.ops if op[0] == 'focus')
    if style[:3] != (0, graphite, 2):
        raise ValueError('Original image-well focus style changed')

    probe = quartz_probe.WindowFocus(inputs, 0x1004)
    shape = (height+2*pad, width+2*pad)
    count = shape[0]*shape[1]
    target = probe.reserve(count*4)

    def overlay(shade):
        encoded = bytes((shade,shade,shade,255)[c] for _ in range(count) for c in probe.byte_order)
        probe.write(probe.target+0x28, '2I', shape[1]*4, target)
        probe.cpu.mem_write(target, encoded)
        probe.blit_calls.clear()
        mask = probe.source_ring(face[:,:,3].tobytes(), quartz_probe.IMAGE_BOUNDS,
                                 quartz_probe.IMAGE_BOUNDS, style, color)
        if (probe.draws[-1] != ('halo', False, quartz_probe.RING_BOUNDS, 2, style[3]) or
                probe.blit_calls != probe.expected_blit_calls):
            raise ValueError('Original image-well RIP overlay route changed')
        raw = np.frombuffer(probe.cpu.mem_read(target, len(encoded)), np.uint8).reshape(*shape, 4)
        return raw[:,:,probe.channel_indices].copy(), np.frombuffer(mask,np.uint8).reshape(shape).copy()

    black, coverage = overlay(0)
    white, second = overlay(255)
    delta = white.astype(int)-black.astype(int)
    if not np.array_equal(coverage, second) or np.any(delta != delta[:,:,:1]):
        raise ValueError('Original image-well focus is not a stable premultiplied overlay')
    rgba = np.concatenate((black, (255-delta[:,:,:1]).astype(np.uint8)), axis=2)
    return face, coverage, rgba


def prepare_reference(case, task):
    settings = case['reference']
    if 'focus_graphite' in settings:
        face, mask, halo = focus_material(task, settings['focus_graphite'])
        name = case['layers'][0]['profile']
        pad = case['layers'][0]['halo_inset']
        width, height = case['cell_size']
        background = np.empty((height, width, 3), np.uint8)
        background[:] = settings['background']
        result = sprite_reference.over(background, np.pad(face,((pad,pad),(pad,pad),(0,0))))
        return {'reference':sprite_reference.over(result, halo), 'backdrop':background,
                name:face, name+'_halo_mask':mask, name+'_halo_rgba':halo}
    if 'strip' not in settings:
        return framebuffer_reference.prepare_reference(case, task)
    # Reference-only measurements of the original optical primitives. The
    # fitter supplies independent geometry and the resulting C renderer.
    face = strips(task, settings['state'])[settings['strip']]
    width, height = case['cell_size']
    if face.shape != (height, width, 4):
        raise ValueError('Registered image-well optical primitive has the wrong size')
    background = np.empty((height, width, 3), np.uint8)
    background[:] = settings['background']
    return {'reference': sprite_reference.over(background, face),
            'backdrop': background, case['layers'][0]['profile']: face}
