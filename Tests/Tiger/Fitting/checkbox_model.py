"""Rounded checkbox geometry adapter to the existing common fitting pipeline."""
import ctypes
from fractions import Fraction

import numpy as np
import torch

from . import coefficients
from .common import DOUBLE, UINT8, compile_library, metrics, write_json

MODES = 17
FIELDS = MODES * MODES + 8 * 18


def geometry_fit(reference, backdrop, mark, held):
    """Fit the independently specified three-layer SDF and stroke model."""
    dtype = torch.float64
    t = torch.arange(18*6, dtype=dtype)/6 + 1/12
    y, x = torch.meshgrid(t, t, indexing='ij')
    z = torch.tensor([7, 6.8, 2.2, .8, 1.1, .24, 1.6, 220, 26, 0, 125, 60, 1.1, .9], dtype=dtype)
    radio=mark>=2
    if mark in (-1,1,3): z[7:12] = torch.tensor([112, 75, -10, 23, 42], dtype=dtype)
    if radio: z[12]=2.3
    if held: z[7] -= 32; z[10] -= 35
    bounds = torch.tensor([[6,8],[6,8],[.5,4],[.2,2],[.5,2],[.01,.8],[.25,10],
                           [0,255],[-100,150],[-100,100],[0,255],[-150,150],[.5,2.5],[.2,2]], dtype=dtype)
    if radio:bounds[12,1]=4
    weights = torch.nn.Parameter(z.clone())
    goal = torch.tensor(reference.mean(axis=2), dtype=dtype)
    paper = torch.tensor(backdrop, dtype=dtype)
    optimizer = torch.optim.Adam([weights], lr=.12)

    def distance(cx, cy, hw, hh, r):
        if radio:
            return (((x-cx).div(hw).square()+(y-cy).div(hh).square()+1e-12).sqrt()-1)*torch.minimum(hw,hh)
        a, b = abs(x-cx)-hw+r, abs(y-cy)-hh+r
        return (a.clamp(min=0).square()+b.clamp(min=0).square()+1e-12).sqrt()+torch.minimum(torch.maximum(a,b),torch.zeros_like(a))-r

    def line(ax,ay,bx,by):
        dx,dy=bx-ax,by-ay
        u=((x-ax)*dx+(y-ay)*dy).div(dx*dx+dy*dy).clamp(0,1)
        return ((x-ax-u*dx).square()+(y-ay-u*dy).square()+1e-12).sqrt()

    for step in range(200):
        optimizer.zero_grad()
        p=weights
        edge=distance(9,8.75,p[0],p[1],p[2])
        face=(.5-edge/p[3]).clamp(0,1)
        inside=(.5-(edge+p[4])/p[3]).clamp(0,1)
        shadow=p[5]*torch.exp(-distance(9,10.2,p[0],p[1],p[2]).clamp(min=0).square()/p[6])*(1-face)
        v=((y-2.5)/12.5).clamp(0,1)
        fill=p[7]+p[8]*(2*v-1).square()+p[9]*v
        border=p[10]+p[11]*v
        ink=torch.zeros_like(face)
        if mark==1: ink=(.5-(torch.minimum(line(5.7,7.1,8.3,11.2),line(8.3,11.2,16,.8))-p[12])/p[13]).clamp(0,1)
        elif mark<0: ink=(.5-distance(9,9,4.2,1.15,.3)/p[13]).clamp(0,1)
        elif mark==3: ink=(.5-(((x-9).square()+(y-8.75).square()+1e-12).sqrt()-p[12])/p[13]).clamp(0,1)
        a=face+shadow+(1-face-shadow)*ink
        color=(inside*fill+(face-inside)*border)*(1-ink)
        avg=lambda q:q.reshape(18,6,18,6).mean((1,3))
        result=avg(color)+(1-avg(a))*paper
        loss=(result-goal).square().mean()
        loss.backward();optimizer.step()
        with torch.no_grad():weights.copy_(torch.maximum(bounds[:,0],torch.minimum(bounds[:,1],weights)))
    return weights.detach().numpy()


def fit_model(case, root, arrays, output, seeds, resolve_source):
    reference, backdrop = arrays['reference'], arrays['backdrop']
    mark = case['mark']; held = case['held']
    source=resolve_source('Libraries/NativeUI/Tiger/Fitted/Checkbox.c')
    conservation=resolve_source('Libraries/NativeUI/Tiger/Fitted/hidpi/SmoothConservation.c')
    library=compile_library(output,'checkbox.dylib',[source,conservation])
    geometry=np.asarray(seeds['geometry'] if 'geometry' in seeds else geometry_fit(reference,backdrop,mark,held),dtype=np.float64)
    fit=library.checkbox_fit_fields
    fit.argtypes=(DOUBLE,ctypes.c_int,UINT8,DOUBLE,DOUBLE);fit.restype=ctypes.c_int
    base=np.empty(18*18); matrix=np.empty((18*18,FIELDS))
    if fit(geometry.ctypes.data_as(DOUBLE),mark,backdrop.ctypes.data_as(UINT8),base.ctypes.data_as(DOUBLE),matrix.ctypes.data_as(DOUBLE))!=FIELDS:
        raise RuntimeError('Checkbox basis changed')
    profiles=coefficients.fit_channels(base,matrix*255,reference)
    finish=np.ascontiguousarray([np.asarray(row['coefficients'])*255 for row in profiles],dtype=np.float64)
    # The device-density prior uses the same geometry with a regularized
    # smooth finish; the shared conservation pass preserves logical integrals.
    keep=np.array([j*MODES+i for j in range(9) for i in range(9)] + list(range(MODES*MODES,FIELDS)))
    basis=matrix[:,keep]
    visual=np.zeros_like(finish)
    visual[:,keep]=np.linalg.solve(basis.T@basis+np.eye(len(keep))*.6,
                            basis.T@(reference.reshape(-1,3)-base[:,None])).T
    write_json(output/'geometry.json', geometry.tolist())
    write_json(output/'finish.json',finish.tolist())
    write_json(output/'visual.json',visual.tolist())
    raster=library.checkbox_render
    raster.argtypes=(DOUBLE,DOUBLE,DOUBLE,ctypes.c_int,ctypes.c_int,ctypes.c_int,UINT8,ctypes.c_int,ctypes.c_int,UINT8);raster.restype=ctypes.c_bool
    def render_ratio(background,p,q):
        size=(18*p+q-1)//q; pixels=np.empty((size,size,3),dtype=np.uint8)
        if not raster(geometry.ctypes.data_as(DOUBLE),finish.ctypes.data_as(DOUBLE),visual.ctypes.data_as(DOUBLE),mark,p,q,background.ctypes.data_as(UINT8),size,size,pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Checkbox native raster rejected allocation')
        return pixels
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[output/'geometry.json',output/'finish.json',output/'visual.json'],
            'valid':all(row['score'][0]==0 for row in profiles),
            'diagnostics':{'geometry':geometry.tolist(),'profiles':[{k:v for k,v in row.items() if k!='coefficients'} for row in profiles]}}


def export_model(recipe, output, results):
    """Export the fit from the common batch directly to the C theme owner."""
    import json
    config=recipe.get('indicator_export',{})
    order=config.get('order',('off','on','held-off','held-on','mixed','held-mixed','disabled-mixed','disabled-on','focused-off','focused-on'))
    symbol=config.get('symbol','checkbox')
    if not symbol.isidentifier():raise ValueError('Invalid indicator export symbol')
    if set(order) != {r['id'] for r in results}:
        raise ValueError('The regular checkbox state matrix is incomplete')
    def values(case, name):
        return json.loads((output/case/(name+'.json')).read_text())
    def row(data):
        return '{'+', '.join(row(v) if isinstance(v,list) else format(v,'.17g') for v in data)+'}'
    header=output/(symbol+'_parameters.h')
    comment='checkbox geometry' if symbol=='checkbox' else 'indicator geometry'
    header.write_text('/* Generated by fit-control.py from independently drawn '+comment+'. */\n'+
        f'static const double {symbol}_geometry[{len(order)}][14] = {{\n'+',\n'.join(row(values(case,'geometry')) for case in order)+'\n};\n'+
        f'static const double {symbol}_finish[{len(order)}][3][{FIELDS}] = {{\n'+',\n'.join(row(values(case,'finish')) for case in order)+'\n};\n'+
        f'static const double {symbol}_visual[{len(order)}][3][{FIELDS}] = {{\n'+',\n'.join(row(values(case,'visual')) for case in order)+'\n};\n')
    return [header]


def focus_core(library,case):
    """Supply the existing switch renderer to the common exterior layer."""
    if 'core_profile' in case:
        raster=library.NXTTigerRasterRadioProfile
        raster.argtypes=(ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,UINT8,
                         ctypes.c_int,ctypes.c_int,UINT8)
        raster.restype=ctypes.c_bool
        def draw(background,scale,destination):
            height,width=background.shape
            return raster(case['core_profile'],case['mark'],scale,1,background.ctypes.data_as(UINT8),
                          width*scale,height*scale,destination)
        return draw
    raster=library.NXTTigerRasterCheckbox
    raster.argtypes=(ctypes.c_int,ctypes.c_bool,ctypes.c_bool,ctypes.c_bool,ctypes.c_int,ctypes.c_int,
                     UINT8,ctypes.c_int,ctypes.c_int,UINT8)
    raster.restype=ctypes.c_bool
    def draw(background,scale,destination):
        height,width=background.shape
        return raster(case['mark'],False,True,True,scale,1,background.ctypes.data_as(UINT8),
                      width*scale,height*scale,destination)
    return draw
