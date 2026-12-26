"""Register a value-dependent layered renderer with the common installed gate."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json

import numpy as np

from . import installed
from .common import UINT8,compile_library,read_native_png


def verify_installed(root,recipe,output,wait_seconds=0):
    fit_dir=output.parent/'fitted';receipt=fit_dir/'fit-receipt.json'
    exports=json.loads(receipt.read_text())['export_sha256'];config=recipe['installed_range']
    for name,checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=checksum:
            raise RuntimeError(f'Current source does not contain fitted export {name}')
    cases={c['id']:c for c in recipe['cases']}
    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=checksum:raise RuntimeError(f'Packaged parameters differ from {name}')
        library=compile_library(directory,'range-installed.dylib',[source/name for name in config['sources']],(source,))
        draw=getattr(library,config['entry_point'])
        draw.argtypes=(C.c_int,C.c_int,C.c_bool,C.c_bool,C.c_bool,C.c_bool,C.c_int,C.c_int,UINT8,UINT8)
        draw.restype=C.c_bool
        for tag in recipe['qualification']['scale_cases']:
            for state in config['states']:
                stem=state['capture']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                ratio=Fraction(meta['scale'],120);rendered=np.empty_like(actual)
                if not draw(background.shape[1]-6,meta['position'],meta['enabled'],meta['held'],
                            meta['active'],meta['focused'],ratio.numerator,ratio.denominator,
                            background.ctypes.data_as(UINT8),rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged range renderer rejected the native allocation')
                reference=None;pin=None
                if state.get('original_case'):
                    case=cases[state['original_case']]
                    reference=read_native_png(fit_dir/state['original_case']/'reference.png')
                    pin=case['reference']['backdrop_sha256']
                result['checks'].append(installed.native_layer_record(directory,stem,state['operation'],tag,actual,
                    rendered,meta,reference,background,pin))
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[o['name'] for o in recipe['qualification']['operations']],
        guest_adapter=config['guest_adapter'],compare=compare)
