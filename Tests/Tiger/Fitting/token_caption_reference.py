"""Register neutral token caption coverage from the pinned original text rasterizer."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def native_token_coverage(task, observations, prior, baseline_offset=0):
    """Recover a common caption mask from black and white stock token states."""
    from .sprite_reference import screenshot
    if len(observations)!=2:raise ValueError('A token caption requires normal and selected samples')
    captured=np.stack([screenshot(task,item['path'],item['crop']) for item in observations])
    _,height,width,_=captured.shape
    if prior.shape[1:]!=(height,width-32):raise ValueError('Original caption allocation changed')
    text=captured[:,:,18:width-14]
    # Both attachment states have a uniform central strip, independent of the
    # caption, before the measured title origin.
    body=np.repeat(captured[:,:,16:17],text.shape[2],axis=2).astype(np.int32)
    alpha=np.arange(256,dtype=np.int32)[None,None,:,None]
    expected=body[:,:,:,None,:]*(255-alpha)//255
    expected[1]+=alpha
    candidate=(expected==text[:,:,:,None,:]).all(axis=4).all(axis=0)
    if not (candidate.sum(axis=2)==1).all():
        raise ValueError('Native token caption inks do not determine a unique common coverage')
    ink=candidate.argmax(axis=2).astype(np.uint8)
    if baseline_offset:
        if not 0<baseline_offset<height or ink[:baseline_offset].any():
            raise ValueError('Native caption baseline cannot be normalized without losing ink')
        ink=np.pad(ink[baseline_offset:],((0,baseline_offset),(0,0)))
    # The original replay identifies glyph bounds. Recover disjoint columns
    # directly, and retain its component attribution at overlapping edges.
    bounds=[]
    for mask in prior:
        columns=np.flatnonzero(mask.any(axis=0))
        if not len(columns):raise ValueError('Original caption has an empty glyph')
        bounds.append((columns[0],columns[-1]))
    glyphs=np.zeros_like(prior)
    coverage=np.arange(256,dtype=np.int32)
    combined=255-(255-coverage[:,None])*(255-coverage[None,:])//255
    for x in range(width-32):
        indices=[i for i,(left,right) in enumerate(bounds) if left<=x<=right]
        if not indices:
            if ink[:,x].any():raise ValueError('Native text exceeds original glyph bounds')
        elif len(indices)==1:
            glyphs[indices[0],:,x]=ink[:,x]
        elif len(indices)==2:
            for y in range(height):
                options=np.argwhere(combined==ink[y,x])
                desired=prior[indices,y,x].astype(int)
                glyphs[indices,y,x]=options[np.square(options-desired).sum(axis=1).argmin()]
        else:raise ValueError('More than two original glyphs overlap a caption column')
    remaining=np.full(ink.shape,255,np.uint8)
    for glyph in glyphs:
        remaining=(remaining.astype(np.uint16)*(255-glyph.astype(np.uint16))//255).astype(np.uint8)
    if not np.array_equal(255-remaining,ink):raise ValueError('Native glyph coverages do not compose')
    return glyphs


def prepare_reference(case,task):
    for name in ('title_raster.py','font-outlines.c'):
        task.verify_pin('.aqua-tab-input/tiger-title-text/'+name)
    sys.path[:0]=[str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'),
                  str(task.EVIDENCE/'tiger-title-text')]
    from title_raster import TitleRaster
    width,height=case['cell_size']
    settings=case['reference'];caption=case['caption'];title=case.get('title',caption)
    masks=[]
    private=Path(getattr(task,'PRIVATE',Path(__file__).resolve().parents[3]/'.build/tiger')).resolve()
    temporary=Path(os.environ.get('TMPDIR',private)).resolve()
    if not temporary.is_relative_to(private):temporary=private
    with TemporaryDirectory(prefix='token-caption-',dir=temporary) as scratch:
        previous=os.environ.get('TMPDIR')
        os.environ['TMPDIR']=scratch
        try:
            raster=TitleRaster(title,Path(scratch),settings['point_size'])
            for left,top,w,h,pixels in raster.masks(title,settings['text_start'],settings['baseline']):
                left+=settings.get('ink_offset_x',0)
                if not (0<=left and 0<=top and left+w<=width and top+h<=height):
                    raise ValueError('Token glyph exceeds its declared image allocation')
                glyph=np.zeros((height,width),np.uint8)
                glyph[top:top+h,left:left+w]=np.frombuffer(pixels,np.uint8).reshape(h,w)
                masks.append(glyph)
        finally:
            if previous is None:os.environ.pop('TMPDIR',None)
            else:os.environ['TMPDIR']=previous
    if len(masks)!=len(caption):
        raise ValueError('Every registered caption character requires a visible glyph')
    if 'capture_pairs' in settings:masks=native_token_coverage(task,settings['capture_pairs'],np.stack(masks),settings.get('native_baseline_offset',0))
    remaining=np.full((height,width),255,np.uint8)
    for glyph in masks:
        remaining=(remaining.astype(np.uint16)*(255-glyph.astype(np.uint16))//255).astype(np.uint8)
    return {'reference':np.repeat(remaining[:,:,None],3,axis=2),
            'backdrop':np.full((height,width),255,np.uint8),'ink':255-remaining,
            'glyph_ink':np.stack(masks)}
