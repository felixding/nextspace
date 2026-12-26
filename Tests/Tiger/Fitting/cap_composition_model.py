"""Shared fitting adapter for ordered cap primitives and exterior focus rings."""
import ctypes as C
from fractions import Fraction
import json

import numpy as np

from .cap_model import Profile, fit_profile, check_uniform_fill
from .rounded_layers import fit_halo
from .common import UINT8, compile_library, digest, write_json, write_png
from .recipe import cases


class Halo(C.Structure):
    _fields_=[('kernel',(C.c_double*3)*5),('bias',C.c_double),('color',C.c_uint8*4)]


class Placement(C.Structure):
    _fields_=[('profile',C.POINTER(Profile)),('x',C.c_int),('y',C.c_int),
              ('width',C.c_int),('halo',C.POINTER(Halo)),('halo_inset',C.c_int),
              ('repeat_tile',C.c_bool),('phase',C.c_int),('end_coverage',C.c_int),
              ('straight_ink',C.c_bool),('ink',C.c_uint8*3)]


SOURCES=['CapLayer.c','CapComposition.c','RoundedLayer.c','ProceduralButton.c',
         'ProceduralCaption.c','hidpi/LayerRaster.c','hidpi/SmoothConservation.c']

_profiles={}


def fit_model(case,root,arrays,output,seeds,resolve_source):
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    library=compile_library(output,'cap-composition.dylib',[production/name for name in SOURCES],(production,))
    profiles={};halos={};parameters={}
    def register(layer):
        name=layer['profile'];face=arrays[name]
        widths=layer['cap_widths'];seed=seeds.get(name)
        smooth=bool(layer.get('smooth_uniform_fill',False))
        inset=layer.get('halo_inset',0)
        if name not in profiles:
            if smooth:check_uniform_fill(face,widths)
            key=(face.shape,digest(face),tuple(widths),json.dumps(seed,sort_keys=True),smooth)
            if key not in _profiles:_profiles[key]=fit_profile(library,face,widths,seed)
            profile,values=_profiles[key]
            profile.smooth_uniform_fill=smooth
            values=dict(values,dimensions=[face.shape[1],face.shape[0],*widths])
            if smooth:values['smooth_uniform_fill']=True
            profiles[name]=profile;parameters[name]=values
        else:
            if parameters[name]['dimensions']!=[face.shape[1],face.shape[0],*widths] or (
                bool(parameters[name].get('smooth_uniform_fill'))!=smooth):
                raise ValueError(f'Inconsistent geometry for reused primitive {name}')
        halo=None
        if inset:
            # A compressed cap can produce an interacting contour within the
            # blur radius. Fit its measured allocation without replacing the
            # reusable face or duplicating its optical parameters.
            halo_name=layer.get('halo_profile',name+'_halo')
            if halo_name not in halos:
                contour=arrays.get(halo_name+'_face')
                if contour is None:contour=np.pad(face,((inset,inset),(inset,inset),(0,0)))
                fitted=fit_halo({'face':contour,
                    'halo_mask':arrays[halo_name+'_mask'],'halo_rgba':arrays[halo_name+'_rgba']})
                halos[halo_name]=Halo(((C.c_double*3)*5)(*((C.c_double*3)(*row) for row in fitted['kernel'])),
                    fitted['bias'],(C.c_uint8*4)(*fitted['color']))
                parameters[halo_name]=fitted
            halo=halos[halo_name]
        ink=layer.get('ink')
        if ink is not None and (len(ink)!=3 or any(not isinstance(v,int) or not 0<=v<=255 for v in ink)):
            raise ValueError('An optical coverage layer requires three 8-bit ink channels')
        return Placement(C.pointer(profiles[name]),*layer['origin'],layer['width'],
                         C.pointer(halo) if halo is not None else None,inset,
                         bool(layer.get('repeat_tile')),layer.get('phase',0),layer.get('end_coverage',0),
                         ink is not None,(C.c_uint8*3)(*(ink or (0,0,0))))

    def place(specifications):
        placements=[register(specification) for specification in specifications]
        return (Placement*len(placements))(*placements)

    layers=place(case['layers'])
    phase_layers=[place(phase) for phase in case.get('phase_layers',[])]
    if phase_layers and len(phase_layers)!=case['phase_steps']+1:
        raise ValueError('Every animation phase must register its optical placement')
    path=output/'cap-composition-fit.json';write_json(path,parameters)
    raster=library.NXTTigerRasterCapLayers
    raster.argtypes=(C.POINTER(Placement),C.c_size_t,C.c_int,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
    raster.restype=C.c_bool
    def raster_layers(background,p,q,placements):
        height,width=background.shape[:2]
        pixels=np.empty(((height*p+q-1)//q,(width*p+q-1)//q,3),np.uint8)
        if not raster(placements,len(placements),width,height,p,q,background.ctypes.data_as(UINT8),pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Cap composition rejected the native allocation')
        return pixels
    def render_ratio(background,p,q):
        return raster_layers(background,p,q,layers)
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    valid=all(score[0]==0 for value in parameters.values() for region in value.get('scores',[]) for score in region)
    result={'render':render,'render_ratio':render_ratio,'valid':valid,'parameter_files':[path],
            'diagnostics':{'profiles':{name:value.get('scores') for name,value in parameters.items()}}}
    if phase_layers:
        def render_phase(background,p,q,phase,steps):
            return raster_layers(background,p,q,phase_layers[phase])
        def phase_reference(background,phase,steps):
            return arrays[f'phase_{phase}']
        for phase in range(len(phase_layers)):
            write_png(output/f'phase-reference-{phase}.png',arrays[f'phase_{phase}'])
        result.update(render_phase=render_phase,phase_reference=phase_reference)
    return result


def export_model(data,output,results):
    config=data['composition_export'];symbol=config['symbol'];all_profiles={}
    for entry in results:
        path=output/entry['id']/'cap-composition-fit.json'
        for name,value in json.loads(path.read_text()).items():
            if name in all_profiles and value!=all_profiles[name]:
                raise ValueError(f'Inconsistent shared primitive {name}')
            all_profiles[name]=value
    def row(value):
        return '{'+','.join(row(v) if isinstance(v,list) else format(v,'.17g') for v in value)+'}'
    lines=['/* Generated by the common fitting tool from independent optical primitives. */']
    for name in config['order']:
        if not name.isidentifier() or not symbol.isidentifier():raise ValueError('Invalid primitive name')
        value=all_profiles[name];prefix=symbol+'_'+name
        if 'kernel' in value:
            lines.append(f'static const NXTTigerRoundedHalo {prefix}='+row([value['kernel'],value['bias'],value['color']])+';')
            continue
        names=[]
        for i,finish in enumerate(value['finish']):
            field=f'{prefix}_{i}';names.append(field)
            values=finish if finish[0] else [[0.]]*4
            lines.append(f'static const double {field}[4][{len(values[0])}]='+row(values)+';')
        lines.append(f'static const NXTTigerCapProfile {prefix}={{'+','.join(map(str,value['dimensions']))+
                     ','+row(value['geometry'])+',{'+','.join('&'+field+'[0][0]' for field in names)+('},true};' if value.get('smooth_uniform_fill') else '}};'))
    path=output/(symbol+'_cap_parameters.h');path.write_text('\n'.join(lines)+'\n');return [path]
