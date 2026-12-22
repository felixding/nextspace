"""Read the pinned native 8H1619 Find-panel indicator and its backing."""
import sys
import numpy as np


def prepare_reference(case, task):
    sys.path.insert(0, str(task.EVIDENCE / 'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    capture = case['reference']['capture']
    path = case['reference'].get('path', '.aqua-tab-input/checkbox-intel-qa/raw/' + capture + '.png')
    task.verify_pin(path)
    pixels = np.asarray(Image.open(task.REFERENCE / path).convert('RGB'))
    x, y = case['reference']['origin']
    width, height = case['cell_size']
    reference = pixels[y:y+height, x:x+width].copy()
    backing = pixels[y:y+height, x-4, :]
    if not np.array_equal(backing[:,0], backing[:,1]) or not np.array_equal(backing[:,0], backing[:,2]):
        raise ValueError('Expected neutral Find panel backing')
    return {'reference': reference, 'backdrop': np.repeat(backing[:,:1], width, axis=1)}
