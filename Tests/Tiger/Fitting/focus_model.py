"""Fit an exterior focus layer around any independently rendered control."""
import ctypes as C
from fractions import Fraction
import json

import numpy as np
import torch

from . import coefficients, recipe
from .common import DOUBLE, UINT8, compile_library, write_json

MODES=24
FIELDS=MODES**2


class Model(C.Structure):
    _fields_=[('width',C.c_int),('height',C.c_int),('inset_x',C.c_int),('inset_y',C.c_int),('core_width',C.c_int),('core_height',C.c_int),('geometry',C.c_double*8),('colors',C.c_double*3),('finish',DOUBLE),('visual',DOUBLE)]


DRAW=C.CFUNCTYPE(C.c_bool,C.c_void_p,C.c_int,UINT8)


def fit_geometry(case,reference,paper,mask):
    w,h=case['cell_size'];x,y,cw,ch=case['core_rect']
    yy,xx=torch.meshgrid(torch.arange(h,dtype=torch.float64)+.5,torch.arange(w,dtype=torch.float64)+.5,indexing='ij')
    initial=torch.tensor([x+cw/2,y+ch/2,cw/2-2,ch/2-2,2.5,3.,.75,0.],dtype=torch.float64)
    geometry=initial.clone().requires_grad_(True)
    colors=torch.tensor([35.,110.,235.],dtype=torch.float64).requires_grad_(True)
    target=torch.tensor(reference[mask],dtype=torch.float64);back=torch.tensor(paper[mask],dtype=torch.float64)[:,None]
    opt=torch.optim.Adam([geometry,colors],lr=.05)
    for _ in range(180):
        opt.zero_grad();g=geometry
        dx=abs(xx-g[0])-g[2]+g[4];dy=abs(yy-g[1]-g[7])-g[3]+g[4]
        distance=(dx.clamp_min(0).square()+dy.clamp_min(0).square()+1e-9).sqrt()+torch.minimum(torch.maximum(dx,dy),torch.zeros_like(dx))-g[4]
        alpha=(g[6]*torch.exp(-distance.clamp_min(0).square()/g[5])).clamp(0,1)[mask][:,None]
        loss=(back*(1-alpha)+colors*alpha-target).square().mean()+.05*(g-initial).square().sum()
        loss.backward();opt.step()
        with torch.no_grad():
            g[2:4].clamp_(2,max(cw,ch)/2+2);g[4].clamp_(.3,6);g[5].clamp_(.2,20);g[6].clamp_(0,1);g[7].clamp_(-2,2);colors.clamp_(0,255)
    return geometry.detach().numpy(),colors.detach().numpy()


def fit_model(case,root,arrays,output,seeds,resolve_source):
    reference=arrays['reference'];paper=arrays['backdrop'];w,h=case['cell_size'];x,y,cw,ch=case['core_rect']
    mask=np.ones((h,w),bool);mask[y:y+ch,x:x+cw]=False
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    sources=[production/'FocusLayer.c',production/'hidpi/LayerRaster.c',production/'hidpi/SmoothConservation.c']
    sources.extend(resolve_source(p) for p in case['core_sources'])
    library=compile_library(output,'focus.dylib',sources)
    corefn=recipe.adapter(case,'core_adapter','focus_core')(library,case)
    geometry,colors=fit_geometry(case,reference,paper,mask)
    finish=np.zeros((3,FIELDS));visual=np.zeros_like(finish)
    model=Model(w,h,x,y,cw,ch,(*geometry,),(*colors,),finish.ctypes.data_as(DOUBLE),visual.ctypes.data_as(DOUBLE))
    model._parameters=(finish,visual)
    fields=library.NXTTigerFocusFields;fields.argtypes=(C.POINTER(Model),UINT8,DOUBLE,DOUBLE);fields.restype=C.c_int
    n=int(mask.sum());base=np.empty((n,3));matrix=np.empty((n,FIELDS))
    if fields(C.byref(model),paper.ctypes.data_as(UINT8),base.ctypes.data_as(DOUBLE),matrix.ctypes.data_as(DOUBLE))!=n:raise RuntimeError('Focus basis allocation mismatch')
    profiles=[];keep=np.array([j*MODES+i for j in range(10) for i in range(10)])
    for c in range(3):
        profile=coefficients.fit_channels(base[:,c],matrix*255,reference[mask,c].reshape(n,1,1))[0]
        finish[c]=np.asarray(profile['coefficients'])*255;profiles.append(profile['score'])
        basis=matrix[:,keep];visual[c,keep]=np.linalg.solve(basis.T@basis+np.eye(len(keep))*.7,basis.T@(reference[mask,c]-base[:,c]))
    values={'geometry':geometry.tolist(),'colors':colors.tolist(),'finish':finish.tolist(),'visual':visual.tolist()}
    write_json(output/'focus-fit.json',values)
    fn=library.NXTTigerRasterFocus;fn.argtypes=(C.POINTER(Model),DRAW,C.c_void_p,C.c_int,C.c_int,UINT8,UINT8);fn.restype=C.c_bool
    def render_ratio(background,p,q):
        pixels=np.empty(((h*p+q-1)//q,(w*p+q-1)//q,3),np.uint8)
        core=np.ascontiguousarray(background[y:y+ch,x:x+cw])
        @DRAW
        def draw(_,scale,destination):
            return corefn(core,scale,destination)
        if not fn(C.byref(model),draw,None,p,q,background.ctypes.data_as(UINT8),pixels.ctypes.data_as(UINT8)):raise RuntimeError('Exterior focus raster failed')
        return pixels
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[output/'focus-fit.json'],
            'valid':all(row[0]==0 for row in profiles),'diagnostics':{'focus_profiles':profiles}}


def export_model(recipe,output,results):
    def row(value):return '{'+','.join(row(v) if isinstance(v,list) else format(v,'.17g') for v in value)+'}'
    declarations=[];models=[]
    symbol=recipe.get("focus_export_symbol","focus")
    if not symbol.isidentifier():raise ValueError("Invalid focus export symbol")
    from .recipe import cases
    registered=dict(cases(recipe))
    for index,result in enumerate(results):
        case=registered[result['id']];directory=output/result['id'];v=json.loads((directory/'focus-fit.json').read_text())
        for name in ('finish','visual'):
            declarations.append(f'static const double {symbol}_{index}_{name}[3][NXT_FOCUS_FIELDS]='+row(v[name])+';')
        models.append('{'+','.join(map(str,case['cell_size']+case['core_rect']))+','+row(v['geometry'])+','+row(v['colors'])+f',&{symbol}_{index}_finish[0][0],&{symbol}_{index}_visual[0][0]'+'}')
    header=output/(symbol+'_layers.h');header.write_text('\n'.join(declarations)+'\nstatic const NXTTigerFocusModel '+symbol+'_models[]={'+',\n'.join(models)+'};\n')
    return [header]
