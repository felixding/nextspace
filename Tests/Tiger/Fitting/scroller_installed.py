"""Measure the installed native scroll bar against the shared layer model."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json
import numpy as np
from . import installed
from .common import UINT8, compile_library, read_native_png


def verify_installed(root, recipe, output, wait_seconds=0, operations=None):
    fitted = output.parent/'fitted'
    receipt = fitted/'fit-receipt.json'
    exports = json.loads(receipt.read_text())['export_sha256']
    config = recipe['installed_scrollers']
    cases = {c['id']: c for c in recipe['cases']}
    for name, checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest() != checksum:
            raise RuntimeError(f'Current source lacks generated scroller export {name}')

    def compare(directory, result):
        source = directory/'renderer-source/Fitted'
        for name, checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest() != checksum:
                raise RuntimeError(f'Packaged parameters differ from {name}')
        lib = compile_library(directory, 'scroller-installed.dylib',
                              [source/name for name in config['sources']], (source,))
        draw = lib.NXTTigerRasterScroller
        draw.restype = C.c_bool
        draw.argtypes = (C.c_int, C.c_bool, C.c_bool, C.c_bool, C.c_float, C.c_float,
                         C.c_int, C.c_int, C.c_int, UINT8, UINT8)
        for tag in recipe['qualification']['scale_cases']:
            for state in config['states']:
                name = state['id']
                stem = name+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():
                    continue
                meta, actual, back = installed.load_native_layer(directory, stem)
                ref = cases[name]['reference']
                ratio = Fraction(meta['scale'],120)
                rendered = np.empty_like(actual)
                pressed = {4:4, 1:5}.get(ref.get('arrow_frame'), 0)
                if not draw(ref['length'], ref['horizontal'], ref['enabled'], ref['active'],
                            ref['value'], ref['proportion'], pressed, ratio.numerator,
                            ratio.denominator, back.ctypes.data_as(UINT8),
                            rendered.ctypes.data_as(UINT8)):
                    raise RuntimeError('Packaged scroller renderer rejected native allocation')
                reference = read_native_png(fitted/name/'reference.png')
                if not ref['horizontal']:
                    reference = np.ascontiguousarray(reference.transpose(1,0,2))
                record = installed.native_layer_record(directory, stem, state['operation'], tag,
                    actual, rendered, meta, reference, back, ref['backdrop_sha256'])
                if 'original_comparison' in record:
                    record['original_comparison']['provenance'] = 'framebuffer' if 'path' in ref else 'original binary replay'
                result['checks'].append(record)
        result['generated_model_sha256'] = exports
        result['fitting_receipt_sha256'] = sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root, recipe, output, wait_seconds, toolkits=['GNUstep'],
        operations=operations or [o['name'] for o in recipe['qualification']['operations']],
        guest_adapter=config['guest_adapter'], compare=compare)
