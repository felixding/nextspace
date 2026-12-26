"""Private original measurements for the shared pane-tab fitter."""
from functools import lru_cache
from pathlib import Path
import copy
import json
import math
import runpy
import struct
import sys

import numpy as np

from . import sprite_reference, framebuffer_reference

SIZES = ("regular", "small", "mini")


def original_environment(task):
    for relative in (
        "pane-caption-proof/machine.py", "pane-caption-proof/trace.py",
        "shared-general-caption/pane_orientations.py",
        "stock-pane-tabs/original.py", "stock-pane-tabs/ink.py",
        "stock-pane-tabs/reference.json"):
        task.verify_pin(".aqua-tab-input/"+relative)
    sys.path[:0] = [str(task.EVIDENCE/name) for name in (
        "stock-pane-tabs", "shared-general-caption", "pane-caption-proof")]
    from original import Destination, artwork_resources, layout_inputs
    from ink import frame_pixels, glyph_source, focus_mask
    return Destination, artwork_resources, layout_inputs, frame_pixels, glyph_source, focus_mask


@lru_cache(maxsize=1)
def destination(task):
    Destination, artwork_resources, layout_inputs, *_ = original_environment(task)
    return Destination(*artwork_resources(layout_inputs()[0]))


@lru_cache(maxsize=8)
def reference_file(task, source):
    relative=".aqua-tab-input/"+source
    task.verify_pin(relative)
    return json.loads((task.REFERENCE/relative).read_text())


def measured_frame(task, settings):
    return reference_file(task,settings["source"])[settings["frame"]]


def optical(task, source):
    primitive = sprite_reference.theme_frame(task, source["resource"], source["frame"])
    return np.ascontiguousarray(primitive.transpose(1,0,2) if source.get("transpose") else primitive)


def material(task, reference):
    return np.concatenate([optical(task,part) for part in reference["parts"]],axis=1)


def backdrop(width, height, settings, task):
    paper=np.empty((height,width,3),np.uint8)
    if settings.get("background")=="window":
        window=np.asarray(destination(task).window,np.uint8).reshape(8,8,4)
        x,y=settings.get("window_origin",[7,11])
        paper[:]=window[(np.arange(height)[:,None]+y-1)%8,(np.arange(width)[None,:]+x)%8,:3]
    else:
        paper[:]=settings.get("background",[255,255,255])
    return paper


@lru_cache(maxsize=1)
def focus_painter_class(task):
    for name in ("stock-popup-focus/original.py","checkbox-focus-transition/verify.py"):
        task.verify_pin(".aqua-tab-input/"+name)
    state=runpy.run_path(str(task.EVIDENCE/"stock-popup-focus/original.py"))["state"]
    binaries=state["read_dvd"](*state["SOURCE_BINS"])
    ring=runpy.run_path(str(task.EVIDENCE/"checkbox-focus-transition/verify.py"))["Ring"]
    return ring,binaries


def pane_focus(task, frame):
    *_,focus_mask=original_environment(task)
    ring,binaries=focus_painter_class(task)
    painter=ring(binaries)
    painter.buffer,painter.output=painter.reserve(16*1024),painter.reserve(16*1024)
    dest=destination(task)
    bounds,mask,opacity,color=focus_mask(dest,frame,painter)
    x,y,w,h=bounds
    mask=np.frombuffer(mask,np.uint8).reshape(h,w).copy()
    packed=np.array([round(v*opacity*255) for v in (*color[:3],1.)],np.uint16)
    rgba=((mask[:,:,None].astype(np.uint16)*packed+254)//255).astype(np.uint8)
    return bounds,mask,rgba


def halo_material(task,face,settings):
    frame=measured_frame(task,settings)
    target=frame["tabs"][frame["focus"][0][0]]
    style,color=next((op[1:3] for op in target["cap_and_fill"] if op[0]=="style"))
    ring,binaries=focus_painter_class(task)
    painter=ring(binaries)
    painter.buffer,painter.output=painter.reserve(16*1024),painter.reserve(16*1024)
    h,w=face.shape[:2]
    x,y=20,20
    painter.write(painter.matrix,"6f",1.,0.,0.,-1.,0.,92.)
    style=(*style[:6],0.,0.,160.,92.,style[-1])
    mask=painter.source_ring(face[:,:,3].tobytes(),(x,y,w,h),(x,y,w,h),style,color)
    assert painter.allocated[1]==(x-3,y-3,w+6,h+6)
    mask=np.frombuffer(mask,np.uint8).reshape(h+6,w+6).copy()
    peak=np.array([round(v*painter.opacity*255) for v in (*color[:3],1.)],np.uint16)
    rgba=((mask[:,:,None].astype(np.uint16)*peak+254)//255).astype(np.uint8)
    return mask,rgba


def joint_halo_calibration(task,raw,mask,rgba,settings):
    """Calibrate one optical kernel against the actual focused shapes at every size and orientation."""
    samples=[(np.pad(raw,((3,3),(3,3),(0,0))),mask,rgba)]
    dest=destination(task)
    ring,binaries=focus_painter_class(task)
    *_,focus_mask=original_environment(task)
    source=settings['calibration_source']
    for key in settings['calibration_frames']:
        frame=reference_file(task,source)[key]
        tab=frame['tabs'][frame['focus'][0][0]]
        x,y,w,h=map(int,tab['hit'])
        face=np.zeros((h,w,4),np.uint8)
        for command,*args in tab['cap_and_fill']:
            if command=='cap':
                key,(left,bottom),(_,_,width,height),*_ = args
                top=bottom-height
            elif command=='tile':
                key,(left,top,width,height),*_ = args
            else:continue
            iw,ih,pixels=dest.sprite(*dest.table[int(key,16)])
            source_alpha=np.asarray(pixels,np.uint8).reshape(ih,iw,4)[:,:,3]
            left,top,width,height=map(int,(left-x,top-y,width,height))
            face[top:top+height,left:left+width,3]=source_alpha[np.arange(height)[:,None]%ih,np.arange(width)[None,:]%iw]
        painter=ring(binaries)
        painter.buffer,painter.output=painter.reserve(16*1024),painter.reserve(16*1024)
        bounds,coverage,opacity,color=focus_mask(dest,frame,painter,(-3,-3,frame['bounds'][2]+6,frame['bounds'][3]+6))
        assert bounds==(x-3,y-3,w+6,h+6)
        coverage=np.frombuffer(coverage,np.uint8).reshape(h+6,w+6).copy()
        peak=np.array([round(v*opacity*255) for v in (*color[:3],1.)],np.uint16)
        optical=((coverage[:,:,None].astype(np.uint16)*peak+254)//255).astype(np.uint8)
        samples.append((np.pad(face,((3,3),(3,3),(0,0))),coverage,optical))
    height=sum(face.shape[0]+4 for face,_,_ in samples)
    width=max(face.shape[1] for face,_,_ in samples)
    sheet=np.zeros((height,width,4),np.uint8)
    coverage=np.zeros((height,width),np.uint8)
    optical=np.zeros_like(sheet)
    y=0
    for face,a,r in samples:
        h,w=a.shape
        sheet[y:y+h,:w]=face;coverage[y:y+h,:w]=a;optical[y:y+h,:w]=r
        y+=h+4
    return sheet,coverage,optical


def material_reference(case,task):
    settings=case["reference"]
    raw=material(task,settings)
    layer=case["layers"][0]
    profile=layer["profile"]
    width,height=case["cell_size"]
    paper=backdrop(width,height,settings,task)
    if layer.get("halo_inset"):
        mask,rgba=halo_material(task,raw,settings)
        inset=layer["halo_inset"]
        painted=sprite_reference.over(paper,np.pad(raw,((inset,inset),(inset,inset),(0,0))))
        result={"reference":sprite_reference.over(painted,rgba),"backdrop":paper,profile:raw,
                profile+"_halo_mask":mask,profile+"_halo_rgba":rgba}
        if settings.get('calibration_frames'):
            sheet,coverage,optical=joint_halo_calibration(task,raw,mask,rgba,settings)
            result.update({profile+'_halo_face':sheet,profile+'_halo_mask':coverage,
                           profile+'_halo_rgba':optical})
        return result
    if raw.shape[:2]!=(height,width):
        raise ValueError("Original pane material dimensions changed")
    return {"reference":sprite_reference.over(paper,raw),"backdrop":paper,profile:raw}


def glyph_data(task):
    for path in ("src/tiger/caption-glyphs.bin","src/tiger/caption-fonts.bin"):
        task.verify_pin(path)
    return ((task.REFERENCE/"src/tiger/caption-glyphs.bin").read_bytes(),
            (task.REFERENCE/"src/tiger/caption-fonts.bin").read_bytes())


def rotated_caption_reference(case,task):
    """Ordered foreground measurements from private perpendicular exposures."""
    settings=case["reference"]
    task.verify_pin(settings["measurement"])
    for path in settings["observations"]:
        task.verify_pin(path)
    with np.load(task.REFERENCE/settings["measurement"],allow_pickle=False) as source:
        glyphs=source["glyph_ink"]
    if (glyphs.dtype!=np.uint8 or
            glyphs.shape!=(len(case["caption"]),*reversed(case["cell_size"]))):
        raise ValueError("Unexpected allocation for rotated caption measurements")
    paper=np.full(glyphs.shape[1:],255,np.uint8)
    remaining=paper.copy()
    for field in glyphs:
        remaining=(remaining.astype(np.uint16)*(255-field)//255).astype(np.uint8)
    return {"reference":np.repeat(remaining[:,:,None],3,axis=2),
            "backdrop":paper,"ink":255-remaining,"glyph_ink":glyphs}


def caption_reference(case,task):
    settings=case["reference"]
    frame=measured_frame(task,settings)
    tab=frame["tabs"][settings["tab"]]
    run,=tab["glyphs"]
    width,height=case["cell_size"]
    pen=2.
    baseline=settings["baseline"]
    _,_,_,_,glyph_source,_=original_environment(task)
    lucida,supplemental=glyph_data(task)
    glyphs=[]
    remaining=np.full((height,width),255,np.uint8)
    # Absolute original advances are used only to measure vector evaluation
    # masks. Invisible whitespace still advances the pen.
    for character,glyph,advance in zip(settings["displayed"],run["glyphs"],run["advances"]):
        left,dy,w,h,coverage=glyph_source(lucida,supplemental,0,settings["points"],glyph,pen)
        if w and h:
            field=np.zeros_like(remaining)
            pixels=np.frombuffer(coverage,np.uint8).reshape(h,w)
            top=baseline+dy
            assert left>=0 and top>=0 and left+w<=width and top+h<=height
            field[top:top+h,left:left+w]=pixels
            if np.any(field):
                glyphs.append(field)
                remaining=(remaining.astype(np.uint16)*(255-field)//255).astype(np.uint8)
        pen=struct.unpack("<f",struct.pack("<f",pen+advance))[0]
    assert len(glyphs)==len(case["caption"])
    return {"reference":np.repeat(remaining[:,:,None],3,axis=2),
            "backdrop":np.full((height,width),255,np.uint8),
            "ink":255-remaining,"glyph_ink":np.stack(glyphs)}


def frame_reference(case,task):
    settings=case["reference"]
    frame=copy.deepcopy(measured_frame(task,settings))
    width,height=case["cell_size"]
    paper=backdrop(width,height,settings,task)
    dest=destination(task)
    _,_,_,frame_pixels,_,_=original_environment(task)
    if frame.get("paper"):
        # Original tabless drawing emits filled rectangles and the one-point
        # line border. The measured source colors are registered in the case.
        result=paper.copy()
        for kind,rect,color in frame["paper"]:
            x,y,w,h=map(int,rect)
            tone=settings["paper_colors"][color]
            if tone=="window-pattern":
                tone=backdrop(width,height,dict(settings,background="window"),task)[y:y+h,x:x+w]
            if kind=="fill":
                result[y:y+h,x:x+w]=tone
            else:
                result[y:y+1,x:x+w]=tone
                result[y+h-1:y+h,x:x+w]=tone
                result[y:y+h,x:x+1]=tone
                result[y:y+h,x+w-1:x+w]=tone
        return {"reference":result,"backdrop":paper}
    if not frame["box"]:
        return {"reference":paper.copy(),"backdrop":paper}
    # The original replay supplies the exact fill and cap order. Captions
    # are independently fitted against the original measured glyph geometry.
    if frame.get("focus") and settings.get("draw_focus",True):
        bounds,mask,rgba=pane_focus(task,frame)
        x,y,w,h=bounds
        index=frame["focus"][0][0]
        old_sprite=dest.sprite
        old_table=dest.table
        dest.table=dict(old_table,**{})
        dest.table[-1]=(-1,0)
        dest.sprite=lambda ident,index:(w,h,tuple(map(tuple,rgba.reshape(-1,4)))) if ident==-1 else old_sprite(ident,index)
        frame["tabs"][index]["cap_and_fill"].append(["cap","-1",[x,y+h],[0,0,w,h],1,2,1.])
    else:
        old_sprite=old_table=None
    try:
        if settings.get("captions",True):
            lucida,supplemental=glyph_data(task)
            bitmap=frame_pixels(dest,frame,lucida,supplemental,settings["points"])
            pixels=np.frombuffer(bitmap,np.uint8).reshape(height,width,4)[:,:,[2,1,0]].copy()
        else:
            pixels=np.frombuffer(dest.render(frame),np.uint8).reshape(height,width,4)[:,:,:3].copy()
    finally:
        if old_sprite:
            dest.sprite, dest.table = old_sprite,old_table
    if settings.get("path"):
        captured=framebuffer_reference.crop(task,settings)
        if not np.array_equal(captured,pixels):
            raise ValueError("Direct original framebuffer differs from its complete pane replay")
        pixels=captured
    return {"reference":pixels,"backdrop":paper}


def prepare_reference(case, task):
    kind=case["reference"]["kind"]
    return {"rotated-caption":rotated_caption_reference,
            "material":material_reference,"caption":caption_reference,
            "frame":frame_reference}[kind](case,task)
