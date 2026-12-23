"""Compare installed square-field bezel and focus against the shared renderer."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json
import numpy as np
from . import installed
from .common import UINT8,compile_library,read_native_png


def verify_installed(root,recipe,output,wait_seconds=0):
    fitted=output.parent/'fitted';receipt=fitted/'fit-receipt.json';exports=json.loads(receipt.read_text())['export_sha256']
    config=recipe['installed_fields'];cases={c['id']:c for c in recipe['cases']}
    for name,checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=checksum:
            raise RuntimeError(f'Current source lacks generated field export {name}')
    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=checksum:raise RuntimeError(f'Packaged parameters differ from {name}')
        lib=compile_library(directory,'field-installed.dylib',[source/name for name in config['sources']],(source,))
        draw=lib.NXTTigerRasterField;draw.restype=C.c_bool
        draw.argtypes=(C.c_int,C.c_bool,C.c_bool,C.c_bool,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
        for tag in recipe['qualification']['scale_cases']:
            for state in config['states']:
                stem=state['capture']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():continue
                meta,actual,back=installed.load_native_layer(directory,stem)
                ratio=Fraction(meta['scale'],120);rendered=np.empty_like(actual)
                if not draw(round(meta['rect'][2])-6,meta['enabled'],meta['editable'],meta['focused'] and meta['active'],7 if state['capture']=='caret-on' else -1,
                    ratio.numerator,ratio.denominator,back.ctypes.data_as(UINT8),rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged field renderer rejected the native allocation')
                case=cases[state['capture']];reference=read_native_png(fitted/state['capture']/'reference.png')
                result['checks'].append(installed.native_layer_record(directory,stem,state['operation'],tag,actual,rendered,meta,
                    reference,back,case['reference']['backdrop_sha256']))
        result['generated_model_sha256']=exports;result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[o['name'] for o in recipe['qualification']['operations']],guest_adapter=config['guest_adapter'],compare=compare)
