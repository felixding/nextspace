"""Compare the complete exterior of a native Tiger rectangular popup shadow."""
import sys

import numpy as np

from .combo_reference import original


def prepare_reference(case, task):
    settings = case['reference']
    sys.path.insert(0, str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image

    def capture(path):
        task.verify_pin(path)
        return np.asarray(Image.open(task.REFERENCE/path).convert('RGB'), np.uint8).copy()

    opened = capture(settings['open_path'])
    backdrop = capture(settings['closed_path'])
    if 'field_crop' in settings:
        fx, fy, fw, fh = settings['field_crop']
        if settings.get('held_path'):
            held = capture(settings['held_path'])
            hx, hy = settings['held_origin']
            field = held[hy:hy+fh, hx:hx+fw]
        else:
            # Replay the combo's original focused, held blue arrow on
            # graphite Appearance when no matched held capture is available.
            field, *_ = original(task).paint(fw-6, fh-6, size=0, tint=1,
                                             focus_tint=6, held=True,
                                             focused=True, caret=True)
            field = np.asarray(field, np.uint8)[:, :, :3]
        if field.shape != (fh, fw, 3):
            raise ValueError('Original closed backing differs from its allocation')
        backdrop[fy:fy+fh, fx:fx+fw] = field
    if settings.get('caret_sample'):
        # The same native control has two captured insertion-point phases.
        # Transfer only the caret column between the corresponding positions.
        caret = settings['caret_sample']
        frame = capture(caret['path'])
        sx, sy, sw, sh = caret['source']
        dx, dy = caret['destination']
        backdrop[dy:dy+sh, dx:dx+sw] = frame[sy:sy+sh, sx:sx+sw]

    x, y, w, h = settings['panel']
    margin = settings['margin']
    bounds = (slice(y-margin, y+h+margin), slice(x-margin, x+w+margin))
    observed = np.ascontiguousarray(opened[bounds])
    backdrop = np.ascontiguousarray(backdrop[bounds])
    alpha = np.zeros((h+2*margin, w+2*margin), np.uint8)
    value = settings.get('panel_alpha', 255)
    if not isinstance(value, int) or not 1 <= value <= 255:
        raise ValueError('Invalid rectangular popup panel alpha')
    alpha[margin:margin+h, margin:margin+w] = value
    if observed.shape != backdrop.shape or observed.shape[:2] != alpha.shape:
        raise ValueError('Original popup crop is incomplete')
    # The list interior contains arbitrary text and a native scroller. This
    # measurement compares every exterior pixel, including covered controls.
    reference = observed.copy()
    reference[alpha != 0] = backdrop[alpha != 0]
    return {'reference': reference, 'backdrop': backdrop, 'alpha': alpha,
            'observed': observed}
