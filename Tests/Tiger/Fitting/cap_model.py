"""Shared asymmetric cap, periodic fill and independent optical field fitting."""
import ctypes as C
from fractions import Fraction
import json

import numpy as np
import torch

from . import coefficients, recipe
from .common import DOUBLE, UINT8, compile_library, write_json, write_png


class Profile(C.Structure):
    _fields_=[('width',C.c_int),('height',C.c_int),('left',C.c_int),('tile',C.c_int),
              ('right',C.c_int),('geometry',C.c_double*15),('finish',DOUBLE*3),
              ('smooth_uniform_fill',C.c_bool)]


def geometry_fit(face):
    height,width=face.shape[:2]
    dtype=torch.float64
    y,x=torch.meshgrid(torch.arange(height,dtype=dtype)+.5,torch.arange(width,dtype=dtype)+.5,indexing='ij')
    goal=torch.tensor(face,dtype=dtype)/255
    pad_x=min(4,width/4);pad_y=min(4,height/4)
    p=torch.nn.Parameter(torch.tensor([pad_x,pad_y,pad_y,5,.7,.15,3,1,min(24,width/2),.91,-.06,.4,.72,.95,.45],dtype=dtype))
    bounds=torch.tensor([[min(1,pad_x),min(9,width/2-.25)],[min(1,pad_y),min(9,height/2-.25)],[min(1,pad_y),min(9,height/2-.25)],[.5,10],[.25,3],[0,.8],[.2,18],[.2,4],[0,width/2],
                         [0,1],[-.5,.5],[0,1],[0,1],[0,1],[0,1]],dtype=dtype)
    optimizer=torch.optim.Adam([p],lr=.035)
    for _ in range(120):
        optimizer.zero_grad()
        hw=width/2-p[0];hh=(height-p[1]-p[2])/2;cy=(height+p[1]-p[2])/2
        dx=(x-width/2).abs()-hw+p[3];dy=(y-cy).abs()-hh+p[3]
        d=(dx.clamp_min(0).square()+dy.clamp_min(0).square()+1e-12).sqrt()+torch.minimum(torch.maximum(dx,dy),torch.zeros_like(dx))-p[3]
        body=(.5-d/p[4]).clamp(0,1);halo=p[5]*torch.exp(-d.clamp_min(0).square()/p[6])*(1-body)
        rim=body-(.5-(d+p[7])/p[4]).clamp(0,1)
        t=((y-p[1])/(height-p[1]-p[2])).clamp(0,1);gloss=(2*t-1).square()
        accent=((x-width+p[8])*1.5+.5).clamp(0,1)
        gray=(p[9]+p[10]*gloss).clamp(0,1)
        color=(1-accent[...,None])*gray[...,None]+accent[...,None]*(p[11:14]+p[10]*gloss[...,None]).clamp(0,1)
        rgb=(body-rim)[...,None]*color+rim[...,None]*p[14]+halo[...,None]*torch.tensor([.3,.48,.65],dtype=dtype)
        result=torch.cat((rgb,(body+halo)[...,None]),dim=2)
        loss=(result-goal).square().mean();loss.backward();optimizer.step()
        with torch.no_grad():p.copy_(torch.maximum(bounds[:,0],torch.minimum(bounds[:,1],p)))
    return p.detach().numpy()


def basis_for(width,height,positions):
    """Continuous separable optical fields at the logical sample centers."""
    fx=np.cos(np.pi*(np.asarray(positions)[:,None]+.5)*np.arange(width)/width)
    fy=np.cos(np.pi*(np.arange(height)[:,None]+.5)*np.arange(height)/height)
    return (fy[:,None,:,None]*fx[None,:,None,:]).reshape(height*len(positions),height*width)


def check_uniform_fill(face,widths):
    left,tile,_=widths
    fill=face[:,left:left+tile,:]
    if tile<1 or fill.shape[1]!=tile or np.any(np.ptp(fill,axis=1)>1):
        raise ValueError("Smooth repeating fill requires a uniform optical tile")


def fit_profile(library, face, widths, seed=None):
    h,w=face.shape[:2];left,tile,right=widths
    region=(left,tile,right)
    geometry=np.asarray(seed if seed is not None else geometry_fit(face),np.float64)
    base=np.empty((h,w,4),np.float64);base_fn=library.NXTTigerCapBase
    base_fn.argtypes=(DOUBLE,C.c_int,C.c_int,C.c_int,C.c_int,C.c_int,DOUBLE);base_fn.restype=C.c_bool
    if not base_fn(geometry.ctypes.data_as(DOUBLE),w,h,left,tile,right,base.ctypes.data_as(DOUBLE)):raise RuntimeError('Cap geometry rejected allocation')
    columns=[np.arange(left),np.arange(left,w-right),np.arange(w-right,w)]
    positions=[columns[0],(columns[1]-left)%tile,columns[2]-w+right]
    finish=[];scores=[]
    for size,x,pos in zip(region,columns,positions):
        if size==0:
            finish.append(np.empty((4,0),np.float64));scores.append([]);continue
        matrix=basis_for(size,h,pos);values=[];errors=[]
        for channel in range(4):
            target=face[:,x,channel:channel+1]
            result=coefficients.fit_channels(base[:,x,channel].ravel()*255,matrix*255,target)[0]
            values.append(result['coefficients']);errors.append(result['score'])
        finish.append(np.asarray(values,np.float64));scores.append(errors)
    profile=Profile(w,h,left,tile,right,(*geometry,), (DOUBLE*3)(*(f.ctypes.data_as(DOUBLE) for f in finish)))
    profile._parameters=finish
    values={'geometry':geometry.tolist(),'finish':[f.tolist() for f in finish],'scores':scores}
    return profile,values


def fit_model(case,root,arrays,output,seeds,resolve_source):
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    library=compile_library(output,'cap.dylib',[production/'CapLayer.c',production/'ProceduralCaption.c',
        production/'hidpi/LayerRaster.c',production/'hidpi/SmoothConservation.c'],(production,))
    profile,values=fit_profile(library,arrays['face'],case['cap_widths'],seeds.get('geometry'))
    profile.smooth_uniform_fill=bool(case.get('smooth_uniform_fill',False))
    if profile.smooth_uniform_fill:check_uniform_fill(arrays['face'],case['cap_widths'])
    scores=values['scores']
    write_json(output/'cap-fit.json',values)
    if 'composite' in arrays:write_png(output/'composite-reference.png',arrays['composite'])
    raster=library.NXTTigerRasterCap;raster.argtypes=(C.POINTER(Profile),C.c_int,C.c_int,C.c_int,UINT8,C.c_void_p,C.c_int,C.c_int,C.c_uint8,UINT8);raster.restype=C.c_bool
    def render_ratio(background,p,q):
        height,width=background.shape;pixels=np.empty(((height*p+q-1)//q,(width*p+q-1)//q,3),np.uint8)
        if not raster(C.byref(profile),width,p,q,background.ctypes.data_as(UINT8),None,0,0,0,pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Cap renderer rejected the native allocation')
        return pixels
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[output/'cap-fit.json'],
            'valid':all(s[0]==0 for errs in scores for s in errs),'diagnostics':{'profiles':scores}}


def export_model(data,output,results):
    config=data['cap_export'];symbol=config['symbol'];order=config['order']
    if not symbol.isidentifier() or set(order)!={r['id'] for r in results}:raise ValueError('Invalid cap registration')
    cases=dict(recipe.cases(data));definitions=[];models=[]
    def row(data):return '{'+','.join(row(v) if isinstance(v,list) else format(v,'.17g') for v in data)+'}'
    for i,identifier in enumerate(order):
        case=cases[identifier];fit=json.loads((output/identifier/'cap-fit.json').read_text())
        names=[]
        for j,finish in enumerate(fit['finish']):
            name=f'{symbol}_{i}_{j}';names.append(name)
            field=finish if finish[0] else [[0.]]*4
            definitions.append(f'static const double {name}[4][{len(field[0])}]='+row(field)+';')
        models.append('{'+','.join(map(str,case['cell_size']+case['cap_widths']))+','+row(fit['geometry'])+',{'+','.join('&'+name+'[0][0]' for name in names)+('},true}' if case.get('smooth_uniform_fill') else '}}'))
    header=output/(symbol+'_cap_parameters.h')
    header.write_text('/* Generated by the common fitting tool from independent geometry and optical fields. */\n'+'\n'.join(definitions)+'\nstatic const NXTTigerCapProfile '+symbol+'_cap_profiles[]={\n'+',\n'.join(models)+'\n};\n')
    return [header]
