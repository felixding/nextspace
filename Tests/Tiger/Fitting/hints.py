"""Optical grid alignment and integer-scale conservation for vector captions."""
import ctypes
import math

import numpy as np
from scipy.optimize import minimize

from .common import UINT8, composite, layer, roi, scale_matrices, SCALES


def render_hint(library, backdrop, scale, values):
    height,width=backdrop.shape
    a=backdrop.copy()
    fn=library.render_hint_caption
    fn.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,*([ctypes.c_double]*8))
    fn.restype=ctypes.c_bool
    if not fn(a.ctypes.data_as(UINT8),width,height,scale,0.,0.,*map(float,values)):
        raise RuntimeError("Caption renderer rejected optical hints")
    return a


def measurements(ink):
    Y,X=np.indices(ink.shape)
    amount=ink.sum()
    return {"ink":float(amount),"softness":float((ink*(1-ink)).sum()/amount),
            "x":float((X*ink).sum()/amount),"y":float((Y*ink).sum()/amount)}


def initial_hints(library, shape, seed):
    """Search the optical phase of the independent vector seed at every density."""
    baseline,xheight,ascender=(seed[k] for k in ("baseline","xheight_anchor","ascender_anchor"))

    def snap(v,s):
        return np.clip(round(v*s)-v*s,-.32,.32)

    records=[]
    for s in SCALES[1:]:
        height,width=(math.ceil(d*s) for d in shape)
        white=np.full((height,width),255,np.uint8)

        def measure(h):
            a=render_hint(library,white,s,h)
            return measurements((255-a.astype(float))/255)

        gamma=1+(seed["gamma"]-1)/s
        base=measure((0.,0.,0.,0.,gamma))
        best=None
        for strength in (.45,.7,1.):
            bs,xs,asc=(snap(v,s)*strength for v in (baseline,xheight,ascender))
            for phase in np.arange(-.30,.301,.05):
                h=(float(phase),float(bs),float(xs),float(asc),float(gamma))
                m=measure(h)
                ink=abs(m["ink"]/base["ink"]-1)
                centroid=abs(m["x"]-base["x"])+abs(m["y"]-base["y"])
                if ink>.03 or centroid>.56:
                    continue
                score=m["softness"]+.035*ink+.0015*centroid+.001*(phase**2+bs**2+xs**2+asc**2)
                if best is None or score<best[0]:
                    best=score,h,m
        if best is None:
            best=base["softness"],(0.,0.,0.,0.,gamma),base
        records.append({"scale":s,"hints":list(best[1]),"unhinted":base,"hinted":best[2],
                        "softness_reduction_percent":100*(1-best[2]["softness"]/base["softness"])})
    return records


def conserved_hints(library, size, reference, backdrop, seed, records, settings):
    """Refine the optical phases against actual logical-area ink conservation."""
    box=roi(settings["roi"])
    for rec in records:
        s=rec["scale"]
        C,D,bg=scale_matrices(backdrop,s)
        base=composite(layer(library,size,bg.shape,s,visual=True),bg)
        white=np.full_like(base,255)
        gamma=1+(seed["gamma"]-1)/s
        original=measurements(1-render_hint(library,white,s,(0,0,0,0,gamma)).astype(float)/255)

        def evaluate(v):
            a=render_hint(library,white,s,v)
            m=measurements(1-a.astype(float)/255)
            b=render_hint(library,base,s,v)
            logical=(C@b.ravel().astype(float)/D).reshape(reference.shape)
            error=(logical-reference)[box]
            rmse=np.sqrt(np.mean(error**2))
            ink=abs(m["ink"]/original["ink"]-1)
            if s==2:
                score=rmse+25*m["softness"]+6*ink
            else:
                score=m["softness"]+.035*ink+.003*(abs(m["x"]-original["x"])+abs(m["y"]-original["y"]))
            return score,m,rmse

        if s==2:
            starts=[np.array([0,0,0,0,gamma]),np.array(rec["hints"]),np.array([-.05,.05,-.05,0,gamma])]
            best=None
            for v in starts:
                opt=minimize(lambda v:evaluate(v)[0],v,method="Powell",
                             bounds=[(-.22,.22)]*4+[(.8,1.10)],
                             options={"maxiter":9,"xtol":.008,"ftol":.0002})
                score,m,rmse=evaluate(opt.x)
                if best is None or score<best[0]:
                    best=score,opt.x,m,rmse
            rec["hints"]=[float(x) for x in best[1]]
            rec["caption_box_rmse"]=float(best[3])
        else:
            rec["hints"][-1]=gamma
        tag=str(int(s*100))
        if tag in settings.get("phase_overrides",{}):
            rec["hints"][0]=settings["phase_overrides"][tag]
        _,m,_=evaluate(rec["hints"])
        rec["hinted"],rec["unhinted"]=m,original
        rec["softness_reduction_percent"]=100*(1-m["softness"]/original["softness"])
    return records


def write_hint_header(path, gamma, records):
    with open(path,"w") as f:
        f.write("/* Device-scale optical alignment coefficients. */\n")
        f.write("static const double hint_scales[]={1.,1.25,1.5,1.75,2.};\n")
        f.write("static const Hint hint_profiles[]={\n")
        f.write(" {0,0,0,0,"+format(gamma,".17g")+"},\n")
        for rec in records:
            f.write(" {"+", ".join(format(v,".17g") for v in rec["hints"])+"},\n")
        f.write("};\n")
