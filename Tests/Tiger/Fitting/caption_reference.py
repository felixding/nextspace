"""Evaluate native caption coverage using the pinned original text replay."""
import sys
import tempfile
from pathlib import Path

import numpy as np


def prepare_reference(case, task):
    settings=case['reference']
    path=settings['path'];task.verify_pin(path)
    for file in ('title_raster.py','font-outlines.c'):
        task.verify_pin('.aqua-tab-input/tiger-title-text/'+file)
    sys.path[:0]=[str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'),str(task.EVIDENCE/'tiger-title-text')]
    from PIL import Image
    from title_raster import TitleRaster
    pixels=np.asarray(Image.open(task.REFERENCE/path).convert('RGB'))
    x,y=settings['origin'];w,h=case['cell_size']
    reference=pixels[y:y+h,x:x+w].copy()
    paper=pixels[y:y+h,settings['backing_x'],:]
    if np.any(paper!=paper[:,:1]):raise ValueError('Caption requires neutral backing')
    backdrop=np.repeat(paper[:,:1],w,axis=1)
    with tempfile.TemporaryDirectory() as directory:
        raster=TitleRaster(case['title'],Path(directory),settings.get('point_size',13))
        glyphs=[];remaining=np.full((h,w),255,np.uint8)
        sequential=backdrop.copy()
        for left,top,gw,gh,ink in raster.masks(case['title'],settings['text_start'],settings['baseline']):
            left-=settings.get('text_origin_x',0)
            glyph=np.zeros((h,w),np.uint8)
            glyph[top:top+gh,left:left+gw]=np.frombuffer(ink,np.uint8).reshape(gh,gw)
            glyphs.append(glyph)
            remaining=(remaining.astype(np.uint16)*(255-glyph)//255).astype(np.uint8)
            sequential=(sequential.astype(np.uint16)*(255-glyph)//255).astype(np.uint8)
    combined=(backdrop.astype(np.uint16)*remaining//255).astype(np.uint8)
    if not np.array_equal(combined,reference[:,:,0]):
        if not np.array_equal(sequential,reference[:,:,0]):
            raise ValueError('Native original replay does not reproduce the screenshot')
        # Original glyph composition rounds after each overlapping glyph.
        # Select the nearest equivalent single-mask value on this backing.
        mismatch=np.argwhere(combined!=sequential)
        for y,x in mismatch:
            values=[v for v in range(256) if int(backdrop[y,x])*v//255==int(sequential[y,x])]
            remaining[y,x]=min(values,key=lambda v:abs(v-int(remaining[y,x])))
    return {'reference':reference,'backdrop':backdrop,'ink':255-remaining,'glyph_ink':np.stack(glyphs)}
