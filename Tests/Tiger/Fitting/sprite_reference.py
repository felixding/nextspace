"""Measure whole optical layers from pinned original theme resources or framebuffers.

The reference reader is used only during development. Its outputs are fitted
by the ordinary cap-composition model; they are never linked into the renderer.
"""
from functools import lru_cache
import runpy
import sys
from struct import unpack_from

import numpy as np


@lru_cache(maxsize=4)
def original_resources(reference):
    sys.path.insert(0,str(reference/'preview'))
    extractor=runpy.run_path(str(reference/'preview/extract-artwork.py'))
    extras=extractor['intel_theme_resources'](reference/'isos/Mac OS X Tiger 10.4.5 (Intel).iso')
    return extractor,extras


def theme_frame(task,resource,frame):
    task.verify_pin('preview/extract-artwork.py')
    extractor,extras=original_resources(task.REFERENCE)
    header=unpack_from('<12H',extractor['resource'](extras,b'pxm#',resource))
    _,_,_,_,height,width,depth,mask_depth,_,_,palette,count=header
    if frame not in range(count):
        raise ValueError('Original optical frame index is outside its resource')
    pixels=extractor['sprite'](extras,resource,width,height,count,(depth,mask_depth),palette)
    return np.frombuffer(pixels,np.uint8).reshape(count,height,width,4)[frame].copy()


def over(destination,source):
    """Original Quartz premultiplied RGB source-over on an opaque backing."""
    return (source[:,:,:3].astype(np.uint16)+
            destination.astype(np.uint16)*(255-source[:,:,3:].astype(np.uint16))//255).astype(np.uint8)


def recover_premultiplied(backdrops,captures,prior,attenuate=None):
    """Find one exact premultiplied optical layer on multiple opaque substrates.

    Multiple integer alpha values can produce identical observations. The
    supplied optical prior resolves that quantization ambiguity consistently.
    """
    paper=np.asarray(backdrops,dtype=np.int16)
    targets=np.asarray(captures,dtype=np.int16)
    estimate=np.asarray(prior,dtype=np.int16)
    if (paper.shape!=targets.shape or paper.ndim!=4 or paper.shape[0]<2 or
        paper.shape[-1]!=3 or estimate.shape!=paper.shape[1:3]+(4,)):
        raise ValueError('Optical recovery requires matching RGB captures and an RGBA prior')
    if attenuate is None:
        def attenuate(paper,alpha):
            scale=(255-np.asarray(alpha,dtype=np.int32))[...,None]
            return paper.astype(np.int32)*scale//255
    h,w=paper.shape[1:3]
    best=np.full((h,w),32767,np.int32)
    result=np.zeros((h,w,4),np.uint8)
    for alpha in range(256):
        source=targets-attenuate(paper,alpha)
        rgb=source[0]
        valid=np.all(source==rgb[None,:,:,:],axis=(0,3))&np.all((rgb>=0)&(rgb<=alpha),axis=2)
        score=np.abs(rgb-estimate[:,:,:3]).sum(axis=2)+np.abs(alpha-estimate[:,:,3])
        take=valid&(score<best)
        result[take,:3]=rgb[take].astype(np.uint8)
        result[take,3]=alpha
        best[take]=score[take]
    if np.any(best==32767):raise ValueError('Original observations have no exact common premultiplied layer')
    observed=result[None,:,:,:3]+attenuate(paper,result[:,:,3])
    if not np.array_equal(observed,targets):
        raise ValueError('The recovered original layer differs from a measured substrate')
    return result


def screenshot(task,path,crop):
    task.verify_pin(path)
    sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    x,y,width,height=crop
    return np.array(Image.open(task.REFERENCE/path).convert('RGB').crop((x,y,x+width,y+height)),np.uint8)


def prepare_reference(case,task):
    if 'materials' in case:return prepare_composition(case,task)
    ref=case['reference']
    optical=theme_frame(task,ref['resource'],ref['frame'])
    width,height=case['cell_size']
    if optical.shape[:2]!=(height,width):
        raise ValueError('Original material dimensions differ from the registered cell')
    background=np.empty((height,width,3),np.uint8)
    background[:]=ref.get('background',[255,255,255])
    expected=over(background,optical)
    if 'path' in ref:
        captured=screenshot(task,ref['path'],ref['crop'])
        if not np.array_equal(captured,expected):
            raise ValueError('Original framebuffer does not match the registered optical replay')
        expected=captured
    return {'reference':expected,'backdrop':background,case['layers'][0]['profile']:optical}


def material(task,source,widths):
    """Register a fixed optical primitive or a cap/center repeat family."""
    if 'capture_pair' in source:
        pair=source['capture_pair']
        white,black=[screenshot(task,pair[key]['path'],pair[key]['crop']).astype(np.int16)
                     for key in ('white','black')]
        if white.shape!=black.shape:
            raise ValueError('Optical capture backgrounds have different geometry')
        attenuation=white-black
        if (np.any(attenuation<0) or np.any(attenuation!=attenuation[:,:,:1])):
            raise ValueError('Optical capture backgrounds do not define a common alpha')
        alpha=255-attenuation[:,:,:1]
        if np.any(black>alpha):raise ValueError('Invalid premultiplied optical capture')
        return np.concatenate((black,alpha),axis=2).astype(np.uint8)
    cap=theme_frame(task,source['resource'],source['frame'])
    if 'center' not in source:return cap
    center=theme_frame(task,source['center']['resource'],source['center']['frame'])
    left,tile,right=widths
    if cap.shape[1]!=left+right or center.shape[1]!=tile or cap.shape[0]!=center.shape[0]:
        raise ValueError('Original cap and periodic material geometry disagree')
    return np.concatenate((cap[:,:left],center,cap[:,left:]),axis=1)


def compose(background,specifications,materials):
    """Replay independently registered original layer placement on the backdrop."""
    result=background.copy()
    height,width=background.shape[:2]
    for layer in specifications:
        primitive=materials[layer['profile']]
        left,tile,right=layer['cap_widths'];extent=layer['width']
        if left+tile+right!=primitive.shape[1] or extent<left+right:
            raise ValueError('Invalid original periodic placement')
        phase=layer.get('phase',0) if layer.get('repeat_tile') else 0
        if phase and (left or right):raise ValueError('Only a cap-free primitive can shift its phase')
        columns=np.arange(extent)
        samples=np.where(columns<left,columns,np.where(columns>=extent-right,
            columns+primitive.shape[1]-extent,left+(columns-left+phase)%tile))
        image=primitive[:,samples]
        coverage=layer.get('end_coverage',0)
        if coverage:
            if not layer.get('repeat_tile') or not 0<coverage<255:
                raise ValueError('Invalid fractional layer coverage')
            image[:,-1]=(image[:,-1].astype(np.uint16)*coverage+254)//255
        x,y=layer['origin'];x0=max(0,x);y0=max(0,y)
        x1=min(width,x+extent);y1=min(height,y+image.shape[0])
        if x0<x1 and y0<y1:
            target=result[y0:y1,x0:x1]
            source=image[y0-y:y1-y,x0-x:x1-x]
            if 'ink' in layer:
                alpha=source[:,:,3:].astype(np.uint16)
                ink=np.asarray(layer['ink'],np.uint16)
                target[:]=(ink*alpha+target.astype(np.uint16)*(255-alpha))//255
            else:
                target[:]=over(target,source)
    return result


def prepare_composition(case,task):
    width,height=case['cell_size'];ref=case['reference']
    background=np.empty((height,width,3),np.uint8)
    background[:]=ref.get('background',[255,255,255])
    materials={}
    phases=case.get('phase_layers',[])
    for layer in (*case['layers'],*(layer for phase in phases for layer in phase)):
        name=layer['profile']
        if name not in materials:
            materials[name]=material(task,case['materials'][name],layer['cap_widths'])
    expected=compose(background,case['layers'],materials)
    if 'path' in ref:
        captured=screenshot(task,ref['path'],ref['crop'])
        if not np.array_equal(captured,expected):
            raise ValueError('Original framebuffer does not match the registered optical replay')
        expected=captured
    for known in ref.get('backdrop_captures',[]):
        paper=np.empty_like(background);paper[:]=known['background']
        captured=screenshot(task,known['path'],known['crop'])
        if not np.array_equal(captured,compose(paper,case['layers'],materials)):
            raise ValueError('Original optical replay differs on a second backdrop')
    arrays={'reference':expected,'backdrop':background,**materials}
    for phase,layers in enumerate(phases):
        target=compose(background,layers,materials)
        known=ref.get('phase_captures',{}).get(str(phase))
        if known:
            captured=screenshot(task,known['path'],known['crop'])
            if not np.array_equal(captured,target):
                raise ValueError(f'Original framebuffer differs from registered animation phase {phase}')
            target=captured
        arrays[f'phase_{phase}']=target
    return arrays
