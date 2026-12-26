"""Bind native segment allocations to the common installed framebuffer gate."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json
import sys
import numpy as np

from . import installed
from .common import UINT8,compile_library,read_native_png


class Segment(C.Structure):
    _fields_=[('width',C.c_int),('flags',C.c_uint),('caption',C.c_void_p)]


def verify_installed(root,recipe,output,wait_seconds=0):
    fitted=output.parent/'fitted';receipt=fitted/'fit-receipt.json'
    exports=json.loads(receipt.read_text())['export_sha256'];config=recipe['installed_segments']
    for name,checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=checksum:
            raise RuntimeError(f'Current source does not contain fitted export {name}')
    cases={c['id']:c for c in recipe['cases']}
    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=checksum:raise RuntimeError(f'Packaged parameters differ from {name}')
        library=compile_library(directory,'segment-installed.dylib',[source/name for name in config['sources']],(source,))
        draw=library.NXTTigerRasterSegments;draw.restype=C.c_bool
        draw.argtypes=(C.POINTER(Segment),C.c_size_t,C.c_bool,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
        caption=library.NXTTigerSegmentCaptionForTitle;caption.restype=C.c_void_p;caption.argtypes=(C.c_char_p,)
        for tag in recipe['qualification']['scale_cases']:
            for state in config['states']:
                stem=state['capture']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                ratio=Fraction(meta['scale'],120);rendered=np.empty_like(actual)
                labels=meta['captions'] or ['']*len(meta['widths'])
                segments=(Segment*len(meta['widths']))(*(Segment(int(width),
                    int(selected)|(2 if i==meta['held'] else 0)|(4 if not meta['enabled'] else 0),
                    caption(labels[i].encode()) if labels[i] else None)
                    for i,(width,selected) in enumerate(zip(meta['widths'],meta['selected']))))
                if not draw(segments,len(segments),meta['active'],meta['focused'],ratio.numerator,ratio.denominator,
                            background.ctypes.data_as(UINT8),rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged segment renderer rejected native allocation')
                if state['capture']=='captioned':
                    path=root/'.build/tiger/reference'/config['caption_reference']['path']
                    if sha256(path.read_bytes()).hexdigest()!=config['caption_reference']['sha256']:
                        raise RuntimeError('Original captioned segment screenshot changed')
                    sys.path.insert(0,str(root/'.build/tiger/reference/.aqua-tab-input/gtk4/pane-allocation/.build/pillow'))
                    from PIL import Image
                    x,y=config['caption_reference']['origin'];reference=np.array(Image.open(path).convert('RGB'))[y:y+30,x:x+206]
                    pin=cases['idle']['reference']['backdrop_sha256']
                else:
                    case=cases[state['capture']]
                    reference=read_native_png(fitted/state['capture']/'reference.png')
                    pin=case['reference']['backdrop_sha256']
                result['checks'].append(installed.native_layer_record(directory,stem,state['operation'],tag,actual,
                    rendered,meta,reference,background,pin))
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[o['name'] for o in recipe['qualification']['operations']],
        guest_adapter=config['guest_adapter'],compare=compare)
