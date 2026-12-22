"""Bind the stock checkbox's registered layers to the common installed gate."""
import ctypes as C
from hashlib import sha256
from fractions import Fraction
import json

import numpy as np

from . import installed
from .common import UINT8, compile_library, read_native_png, rgb

STATES=(('off',0,False,True,False),('on',1,False,True,False),
        ('held-off',0,True,True,False),('held-on',1,True,True,False),('disabled-on',1,False,False,False),
        ('mixed',-1,False,True,False),('held-mixed',-1,True,True,False),('disabled-mixed',-1,False,False,False),
        ('focused-off',0,False,True,True),('focused-on',1,False,True,True))
CAPTION_STATES=('off','on','held-off','held-on','focused-off','focused-on','focused-off-repeat','focused-on-repeat','focus-cleared')


def verify_installed(root, recipe, output, wait_seconds=0):
    fit_dir=output.parent/'fitted';fit_receipt=fit_dir/'fit-receipt.json'
    exports=json.loads(fit_receipt.read_text())['export_sha256']
    for name,expected in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(f'The current source does not contain fitted export {name}')
    cases={case['id']:case for case in recipe['cases']}
    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,expected in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=expected:
                raise RuntimeError(f'The packaged parameters differ from fitted export {name}')
        library=compile_library(directory,'checkbox-installed.dylib',[source/name for name in (
            'Checkbox.c','CheckboxRenderer.c','CheckboxFocus.c','FocusLayer.c','CaptionLayer.c','ProceduralCaption.c',
            'hidpi/LayerRaster.c','hidpi/SmoothConservation.c')],(source,))
        core=library.NXTTigerRasterCheckbox
        core.argtypes=(C.c_int,C.c_bool,C.c_bool,C.c_bool,C.c_int,C.c_int,UINT8,C.c_int,C.c_int,UINT8);core.restype=C.c_bool
        focus=library.NXTTigerRasterCheckboxFocus
        focus.argtypes=(C.c_int,C.c_int,C.c_int,UINT8,UINT8);focus.restype=C.c_bool
        caption=library.NXTTigerRasterCaption
        caption.argtypes=(C.c_void_p,C.c_int,C.c_int,UINT8,UINT8);caption.restype=C.c_bool
        title=library.NXTTigerCaptionForTitle;title.argtypes=(C.c_char_p,);title.restype=C.c_void_p
        model=title(cases['caption']['title'].encode())
        def layer(stem):return installed.load_native_layer(directory,stem)
        def write(stem,operation,tag,meta,actual,expected,background,case_id=None,capture=None):
            ref=read_native_png(fit_dir/case_id/'reference.png') if case_id else None
            pin=cases[case_id]['reference']['backdrop_sha256'] if case_id else None
            result['checks'].append(installed.native_layer_record(directory,stem,operation,tag,actual,expected,meta,
                ref,background,pin,capture=capture))
        for tag in recipe['qualification']['scale_cases']:
            for state,mark,held,enabled,focused in STATES:
                stem=f'{state}-{tag}'
                meta,actual,background=layer(stem);width,height=meta['pixel_size'];ratio=Fraction(meta['scale'],120)
                rendered=np.empty_like(actual)
                if focused:
                    outstem='exterior-'+stem
                    outer,observed,paper=layer(outstem);expected=np.empty_like(observed)
                    if not focus(mark,ratio.numerator,ratio.denominator,paper.ctypes.data_as(UINT8),expected.ctypes.data_as(UINT8)):
                        raise RuntimeError('Packaged focus renderer rejected allocation')
                    case_id='focus-on' if mark else 'focus-off'
                    write(outstem,'installed_'+case_id.replace('-','_')+'_exterior_pixels',tag,outer,observed,expected,paper,case_id,stem)
                    left=meta['crop_origin'][0]-outer['crop_origin'][0];top=meta['crop_origin'][1]-outer['crop_origin'][1]
                    rendered=expected[top:top+height,left:left+width]
                elif not core(mark,held,enabled,focused,ratio.numerator,ratio.denominator,background.ctypes.data_as(UINT8),width,height,rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError(f'Packaged renderer rejected {stem}')
                write(stem,'installed_'+state.replace('-','_')+'_pixels',tag,meta,actual,rendered,background,state)
            for state,mark in (('focused-off-repeat',0),('focused-on-repeat',1)):
                capture=f'{state}-{tag}';stem='exterior-'+capture
                meta,actual,background=layer(stem);ratio=Fraction(meta['scale'],120);expected=np.empty_like(actual)
                if not focus(mark,ratio.numerator,ratio.denominator,background.ctypes.data_as(UINT8),expected.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged repeated focus renderer rejected allocation')
                write(stem,'installed_focus_'+('on' if mark else 'off')+'_exterior_repeat_pixels',tag,meta,actual,expected,background,'focus-on' if mark else 'focus-off',capture)
            for state in CAPTION_STATES:
                capture=f'{state}-{tag}';stem='caption-'+capture
                meta,actual,background=layer(stem);width,height=meta['pixel_size'];ratio=Fraction(meta['scale'],120)
                rendered=np.empty((height,width),np.uint8)
                if not caption(model,ratio.numerator,ratio.denominator,background.ctypes.data_as(UINT8),rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError(f'Packaged caption renderer rejected {stem}')
                write(stem,'installed_caption_'+state.replace('-','_')+'_pixels',tag,meta,actual,rgb(rendered),background,'caption',capture)
            # The normal focus loss must remove the complete exterior, without stale backing.
            stem='exterior-focus-cleared-'+tag;meta,actual,background=layer(stem)
            _,expected,_=layer('exterior-on-'+tag)
            write(stem,'focus_exterior_cleared',tag,meta,actual,expected,background,capture='focus-cleared-'+tag)
        result['fitting_receipt_sha256']=sha256(fit_receipt.read_bytes()).hexdigest()
        result['generated_model_sha256']=exports
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[op['name'] for op in recipe['qualification']['operations']],guest_adapter='guest_checkbox.py',compare=compare)
