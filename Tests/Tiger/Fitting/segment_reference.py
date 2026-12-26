"""Reference adapter for the source-ordered native segmented control."""
from functools import lru_cache
from pathlib import Path
import runpy
import sys
import tempfile

import numpy as np


@lru_cache(maxsize=1)
def primitives(task):
    relative='.aqua-tab-input/segment-intel-reference/extract.py'
    task.verify_pin(relative)
    return runpy.run_path(str(task.REFERENCE/relative))['source_parts']()


def screenshot(task,path):
    task.verify_pin(path)
    sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    return np.array(Image.open(task.REFERENCE/path).convert('RGB'))


def captured_caption(case,task):
    settings=case['reference'];w,h=case['cell_size']
    pixels=screenshot(task,settings['path'])
    x,y=settings['origin'];reference=pixels[y:y+h,x:x+w].astype(int)
    bx,by=settings['blank_origin'];paper=pixels[by:by+h,bx:bx+w].astype(int)
    for name in ('title_raster.py','font-outlines.c'):
        task.verify_pin('.aqua-tab-input/tiger-title-text/'+name)
    sys.path.insert(0,str(task.EVIDENCE/'tiger-title-text'))
    from title_raster import TitleRaster
    with tempfile.TemporaryDirectory() as temporary:
        raster=TitleRaster(case['title'],Path(temporary),13)
        glyphs=[];remaining=np.full((h,w),255,np.uint8);sequential=paper.copy()
        for left,top,gw,gh,ink in raster.masks(case['title'],settings['text_start'],settings['baseline']):
            glyph=np.zeros((h,w),np.uint8)
            glyph[top:top+gh,left:left+gw]=np.frombuffer(ink,np.uint8).reshape(gh,gw)
            glyphs.append(glyph)
            remaining=(remaining.astype(np.uint16)*(255-glyph)//255).astype(np.uint8)
            sequential=sequential*(255-glyph[:,:,None].astype(int))//255
    if not np.array_equal(sequential,reference):raise ValueError('Original caption replay differs from native capture')
    mismatches=np.any(paper*remaining[:,:,None].astype(int)//255!=reference,axis=2)
    for yy,xx in zip(*np.where(mismatches)):
        valid=[value for value in range(256) if np.array_equal(paper[yy,xx]*value//255,reference[yy,xx])]
        if not valid:raise ValueError('Original caption needs sequential glyph composition')
        remaining[yy,xx]=min(valid,key=lambda value:abs(value-int(remaining[yy,xx])))
    return {'reference':np.repeat(remaining[:,:,None],3,axis=2),'backdrop':np.full((h,w),255,np.uint8),
            'ink':255-remaining,'glyph_ink':np.stack(glyphs)}


def focus_primitive(case,task,layer,reference):
    settings=case['reference'];w,h=case['cell_size']
    blank=screenshot(task,settings['blank_path'])
    x,y=settings['origin'];base=blank[y:y+h,x:x+w].astype(int)
    mask=np.full(base.shape[:2],-1)
    color=np.array([100,139,173,204])
    for coverage in range(0,256,3):
        source=(color*coverage+254)//255
        value=source[:3]+base*(255-source[3])//255
        hit=np.all(value==reference,axis=2)&(mask<0)
        mask[hit]=coverage
    if np.any(mask<0):raise ValueError('Original focus ring has unresolved coverage')
    x,y=layer['origin'];width=layer['width']
    raw=((mask[y:y+30,x:x+width,None]*color+254)//255).astype(np.uint8)
    left,tile,right=layer['cap_widths']
    body=raw[:,left:width-right]
    if not np.array_equal(body,np.tile(body[:,:tile],(1,(body.shape[1]+tile-1)//tile,1))[:,:body.shape[1]]):
        raise ValueError('Focus ring repeat is not exact')
    return np.ascontiguousarray(np.concatenate((raw[:,:left],body[:,:tile],raw[:,width-right:]),axis=1))


def prepare_reference(case,task):
    if case.get('model')=='standalone-caption':return captured_caption(case,task)
    settings=case['reference'];width,height=case['cell_size'];arrays={}
    if 'path' in settings:
        pixels=screenshot(task,settings['path'])
        x,y=settings['origin'];reference=pixels[y:y+height,x:x+width].copy()
        if settings.get('alternate_path'):
            alternate=screenshot(task,settings['alternate_path'])
            cx,cy,cw,ch=settings['cursor_rect']
            rx,ry=cx-x,cy-y
            reference[ry:ry+ch,rx:rx+cw]=alternate[cy:cy+ch,cx:cx+cw]
        bx,by=settings['backdrop_origin'];backdrop=pixels[by:by+height,bx:bx+width].copy()
    else:
        backdrop=np.full((height,width,3),settings['gray'],np.uint8)
        reference=backdrop.copy()
    for layer in case['layers']:
        name=layer['profile']
        if layer.get('focus_overlay'):
            arrays[name]=focus_primitive(case,task,layer,reference)
        else:
            source=layer.get('source',name)
            w,h,data=primitives(task)[source];face=np.frombuffer(data,np.uint8).reshape(h,w,4)
            phase=layer.get('phase',0)
            if phase:face=np.roll(face,-phase,axis=1)
            arrays[name]=np.ascontiguousarray(face)
    if 'path' not in settings:
        for layer in case['layers']:
            source=arrays[layer['profile']]
            x,y=layer['origin'];w=layer['width'];h=source.shape[0]
            left,tile,right=layer['cap_widths'];length=w-left-right
            raw=np.concatenate((source[:,:left],source[:,left+np.arange(length)%tile],source[:,left+tile:]),axis=1).astype(int)
            destination=reference[y:y+h,x:x+w]
            destination[:]=raw[:,:,:3]+destination.astype(int)*(255-raw[:,:,3:])//255
    return {'reference':np.ascontiguousarray(reference),'backdrop':np.ascontiguousarray(backdrop),**arrays}
