"""Private original menu measurements for the common control fitting pipeline."""
from functools import lru_cache
from pathlib import Path
import sys
import tempfile

import numpy as np


def source_pixels(task, name, width, height):
    path=f'src/tiger/{name}.rgba'
    task.verify_pin(path)
    return np.frombuffer((task.REFERENCE/path).read_bytes(),np.uint8).reshape(height,width,4).copy()


@lru_cache(maxsize=1)
def title_raster(task):
    for name in ('title_raster.py','font-outlines.c'):
        task.verify_pin('.aqua-tab-input/tiger-title-text/'+name)
    sys.path[:0]=[str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'),str(task.EVIDENCE/'tiger-title-text')]
    from title_raster import TitleRaster
    work=Path(tempfile.mkdtemp(prefix='menu-caption-'))
    return TitleRaster('None510230',work,14)


def prepare_reference(case,task):
    settings=case['reference'];w,h=case['cell_size']
    if settings['kind']=='coverage-transfer':
        source=source_pixels(task,'menu-mark',12,36)[12:24]
        values=np.unique(source[:,:,[3,0]].reshape(-1,2),axis=0)
        if len(values)!=w or h!=1:raise ValueError('Original optical transfer sample count changed')
        coverage=values[:,0].reshape(h,w).copy()
        reference=np.repeat(values[:,1].reshape(h,w,1),3,axis=2)
        return {'reference':reference,'backdrop':np.zeros((h,w,3),np.uint8),'coverage':coverage}
    if settings['kind']=='periodic':
        source=source_pixels(task,settings['source'],8,8)
        if np.any(source!=source[:,:1]):raise ValueError('Menu brush is not row-periodic')
        layer=np.tile(source,(h//8,w//8,1))
        backdrop=np.full((h,w,3),settings['backing'],np.uint8)
        reference=(layer[:,:,:3].astype(np.uint16)+(backdrop.astype(np.uint16)*(255-layer[:,:,3:4])+127)//255).clip(0,255).astype(np.uint8)
        return {'reference':reference,'backdrop':backdrop,'layer':layer}
    backdrop=np.full((h,w),255,np.uint8)
    if settings['kind']=='mark':
        layer=source_pixels(task,'menu-mark',12,36)
        ink=layer[12:24,:,3].copy()
        glyphs=np.array([ink])
    else:
        raster=title_raster(task)
        glyphs=[]
        for x,y,gw,gh,coverage in raster.masks(case['title'],0,14):
            plane=np.zeros((h,w),np.uint8)
            x+=1
            if x<0 or y<0 or x+gw>w or y+gh>h:raise ValueError('Caption exceeds its measured allocation')
            plane[y:y+gh,x:x+gw]=np.frombuffer(coverage,np.uint8).reshape(gh,gw)
            glyphs.append(plane)
        remaining=backdrop.copy()
        for plane in glyphs:remaining=(remaining.astype(np.uint16)*(255-plane)//255).astype(np.uint8)
        ink=255-remaining
        glyphs=np.stack(glyphs)
    return {'reference':np.repeat((255-ink)[:,:,None],3,axis=2),'backdrop':backdrop,'ink':ink,'glyph_ink':glyphs}
