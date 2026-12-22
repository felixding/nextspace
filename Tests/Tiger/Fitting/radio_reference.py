"""Pinned original AppKit indicator captures and matching-backing evaluations."""
from functools import lru_cache
import sys

import numpy as np


@lru_cache(maxsize=1)
def original(task):
    for name in ('verify.py','original.py'):
        task.verify_pin('.aqua-tab-input/radio-intel-reference/'+name)
    sys.path.insert(0,str(task.EVIDENCE/'radio-intel-reference'))
    from verify import check_archive, check_artwork, read_dvd, art
    data=read_dvd()
    radio,_=check_archive(data)
    return data,check_artwork(radio),art


@lru_cache(maxsize=32)
def evaluated(task,phase,value,paper):
    data,artwork,art=original(task)
    case=artwork[1,phase,0,value]
    _,_,sprite=art(data['Extras2.rsrc'],*case['frame'])
    raw=np.frombuffer(sprite,np.uint8).reshape(18,18,4).astype(np.uint16)
    face=(raw[:,:,:3]+(paper*(255-raw[:,:,3:])+127)//255).astype(np.uint8)
    if phase!='key':return face
    task.verify_pin('.aqua-tab-input/checkbox-focus-exact/quartz_probe.py')
    sys.path.insert(0,str(task.EVIDENCE/'checkbox-focus-exact'))
    from quartz_probe import WindowFocus, IMAGE_BOUNDS
    _,style,color=next(op for op in case['operations'] if op[0]=='focus')
    backing=np.full((24,24,3),paper,np.uint8)
    backing[3:21,3:21]=face
    probe=WindowFocus(data,0x1004)
    pixels,receipt=probe.paint({'style':style,'color':color},sprite,IMAGE_BOUNDS,
        [tuple(map(int,pixel)) for pixel in backing.reshape(-1,3)])
    if not receipt['a8_sha256']:raise RuntimeError('Missing original focus evaluation')
    return np.asarray(pixels,np.uint8).reshape(24,24,3)


def prepare_reference(case,task):
    settings=case['reference'];width,height=case['cell_size']
    if 'replay_backing' in settings:
        shade=settings['replay_backing']
        pixels=evaluated(task,settings['phase'],settings['value'],shade)
        if pixels.shape[:2]==(24,24) and (width,height)==(18,18):
            pixels=pixels[3:21,3:21]
        if pixels.shape!=(height,width,3):raise ValueError('Original replay allocation changed')
        return {'reference':pixels.copy(),'backdrop':np.full((height,width),shade,np.uint8)}
    sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    path=settings['path'];task.verify_pin(path)
    pixels=np.asarray(Image.open(task.REFERENCE/path).convert('RGB'))
    x,y=settings['origin'];reference=pixels[y:y+height,x:x+width].copy()
    stripe=pixels[y:y+height,settings['backing_x'],:]
    if np.any(stripe!=stripe[:,:1]):raise ValueError('Expected neutral indicator backing')
    background=np.repeat(stripe[:,:1],width,axis=1)
    if settings.get('caption_overlap'):
        # The recorded neighboring caption lies beyond the original halo's
        # verified bounds. It is independently qualified as a text layer.
        if (width,height)!=(24,24):raise ValueError('Invalid focus allocation')
        reference[:,23]=background[:,23,None]
    return {'reference':reference,'backdrop':background}
