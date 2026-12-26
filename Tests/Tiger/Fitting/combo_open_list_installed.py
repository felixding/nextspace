"""Measure the actual compact lane and composited rectangular list shadow."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json
import tarfile

import numpy as np

from . import installed
from .common import UINT8, compare_pixels, compile_library, read_native_png, write_png
from .compositor_pixels import composite, rectangular_shadow_mask, shadow_profile
from .rectangular_shadow_model import native_mask, ranks_from_source


def verify_installed(root, recipe, output, wait_seconds=0):
    fitted = output.parent/'fitted'
    receipt = fitted/'fit-receipt.json'
    exports = json.loads(receipt.read_text())['export_sha256']
    cases = {c['id']:c['reference'] for c in recipe['cases']}
    config = recipe['installed_open_list']
    for name, checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest() != checksum:
            raise RuntimeError('Current source differs from generated '+name)

    def compare(directory, result):
        source = directory/'renderer-source/Fitted'
        archive = root/'.build/native-ui/nextspace-browser-controls-update.tar.gz'
        with tarfile.open(archive, 'r:gz') as package:
            member = next(m for m in package.getmembers()
                          if m.name.endswith('/.build/native-ui/runtime-update/nextspace-compositor'))
            expected_compositor = sha256(package.extractfile(member).read()).hexdigest()
        if result['runtime'].get('compositor_binary_sha256') != expected_compositor:
            raise RuntimeError('Installed compositor differs from the published package')
        for name, checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest() != checksum:
                raise RuntimeError('Packaged compact parameters differ from '+name)
        library = compile_library(directory, 'combo-open-list-installed.dylib',
                                  [source/name for name in config['sources']], (source,))
        draw = library.NXTTigerRasterCompactScroller
        draw.restype = C.c_bool
        draw.argtypes = (C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_float, C.c_float,
                         C.c_int, C.c_int, C.c_int, UINT8, UINT8)
        ranks = ranks_from_source(source)

        def compare_scroller(stem, tag, name, reference_name=None, screen=None):
            path = directory/(stem+'-rect.json')
            if not path.exists():
                return
            meta, actual, back = installed.load_native_layer(directory, stem)
            ref = cases[reference_name or name]
            measured = meta['geometry']
            settings = (measured['h'], measured['enabled'], ref['active'], ref['tint'],
                        measured['value'], measured['proportion'], ref['pressed'])
            ratio = Fraction(meta['scale'],120)
            rendered = np.empty_like(actual)
            if not draw(int(settings[0]), *settings[1:], ratio.numerator, ratio.denominator,
                        back.ctypes.data_as(UINT8), rendered.ctypes.data_as(UINT8)):
                raise RuntimeError('Packaged compact renderer rejected native allocation')
            reference = np.ascontiguousarray(read_native_png(fitted/(reference_name or name)/'reference.png').transpose(1,0,2))
            record = installed.native_layer_record(directory, stem, 'installed_'+name+'_pixels',
                tag, actual, rendered, meta, reference, back, ref['backdrop_sha256'], capture=screen)
            if 'original_comparison' in record:
                record['original_comparison']['provenance'] = 'actual Tiger framebuffer'
            record['native_part_geometry'] = measured['parts']
            if (measured['parts'] != ref['parts'] or
                    abs(measured['proportion']-ref['proportion']) > 1e-5):
                record.update(status='failed', original_part_geometry=ref['parts'],
                              original_knob_proportion=ref['proportion'],
                              installed_knob_proportion=measured['proportion'])
            result['checks'].append(record)

        def compare_shadow(name, direction, tag):
            stem = name+'-'+tag
            path = directory/(stem+'-rect.json')
            if not path.exists() or not (directory/(stem+'-backdrop.rgb')).exists():
                return
            meta = json.loads(path.read_text())
            width,height = meta['pixel_size']
            actual = np.frombuffer((directory/(stem+'-crop.rgb')).read_bytes(),np.uint8).reshape(height,width,3)
            background = np.frombuffer((directory/(stem+'-backdrop.rgb')).read_bytes(),np.uint8).reshape(height,width,3)
            before = np.frombuffer((directory/(stem+'-backdrop-before.rgb')).read_bytes(),np.uint8).reshape(height,width,3)
            left,top,right,bottom = meta['body_device']
            alpha = np.zeros((height,width),np.uint8)
            alpha[top:bottom,left:right] = 255
            ratio = Fraction(meta['scale'],120)
            profile = shadow_profile(ratio,9,-1 if direction else 5,500,0)
            shadow = native_mask(library,alpha,profile)
            independent = rectangular_shadow_mask(alpha,profile)
            clear = np.zeros((height,width,4),np.uint8)
            expected = composite(clear,shadow,background,ranks,meta['crop_origin'])
            expected[alpha != 0] = actual[alpha != 0]
            record = installed.native_layer_record(directory,stem,'installed_'+name+'_shadow',tag,actual,expected,meta)
            record.update(exterior_pixels=int(np.count_nonzero(alpha==0)),
                          independently_differing_mask_pixels=int(np.count_nonzero(shadow!=independent)),
                          repeat_byte_identical=bool(np.array_equal(shadow,native_mask(library,alpha,profile))),
                          pre_open_backdrop_changes=int(np.count_nonzero(np.any(background!=before,axis=2)&(alpha==0))))
            if record['independently_differing_mask_pixels'] or not record['repeat_byte_identical']:
                record['status'] = 'failed'
            write_png(directory/(stem+'-shadow.png'),np.repeat(shadow[:,:,None],3,axis=2))
            result['checks'].append(record)

        for tag in recipe['qualification']['scale_cases']:
            for name in config['standalone']:
                compare_scroller(name+'-'+tag,tag,name)
            for popup in config['popups']:
                name = popup['name']
                compare_shadow(name,popup['above'],tag)
                bar = popup.get('scroller_case')
                if bar:
                    compare_scroller(bar+'-'+tag,tag,bar,screen=name+'-'+tag)
                middle = popup.get('line_middle_case')
                if middle:
                    original = 'graphite-list-middle' if popup['tint']==6 else 'blue-list-middle'
                    compare_scroller(middle+'-'+tag,tag,middle,original)
                if popup.get('scroll'):
                    compare_scroller('combo-scrolled-'+tag,tag,'combo-scrolled','blue-list-bottom')
        result['generated_model_sha256'] = exports
        result['fitting_receipt_sha256'] = sha256(receipt.read_bytes()).hexdigest()

    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[row['name'] for row in recipe['qualification']['operations']],
        guest_adapter='guest_combo_open_list.py',compare=compare)
