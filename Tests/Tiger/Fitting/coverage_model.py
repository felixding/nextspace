"""Generic quantized optical transfer curve for independently fitted masks."""
import ctypes as C
from fractions import Fraction
import json
import numpy as np
from scipy.optimize import linprog
from .common import DOUBLE,UINT8,compile_library,write_json


class Model(C.Structure):
    _fields_=[('degree',C.c_int),('coefficients',DOUBLE)]


def fit_model(case,root,arrays,output,seeds,resolve_source):
    coverage=arrays['coverage'];goal=arrays['reference'][:,:,0].ravel().astype(float);degree=case['degree']
    x=coverage.ravel().astype(float)/255
    matrix=np.stack([x**i for i in range(1,degree+1)],axis=1)
    result=linprog(np.zeros(degree),A_ub=np.concatenate((matrix,-matrix)),
                    b_ub=np.concatenate((goal+.499999,-goal+.499999)),
                    bounds=[(None,None)]*degree,method='highs')
    if not result.success:raise RuntimeError('Independent transfer curve cannot reproduce the quantized measurements')
    coefficients=np.ascontiguousarray(result.x,dtype=np.float64)
    model=Model(degree,coefficients.ctypes.data_as(DOUBLE));model._coefficients=coefficients
    source=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    lib=compile_library(output,'coverage-transfer.dylib',[source/'CoverageTransfer.c',source/'hidpi/LayerRaster.c',source/'hidpi/SmoothConservation.c'],(source,))
    draw=lib.NXTTigerRasterCoverage
    draw.argtypes=(C.POINTER(Model),C.c_int,C.c_int,C.c_int,C.c_int,UINT8,UINT8,UINT8);draw.restype=C.c_bool
    def render_ratio(background,p,q):
        h,w=background.shape[:2];out=np.empty(((h*p+q-1)//q,(w*p+q-1)//q,3),np.uint8)
        if not draw(C.byref(model),w,h,p,q,coverage.ctypes.data_as(UINT8),background.ctypes.data_as(UINT8),out.ctypes.data_as(UINT8)):
            raise RuntimeError('Coverage transfer rejected allocation')
        return out
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    path=output/'coverage-fit.json';write_json(path,{'degree':degree,'coefficients':coefficients.tolist()})
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[path],'valid':True,'diagnostics':{'degree':degree}}


def export_model(recipe,output,results):
    symbol=recipe['coverage_export_symbol']
    if not symbol.isidentifier():raise ValueError('Invalid transfer symbol')
    definitions=[]
    for row in results:
        model=json.loads((output/row['id']/'coverage-fit.json').read_text());name=symbol+'_'+row['id'].replace('-','_')
        if not name.isidentifier():raise ValueError('Invalid transfer name')
        values=','.join(format(x,'.17g') for x in model['coefficients'])
        definitions.append(f'static const double {name}_coefficients[]={{'+values+'};\n'+
                           f'static const NXTTigerCoverageTransfer {name}={{{model["degree"]},{name}_coefficients}};')
    header=output/(symbol+'_coverage.h');header.write_text('/* Generated optical transfer parameters. */\n'+'\n'.join(definitions)+'\n')
    return [header]
