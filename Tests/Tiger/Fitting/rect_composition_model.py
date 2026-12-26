"""Fit reusable ordered, opaque optical rectangles through the common pipeline."""
import ctypes as C
from fractions import Fraction
import json
import numpy as np
from .common import UINT8,DOUBLE,compile_library,write_json,digest
from .coefficients import fit_channels
from .periodic_model import Model


class Placement(C.Structure):
    _fields_=[('profile',C.POINTER(Model)),('x',C.c_int),('y',C.c_int),
              ('width',C.c_int),('height',C.c_int),('vertical',C.c_bool)]


SOURCES=['RectComposition.c','PeriodicLayer.c','hidpi/LayerRaster.c','hidpi/SmoothConservation.c']
_cache={}


def fit_model(case,root,arrays,output,seeds,resolve_source):
    source=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    library=compile_library(output,'rect-composition.dylib',[source/name for name in SOURCES],(source,))
    models=[];placements=[];fitted={}
    for layer in case['layers']:
        name=layer['profile'];goal=arrays[name].reshape(-1,1,4);period=len(goal)
        key=digest(goal)
        if key not in _cache:
            sample=np.arange(period)+.5
            matrix=np.cos(np.pi*sample[:,None]*np.arange(period)/period)
            _cache[key]=fit_channels(np.zeros(period),matrix,goal)
        profiles=_cache[key]
        values=np.ascontiguousarray([profile['coefficients'] for profile in profiles],np.float64)
        model=Model(period,values.ctypes.data_as(DOUBLE));model._coefficients=values;models.append(model)
        fitted[name]={'period':period,'coefficients':values.tolist(),'scores':[p['score'] for p in profiles]}
        placements.append(Placement(C.pointer(model),*layer['rect'],layer.get('vertical',False)))
    layers=(Placement*len(placements))(*placements)
    draw=library.NXTTigerRasterRectLayers;draw.restype=C.c_bool
    draw.argtypes=(C.POINTER(Placement),C.c_size_t,C.c_int,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
    def render_ratio(background,p,q):
        h,w=background.shape[:2];out=np.empty(((h*p+q-1)//q,(w*p+q-1)//q,3),np.uint8)
        if not draw(layers,len(layers),w,h,p,q,background.ctypes.data_as(UINT8),out.ctypes.data_as(UINT8)):
            raise RuntimeError('Rectangular composition rejected the control allocation')
        return out
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    path=output/'rect-composition-fit.json';write_json(path,fitted)
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[path],
        'valid':all(score[0]==0 for p in fitted.values() for score in p['scores']),
        'diagnostics':{'profiles':{n:v['scores'] for n,v in fitted.items()}}}


def export_model(recipe,output,results):
    symbol=recipe['rectangle_export_symbol'];profiles={}
    for result in results:
        path=output/result['id']/'rect-composition-fit.json'
        for name,value in json.loads(path.read_text()).items():
            if name in profiles and value!=profiles[name]:raise ValueError(f'Inconsistent shared profile {name}')
            profiles[name]=value
    definitions=['/* Independently fitted optical profiles for rectangular layers. */']
    for name,value in profiles.items():
        if not symbol.isidentifier() or not name.isidentifier():raise ValueError('Invalid profile symbol')
        prefix=symbol+'_'+name
        coefficients=','.join(format(c,'.17g') for row in value['coefficients'] for c in row)
        definitions.append(f'static const double {prefix}_coefficients[]={{'+coefficients+'};')
        definitions.append(f'static const NXTTigerPeriodicLayer {prefix}={{{value["period"]},{prefix}_coefficients}};')
    path=output/(symbol+'_rect_parameters.h');path.write_text('\n'.join(definitions)+'\n');return [path]
