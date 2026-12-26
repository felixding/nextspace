"""Shared premultiplied rounded-control fitting and runtime export."""
import ctypes as C
from fractions import Fraction
import json
import re

import numpy as np
from scipy.linalg import solve
from scipy.ndimage import convolve, binary_dilation, generate_binary_structure
from scipy.optimize import linprog

from . import caption, coefficients, vector_caption
from .common import DOUBLE, UINT8, compile_library, write_json

EXACT_FIELDS=1077
VISUAL_FIELDS=36


def c_row(values):
    return '{'+','.join(c_row(v) if isinstance(v,list) else format(v,'.17g') for v in values)+'}'


def fit_profile(base,basis,visual,face):
    """Fit the independent coverage and color layers before compositing."""
    exact=[];scores=[]
    for channel in range(4):
        result=coefficients.fit_channels(base[:,1 if channel==3 else 0],basis*255,face[:,:,channel:channel+1])[0]
        exact.append(result['coefficients']);scores.append(result['score'])
    smooth=solve(visual.T@visual+.05*np.eye(VISUAL_FIELDS),visual.T@(face.reshape(-1,4)/255),assume_a='pos').T
    return {'exact':exact,'visual':smooth.tolist(),'scores':scores}


def calibrated_face(case,arrays):
    """Recover quantized premultiplied targets from the photographed composite.

    The original binary provides coverage. Move coverage only as much as
    needed for a physically valid premultiplied color at the original backing.
    """
    reference=arrays['reference'];ink=arrays['ink'];paper=arrays['backdrop'].astype(int)
    target=reference.copy();target[ink>0]=np.repeat(reference[:,case['fill_probe_x']:case['fill_probe_x']+1,:],reference.shape[1],axis=1)[ink>0]
    original=arrays['face'][:,:,3].astype(int);alpha=original.copy()
    def premultiplied(coverage):return target.astype(int)-paper[:,:,None]*(255-coverage[:,:,None])//255
    color=premultiplied(alpha)
    missing=np.any((color<0)|(color>alpha[:,:,None]),axis=2)
    for distance in range(1,256):
        if not missing.any():break
        for delta in (-distance,distance):
            candidate=(original+delta).clip(0,255);values=premultiplied(candidate)
            valid=missing&np.all((values>=0)&(values<=candidate[:,:,None]),axis=2)
            alpha[valid]=candidate[valid];color[valid]=values[valid];missing[valid]=False
    if missing.any():raise ValueError('Original photographed control cannot be composited with its measured backing')
    return np.concatenate((color,alpha[:,:,None]),axis=2).astype(np.uint8)

def fit_halo(arrays):
    """Fit a small convolution of the independently rendered contour."""
    mask=arrays['halo_mask'];rgba=arrays['halo_rgba'].astype(int)
    peak=rgba.reshape(-1,4).max(axis=0)
    if not np.array_equal((mask.astype(int)[:,:,None]*peak+254)//255,rgba) or np.any(mask%3):
        raise ValueError('Rounded halo does not have a uniform quantized optical color')
    solid=arrays['face'][:,:,3]>=128
    edge=(binary_dilation(solid,structure=generate_binary_structure(2,1))&~solid).astype(float)
    fields=[]
    for y in range(5):
        for x in range(3):
            kernel=np.zeros((5,5));kernel[y,2-x]=kernel[y,2+x]=1
            fields.append(convolve(edge,kernel,mode='constant').ravel())
    matrix=np.asarray(fields).T
    matrix=np.c_[matrix,matrix.sum(axis=1)>0]
    target=mask.ravel()/3
    hi=target<85;lo=target>0
    prior=np.array([85*(3-abs(y-2))*(3-x)/27 for y in range(5) for x in range(3)]+[0.])
    constraints=np.r_[matrix[hi],-matrix[lo]]
    bounds=np.r_[target[hi]+.49999,-target[lo]+.49999]-constraints@prior
    count=len(prior)
    result=linprog(np.ones(count*2),A_ub=np.c_[constraints,-constraints],b_ub=bounds,
        bounds=[(0,2)]*(count*2),method='highs')
    if not result.success:raise ValueError('Rounded halo kernel cannot reproduce the original coverage')
    values=prior+result.x[:count]-result.x[count:]
    actual=np.clip(np.floor(matrix@values+.5),0,85)
    if np.any(actual!=target):raise ValueError('Rounded halo coverage still differs after fitting')
    return {'kernel':values[:-1].reshape(5,3).tolist(),'bias':float(values[-1]),'color':peak.tolist()}


def definition(case,seed,profiles,prefix,halo):
    """Emit independent contours and profiles with a reusable variant descriptor."""
    from tempfile import TemporaryDirectory
    from pathlib import Path
    # Use the same vector writer used by the existing rounded and caption fits.
    with TemporaryDirectory(dir=case['_output']) as directory:
        path=Path(directory)/'outlines.h';caption.write_caption_header(path,seed,exact=True);body=path.read_text()
    body=body.replace('static const Segment','static const NXTTigerCaptionSegment')
    for token in ('caption_gamma','segments','glyph_ends'):
        body=re.sub(r'\b'+token+r'\b',prefix+token,body)
    title=json.dumps(case['title']);width,height=case['cell_size']
    lines=[body,f'static const NXTTigerCaptionModel {prefix}caption = {{{title},{width+6},{height+6},{prefix}segments,sizeof({prefix}segments)/sizeof(*{prefix}segments),{prefix}glyph_ends,sizeof({prefix}glyph_ends)/sizeof(*{prefix}glyph_ends),{seed["gamma"]:.17g}}};']
    for i,profile in enumerate(profiles):
        key=f'{prefix}profile{i}'
        lines.extend((f'static const double {key}_exact[4][NXT_ROUNDED_EXACT_FIELDS]={c_row(profile["exact"])};',
                      f'static const double {key}_visual[4][NXT_ROUNDED_VISUAL_FIELDS]={c_row(profile["visual"])};',
                      f'static const NXTTigerRoundedProfile {key}={{&{key}_exact[0][0],&{key}_visual[0][0]}};'))
    halo_pointer='NULL'
    if halo:
        lines.append(f'static const NXTTigerRoundedHalo {prefix}halo={{'+c_row(halo['kernel'])+','+format(halo['bias'],'.17g')+','+c_row(halo['color'])+'};')
        halo_pointer=f'&{prefix}halo'
    variant='{'+json.dumps(case['variant'])+f',&{prefix}profile0,&{prefix}profile{len(profiles)-1},&{prefix}caption,{case.get("caption_gray",0):.17g},{halo_pointer}'+'}'
    return '\n'.join(lines)+'\n',variant


def header(output,entries):
    lines=[];groups={}
    for index,(case,seed,profiles,halo) in enumerate(entries):
        group=(case['title'],*case['cell_size']);key=case['variant'];prefix=f'rounded_{index}_'
        body,variant=definition(dict(case,_output=output),seed,profiles,prefix,halo)
        state=groups.setdefault(group,{})
        if key in state:
            if state[key][1:]!=(seed,profiles,halo):raise ValueError(f'Inconsistent fitted variant {key}')
            continue
        lines.append(body);state[key]=(variant,seed,profiles,halo)
    models=[]
    for index,((title,w,h),states) in enumerate(groups.items()):
        name=f'rounded_variants_{index}'
        lines.append(f'static const NXTTigerRoundedVariant {name}[]={{'+',\n'.join(v[0] for v in states.values())+'};\n')
        models.append('{'+json.dumps(title)+f',{w},{h},sizeof({name})/sizeof(*{name}),{name}'+'}')
    lines.append('static const NXTTigerRoundedModel rounded_models[]={'+',\n'.join(models)+'};\n')
    path=output/'rounded_models.h';path.write_text('\n'.join(lines));return path


class PreparedFrame:
    def __init__(self,release,pointer):self.release=release;self.pointer=pointer
    def __del__(self):
        if self.pointer:self.release(self.pointer)


def fit_model(case,root,arrays,output,seeds,resolve_source):
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    sources=[production/'ProceduralButton.c',production/'ProceduralCaption.c',production/'RoundedLayer.c',production/'RoundedRegistry.c',production/'hidpi/SmoothConservation.c']
    # Independent outline coverage uses the same C quantization evaluator.
    (output/'color_caption.h').write_text('static const double caption_gamma=1;\nstatic const Segment segments[]={{{0,0},{0,0},{0,0},true}};\nstatic const size_t glyph_ends[]={1};\n')
    evaluator=compile_library(output,'caption-basis.dylib',[resolve_source('Tests/Tiger/Fitting/ColorCaption.c')],(output,production))
    fitted=vector_caption.fit_caption(resolve_source(case['font']['path']),case['caption'],arrays['glyph_ink'],case['caption_fit'],seeds.get('caption'))
    fitted=vector_caption.refine_quantized_caption(evaluator,fitted,arrays['ink'])
    write_json(output/'caption-fit.json',fitted)
    basis_lib=compile_library(output,'rounded-basis.dylib',[production/'ProceduralButton.c'])
    field=basis_lib.NXTTigerRoundedFields;field.argtypes=(C.c_int,C.c_int,DOUBLE,DOUBLE,DOUBLE);field.restype=C.c_int
    n=arrays['backdrop'].size;base=np.empty((n,2));basis=np.empty((n,EXACT_FIELDS));visual=np.empty((n,VISUAL_FIELDS))
    if field(*case['cell_size'],base.ctypes.data_as(DOUBLE),basis.ctypes.data_as(DOUBLE),visual.ctypes.data_as(DOUBLE))!=EXACT_FIELDS:raise RuntimeError('Rounded geometry basis changed')
    faces=arrays.get('endpoints',arrays['face'][None,:,:,:])
    if case.get('composition')=='calibrated-premultiplied':faces=calibrated_face(case,arrays)[None,:,:,:]
    profiles=[fit_profile(base,basis,visual,face) for face in faces]
    write_json(output/'profiles.json',profiles)
    halo=fit_halo(arrays) if 'halo_mask' in arrays else None
    if halo:write_json(output/'rounded-halo.json',halo)
    generated=header(output,[(case,fitted,profiles,halo)])
    # Keep the case's parameter header distinct from the final grouped export.
    (output/'rounded-case.h').write_bytes(generated.read_bytes())
    library=compile_library(output,'rounded-fitted.dylib',sources,(output,production))
    get=library.NXTTigerRoundedForTitle;get.argtypes=(C.c_char_p,);get.restype=C.c_void_p
    variant=library.NXTTigerRoundedVariantNamed;variant.argtypes=(C.c_void_p,C.c_char_p);variant.restype=C.c_void_p
    model=get(case['title'].encode());state=variant(model,case['variant'].encode())
    prepare=library.NXTTigerPrepareRoundedFrame;prepare.argtypes=(C.c_void_p,C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_int,UINT8);prepare.restype=C.c_void_p
    draw=library.NXTTigerDrawRoundedFrame;draw.argtypes=(C.c_void_p,C.c_int,C.c_int,UINT8);draw.restype=C.c_bool
    release=library.NXTTigerReleaseRoundedFrame;release.argtypes=(C.c_void_p,);release.restype=None
    cache={};phase=Fraction(case['reference'].get('phase',0)).limit_denominator(1024)
    def render_phase(background,p,q,amount,steps):
        scale=Fraction(p,q);key=(scale,background.shape,background.tobytes());h,w=((d*p+q-1)//q for d in background.shape)
        if key not in cache:
            height,width=background.shape
            ptr=prepare(model,state,width-6,height-6,p,q,background.ctypes.data_as(UINT8))
            if not ptr:raise RuntimeError('Rounded model preparation failed')
            cache[key]=PreparedFrame(release,ptr)
        result=np.empty((h,w,3),np.uint8)
        if not draw(cache[key].pointer,amount,steps,result.ctypes.data_as(UINT8)):raise RuntimeError('Rounded model raster failed')
        return result
    def render_ratio(background,p,q):
        return render_phase(background,p,q,phase.numerator,phase.denominator)
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    crossings=sum(vector_caption.outline_crossings(points,topology) for points,topology in zip(fitted['points'],fitted['contours']))
    result={'render':render,'render_ratio':render_ratio,'valid':not crossings and all(not score[0] for profile in profiles for score in profile['scores']),
            'parameter_files':[output/'profiles.json',output/'caption-fit.json',output/'rounded-case.h']+
                ([output/'rounded-halo.json'] if halo else []),
            'diagnostics':{'outline_crossings':crossings,'profiles':[profile['scores'] for profile in profiles]}}
    if case.get('phase_steps'):
        if len(faces)!=2:raise ValueError('An animated model requires both original endpoints')
        def phase_reference(background,amount,steps):
            values=np.rint((faces[0].astype(float)*(steps-amount)+faces[1].astype(float)*amount)/steps).astype(np.uint16)
            composite=values[:,:,:3]+background.astype(np.uint16)[:,:,None]*(255-values[:,:,3:])//255
            if halo:
                overlay=arrays['halo_rgba'].astype(np.uint16)
                composite=overlay[:,:,:3]+composite*(255-overlay[:,:,3:])//255
            gray=case.get('caption_gray',0);ink=arrays['ink'].astype(np.uint16)[:,:,None]
            if gray:return (composite+(gray-composite)*ink/255).astype(np.uint8)
            return (composite*(255-ink)//255).astype(np.uint8)
        result.update(render_phase=render_phase,phase_reference=phase_reference)
    return result


def export_model(recipe,output,results):
    from .recipe import cases
    registered=dict(cases(recipe));entries=[]
    for row in results:
        directory=output/row['id'] if 'id' in row else output
        halo=directory/'rounded-halo.json'
        entries.append((registered[row.get('id')],json.loads((directory/'caption-fit.json').read_text()),
                        json.loads((directory/'profiles.json').read_text()),json.loads(halo.read_text()) if halo.is_file() else None))
    return [header(output,entries)]
