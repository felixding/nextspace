"""Bind a generated cap-and-fill model to the common installed pixel gate."""
import ctypes as C
from hashlib import sha256
from fractions import Fraction
import json

import numpy as np

from . import installed
from .common import UINT8,compile_library,read_native_png


def verify_installed(root,recipe,output,wait_seconds=0):
    fit_dir=output.parent/'fitted';receipt=fit_dir/'fit-receipt.json'
    exports=json.loads(receipt.read_text())['export_sha256'];config=recipe['installed_cap']
    for name,digest in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=digest:
            raise RuntimeError(f'Current source does not contain fitted export {name}')
    cases={c['id']:c for c in recipe['cases']}
    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,digest in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=digest:raise RuntimeError(f'Packaged parameters differ from {name}')
        library=compile_library(directory,'cap-installed.dylib',[source/name for name in config['sources']],(source,))
        draw=getattr(library,config['entry_point']);draw.argtypes=(C.c_int,C.c_int,C.c_int,C.c_int,UINT8,C.c_char_p,C.c_uint8,UINT8);draw.restype=C.c_bool
        for tag in recipe['qualification']['scale_cases']:
            for state in config['states']:
                stem=state['capture']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                ratio=Fraction(meta['scale'],120);rendered=np.empty_like(actual)
                title=meta.get('title','').encode();profile=state['profile']
                if not draw(profile,background.shape[1],ratio.numerator,ratio.denominator,background.ctypes.data_as(UINT8),title,state.get('ink',0),rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged cap renderer rejected native allocation')
                reference=None;pin=None
                if state.get('original_case'):
                    case=cases[state['original_case']];reference=read_native_png(fit_dir/state['original_case']/'composite-reference.png');pin=case['reference']['backdrop_sha256']
                    if state.get('reference_overlay'):
                        overlay=state['reference_overlay'];x,y=overlay['origin'];pixels=read_native_png(fit_dir/overlay['case']/'reference.png')
                        reference=reference.copy();reference[y:y+pixels.shape[0],x:x+pixels.shape[1]]=pixels
                result['checks'].append(installed.native_layer_record(directory,stem,state['operation'],tag,actual,rendered,meta,reference,background,pin))
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],operations=[o['name'] for o in recipe['qualification']['operations']],guest_adapter=config['guest_adapter'],compare=compare)
