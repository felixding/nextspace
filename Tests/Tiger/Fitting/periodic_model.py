"""Fit a continuous periodic optical field; usable by any repeating surface."""
import ctypes as C
from fractions import Fraction
import json
import numpy as np
from . import coefficients
from .common import DOUBLE, UINT8, compile_library, write_json


class Model(C.Structure):
    _fields_=[('period',C.c_int),('coefficients',DOUBLE)]


def fit_model(case,root,arrays,output,seeds,resolve_source):
    period=case['period'];layer=arrays['layer']
    goal=layer[:period,:1,:].copy()
    y=np.arange(period)+.5
    matrix=np.cos(np.pi*y[:,None]*np.arange(period)/period)
    profiles=coefficients.fit_channels(np.zeros(period),matrix,goal)
    values=np.ascontiguousarray([profile['coefficients'] for profile in profiles],np.float64)
    model=Model(period,values.ctypes.data_as(DOUBLE))
    model._coefficients=values
    source=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    lib=compile_library(output,'periodic.dylib',[source/'PeriodicLayer.c',source/'hidpi/LayerRaster.c',source/'hidpi/SmoothConservation.c'],(source,))
    draw=lib.NXTTigerRasterPeriodic
    draw.argtypes=(C.POINTER(Model),C.c_int,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
    draw.restype=C.c_bool
    def render_ratio(background,p,q):
        h,w=background.shape[:2]
        data=np.empty(((h*p+q-1)//q,(w*p+q-1)//q,3),np.uint8)
        if not draw(C.byref(model),w,h,p,q,background.ctypes.data_as(UINT8),data.ctypes.data_as(UINT8)):
            raise RuntimeError('Periodic layer rejected allocation')
        return data
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    path=output/'periodic-fit.json'
    write_json(path,{'period':period,'coefficients':values.tolist(),'scores':[p['score'] for p in profiles]})
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[path],
            'valid':all(p['score'][0]==0 for p in profiles),'diagnostics':{'periodic_scores':[p['score'] for p in profiles]}}


def export_model(recipe,output,results):
    symbol=recipe['periodic_export_symbol']
    if not symbol.isidentifier():raise ValueError('Invalid periodic export symbol')
    definitions=[]
    for result in results:
        case=result['id']
        if not case.isidentifier():raise ValueError('Invalid periodic layer name')
        model=json.loads((output/case/'periodic-fit.json').read_text())
        name=symbol+'_'+case
        coefficients=','.join(format(c,'.17g') for row in model['coefficients'] for c in row)
        definitions.append(f'static const double {name}_coefficients[]={{'+coefficients+'};\n'+
                           f'static const NXTTigerPeriodicLayer {name}={{{model["period"]},{name}_coefficients}};')
    header=output/(symbol+'_periodic_layers.h')
    header.write_text('/* Generated continuous optical parameters. */\n'+'\n'.join(definitions)+'\n')
    return [header]
