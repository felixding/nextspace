"""Complete original pane frame, including the exterior focus allocation."""
import copy
import numpy as np

from . import framebuffer_reference, tab_view_reference as original
from .common import digest


def prepare_reference(case,task):
    settings=case["reference"]
    pad=settings["padding"];width,height=settings["width"],settings["height"]
    # Some stock states exist only after an ordered event sequence, or
    # on a real window with a material owned by that window. Keep both
    # independently observed exposures, with all margins and page pixels.
    if "repeated_framebuffer" in settings:
        image=framebuffer_reference.crop(task,settings["framebuffer"])
        again=framebuffer_reference.crop(task,settings["repeated_framebuffer"])
        if image.shape!=(height+2*pad,width+2*pad,3) or not np.array_equal(image,again):
            raise ValueError("Original AppKit scene did not repeat at the registered allocation")
        paper=original.backdrop(width+2*pad,height+2*pad,dict(settings,window_origin=[7-pad,11-pad]),task)
        return {"reference":image,"backdrop":paper}
    inner=original.frame_reference(dict(case,cell_size=[width,height]),task)
    if not pad:return inner
    paper=original.backdrop(width+2*pad,height+2*pad,
                            dict(settings,window_origin=[7-pad,11-pad]),task)
    assert np.array_equal(paper[pad:pad+height,pad:pad+width],inner["backdrop"])
    result=paper.copy();result[pad:pad+height,pad:pad+width]=inner["reference"]
    # Preserve clipping of the tab face and text at the view boundary.
    # The original Quartz focus style is evaluated over the enclosing
    # visible rectangle, so only the exterior halo may use its full outset.
    frame=copy.deepcopy(original.measured_frame(task,settings))
    if frame.get("focus") and settings.get("draw_focus",True):
        _,_,_,_,_,focus_mask=original.original_environment(task)
        ring,binaries=original.focus_painter_class(task)
        probe=ring(binaries)
        probe.buffer,probe.output=probe.reserve(16*1024),probe.reserve(16*1024)
        bounds,mask,opacity,color=focus_mask(original.destination(task),frame,probe,
            (-pad,-pad,width+2*pad,height+2*pad))
        x,y,w,h=bounds
        mask=np.frombuffer(mask,np.uint8).reshape(h,w)
        rgba=((mask[:,:,None].astype(np.uint16)*np.array(
            [round(v*opacity*255) for v in (*color[:3],1.)],np.uint16)+254)//255).astype(np.uint8)
        for j in range(h):
            for i in range(w):
                px,py=x+i,y+j
                if (0<=px<width and 0<=py<height) or not (-pad<=px<width+pad and -pad<=py<height+pad):continue
                dst=result[py+pad,px+pad].astype(int);src=rgba[j,i].astype(int)
                result[py+pad,px+pad]=(src[:3]+dst*(255-src[3])//255).astype(np.uint8)
    if "framebuffer" in settings:
        # Keep the independent AppKit replay as a pinned geometry and drawing
        # check. WindowServer compositing and rotated typesetting are optical
        # properties of the actual screen destination.
        if digest(result)!=settings["offscreen_sha256"]:
            raise ValueError("Original pane replay changed")
        measured=framebuffer_reference.crop(task,settings["framebuffer"])
        if measured.shape!=result.shape:
            raise ValueError("Different framebuffer and replay allocations")
        result=measured
    return {"reference":result,"backdrop":paper}
