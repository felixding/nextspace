"""Rounded-button geometry model. Orchestration and verification live in the shared AppKit pipeline."""
import ctypes
from fractions import Fraction
import math

import numpy as np
from scipy.linalg import solve

from . import caption, vector_caption, coefficients
from .common import DOUBLE, UINT8, compile_library, metrics, write_json

def palette_fields(library,size,backdrop):
    count=backdrop.size
    base=np.empty(count); alpha=np.empty(count)
    fields=np.empty((count,997))
    fn=library.color_fit_fields
    fn.argtypes=(ctypes.c_int,ctypes.c_int,UINT8,DOUBLE,DOUBLE,DOUBLE)
    fn.restype=ctypes.c_int
    if fn(*size,backdrop.ctypes.data_as(UINT8),base.ctypes.data_as(DOUBLE),
          alpha.ctypes.data_as(DOUBLE),fields.ctypes.data_as(DOUBLE))!=997:
        raise RuntimeError("Color fitting basis changed")
    return base,fields*255


def native_raster_ratio(library,size,backdrop,p,q):
    fn=library.color_render_native
    fn.argtypes=(ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,UINT8,ctypes.c_int,ctypes.c_int,UINT8)
    fn.restype=ctypes.c_bool
    h,w=((d*p+q-1)//q for d in backdrop.shape)
    pixels=np.empty((h,w,3),np.uint8)
    if not fn(*size,p,q,backdrop.ctypes.data_as(UINT8),w,h,pixels.ctypes.data_as(UINT8)):
        raise RuntimeError("Rounded-button renderer rejected the native allocation")
    return pixels


def native_raster(library,size,backdrop,scale):
    ratio=Fraction(scale)
    return native_raster_ratio(library,size,backdrop,ratio.numerator,ratio.denominator)


def fit_model(case,root,arrays,output,seeds,resolve_source):
    if case.get('composition') in ('premultiplied','calibrated-premultiplied'):
        from . import rounded_layers
        return rounded_layers.fit_model(case,root,arrays,output,seeds,resolve_source)
    reference,face,ink,glyph_ink,backdrop=(arrays[n] for n in ("reference","face","ink","glyph_ink","backdrop"))
    if len(glyph_ink)!=len(case["caption"]) or not np.array_equal(glyph_ink.sum(0),ink):
        raise ValueError("Original glyph evaluation does not reconstruct the reference caption")
    if backdrop.ndim!=2:
        raise ValueError("The current rounded-button model uses a neutral backdrop")
    font=resolve_source(case["font"]["path"])
    production=resolve_source(case["renderer_directory"])
    source=root/"Tests/Tiger/Fitting"
    # The C basis endpoint is usable before the newly fitted coefficients exist.
    (output/"color_parameters.h").write_text("static const double exact_color[3][997]={{0}};\nstatic const double visual_color[3][36]={{0}};\n")
    (output/"color_caption.h").write_text("static const double caption_gamma=1;\nstatic const Segment segments[]={{{0,0},{0,0},{0,0},true}};\nstatic const size_t glyph_ends[]={1};\n")
    sources=[source/"ColorButton.c",source/"ColorCaption.c",production/"hidpi/SmoothConservation.c"]
    basis=compile_library(output,"basis.dylib",sources,(output,production))
    seed=seeds.get("caption")
    fitted_caption=vector_caption.fit_caption(font,case["caption"],glyph_ink,case["caption_fit"],seed)
    write_json(output/"caption-continuous-seed.json",fitted_caption)
    fitted_caption=vector_caption.refine_quantized_caption(basis,fitted_caption,ink)
    caption.write_caption_header(output/"color_caption.h",fitted_caption,exact=True)
    caption_library=compile_library(output,"caption.dylib",sources,(output,production))
    caption_fn=caption_library.render_color_caption
    caption_fn.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,ctypes.c_double)
    caption_fn.restype=ctypes.c_bool
    remaining=np.full(ink.shape,255,np.uint8)
    if not caption_fn(remaining.ctypes.data_as(UINT8),ink.shape[1],ink.shape[0],1.):raise RuntimeError("Caption render failed")
    # The original replay shows a uniform fill under the centered label.
    # Sample the same unoccluded scanline from the actual screenshot. This
    # fits the face independently and avoids encoding caption errors in it.
    probe=case["fill_probe_x"]
    if np.any(ink[:,probe]):raise ValueError("The fill probe overlaps the caption")
    face_target=reference.copy()
    for y,x in np.argwhere(ink>0):face_target[y,x]=reference[y,probe]
    base,matrix=palette_fields(basis,tuple(case["cell_size"]),backdrop)
    profiles=coefficients.fit_channels(base,matrix,face_target)
    # A low-dimensional smooth visual palette draws directly at device density.
    count=backdrop.size;alpha=np.empty(count);fields=np.empty((count,36))
    visual=basis.color_visual_fields
    visual.argtypes=(ctypes.c_int,ctypes.c_int,DOUBLE,DOUBLE);visual.restype=ctypes.c_int
    if visual(*case["cell_size"],alpha.ctypes.data_as(DOUBLE),fields.ctypes.data_as(DOUBLE))!=36:raise RuntimeError("Color visual basis changed")
    vcoef=solve(fields.T@fields+.05*np.eye(36),fields.T@(face[:,:,:3].reshape(count,3)/255),assume_a="pos").T
    def table(name,values):
        return f"static const double {name}[3][{len(values[0])}]={{\n"+",\n".join("{"+", ".join(format(v,".17g") for v in row)+"}" for row in values)+"\n};\n"
    (output/"color_parameters.h").write_text(table("exact_color",[row["coefficients"] for row in profiles])+table("visual_color",vcoef))
    library=compile_library(output,"fitted.dylib",sources,(output,production))
    crossings=[vector_caption.outline_crossings(points,topology) for points,topology in zip(fitted_caption["points"],fitted_caption["contours"])]
    return {
        "render": lambda background,scale: native_raster(library,tuple(case["cell_size"]),background,scale),
        "render_ratio": lambda background,p,q: native_raster_ratio(library,tuple(case["cell_size"]),background,p,q),
        "parameter_files": [output/"color_caption.h",output/"color_parameters.h"],
        "valid": not any(crossings) and all(row["score"][0]==0 for row in profiles),
        "diagnostics": {
            "caption": fitted_caption,
            "caption_remaining_diff": metrics(remaining,255-ink),
            "caption_crossings": crossings,
            "profiles": profiles,
        },
    }
