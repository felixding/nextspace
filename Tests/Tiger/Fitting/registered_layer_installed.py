"""Compare a registered native layer using the common installed control gate."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
import os

import numpy as np

from . import installed
from .common import UINT8, compile_library, read_native_png, digest, write_json

from .native_raster_model import TYPES,encode_arguments


def completed_scales(root,recipe,output,fit_hash,exports):
    """Reuse complete densities only from the exact delivered, cleaned-up model."""
    package=installed.file_hash(installed.review_archive(root))
    contract=recipe['qualification']
    required={op['name'] for op in contract['operations']
              if op.get('all_scales') and 'GNUstep' in op.get('toolkits',contract['toolkits'])}
    retained={}
    for path in sorted(output.glob('attempt-*/installed-receipt.json'),reverse=True):
        try:
            prior=json.loads(path.read_text())
            if (prior.get('package_sha256')!=package or prior.get('fitting_receipt_sha256')!=fit_hash or
                prior.get('generated_model_sha256')!=exports or prior.get('storage_check')!='passed' or
                not prior.get('desktop_opened') or not prior.get('cleanup_verified') or not prior.get('state_restored') or
                prior.get('tiger_binary_expected_sha256')!=prior.get('runtime',{}).get('tiger_binary_sha256')):
                continue
            cleanup=json.loads((path.parent/'cleanup.json').read_text())
            if (cleanup.get('session_exit')!=0 or cleanup.get('errors') or cleanup.get('live') or
                cleanup.get('detached_processes',{}).get('remaining') or not cleanup.get('socket_directory_removed')):
                continue
        except (OSError,ValueError,KeyError):
            continue
        for tag in contract['scale_cases']:
            if tag in retained:continue
            rows={row['operation']:row for row in prior['checks']
                  if row.get('scale_case')==tag and row['toolkit']=='GNUstep'}
            if not required or not required.issubset(rows) or any(rows[name]['status']!='passed' for name in required):
                continue
            evidence=[row for row in rows.values() if row['operation'] in required]
            files=set()
            try:
                for row in evidence:
                    if 'crop' not in row:continue
                    stem=row['crop'].removesuffix('-crop.png')
                    names={row['capture'],row['crop'],row['diff'],stem+'-rect.json',stem+'-crop.rgb',stem+'-expected.png'}
                    if 'original_comparison' in row:names.add(stem+'-original-diff.png')
                    meta=json.loads((path.parent/(stem+'-rect.json')).read_text())
                    if meta.get('backdrop_device'):
                        names.update(stem+suffix for suffix in ('-backdrop.rgb','-backdrop.png',
                            '-backdrop-closed.rgb','-backdrop-closed.png'))
                    if row.get('backdrop')=='matched':
                        names.update(stem+suffix for suffix in ('-backdrop-matched.rgb','-backdrop-matched.png'))
                    names.update(row[key] for key in ('surface','shadow') if key in row)
                    if any(Path(name).name!=name or not (path.parent/name).is_file() for name in names):
                        raise ValueError('Retained native image evidence is incomplete')
                    meta,actual,_=installed.load_native_layer(path.parent,stem)
                    expected=read_native_png(path.parent/(stem+'-expected.png'))
                    if row.get('differing_pixels') or not np.array_equal(actual,expected):
                        raise ValueError('Retained native framebuffer evidence differs')
                    files.update(names)
            except (ValueError,OSError,KeyError):
                continue
            retained[tag]=(path,evidence,files)
    return retained


def combine_scales(root,result,retained):
    if not retained:return result
    directory=root/result['artifact_dir']
    retained_records=[]
    for tag,(path,rows,files) in retained.items():
        for name in sorted(files):
            target=directory/name;source=path.parent/name
            if target.exists():
                if installed.file_hash(target)!=installed.file_hash(source):
                    raise RuntimeError('Retained scale evidence conflicts with the new native capture')
            else:os.link(source,target)
        for row in rows:result['checks'].append(row)
        retained_records.append({'scale_case':tag,'receipt':str(path.relative_to(root)),
                                 'sha256':installed.file_hash(path),'checks':len(rows)})
    result['retained_scale_evidence']=retained_records
    write_json(directory/'installed-receipt.json',result)
    return result


def compare_image_observations(directory, result, recipe, fitted, cases):
    """Extend the registered device comparison to caller-owned image draws."""
    settings = recipe['installed_layer']
    if 'image_observation_adapter' not in settings:
        return
    from .recipe import adapter
    from .framebuffer_reference import crop
    from .reference import task
    compose = adapter(settings, 'image_observation_adapter', 'compose_caller_image')
    originals = {}
    for tag in recipe['qualification']['scale_cases']:
        scale = tag.split('-')[0]
        for observation in recipe['image_observations']:
            stem = observation['id']+'-'+tag
            if not (directory/(stem+'-rect.json')).is_file():
                continue
            metadata, actual, background = installed.load_native_layer(directory, stem)
            ref = observation['reference']
            frame = cases[observation['frame_case']]
            generated = read_native_png(fitted/frame['id']/('native-'+scale+'.png'))
            if digest(generated) != frame['expected_native_sha256'][scale] or digest(background) != ref['backdrop_sha256']:
                raise RuntimeError(f'Unverified caller-image frame or backing for {stem}')
            expected = compose(observation, metadata, generated)
            if observation['id'] not in originals:
                original = crop(task, ref)
                if digest(original) != ref['sha256']:
                    raise RuntimeError(f'Pinned caller-image reference changed for {stem}')
                originals[observation['id']] = original
            row = installed.native_layer_record(directory, stem, observation['operation'], tag, actual, expected,
                metadata, originals[observation['id']], background, ref['backdrop_sha256'], capture=metadata['capture'])
            if 'original_comparison' in row:
                row['original_comparison']['provenance'] = 'framebuffer'
            result['checks'].append(row)


def compare_composed_observations(directory, result, recipe, source, library):
    """Compare independent popup paper and shadow over measured device backings."""
    observations=recipe.get('composed_observations',())
    if not observations:return
    from .recipe import adapter
    from .framebuffer_reference import crop
    from .reference import task
    from .rectangular_shadow_model import ranks_from_source
    from .compositor_pixels import composite,shadow_profile
    from .common import compare_pixels,write_png

    render=adapter(recipe['installed_layer'],'composed_observation_adapter','render_composed_surface')
    ranks=ranks_from_source(source)

    def generated(observation,metadata,background,stem):
        ratio=Fraction(metadata['scale'],120)
        surface,shadow=render(library,observation,metadata,ratio)
        width,height=metadata['pixel_size']
        if (background.shape!=(height,width,3) or surface.shape!=(height,width,4) or
                shadow.shape!=(height,width) or surface.dtype!=np.uint8 or shadow.dtype!=np.uint8):
            raise ValueError('Composed surface allocation differs for '+stem)
        if np.any(surface[:,:,:3]>surface[:,:,3:]):
            raise ValueError('Composed surface is not premultiplied for '+stem)
        alpha=observation.get('surface_alpha',1.)
        observed=metadata.get('geometry',{}).get('alpha',alpha)
        if abs(observed-alpha)>.001:
            raise ValueError('Native window opacity differs for '+stem)
        write_png(directory/(stem+'-surface.png'),surface)
        write_png(directory/(stem+'-shadow.png'),np.repeat(shadow[:,:,None],3,axis=2))
        faded_radius=None
        if alpha!=1. and 'shadow_profile' in observation.get('paint',{}):
            faded_radius=shadow_profile(ratio,observation['paint']['shadow_profile']['radius'])[0]
        expected=composite(surface,shadow,background,ranks,metadata['crop_origin'],
                           surface_alpha=alpha,shadow_radius=faded_radius)
        return expected,dict(surface=stem+'-surface.png',shadow=stem+'-shadow.png',
                             surface_sha256=digest(surface),shadow_sha256=digest(shadow))

    def original_capture(capture):
        pixels=crop(task,capture)
        if digest(pixels)!=capture['sha256']:
            raise ValueError('Pinned original composed capture changed')
        return pixels

    for observation in observations:
        name=observation['id'];reference=observation['original']
        metadata=reference['metadata']
        if metadata['scale']!=120:raise ValueError('Original composed allocation must be at 1x')
        actual=original_capture(reference['capture']);background=original_capture(reference['backdrop'])
        stem=name+'-original'
        expected,layers=generated(observation,metadata,background,stem)
        write_png(directory/(stem+'.png'),actual)
        write_png(directory/(stem+'-backdrop.png'),background)
        write_png(directory/(stem+'-expected.png'),expected)
        record=compare_pixels(actual,expected,directory/(stem+'-diff.png'))
        result['checks'].append(dict(toolkit='GNUstep',operation=reference['operation'],scale_case=None,density=100,
            status='passed' if not record['differing_pixels'] else 'failed',**record,**layers,
            capture=stem+'.png',diff=stem+'-diff.png',provenance='original framebuffer'))
        for tag in recipe['qualification']['scale_cases']:
            stem=name+'-'+tag
            if not (directory/(stem+'-rect.json')).is_file():continue
            metadata,actual,before=installed.load_native_layer(directory,stem)
            if not metadata.get('backdrop_device'):
                raise ValueError('Composed layer requires a device backdrop for '+stem)
            closed=np.frombuffer((directory/(stem+'-backdrop-closed.rgb')).read_bytes(),np.uint8).reshape(before.shape)
            choice=observation.get('installed_backdrop','before')
            if choice not in ('before','closed','matched'):raise ValueError('Invalid composed backdrop choice')
            if choice=='matched':
                background=np.frombuffer((directory/(stem+'-backdrop-matched.rgb')).read_bytes(),np.uint8).reshape(before.shape)
            else:background=before if choice=='before' else closed
            try:
                expected,layers=generated(observation,metadata,background,stem)
            except (ValueError,RuntimeError) as error:
                result['checks'].append(dict(toolkit='GNUstep',operation=observation['operation'],scale_case=tag,
                    status='failed',error=str(error),capture=metadata.get('capture','')+'-screen.png'))
                continue
            row=installed.native_layer_record(directory,stem,observation['operation'],tag,actual,expected,metadata,
                capture=metadata.get('capture'))
            row.update(layers,backdrop=choice,backdrop_sha256=digest(background),
                before_closed_differing_pixels=int(np.count_nonzero(np.any(before!=closed,axis=2))))
            result['checks'].append(row)


def verify_installed(root,recipe,output,wait_seconds=0):
    fitted=output.parent/'fitted'
    receipt=fitted/'fit-receipt.json'
    fit=json.loads(receipt.read_text())
    exports=fit.get('export_sha256',{}) if recipe.get('_diagnose_failed_fit') else fit['export_sha256']
    fit_hash=sha256(receipt.read_bytes()).hexdigest()
    retained=completed_scales(root,recipe,output,fit_hash,exports) if recipe.get('_resume_installed') else {}
    selected=[tag for tag in recipe['qualification']['scale_cases'] if tag not in retained]
    # A complete rerun remains available. Resume is for partial completion only.
    if not selected:retained={};selected=recipe['qualification']['scale_cases']
    recipe=dict(recipe,qualification=dict(recipe['qualification'],scale_cases=selected))
    settings=recipe['installed_layer']
    cases={case['id']:case for case in recipe['cases']}
    for name,checksum in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=checksum:
            raise RuntimeError(f'Current source lacks generated export {name}')

    def compare(directory,result):
        source=directory/'renderer-source/Fitted'
        for name,checksum in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=checksum:
                raise RuntimeError(f'Packaged parameters differ from {name}')
        prefix='Libraries/NativeUI/Tiger/Fitted/'
        for name,checksum in recipe.get('input_sha256',{}).items():
            if name.startswith(prefix):
                path=source/name.removeprefix(prefix)
                if sha256(path.read_bytes()).hexdigest()!=checksum:
                    raise RuntimeError(f'Packaged renderer source differs from {name}')
        libraries={};renderers={};rendered_cache={}
        def renderer_for(case):
            layer=case.get('installed_layer',settings)
            files=tuple(layer['sources'])
            if files not in libraries:
                number=len(libraries)
                name='registered-layer.dylib' if not number else f'registered-layer-{number}.dylib'
                libraries[files]=compile_library(directory,name,[source/item for item in files],(source,))
            arguments=layer['arguments']
            signature=tuple(TYPES[arg['type']] for arg in arguments)
            key=(files,layer['entry_point'],signature)
            if key not in renderers:
                draw=getattr(libraries[files],layer['entry_point'])
                draw.restype=C.c_bool
                draw.argtypes=signature+(C.c_int,C.c_int,UINT8,UINT8)
                renderers[key]=draw
            return renderers[key],arguments,key
        for tag in recipe['qualification']['scale_cases']:
            for state in settings['states']:
                stem=state['id']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():
                    continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                case=cases[state['case']]
                ref=case['reference']
                draw,arguments,renderer_key=renderer_for(case)
                for name,checksum in case.get('input_sha256',{}).items():
                    if name.startswith(prefix) and sha256((source/name.removeprefix(prefix)).read_bytes()).hexdigest()!=checksum:
                        raise RuntimeError(f'Packaged case renderer source differs from {name}')
                ratio=Fraction(meta['scale'],120)
                p,q=ratio.numerator,ratio.denominator
                width,height=case['cell_size']
                if background.shape!=(height,width,3) or actual.shape!=((height*p+q-1)//q,(width*p+q-1)//q,3):
                    raise RuntimeError(f'Unexpected backing or native allocation for {stem}')
                phases=state.get('phase_candidates',[state.get('phase',ref.get('phase'))])
                remaining=[]
                for phase in phases:
                    case_arguments=dict(ref,**state.get('arguments',{}))
                    if phase is not None:case_arguments['phase']=phase
                    values=[(meta if arg.get('metadata') else case_arguments)[arg['field']] for arg in arguments]
                    cache_key=(renderer_key,tuple(values),p,q,actual.shape,digest(background))
                    rendered=rendered_cache.get(cache_key)
                    if rendered is None:
                        rendered=np.empty_like(actual)
                        if not draw(*encode_arguments(arguments,values),p,q,background.ctypes.data_as(UINT8),rendered.ctypes.data_as(UINT8)):
                            raise RuntimeError(f'Packaged renderer rejected {stem}')
                        rendered_cache[cache_key]=rendered
                    different=int(np.any(actual!=rendered,axis=2).sum())
                    remaining.append((different,phase,rendered))
                    if not different:break
                _,phase,rendered=min(remaining,key=lambda row:row[0])
                if state.get('right_adjacent_case'):
                    offset=meta['right_adjacent_offset']
                    neighbor=cases[state['right_adjacent_case']]
                    if neighbor['cell_size']!=case['cell_size'] or offset not in (actual.shape[1]-1,actual.shape[1]):
                        raise ValueError(f'Invalid adjoining layer allocation for {stem}')
                    if offset<actual.shape[1]:
                        values=[(meta if arg.get('metadata') else neighbor['reference'])[arg['field']] for arg in arguments]
                        adjacent=np.empty_like(actual)
                        if not draw(*encode_arguments(arguments,values),p,q,background.ctypes.data_as(UINT8),adjacent.ctypes.data_as(UINT8)):
                            raise RuntimeError(f'Packaged renderer rejected the adjoining layer for {stem}')
                        # A rounded device edge can put the neighbor's first
                        # column inside the independently rendered allocation.
                        rendered=rendered.copy()
                        rendered[:,offset:]=adjacent[:,:actual.shape[1]-offset]
                phased=phase is not None and 'phase_layers' in case
                reference=read_native_png(fitted/state['case']/(f'phase-reference-{phase}.png' if phased else 'reference.png'))
                expected_hash=ref[f'phase_{phase}_sha256'] if phased else ref['sha256']
                if digest(reference)!=expected_hash:
                    raise RuntimeError(f'Fitted reference for {stem} differs from the pinned original')
                row=installed.native_layer_record(directory,stem,state['operation'],tag,actual,rendered,meta,
                    reference,background,ref['backdrop_sha256'],capture=meta.get('capture'))
                if phase is not None:row['phase']=phase
                if 'original_comparison' in row:
                    direct=str(phase) in ref.get('phase_captures',{}) if phased else 'path' in ref
                    row['original_comparison']['provenance']=ref.get('provenance',
                        'framebuffer' if direct else 'original binary replay')
                result['checks'].append(row)
        compare_image_observations(directory,result,recipe,fitted,cases)
        for observation in recipe.get('caller_animation',{}).get('observations',[]):
            for tag in recipe['qualification']['scale_cases']:
                stem=observation['id']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():
                    continue
                meta,actual,paper=installed.load_native_layer(directory,stem)
                scale=tag.split('-')[0]
                width,height=observation['logical_size']
                expected=np.empty((height*int(scale)//100,width*int(scale)//100,3),dtype=np.uint8)
                for left,top,wide,high,color in observation['fills']:
                    x0,y0,x1,y1=(v*int(scale)//100 for v in (left,top,left+wide,top+high))
                    expected[y0:y1,x0:x1]=color
                if digest(expected)!=observation['expected_native_sha256'][scale]:
                    raise RuntimeError('Frozen caller frame target changed for '+stem)
                row=installed.native_layer_record(directory,stem,observation['operation'],tag,actual,
                    expected,meta,capture=meta['capture'])
                row['provenance']='project-generated caller image on the native device grid'
                result['checks'].append(row)
        if recipe.get('composed_observations'):
            renderer_for({})
            compare_composed_observations(directory,result,recipe,source,libraries[tuple(settings['sources'])])
        for tag in recipe['qualification']['scale_cases']:
            for state in recipe.get('complete_framebuffers',[]):
                stem=state['id']+'-'+tag
                if not (directory/(stem+'-rect.json')).is_file():
                    continue
                meta,actual,background=installed.load_native_layer(directory,stem)
                size=meta['generated']['size']
                if not meta['generated']['ok'] or meta['generated']['scale']!=meta['scale']/120:
                    raise RuntimeError(f'Full AppKit render not generated at the requested density: {stem}')
                expected=np.frombuffer((directory/(stem+'-generated.rgb')).read_bytes(),np.uint8).reshape(
                    int(size[1]),int(size[0]),3)
                ref=state['reference'];reference=None
                if meta['scale']==120:
                    from .framebuffer_reference import crop
                    from .reference import task
                    reference=crop(task,ref)
                    if digest(reference)!=ref['sha256']:
                        raise RuntimeError(f'Complete original framebuffer changed: {stem}')
                row=installed.native_layer_record(directory,stem,state['operation'],tag,actual,expected,meta,
                    reference,background,ref.get('backdrop_sha256'),capture=meta.get('capture'))
                row['generated_provenance']='native AppKit drawing backing'
                if 'original_comparison' in row:row['original_comparison']['provenance']='framebuffer'
                result['checks'].append(row)
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    result=installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[operation['name'] for operation in recipe['qualification']['operations']],
        guest_adapter=settings['guest_adapter'],compare=compare)
    return combine_scales(root,result,retained)
