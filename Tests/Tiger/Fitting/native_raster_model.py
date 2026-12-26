"""Verify an independently specified analytic renderer in the common fitter.

Use this model when original behavior analysis supplies all equation
parameters. Unknown optical parameters can still use the fitting adapters.
"""
import ctypes as C
from fractions import Fraction
from hashlib import sha256

import numpy as np

from .common import UINT8,compile_library,write_json


TYPES={'int':C.c_int,'bool':C.c_bool,'float':C.c_float,'double':C.c_double,'utf8':C.c_char_p}
_libraries={}


def encode_arguments(arguments,values):
    """Translate declared UTF-8 string arguments for native renderer calls."""
    return [value.encode('utf-8') if argument['type']=='utf8' else value
            for argument,value in zip(arguments,values)]


def fit_model(case,root,arrays,output,seeds,resolve_source):
    settings=case['installed_layer']
    source=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    files=[source/name for name in settings['sources']]
    key=(str(source),tuple((str(path),sha256(path.read_bytes()).hexdigest()) for path in files))
    if key not in _libraries:
        _libraries[key]=compile_library(output,'native-raster.dylib',files,(source,))
    draw=getattr(_libraries[key],settings['entry_point'])
    arguments=settings['arguments']
    draw.argtypes=tuple(TYPES[arg['type']] for arg in arguments)+(C.c_int,C.c_int,UINT8,UINT8)
    draw.restype=C.c_bool
    if any(arg.get('metadata') for arg in arguments):
        raise ValueError('Analytic fitting requires declared original parameters')
    parameters={arg['field']:case['reference'][arg['field']] for arg in arguments}
    values=encode_arguments(arguments,parameters.values())

    def render_ratio(background,p,q):
        h,w=background.shape[:2]
        pixels=np.empty(((h*p+q-1)//q,(w*p+q-1)//q,3),np.uint8)
        if not draw(*values,p,q,background.ctypes.data_as(UINT8),pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Analytic renderer rejected the registered allocation')
        return pixels

    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)

    path=output/'native-raster-parameters.json'
    write_json(path,parameters)
    return {'render':render,'render_ratio':render_ratio,'valid':True,
            'parameter_files':[path],'diagnostics':{'entry_point':settings['entry_point']}}
