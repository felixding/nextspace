"""Offline fitting of the pressed-state color ramps and independent caption."""
import ctypes

import numpy as np
from scipy import sparse
from scipy.linalg import solve
from scipy.optimize import linprog

from .common import DOUBLE, array_definition


def cubic(value):
    value=abs(value)
    return np.where(value<1,(4-6*value**2+3*value**3)/6,
                    np.where(value<2,(2-value)**3/6,0))


def fit_palette(library, face, shade, seed):
    # The C basis is evaluated at the independent geometric cap coordinates.
    # The supplementary smooth cap splines and two continuous fill ramps
    # are the same basis used by ProceduralButton.c.
    count=40*102
    n=len(seed["premul_coefficients"])
    pbase,abase=np.empty(count),np.empty(count)
    initial_fields=np.empty((count,n))
    fn=library.render_button_fields
    fn.argtypes=(DOUBLE,DOUBLE,DOUBLE)
    fn.restype=ctypes.c_int
    if fn(pbase.ctypes.data_as(DOUBLE),abase.ctypes.data_as(DOUBLE),
          initial_fields.ctypes.data_as(DOUBLE))!=n:
        raise RuntimeError("Held-state fitting basis differs from the integrated renderer")
    x,y=np.meshgrid(np.arange(102)+.5-3,np.arange(40)+.5-3)
    x,y=x.ravel(),y.ravel()
    cap=np.minimum(x,96-x)
    fade=np.clip((20-cap)/3,0,1)
    bx=np.array([cubic((cap-v)/1.25)*fade for v in np.arange(3,21,1.25)]).T
    by=np.array([cubic((y-v)/1.25) for v in np.arange(2,31,1.25)]).T
    fields=[initial_fields,(bx[:,:,None]*by[:,None,:]).reshape(count,-1)]
    for lo,hi in ((4,14),(14,30)):
        u=np.clip((y-lo)/(hi-lo)*2-1,-1,1)
        fields.append(np.polynomial.chebyshev.chebvander(u,9)*
                      (np.logical_and(y>=lo,y<hi)*(1-fade))[:,None])
    matrix=np.concatenate(fields,axis=1)*255
    k=matrix.shape[1]
    if k!=997:raise RuntimeError("Unexpected held palette dimension")
    prior=np.array(seed["premul_coefficients"])-shade/255*np.array(seed["alpha_coefficients"])
    base=pbase*255+shade*(1-abase)+initial_fields@prior*255
    # Tiger's reference replay quantizes the face before its separate
    # caption draw and truncates the backing contribution.
    source=face.reshape(count,4).astype(int)
    targets=source[:,:3]+shade*(255-source[:,3:])//255
    basis=sparse.csr_matrix(matrix)
    profiles=[]
    for channel in range(3):
        target=targets[:,channel]
        lo=np.where(target==0,-np.inf,target-.4999999)
        hi=np.where(target==255,np.inf,target+.4999999)
        coeff=solve(matrix.T@matrix+np.eye(k)*.005,matrix.T@(target-base),assume_a="pos")
        def score(values):
            pixels=np.clip(np.floor(base+matrix@values+.5),0,255).astype(int)
            delta=abs(pixels-target)
            return int(np.count_nonzero(delta)),int(delta.max())
        initial=best=score(coeff)
        upper=np.flatnonzero(np.isfinite(hi))
        lower=np.flatnonzero(np.isfinite(lo))
        rows=np.r_[upper,lower]
        J=sparse.vstack([basis[upper],-basis[lower]],format="csr")
        slack=sparse.csr_matrix((-np.ones(len(rows)),(np.arange(len(rows)),rows)),shape=(len(rows),count))
        changes=sparse.hstack([J,-J,slack],format="csr")
        for _ in range(2):
            if not best[0]:break
            value=base+matrix@coeff
            result=linprog(np.r_[np.full(2*k,.0003),np.ones(count)],A_ub=changes,
                           b_ub=np.r_[hi[upper]-value[upper],value[lower]-lo[lower]],
                           bounds=[(0,.3)]*(2*k)+[(0,None)]*count,method="highs",
                           options={"time_limit":40,"primal_feasibility_tolerance":1e-8})
            if result.x is None:continue
            trial=coeff+result.x[:k]-result.x[k:2*k]
            if score(trial)<best:coeff,best=trial,score(trial)
        if best[0]:raise RuntimeError(f"Held-state channel {channel} has {best[0]} differing pixels")
        coeff[:n]+=prior
        profiles.append({"initial_score":initial,"score":best,"coefficients":coeff.tolist()})
    return profiles


def fit_visual_palette(library, face):
    alpha=np.empty(4080)
    basis=np.empty((4080,36))
    fn=library.render_held_visual_fields
    fn.argtypes=(DOUBLE,DOUBLE)
    fn.restype=ctypes.c_int
    if fn(alpha.ctypes.data_as(DOUBLE),basis.ctypes.data_as(DOUBLE))!=36:
        raise RuntimeError("Unexpected visual palette basis size")
    target=face.reshape(4080,4)[:,:3]/255
    penalty=np.zeros((30,36))
    j=0
    for band in range(2):
        for term in range(3):
            for k in range(5):
                start=band*18+term*6+k
                penalty[j,start:start+2]=(1,-1)
                j+=1
    profiles=[]
    for channel in range(3):
        coeff=solve(basis.T@basis+.1*penalty.T@penalty+np.eye(36)*.03,
                    basis.T@target[:,channel],assume_a="pos")
        profiles.append({"coefficients":coeff.tolist(),
                         "rmse":float(np.sqrt(((basis@coeff-target[:,channel])**2).mean())*255)})
    return profiles


def write_palette(path, profiles):
    content="/* Independently fitted continuous held-state cap and fill coefficients. */\n"
    for shade in ("170","168"):
        for channel,result in zip(("red","green","blue"),profiles[shade]):
            content+=array_definition(f"held_{shade}_{channel}",result["coefficients"],True)
    path.write_text(content)


def write_visual_palette(path, profiles):
    content="/* Smooth independent held palette fitted to the measured face. */\n"
    for channel,result in zip(("red","green","blue"),profiles):
        content+=array_definition(f"held_visual_{channel}",result["coefficients"],True)
    path.write_text(content)


def write_disabled_palette(path, profiles):
    content="/* Independently fitted disabled-state neutral lighting coefficients. */\n"
    for shade in ("170","168"):
        channels=profiles[shade]
        if any(row["coefficients"]!=channels[0]["coefficients"] for row in channels[1:]):
            raise ValueError("The disabled reference no longer has a neutral palette")
        content+=array_definition(f"disabled_{shade}",channels[0]["coefficients"],True)
    path.write_text(content)


def focused_face(face, ink, reference, shade):
    """Recover the pre-caption evaluation intervals for the focus-ring fit."""
    face=face.astype(int)
    original=face[:,:,:3]+shade*(255-face[:,:,3:])//255
    target=reference.copy()
    for y,x in np.argwhere(ink>0):
        remaining=255-int(ink[y,x])
        for channel in range(3):
            if original[y,x,channel]*remaining//255==reference[y,x,channel]:
                target[y,x,channel]=original[y,x,channel]
            else:
                possible=np.flatnonzero(np.arange(256)*remaining//255==reference[y,x,channel])
                if not len(possible):raise ValueError("No original focus caption interval")
                target[y,x,channel]=possible[np.argmin(abs(possible-original[y,x,channel]))]
    return target


def fit_focus_visual(library, targets):
    fn=library.render_focus_visual_fields
    fn.argtypes=(ctypes.c_int,DOUBLE,DOUBLE)
    fn.restype=ctypes.c_int
    rows,goals=[],[]
    for shade,target in targets.items():
        base=np.empty(4080)
        basis=np.empty((4080,30))
        if fn(int(shade),base.ctypes.data_as(DOUBLE),basis.ctypes.data_as(DOUBLE))!=30:
            raise RuntimeError("Unexpected smooth focus-ring basis size")
        rows.append(basis)
        goals.append(target.reshape(4080,3)/255-base[:,None])
    matrix=np.concatenate(rows)
    target=np.concatenate(goals)
    profiles=[]
    for channel in range(3):
        coefficients=solve(matrix.T@matrix+.1*np.eye(30),matrix.T@target[:,channel],assume_a="pos")
        profiles.append({"coefficients":coefficients.tolist(),
                         "rmse":float(np.sqrt(((matrix@coefficients-target[:,channel])**2).mean())*255)})
    return profiles


def write_focus_palette(path, profiles, visual=False):
    if visual:
        content="/* Smooth independent focus ring fitted in normal coordinates. */\n"
        for channel,result in zip(("red","green","blue"),profiles):
            content+=array_definition(f"focus_visual_{channel}",result["coefficients"],True)
    else:
        content="/* Independently fitted continuous focus-ring and face coefficients. */\n"
        for shade in ("170","168"):
            for channel,result in zip(("red","green","blue"),profiles[shade]):
                content+=array_definition(f"focus_{shade}_{channel}",result["coefficients"],True)
    path.write_text(content)
