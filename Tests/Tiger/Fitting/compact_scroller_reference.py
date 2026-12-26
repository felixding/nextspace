"""Original 11-point vertical NSScroller geometry and compact cap primitives."""
import os
import sys

import numpy as np

from .scroller_reference import original_model, compose_source


def measure(settings, reference_root):
    os.environ.setdefault('LIBUNICORN_PATH', str(reference_root/'.aqua-tab-input/scroller-trace'))
    app, atlas_data, read_frame = original_model(reference_root)
    length = settings['length']
    enabled = settings['enabled']
    active = settings['active']
    tint = settings['tint']
    pressed = settings.get('pressed', 0)
    app.register('-[NSScroller setControlSize:]', '-[NSScroller controlSize]')
    app.configure(length=float(length), enabled=enabled, active=active, variant=3,
                  tint=tint, value=settings['value'], proportion=settings['proportion'])
    app.method('setControlSize:', 1)
    app.rect = (0., 0., 11., float(length))
    app.write(app.view + 8, '4f', *app.rect)
    app.write(app.view + 0x18, '4f', *app.rect)
    app.method('checkSpaceForParts')
    app.method('setFloatValue:knobProportion:', float(settings['value']),
               float(settings['proportion']))
    assert app.method('controlSize') == 1
    usable = app.method('usableParts')
    parts = [app.method('rectForPart:', part, rect=True) for part in range(1, 7)]
    app.method('drawRect:', *app.rect)
    operations = list(app.draw_ops)
    arrow_resource = 474
    arrow_frame = 0 if active else 3
    if pressed and active and usable:
        app.method('drawArrow:highlightPart:', 0, int(pressed == 4))
        arrow_resource, arrow_frame = app.draw_ops[-1][2]
        assert arrow_resource == (2784 if tint == 6 else 474)
        assert arrow_frame == (4 if pressed == 4 else 1)
        operations = [op[:2] + ((arrow_resource, arrow_frame),) + op[3:]
                      if op[0] == 'composite' and op[2][0] == 474 else op
                      for op in operations]

    def orient(image):
        return np.ascontiguousarray(image.transpose(1, 0, 2))

    reference = orient(compose_source(atlas_data, app.atlas, read_frame,
                                      operations, 11, length))
    profiles = {}
    layers = []

    def sprite(resource, frame):
        width, height, data = read_frame(atlas_data, app.atlas, (resource, frame))
        return orient(np.frombuffer(data, np.uint8).reshape(height, width, 4))

    def add(name, material, start, width, caps):
        profiles[name] = np.ascontiguousarray(material)
        layers.append(dict(profile=name, origin=[int(start), 0], width=int(width),
                           cap_widths=list(caps)))

    if not usable:
        add('disabled', sprite(2620, 1), 0, length, (0, 8, 0))
        return reference, profiles, layers, parts

    track = parts[5]
    track_caps = sprite(2610, 0)
    add('track', np.concatenate((track_caps[:, :8], sprite(2620, 0),
                                 track_caps[:, 8:]), axis=1),
        track[1], track[3], (8, 8, 8))
    add('start', sprite(475, 0), 0, 14, (0, 14, 0))
    end_name = f'end_{"graphite_" if arrow_resource == 2784 else ""}{arrow_frame}'
    add(end_name, sprite(arrow_resource, arrow_frame), length - 34, 34, (0, 34, 0))
    if usable == 2:
        knob = parts[1]
        position, span = int(knob[1]), int(knob[3])
        if active:
            phase = position % 12
            cap_resource, tile_resource = (10261, 10281) if tint == 6 else (2630, 2660)
            caps = sprite(cap_resource, phase)
            tile = np.roll(sprite(tile_resource, 0), -((position + 9) % 12), axis=1)
            name = f'thumb_{"graphite" if tint == 6 else "blue"}_{phase:02d}'
            period = 12
        else:
            caps, tile = sprite(2640, 0), sprite(2670, 0)
            name, period = 'thumb_inactive', 8
        add(name, np.concatenate((caps[:, :10], tile, caps[:, 10:]), axis=1),
            position, span, (10, period, 10))
    return reference, profiles, layers, parts


def prepare_reference(case, task):
    for name in ('scroller-trace/replay.py', 'scroller-trace/pixels.py',
                 'pane-caption-proof/machine.py', 'pane-caption-proof/trace.py'):
        task.verify_pin('.aqua-tab-input/' + name)
    settings = case['reference']
    reference, profiles, layers, parts = measure(settings, task.REFERENCE)
    if [list(part) for part in parts] != settings['parts']:
        raise ValueError('Original compact scroller geometry changed')
    normalized = [{k: v for k, v in layer.items() if k != 'smooth_uniform_fill'}
                  for layer in case['layers']]
    if layers != normalized:
        raise ValueError('Original compact scroller drawing geometry changed')
    if settings.get('path'):
        path = settings['path']
        task.verify_pin(path)
        sys.path.insert(0, str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
        from PIL import Image
        image = np.asarray(Image.open(task.REFERENCE/path).convert('RGB'), np.uint8)
        x, y, w, h = settings['crop']
        captured = np.ascontiguousarray(image[y:y+h, x:x+w].transpose(1, 0, 2))
        if not np.array_equal(reference, captured):
            raise ValueError('Original compact scroller replay differs from its actual framebuffer')
        reference = captured
    return {'reference': reference, 'backdrop': np.full_like(reference, 255), **profiles}
