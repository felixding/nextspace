"""Replay the shared AppKit square bezel on explicit original backdrops."""

from functools import lru_cache
from math import ceil
import sys

import numpy as np


@lru_cache(maxsize=2)
def original(task):
    provider = '.aqua-tab-input/tiger-square-field-provider/source_replay.py'
    task.verify_pin(provider)
    sys.path.insert(0, str((task.REFERENCE / provider).parent))
    from source_replay import Original, word, Image
    return Original(), word, Image


def prepare_reference(case, task):
    oracle, word, Image = original(task)
    settings = case['reference']
    width, height = settings['width'], settings['height']
    pad = 4
    expected_size = [ceil(width)+2*pad, ceil(height)+2*pad]
    if case['cell_size'] != expected_size:
        raise ValueError('Square bezel replay differs from the original allocation')
    backing = tuple(settings['background'])
    paper = Image.new('RGBA', expected_size, backing+(255,))
    if settings['focused']:
        if width!=int(width) or height!=int(height):
            raise ValueError('Original fractional focus-ring coverage requires a native capture')
        paper = oracle.quartz.composite(paper, oracle.styles[6 if settings['graphite'] else 1],
                                       (pad, pad, int(width), int(height)))
    reference = np.array(paper.convert('RGB'),np.uint8)
    def fill_rect(x,y,w,h,ink,single=False):
        # Original CGContextFillRects submits logical rectangles. Evaluate
        # fractional edges against the known backing with pixel-area coverage.
        x,y=x+pad,y+pad
        columns=np.arange(reference.shape[1])
        rows=np.arange(reference.shape[0])
        horizontal=np.maximum(0,np.minimum(columns+1,x+w)-np.maximum(columns,x))
        vertical=np.maximum(0,np.minimum(rows+1,y+h)-np.maximum(rows,y))
        # The saved original demonstrates distinct coverage quantization
        # for the single-rectangle and batched Quartz drawing paths.
        alpha=np.minimum(255,np.floor(vertical[:,None,None]*horizontal[None,:,None]*(255 if single else 256))).astype(np.int32)
        # Reproduce the independently observed two fixed-point products.
        source = np.asarray(ink[:3],np.int32)*alpha
        under = reference.astype(np.int32)*(255-alpha)
        mixed = (source+source//256+under+under//256+2)//256
        reference[:] = np.where(alpha==255,ink[:3],np.where(alpha==0,reference,mixed))
    if settings['drawsBackground']:
        ink = tuple(settings[key] for key in ('red', 'green', 'blue'))+(255,)
        fill_rect(0,0,width,height,ink,True)
    if settings['bordered']:
        # The original date picker specifies NSFrameRectWithWidth(rect, 1).
        for x, y, w, h in ((0, 0, width, 1), (0, 1, 1, height-2),
                            (width-1, 1, 1, height-2), (0, height-1, width, 1)):
            fill_rect(x,y,w,h,(0,0,0))
    elif settings['bezeled']:
        field = oracle.field
        field.ops.clear()
        field.call('__NSDrawCarbonThemeBezel', *map(word, (0., 0., float(width), float(height))),
                   int(settings['editable']), 1)
        color = None
        for op in field.ops:
            if op[0] == 'cg-color':
                color = oracle.quartz.device_gray(op[1])
            elif op[0] == 'cg-fill' and color is not None:
                for x, y, w, h in op[1:]:
                    fill_rect(x,y,w,h,color,len(op)==2)
            else:
                raise ValueError(f'Unresolved original square bezel operation {op}')
    backdrop = np.empty_like(reference)
    backdrop[:] = backing
    return {'reference': np.ascontiguousarray(reference), 'backdrop': backdrop}
