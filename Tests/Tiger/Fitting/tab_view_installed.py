"""Use the common installed gate for the stock NSTabView composition model."""
from fractions import Fraction
from hashlib import sha256
import json
import tarfile

import numpy as np

from . import installed, tab_view_model as model
from .common import UINT8, compile_library, digest, read_native_png, write_json
from .registered_layer_installed import completed_scales, combine_scales


def verify_installed(root, recipe, output, wait_seconds=0):
    fitted=output.parent/'fitted'
    receipt=fitted/'fit-receipt.json'
    fit=json.loads(receipt.read_text())
    fit_hash=sha256(receipt.read_bytes()).hexdigest()
    exports=fit.get('export_sha256',{})
    retained=completed_scales(root,recipe,output,fit_hash,exports) if recipe.get('_resume_installed') else {}
    selected=[tag for tag in recipe['qualification']['scale_cases'] if tag not in retained]
    if not selected:
        retained={};selected=recipe['qualification']['scale_cases']
    recipe=dict(recipe,qualification=dict(recipe['qualification'],scale_cases=selected))
    prefix='Libraries/NativeUI/Tiger/Fitted/'
    sources={name.removeprefix(prefix):checksum for name,checksum in recipe['input_sha256'].items()
             if name.startswith(prefix)}
    for name,checksum in sources.items():
        if installed.file_hash(root/prefix/name)!=checksum:
            raise RuntimeError(f'Current pane renderer differs from the registered source: {name}')
    accepted={row['id']:row for row in fit['cases']}

    def compare(directory,result):
        archive=installed.review_archive(root)
        with tarfile.open(archive) as package:
            def packaged_hash(suffix):
                entry=next(m for m in package.getmembers() if m.isfile() and m.name.endswith(suffix))
                return sha256(package.extractfile(entry).read()).hexdigest()
            # The cumulative archive also carries the unpatched platform
            # build. Authenticate the GUI from the actual runtime update.
            gui_hash=packaged_hash('/project/.build/native-ui/runtime-update/native-ui/libgnustep-gui.so.0.32.0')
            probe_hash=packaged_hash('/project/Tests/Tiger/Fitting/probes/tab-view-native.m')
        compiled=result.get('compile',{}).get('probe-native',{})
        if compiled.get('status')!='passed' or compiled.get('source_sha256')!=probe_hash:
            raise RuntimeError('The native probe differs from the delivered source')
        if sha256((root/'Tests/Tiger/Fitting/probes/tab-view-native.m').read_bytes()).hexdigest()!=probe_hash:
            raise RuntimeError('The live native probe differs from the delivered source')
        def authenticate(mappings):
            gui=[checksum for path,checksum in mappings.items() if 'libgnustep-gui.so' in path]
            theme=[checksum for path,checksum in mappings.items() if 'Tiger.theme/Tiger' in path]
            if not gui or set(gui)!={gui_hash} or not theme or set(theme)!={result['tiger_binary_expected_sha256']}:
                raise RuntimeError('The stock control ran with a different toolkit or theme binary')
        authenticate(result['runtime']['pane_probe_mappings'])
        for row in result['checks']:
            if row['operation']=='real_application':authenticate(row['runtime'])
        result['stock_gui_binary_sha256']=gui_hash
        result['native_probe_source_sha256']=probe_hash
        source=directory/'renderer-source/Fitted' 
        for name,checksum in sources.items():
            if installed.file_hash(source/name)!=checksum:
                raise RuntimeError(f'Packaged pane renderer differs from the registered source: {name}')
        library=compile_library(directory,'installed-pane.dylib',[source/name for name in model.SOURCE_FILES],(source,))
        draw=model.configure(library)
        for case in recipe['cases']:
            settings=case['reference'];model.check_geometry(library,settings)
            values=model.paint_inputs(settings)
            original=read_native_png(fitted/case['id']/'reference.png')
            if digest(original)!=settings['sha256']:
                raise RuntimeError(f'Original pane comparison changed: {case["id"]}')
            fitted_scales={int(row['scale']*100):row['native_sha256'] for row in accepted[case['id']]['scales']}
            for tag in selected:
                stem=case['id']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                # The common neutral capture returns one intensity per pixel.
                # The pane renderer accepts interleaved RGB backing samples.
                if background.ndim==2:
                    background=np.repeat(background[:,:,None],3,axis=2)
                p,q=Fraction(meta['scale'],120).as_integer_ratio()
                width,height=case['cell_size']
                if background.shape!=(height,width,3) or actual.shape!=((height*p+q-1)//q,(width*p+q-1)//q,3):
                    raise RuntimeError(f'Unregistered pane allocation in {stem}')
                expected=np.empty_like(actual)
                if not draw(*values,p,q,background.ctypes.data_as(UINT8),None,expected.ctypes.data_as(UINT8)):
                    raise RuntimeError(f'Packaged pane renderer rejected {stem}')
                row=installed.native_layer_record(directory,stem,'pane_pixels_'+case['id'],tag,actual,expected,meta,
                    original,background,settings['backdrop_sha256'])
                row['backdrop_sha256']=digest(background)
                row['expected_native_sha256']=digest(expected)
                row['accepted_native_byte_identical']=(row['backdrop_sha256']==settings['backdrop_sha256'] and
                    row['expected_native_sha256']==fitted_scales[100*p//q])
                if not row['accepted_native_byte_identical']:
                    row.update(status='failed',accepted_comparison_error='The installed backing or raster differs from the accepted device case')
                if 'original_comparison' in row:
                    row['original_comparison']['provenance']=settings.get('provenance','original binary replay')
                result['checks'].append(row)
        result['pane_renderer_sha256']=sources
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=fit_hash

    result=installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[operation['name'] for operation in recipe['qualification']['operations']],
        # The 1170 full-window samples and six ordinary service runs share
        # one real desktop. Bound the whole job without splitting that seat.
        guest_adapter='guest_tab_view.py',compare=compare,review_timeout=3600)
    if result.get('artifact_dir'):
        evidence=root/result['artifact_dir'];initial=evidence/'initial.json';restored=evidence/'restored.json'
        if initial.is_file() and restored.is_file():
            before=json.loads(initial.read_text());after=json.loads(restored.read_text())
            if any(before.get(name)!=after.get(name) for name in ('keyboard_mode','accessibility')):
                result.update(status='failed',state_restored=False,restore_error='Keyboard or accessibility settings were not restored')
        else:
            result.update(status='failed',state_restored=False,restore_error='Missing keyboard and accessibility restoration evidence')
        write_json(evidence/'installed-receipt.json',result)
    return combine_scales(root,result,retained)
