"""Measure the original stock disclosure drawing, layout and focus routes."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import runpy

import numpy as np

from . import framebuffer_reference, image_well_reference, sprite_reference


@lru_cache(maxsize=2)
def original(task, expected):
    names = ('pane-caption-proof/machine.py','pane-caption-proof/trace.py',
             'checkbox-draw-trace/appkit.py','ordinary-push-button-reference/original.py',
             'ordinary-push-button-reference/push_replay.py','ordinary-push-button-reference/events.py',
             'ordinary-push-button-services/replay.py')
    for name in names:
        task.verify_pin('.aqua-tab-input/'+name)
    task.verify_pin('preview/extract-artwork.py')
    path = task.EVIDENCE/'stock-disclosure/replay.py'
    tracked = task.ROOT/'Tests/Tiger/Tools/replays/stock-disclosure/replay.py'
    if any(sha256(item.read_bytes()).hexdigest()!=expected for item in (path,tracked)):
        raise ValueError('Original disclosure replay changed')
    replay = runpy.run_path(str(path))
    machine = replay['Disclosure']()
    machine.configure(5)
    machine.outline_source()
    return machine,replay['art'],replay['OutlineSelection']()


def optical(machine, art, reference):
    width,height,rgba=art(machine.extras,*reference)
    return np.frombuffer(rgba,np.uint8).reshape(height,width,4).copy()


def over(destination,source,x,y):
    """The original premultiplied source-over operation at integer positions."""
    h,w=destination.shape[:2]
    sh,sw=source.shape[:2]
    x0,y0=max(0,x),max(0,y)
    x1,y1=min(w,x+sw),min(h,y+sh)
    if x0>=x1 or y0>=y1:return
    paper=destination[y0:y1,x0:x1]
    face=source[y0-y:y1-y,x0-x:x1-x]
    if paper.shape[2]==4:
        paper[:]=(face.astype(np.uint16)+paper.astype(np.uint16)*(255-face[:,:,3:].astype(np.uint16))//255).astype(np.uint8)
    else:
        paper[:]=sprite_reference.over(paper,face)


def image_placement(machine,art,operation):
    kind,ref,flipped,destination,source,mode,fraction=operation
    assert flipped==1 and mode==2 and fraction==1.,operation
    material=optical(machine,art,ref)
    h,w=material.shape[:2]
    if kind=='image':
        x,bottom=map(int,destination)
        sx,sy,sw,sh=map(int,source)
        if sw==0 and sh==0:sw,sh=w,h
        top=bottom-sh
        sy=h-sy-sh
        return material[sy:sy+sh,sx:sx+sw],x,top,(x-sx,top-sy)
    if kind=='tile':
        x,y,sw,sh=map(int,destination)
        sx,sy=map(int,source)
        if sw<=0 or sh<=0:return material[:0,:0],x,y,(x,y)
        tile=material[(np.arange(sh)+sy)%h][:,(np.arange(sw)+sx)%w]
        return tile,x,y,(x,y)
    raise ValueError('Unexpected optical operation '+kind)


@lru_cache(maxsize=96)
def focus_pixels(task,tint,shape,pixels):
    face=np.zeros((*shape,4),np.uint8)
    face[:,:,3]=np.frombuffer(pixels,np.uint8).reshape(shape)
    return image_well_reference.focus_material(task,tint==6,face)[1:]


def focus_material(task,tint,face):
    mask,rgba=focus_pixels(task,tint,face.shape[:2],face[:,:,3].tobytes())
    return mask.copy(),rgba.copy()


def backdrop_for(case):
    width,height=case['cell_size'];settings=case['reference']
    paper=np.empty((height,width,3),np.uint8)
    if 'background_rows' in settings:
        rows=np.array(settings['background_rows'],np.uint8)
        if rows.shape!=(height,3):raise ValueError('Wrong original backing rows')
        paper[:]=rows[:,None,:]
    else:
        paper[:]=settings['background']
    return paper


def measure(case,task):
    """Replay a complete native allocation and return its fitting primitives."""
    settings=case['reference'];machine,art,selection=original(task,case['disclosure_replay_sha256'])
    style,width,height=map(settings.get,('style','width','height'))
    pad=0 if style==0 else 3
    paper=backdrop_for(case)
    reference=paper.copy()
    if style==0:
        if settings.get('selected'):
            primary=0
            for value in settings['highlight'].split():primary=(primary<<8)|round(float(value)*255)
            color=selection.backing(primary,key=settings['active'])
            if not np.all(paper==color):raise ValueError('Original selected outline backing changed')
        operation=machine.draw_outline(width,height,settings['expanded'],settings['held'],settings['enabled'])
        cropped,x,y,position=image_placement(machine,art,operation)
        primitive=optical(machine,art,operation[1]);name=settings['face_profile']
        layers=[{'profile':name,'origin':list(position),'width':primitive.shape[1],
                 'cap_widths':[0,primitive.shape[1],0]}]
        over(reference,cropped,x,y)
        return {'reference':reference,'backdrop':paper,name:primitive},layers

    options={key:settings[key] for key in ('size','tint','active','enabled','expanded','held','focused')}
    machine.configure(style,width=width,height=height,**options)
    # A cell tint can override the system tint independently from the focus ring.
    if settings.get('cell_tint'):
        machine.call('-[NSCell setControlTint:]',machine.cell,0,settings['cell_tint'])
    drawn=machine.draw();operations=drawn['operations']
    actual_focused=bool(drawn['caller'][-1])
    if settings['focused']!=actual_focused:
        raise ValueError('Original control did not draw the registered focus state')
    parts=[op for op in operations if op[0] in ('image','tile')]
    name=settings['face_profile']
    if style==5:
        assert len(parts)==1,parts
        _,x,y,_=image_placement(machine,art,parts[0]);face=optical(machine,art,parts[0][1])
        layers=[{'profile':name,'origin':[x+pad,y+pad],'width':face.shape[1],
                 'cap_widths':[0,face.shape[1],0]}]
        materials={name:face}
        over(reference,face,x+pad,y+pad)
        if actual_focused:
            halo_name=settings['halo_profile']
            _,halo=focus_material(task,settings['tint'],face)
            layers.append({'profile':halo_name,'origin':[x,y],
                           'width':halo.shape[1],'cap_widths':[0,halo.shape[1],0]})
            materials[halo_name]=halo
            over(reference,halo,x,y)
        return {'reference':reference,'backdrop':paper,**materials},layers

    assert style==14 and len(parts)==4,parts
    left,right,center,glyph=parts
    cap=optical(machine,art,left[1]);tile=optical(machine,art,center[1]);arrow=optical(machine,art,glyph[1])
    assert cap.shape==(26,22,4) and tile.shape==(26,5,4) and np.all(tile==tile[:,:1]),parts
    compact=np.concatenate((cap[:,:11],tile[:,:1],cap[:,11:]),axis=1)
    _,x,y,_=image_placement(machine,art,left)
    assert x==0
    face=np.zeros((26,width,4),np.uint8)
    for part in (left,right,center):
        pixels,dx,dy,_=image_placement(machine,art,part)
        over(face,pixels,dx,dy-y)
    layers=[{'profile':name,'origin':[pad,y+pad],'width':width,'cap_widths':[11,1,11],
             'smooth_uniform_fill':True}]
    materials={name:compact}
    over(reference,face,pad,y+pad)
    if actual_focused:
        _,actual_halo=focus_material(task,settings['tint'],face)
        halo_name=settings['rounded_halo_profile']
        layers[0].update(halo_inset=pad,halo_profile=halo_name)
        contour=face if width<18 else compact
        mask,halo=focus_material(task,settings['tint'],contour)
        # The effect depends on the alpha contour and the system tint. Face
        # shading, button state and explicit face tint do not change it.
        shape=np.zeros_like(contour)
        shape[:,:,3]=contour[:,:,3]
        materials[halo_name+'_face']=np.pad(shape,((pad,pad),(pad,pad),(0,0)))
        materials[halo_name+'_mask']=mask
        materials[halo_name+'_rgba']=halo
        over(reference,actual_halo,0,y)
    arrow_pixels,ax,ay,_=image_placement(machine,art,glyph)
    assert np.array_equal(arrow_pixels,arrow)
    arrow_name=settings['arrow_profile']
    materials[arrow_name]=arrow
    layers.append({'profile':arrow_name,'origin':[ax+pad,ay+pad],'width':arrow.shape[1],
                   'cap_widths':[0,arrow.shape[1],0]})
    over(reference,arrow,ax+pad,ay+pad)
    return {'reference':reference,'backdrop':paper,**materials},layers


def prepare_reference(case,task):
    result,layers=measure(case,task)
    if layers!=case['layers']:
        raise ValueError('Registered native layer placement differs from AppKit replay')
    settings=case['reference']
    if 'path' in settings:
        captured=framebuffer_reference.crop(task,settings)
        if not np.array_equal(captured,result['reference']):
            raise ValueError('Original disclosure framebuffer differs from its binary replay')
        result['reference']=captured
    return result
