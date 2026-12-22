"""Installed verification for registered rounded controls and animated states."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json

import numpy as np

from . import installed
from .common import UINT8, compare_pixels, compile_library, digest, read_native_png, write_png


def verify_installed(root,recipe,output,wait_seconds=0):
    fit_dir=output.parent/'fitted';fit_receipt=fit_dir/'fit-receipt.json';fitted=json.loads(fit_receipt.read_text())
    exports=fitted['export_sha256'];config=recipe['installed_control'];cases={c['id']:c for c in recipe['cases']}
    for name,expected in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=expected:
            raise RuntimeError(f'Current source does not contain fitted export {name}')

    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,expected in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=expected:raise RuntimeError(f'Package differs from fitted export {name}')
        library=compile_library(directory,'rounded-installed.dylib',[source/name for name in (
            'ProceduralButton.c','ProceduralCaption.c','RoundedLayer.c','RoundedRegistry.c','FittedButton.c',
            'hidpi/SmoothConservation.c','hidpi/HidpiButton.c','hidpi/LogicalReconstruction.c','hidpi/sharpness/SharpCaption.c')],(source,))
        get=library.NXTTigerRoundedForTitle;get.argtypes=(C.c_char_p,);get.restype=C.c_void_p
        variant=library.NXTTigerRoundedVariantNamed;variant.argtypes=(C.c_void_p,C.c_char_p);variant.restype=C.c_void_p
        prepare=library.NXTTigerPrepareRoundedFrame;prepare.argtypes=(C.c_void_p,C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_int,UINT8);prepare.restype=C.c_void_p
        draw=library.NXTTigerDrawRoundedFrame;draw.argtypes=(C.c_void_p,C.c_int,C.c_int,UINT8);draw.restype=C.c_bool
        release=library.NXTTigerReleaseRoundedFrame;release.argtypes=(C.c_void_p,);release.restype=None
        model=get(config['title'].encode());steps=config['phase_steps'];cache={}
        if not model:raise RuntimeError('The fitted registered control is absent from the native model table')
        def read(stem):
            meta=json.loads((directory/(stem+'-rect.json')).read_text());w,h=meta['pixel_size'];actual=np.frombuffer((directory/(stem+'-crop.rgb')).read_bytes(),np.uint8).reshape(h,w,3)
            ratio=Fraction(meta['scale'],120);lw,lh=map(int,meta['rect'][2:]);rows=[]
            for y in range(lh+6):
                row=min(h-1,int((y+.5)*ratio.numerator/ratio.denominator));left=actual[row,0];right=actual[row,-1]
                if not np.all(left==right) or not np.all(left==left[0]):raise RuntimeError(f'Non-neutral measured backing in {stem}')
                rows.append(left[0])
            paper=np.ascontiguousarray(np.repeat(np.asarray(rows,np.uint8)[:,None],lw+6,axis=1));return meta,actual,paper,ratio,lw,lh
        def expected(state,meta,paper,ratio,lw,lh,phase):
            key=(state,ratio,lw,lh,digest(paper))
            if key not in cache:
                ptr=prepare(model,variant(model,state.encode()),lw,lh,ratio.numerator,ratio.denominator,paper.ctypes.data_as(UINT8))
                if not ptr:raise RuntimeError(f'Installed rounded model rejected {state}')
                cache[key]=ptr
            w,h=meta['pixel_size'];image=np.empty((h,w,3),np.uint8)
            if not draw(cache[key],phase,steps,image.ctypes.data_as(UINT8)):raise RuntimeError('Installed rounded frame failed')
            return image
        def stable(tag,state,case_id):
            stem=f'{config["prefix"]}-{state}-{tag}';meta,actual,paper,ratio,lw,lh=read(stem);image=expected(state,meta,paper,ratio,lw,lh,0)
            reference=read_native_png(fit_dir/case_id/'reference.png');pin=cases[case_id]['reference']['backdrop_sha256']
            result['checks'].append(installed.native_layer_record(directory,stem,f'installed_rounded_{state}_pixels',tag,actual,image,meta,reference,paper,pin))
        def animation(tag,capture,state,reference_cases):
                prefix=config['prefix']+('-'+capture if capture else '')
                stems=sorted(p.name.removesuffix('-rect.json') for p in directory.glob(f'{prefix}-{tag}-[0-9][0-9]-rect.json'))
                if not stems:raise RuntimeError(f'No ordinary animation captures for {tag}')
                # Compare against the finite registered native animation, never
                # silently accept an approximate phase or a matching color alone.
                meta,actual,paper,ratio,lw,lh=read(stems[0]);frames={phase:expected(state,meta,paper,ratio,lw,lh,phase) for phase in range(steps+1)}
                exact={digest(image):phase for phase,image in frames.items()};matches=[];unmatched=[];different=maximum=0
                for stem in stems:
                    meta,actual,substrate,ratio,lw,lh=read(stem)
                    if digest(substrate)!=digest(paper):raise RuntimeError('Animation backing changed during the ordinary sequence')
                    phase=exact.get(digest(actual))
                    if phase is None:
                        phase=min(frames,key=lambda i:np.count_nonzero(np.any(actual!=frames[i],axis=2)))
                        comparison=compare_pixels(actual,frames[phase],directory/(stem+'-diff.png'))
                        unmatched.append({'capture':stem,'nearest_phase':phase,**comparison});different+=comparison['differing_pixels'];maximum=max(maximum,comparison['pixel_diff']['maximum'])
                    else:matches.append((phase,stem))
                # Retain a real native frame nearest each original observed
                # phase, plus its exact device and direct original comparison.
                witnesses=[]
                for case_id in reference_cases:
                    target=round(cases[case_id]['reference']['phase']*steps)
                    if not matches:continue
                    phase,stem=min(matches,key=lambda row:abs(row[0]-target))
                    meta,actual,substrate,ratio,lw,lh=read(stem)
                    pinned=phase==target and meta['scale']==120
                    ref=read_native_png(fit_dir/case_id/'reference.png') if pinned else None
                    record=installed.native_layer_record(directory,stem,f'installed_rounded_{state}_witness',tag,actual,frames[phase],meta,
                        ref,substrate,cases[case_id]['reference']['backdrop_sha256'] if pinned else None)
                    record.update(phase=phase,reference_phase=target)
                    witnesses.append(record)
                    if record['status']!='passed':different+=(record.get('original_comparison') or record)['differing_pixels']
                observed=sorted({phase for phase,_ in matches})
                result['checks'].append({'toolkit':'GNUstep','operation':f'installed_rounded_{capture or state}_pixels','scale_case':tag,
                    'status':'passed' if not different and len(observed)>1 else 'failed','differing_pixels':different,'maximum_channel_error':maximum,
                    'samples':len(stems),'matching_samples':len(matches),'observed_phases':observed,'witnesses':witnesses,'unmatched':unmatched})
        try:
            for tag in recipe['qualification']['scale_cases']:
                for entry in config['animations']:
                    animation(tag,entry['capture'],entry['state'],entry.get('reference_cases',[]))
                for state,case_id in config['stable_reference_cases'].items():stable(tag,state,case_id)
            if config.get('real_application_pixels'):
                application=next((row for row in result['checks'] if row['operation']=='real_application' and row['toolkit']=='GNUstep'),{})
                records=[]
                cancel_functions={'idle':'NXTTigerRasterFittedCancel','held':'NXTTigerRasterHeldCancel',
                    'disabled':'NXTTigerRasterDisabledCancel','focused':'NXTTigerRasterFocusedCancel'}
                for sample in application.get('cases',[]):
                    for name,stem in sample.get('native_samples',{}).items():
                        meta,actual,paper,ratio,lw,lh=read(stem)
                        if name=='save':
                            phase,image=min(((phase,expected('pulse',meta,paper,ratio,lw,lh,phase)) for phase in range(steps+1)),
                                key=lambda pair:np.count_nonzero(np.any(actual!=pair[1],axis=2)))
                        else:
                            fn=getattr(library,cancel_functions[meta['state']])
                            fn.argtypes=(C.c_int,C.c_int,C.c_int,C.c_int,UINT8,C.c_int,C.c_int,UINT8);fn.restype=C.c_bool
                            w,h=meta['pixel_size'];rgba=np.empty((h,w,4),np.uint8)
                            if not fn(lw,lh,ratio.numerator,ratio.denominator,paper.ctypes.data_as(UINT8),w,h,rgba.ctypes.data_as(UINT8)):
                                raise RuntimeError('Real alert allocation rejected by the installed fitted renderer')
                            phase=0;image=np.ascontiguousarray(rgba[:,:,:3])
                        record=installed.native_layer_record(directory,stem,'real_alert_pixel_sample',str(sample['scale']),actual,image,meta)
                        record.update(title=name,phase=phase,route=sample['route'],capture=sample['capture'])
                        records.append(record);result['checks'].append(record)
                coverage={(r['scale_case'],r['title'],r['route']) for r in records}
                required={(tag,name,route) for tag in recipe['qualification']['scale_cases'] if tag!='100-return'
                    for name in ('save','cancel') for route in ('pointer','save')}
                result['checks'].append({'toolkit':'GNUstep','operation':'real_alert_pixels','scale_case':None,
                    'status':'passed' if coverage==required and all(r['status']=='passed' for r in records) else 'failed',
                    'samples':len(records),'differing_pixels':sum(r['differing_pixels'] for r in records),
                    'maximum_channel_error':max((r['pixel_diff']['maximum'] for r in records),default=0)})
        finally:
            for ptr in cache.values():release(ptr)
        result['fitting_receipt_sha256']=sha256(fit_receipt.read_bytes()).hexdigest();result['generated_model_sha256']=exports
    # Retain ordinary Cancel regression coverage while qualifying this model
    # in the exact same native AppKit desktop and fixture session.
    operations=list(config['driver_operations'])
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],operations=operations,
        compare=compare,compare_default=True)
