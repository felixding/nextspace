"""Evaluate the normal compiled pane renderer through the common model API."""
import ctypes as C
from fractions import Fraction
from pathlib import Path
from hashlib import sha256

import numpy as np

from .common import UINT8,compile_library,write_json

SOURCE_FILES=("TabViewRenderer.c","CapLayer.c","RoundedLayer.c","QuantizedHalo.c","ProceduralButton.c",
              "ProceduralCaption.c","OrderedCaption.c","hidpi/LayerRaster.c","hidpi/SmoothConservation.c")
FIELDS=("width","height","type","size","tint","focus_tint","active","truncated","draws_background",
        "color","padding","selected","pressed","focused","count","tabs")
TYPES=(C.c_int,)*6+(C.c_bool,)*3+(C.c_int,)*6+(C.POINTER(C.c_int),)
_libraries={}


class Rect(C.Structure):
    _fields_=[(key,C.c_int) for key in ("x","y","width","height")]
    def array(self):return [self.x,self.y,self.width,self.height]


class Slot(C.Structure):
    _fields_=[("hit",Rect),("label",Rect)]


def configure(library):
    draw=library.NXTTigerRasterPane
    draw.argtypes=TYPES+(C.c_int,UINT8,C.c_int,C.c_int,UINT8,UINT8,UINT8);draw.restype=C.c_bool
    layout=library.NXTTigerPaneLayout
    layout.argtypes=(C.c_int,C.c_int,C.c_int,C.c_int,C.c_bool,C.c_int,
                     C.POINTER(C.c_int),C.POINTER(Slot));layout.restype=C.c_bool
    minimum=library.NXTTigerPaneMinimumSize
    minimum.argtypes=(C.c_int,C.c_int,C.c_int,C.POINTER(C.c_int),C.POINTER(C.c_int),C.POINTER(C.c_int))
    minimum.restype=None
    for name in ("NXTTigerPaneContent","NXTTigerPaneBorder"):
        fn=getattr(library,name);fn.argtypes=(C.c_int,)*4;fn.restype=Rect
    return draw


def parameters(settings):
    values=[settings[name] for name in FIELDS[:-2]]
    tabs=np.asarray(settings["tabs"],np.int32).reshape(-1)
    if tabs.size!=4*settings["count"]:raise ValueError("Invalid pane tab measurement array")
    array=(C.c_int*len(tabs))(*map(int,tabs))
    return (*values,settings["count"],array)


def paint_inputs(settings):
    material=None
    if "window_material" in settings:
        # An isolated material swatch measured with the pane hidden. The
        # installed control obtains this from its actual NSWindow brush.
        from . import framebuffer_reference
        file=settings["window_material"]
        class Material:
            REFERENCE=Path(__file__).resolve().parents[3]/".build/tiger/reference"
            EVIDENCE=REFERENCE/Path(file["path"]).parts[0]
            @classmethod
            def verify_pin(cls,name):
                if name!=file["path"] or sha256((cls.REFERENCE/name).read_bytes()).hexdigest()!=file["sha256"]:
                    raise RuntimeError("The independent window paper changed")
        pixels=framebuffer_reference.crop(Material,file)
        material=pixels.ctypes.data_as(UINT8)
    return (*parameters(settings),settings.get("committed_from",-1),material)


def check_geometry(library,settings):
    count=settings["count"];tabs=parameters(settings)[-1];slots=(Slot*count)()
    layout=library.NXTTigerPaneLayout
    assert layout(settings["width"],settings["height"],settings["type"],settings["size"],
                  settings["truncated"],count,tabs,slots)
    content=library.NXTTigerPaneContent(settings["width"],settings["height"],settings["type"],settings["size"]).array()
    border=library.NXTTigerPaneBorder(settings["width"],settings["height"],settings["type"],settings["size"]).array()
    w,h=C.c_int(),C.c_int();library.NXTTigerPaneMinimumSize(settings["type"],settings["size"],count,tabs,C.byref(w),C.byref(h))
    actual={"hits":[slot.hit.array() for slot in slots],"labels":[slot.label.array() for slot in slots],
            "content":content,"border":border,"minimum":[w.value,h.value]}
    for name,expected in settings.get("geometry",{}).items():
        if actual[name]!=expected:raise RuntimeError(f"Stock pane {name} differs: {actual[name]} != {expected}")
    return actual


def fit_model(case,root,arrays,output,seeds,resolve_source):
    source=resolve_source("Libraries/NativeUI/Tiger/Fitted")
    paths=[source/name for name in SOURCE_FILES]
    key=(str(source),tuple(sha256(path.read_bytes()).hexdigest() for path in paths))
    if key not in _libraries:
        _libraries[key]=compile_library(output,"pane-raster.dylib",paths,(source,))
    library=_libraries[key];draw=configure(library)
    settings=case["reference"];geometry=check_geometry(library,settings)
    values=paint_inputs(settings)
    def render_ratio(background,p,q):
        height,width=background.shape[:2]
        pixels=np.empty(((height*p+q-1)//q,(width*p+q-1)//q,3),np.uint8)
        if not draw(*values,p,q,background.ctypes.data_as(UINT8),None,pixels.ctypes.data_as(UINT8)):
            raise RuntimeError("Stock pane renderer rejected measured allocation")
        return pixels
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    record=output/"pane-geometry.json";write_json(record,geometry)
    return {"render":render,"render_ratio":render_ratio,"valid":True,"parameter_files":[record],
            "diagnostics":{"geometry":geometry}}
