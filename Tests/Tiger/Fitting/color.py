"""Fit an independently drawn RGB button using the shared cap/fill basis."""
import ctypes
from fractions import Fraction
import json
import math
from hashlib import sha256
import time

import numpy as np
from scipy import sparse
from scipy.linalg import solve
from scipy.optimize import linprog
import torch

from . import caption
from .common import (DOUBLE, UINT8, SCALES, box_average, compile_library, digest,
                     metrics, reconstruct, write_json, write_png)


def initialize_caption(font, text, ink, boxes):
    points, contours = [], []
    for (outline, on, ends), rect in zip(caption.font_outlines(font, text),boxes):
        x0,y0,x1,y1=rect
        y,x=np.nonzero(ink[y0:y1,x0:x1])
        lo=np.array([x.min()+x0,y.min()+y0],float)+.13
        hi=np.array([x.max()+x0+1,y.max()+y0+1],float)-.13
        shape=outline.copy();shape[:,1]*=-1
        shape=(shape-shape.min(0))/(shape.max(0)-shape.min(0))*(hi-lo)+lo
        points.append(shape.tolist())
        contours.append({"on":on.tolist(),"ends":ends})
    return {"points":points,"contours":contours,"gamma":1.0}


def refine_contours(seed, maximum_length=1.1):
    """Subdivide the independent outlines before fitting fine curve geometry."""
    new_points,new_contours=[],[]
    for points,topology in zip(seed["points"],seed["contours"]):
        result,on,ends=[],[],[]
        for contour in caption.expanded_contours(np.asarray(points),topology["on"],topology["ends"]):
            i=0
            while i<len(contour)-1:
                a=contour[i][0];b,line=contour[i+1]
                if line:
                    n=max(1,math.ceil(np.linalg.norm(b-a)/maximum_length))
                    for j in range(n):result.append((a+(b-a)*j/n).tolist());on.append(1)
                    i+=1
                else:
                    c=contour[i+2][0]
                    n=max(1,math.ceil((np.linalg.norm(b-a)+np.linalg.norm(c-b))/maximum_length))
                    def point(t):return (1-t)**2*a+2*t*(1-t)*b+t*t*c
                    for j in range(n):
                        t=j/n;start=point(t);control=start+((1-t)*(b-a)+t*(c-b))/n
                        result.extend((start.tolist(),control.tolist()));on.extend((1,0))
                    i+=2
            ends.append(len(result)-1)
        new_points.append(result);new_contours.append({"on":on,"ends":ends})
    return {"points":new_points,"contours":new_contours,"gamma":seed["gamma"]}


def fit_caption(font, text, ink, settings, output):
    seed=refine_contours(initialize_caption(font,text,ink,settings["glyph_boxes"]))
    params=[caption.t(p).requires_grad_(True) for p in seed["points"]]
    start=[p.detach().clone() for p in params]
    models=[]
    height,width=ink.shape
    for p,topology in zip(seed["points"],seed["contours"]):
        values=np.asarray(p)
        bounds=(max(0,int(values[:,0].min())-3),max(0,int(values[:,1].min())-3),
                min(width,int(np.ceil(values[:,0].max()))+3),min(height,int(np.ceil(values[:,1].max()))+3))
        models.append(caption.model(topology["on"],topology["ends"],bounds))
    target=caption.t(ink.astype(float)/255)
    gamma=caption.t(1.).requires_grad_(True)
    optimizer=torch.optim.Adam([{"params":params,"lr":.025},{"params":[gamma],"lr":.003}],foreach=False)
    roi=caption.roi(settings["comparison_roi"])
    best=None
    for step in range(settings.get("warm_steps",450)):
        if step in (300,475):
            for group in optimizer.param_groups:group["lr"]*=.25
        optimizer.zero_grad()
        coverage=1-torch.stack([1-caption.coverage(p,m,ink.shape) for p,m in zip(params,models)]).prod(0)
        coverage=torch.where(coverage>0,coverage.clamp_min(1e-10).pow(gamma),torch.zeros_like(coverage))
        error=(coverage[roi]-target[roi]).square().mean()
        blurred=torch.nn.functional.avg_pool2d((coverage-target)[None,None],3,1,1)[0,0]
        blur_weight=2. if step<150 else .2 if step<300 else 0.
        loss=error+blur_weight*blurred[roi].square().mean()+.00001*sum((p-s).square().mean() for p,s in zip(params,start))
        loss.backward();optimizer.step()
        with torch.no_grad():
            gamma.clamp_(.65,1.5)
            for p,s in zip(params,start):p.copy_(torch.maximum(torch.minimum(p,s+1.2),s-1.2))
            score=float(error)
            if best is None or score<best[0]:best=(score,[p.detach().tolist() for p in params],float(gamma))
    seed.update(points=best[1],gamma=best[2])
    write_json(output/"caption-continuous-seed.json",seed)
    return caption.fit_exact_caption(255-ink,np.full_like(ink,255),seed,
                                     dict(settings,require_exact=False,interval_passes=2,interval_step=.12))


def refine_quantized_caption(library,seed,ink):
    """Resolve saturated coverage residuals with the actual C vector rasterizer."""
    fn=library.color_compare_outline
    fn.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,ctypes.c_double,DOUBLE,ctypes.c_int,
                 ctypes.POINTER(ctypes.c_int),ctypes.c_int)
    fn.restype=ctypes.c_bool
    points=[np.asarray(p).copy() for p in seed["points"]]
    topology=seed["contours"]
    target=255-ink

    def segments(values,t):
        result=[]
        for contour in caption.expanded_contours(values,t["on"],t["ends"]):
            i=0
            while i<len(contour)-1:
                a=contour[i][0];b,line=contour[i+1]
                c=b if line else contour[i+2][0]
                if line:b=a
                result.append([*a,*b,*c,float(line)])
                i+=1 if line else 2
        return np.asarray(result,dtype=np.float64)

    cached=[segments(p,t) for p,t in zip(points,topology)]
    ends=np.cumsum([len(v) for v in cached]).astype(np.int32)
    def raster(index=None):
        if index is not None:cached[index]=segments(points[index],topology[index])
        vector=np.concatenate(cached,axis=0)
        out=np.full(ink.shape,255,np.uint8)
        if not fn(out.ctypes.data_as(UINT8),ink.shape[1],ink.shape[0],seed["gamma"],
                 vector.ctypes.data_as(DOUBLE),len(vector),ends.ctypes.data_as(ctypes.POINTER(ctypes.c_int)),len(ends)):
            raise RuntimeError("Independent caption comparison failed")
        delta=out.astype(int)-target
        return (int(np.square(delta).sum()),int(np.count_nonzero(delta)),int(abs(delta).max())),delta

    best,delta=raster(); initial=best
    # A saturated pixel has a zero local area derivative. Move neighboring
    # points together along a smooth weight before the small interval search.
    for step in (.65,.35,.15):
        for index,p in enumerate(points):
            locations=np.argwhere(abs(delta)>2)
            for y,x in locations:
                if delta[y,x]==0:continue
                distance=np.linalg.norm(p-np.array([x+.5,y+.5]),axis=1)
                if distance.min()>2.2:continue
                original=p.copy();chosen=original.copy()
                for radius in (.8,1.5,2.3):
                    influence=np.exp(-.5*(distance/radius)**2)[:,None]
                    for direction in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
                        p[:]=original+step*influence*np.asarray(direction)
                        score,trial=raster(index)
                        if score<best:best,delta,chosen=score,trial,p.copy()
                p[:]=chosen;cached[index]=segments(p,topology[index])
        print(f"C contour refinement {step:g}: {best[1]} differences, max {best[2]}",flush=True)
    for step in (.30,.15,.075,.035,.015):
        if best[1]==0:break
        for index,p in enumerate(points):
            residual=np.argwhere(abs(delta)>0)
            if not len(residual):break
            locations=residual[:,::-1]+.5
            distance=np.linalg.norm(p[:,None,:]-locations[None,:,:],axis=2)
            candidates=np.flatnonzero(distance.min(1)<1.75)
            for point in candidates:
                for axis in range(2):
                    original=p[point,axis]
                    choice=original
                    for movement in (-step,step):
                        p[point,axis]=original+movement
                        score,trial=raster(index)
                        if score<best:best,delta,choice=score,trial,p[point,axis]
                    p[point,axis]=choice
                    cached[index]=segments(p,topology[index])
        print(f"C caption refinement {step:g}: {best[1]} differences, max {best[2]}",flush=True)
    result=dict(seed,points=[p.tolist() for p in points])
    result["quantized_refinement"]={"initial":initial,"final":best}
    return result


def palette_fields(library,size,backdrop):
    count=backdrop.size
    base=np.empty(count); alpha=np.empty(count)
    fields=np.empty((count,997))
    fn=library.color_fit_fields
    fn.argtypes=(ctypes.c_int,ctypes.c_int,UINT8,DOUBLE,DOUBLE,DOUBLE)
    fn.restype=ctypes.c_int
    if fn(*size,backdrop.ctypes.data_as(UINT8),base.ctypes.data_as(DOUBLE),
          alpha.ctypes.data_as(DOUBLE),fields.ctypes.data_as(DOUBLE))!=997:
        raise RuntimeError("Color fitting basis changed")
    return base,fields*255


def exact_palette(library,size,backdrop,reference):
    base,matrix=palette_fields(library,size,backdrop)
    basis=sparse.csr_matrix(matrix)
    profiles=[]
    for c in range(3):
        goal=reference[:,:,c].ravel().astype(int)
        coeff=solve(matrix.T@matrix+np.eye(matrix.shape[1])*.01,
                    matrix.T@(goal-base),assume_a="pos")
        def score(values):
            pixel=np.clip(np.floor(base+matrix@values+.5),0,255).astype(int)
            delta=abs(pixel-goal)
            return int(np.count_nonzero(delta)),int(delta.max()),float(delta.mean())
        start=best=score(coeff)
        upper=np.flatnonzero(goal<255);lower=np.flatnonzero(goal>0)
        rows=np.r_[upper,lower]
        J=sparse.vstack([basis[upper],-basis[lower]],format="csr")
        slack=sparse.csr_matrix((-np.ones(len(rows)),(np.arange(len(rows)),rows)),shape=(len(rows),len(goal)))
        changes=sparse.hstack([J,-J,slack],format="csr")
        k=matrix.shape[1]
        for _ in range(3):
            if best[0]==0:break
            raw=base+matrix@coeff
            result=linprog(np.r_[np.full(2*k,.0003),np.ones(len(goal))],A_ub=changes,
                b_ub=np.r_[goal[upper]+.499999-raw[upper],raw[lower]-goal[lower]+.499999],
                bounds=[(0,.4)]*(2*k)+[(0,None)]*len(goal),method="highs",
                options={"time_limit":35,"primal_feasibility_tolerance":1e-8})
            if result.x is None:continue
            trial=coeff+result.x[:k]-result.x[k:2*k]
            if score(trial)<best:coeff,best=trial,score(trial)
        print(f"Color channel {c}: {start[0]} -> {best[0]} differing pixels",flush=True)
        profiles.append({"initial_score":start,"score":best,"coefficients":coeff.tolist()})
    return profiles


def evaluate(library,size,backdrop,reference,output):
    fn=library.color_render_native
    fn.argtypes=(ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,UINT8,ctypes.c_int,ctypes.c_int,UINT8)
    fn.restype=ctypes.c_bool
    def raster(scale):
        ratio=Fraction(scale)
        h,w=(math.ceil(d*scale) for d in backdrop.shape)
        pixels=np.empty((h,w,3),np.uint8)
        if not fn(*size,ratio.numerator,ratio.denominator,backdrop.ctypes.data_as(UINT8),w,h,pixels.ctypes.data_as(UINT8)):
            raise RuntimeError("Color renderer rejected the native allocation")
        return pixels
    anchor=raster(1.)
    records=[]
    for scale in SCALES:
        pixels=raster(scale)
        prior=raster(scale)
        box=np.stack([box_average(pixels[:,:,c],backdrop,scale) for c in range(3)],axis=2)
        restored=box if scale in (1.,2.) else np.stack([reconstruct(pixels[:,:,c],prior[:,:,c],anchor[:,:,c],backdrop,scale) for c in range(3)],axis=2)
        tag=int(scale*100)
        delta=np.abs(restored.astype(int)-reference.astype(int))
        mask=np.any(delta,axis=2)
        diff=np.zeros_like(restored);diff[mask,0]=np.minimum(255,30+8*delta.max(2)[mask])
        for name,image in (("native",pixels),("reconstructed",restored),("diff",diff)):
            write_png(output/f"{name}-{tag}.png",image)
        record={"scale":scale,"shape":list(pixels.shape),"differing_pixels":int(mask.sum()),"pixel_diff":metrics(restored,reference),
                "box_average_diff":metrics(box,reference),"repeat_byte_identical":np.array_equal(prior,pixels),"native_sha256":digest(pixels)}
        records.append(record)
        print(f"Color button {tag}%: {record['differing_pixels']} differing logical pixels, maximum {record['pixel_diff']['maximum']}",flush=True)
    write_png(output/"reference.png",reference)
    return records


def source_path(root,case,name):
    path=root/name
    if path.exists():return path
    for previous,current in case.get("source_relocations",{}).items():
        if name==previous or name.startswith(previous+"/"):
            return root/(current+name[len(previous):])
    return path


def fit(case,root,fixture,output,caption_seed=None):
    started=time.monotonic(); output.mkdir(parents=True,exist_ok=True)
    for name,expected in case["input_sha256"].items():
        if sha256(source_path(root,case,name).read_bytes()).hexdigest()!=expected:raise ValueError(f"Changed color renderer input {name}")
    font=source_path(root,case,case["font"]["path"])
    if sha256(font.read_bytes()).hexdigest()!=case["font"]["sha256"]:raise ValueError("Independent font changed")
    with np.load(fixture,allow_pickle=False) as d:
        reference,face,ink,backdrop=(np.ascontiguousarray(d[n]) for n in ("reference","face","ink","backdrop"))
    if digest(reference)!=case["reference"]["sha256"]:raise ValueError("Actual Tiger screenshot changed")
    for name,array in (("face",face),("ink",ink),("backdrop",backdrop)):
        if digest(array)!=case["reference"][name+"_sha256"]:raise ValueError(f"Changed original {name}")
    torch.set_num_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    production=source_path(root,case,case["renderer_directory"])
    source=root/"Tests/Tiger/Fitting"
    # The C basis endpoint is usable before the newly fitted coefficients exist.
    (output/"color_parameters.h").write_text("static const double exact_color[3][997]={{0}};\nstatic const double visual_color[3][36]={{0}};\n")
    (output/"color_caption.h").write_text("static const double caption_gamma=1;\nstatic const Segment segments[]={{{0,0},{0,0},{0,0},true}};\nstatic const size_t glyph_ends[]={1};\n")
    sources=[source/"ColorButton.c",source/"ColorCaption.c",production/"hidpi/SmoothConservation.c"]
    basis=compile_library(output,"basis.dylib",sources,(output,production))
    if caption_seed is None:
        fitted_caption=fit_caption(font,case["caption"],ink,case["caption_fit"],output)
    else:
        # A prior independently drawn vector seed enables a repeatable warm fit.
        seed=json.loads(caption_seed.read_text())
        fitted_caption=caption.fit_exact_caption(255-ink,np.full_like(ink,255),seed,
            dict(case["caption_fit"],require_exact=False,interval_passes=1,interval_step=.12))
    fitted_caption=refine_quantized_caption(basis,fitted_caption,ink)
    caption.write_caption_header(output/"color_caption.h",fitted_caption,exact=True)
    caption_library=compile_library(output,"caption.dylib",sources,(output,production))
    caption_fn=caption_library.render_color_caption
    caption_fn.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,ctypes.c_double)
    caption_fn.restype=ctypes.c_bool
    remaining=np.full(ink.shape,255,np.uint8)
    if not caption_fn(remaining.ctypes.data_as(UINT8),ink.shape[1],ink.shape[0],1.):raise RuntimeError("Caption render failed")
    # The original replay shows a uniform fill under the centered label.
    # Sample the same unoccluded scanline from the actual screenshot. This
    # fits the face independently and avoids encoding caption errors in it.
    probe=case["fill_probe_x"]
    if np.any(ink[:,probe]):raise ValueError("The fill probe overlaps the caption")
    face_target=reference.copy()
    for y,x in np.argwhere(ink>0):face_target[y,x]=reference[y,probe]
    profiles=exact_palette(basis,tuple(case["cell_size"]),backdrop,face_target)
    # A low-dimensional smooth visual palette draws directly at device density.
    count=backdrop.size;alpha=np.empty(count);fields=np.empty((count,36))
    visual=basis.color_visual_fields
    visual.argtypes=(ctypes.c_int,ctypes.c_int,DOUBLE,DOUBLE);visual.restype=ctypes.c_int
    if visual(*case["cell_size"],alpha.ctypes.data_as(DOUBLE),fields.ctypes.data_as(DOUBLE))!=36:raise RuntimeError("Color visual basis changed")
    vcoef=solve(fields.T@fields+.05*np.eye(36),fields.T@(face[:,:,:3].reshape(count,3)/255),assume_a="pos").T
    def table(name,values):
        return f"static const double {name}[3][{len(values[0])}]={{\n"+",\n".join("{"+", ".join(format(v,".17g") for v in row)+"}" for row in values)+"\n};\n"
    (output/"color_parameters.h").write_text(table("exact_color",[row["coefficients"] for row in profiles])+table("visual_color",vcoef))
    library=compile_library(output,"fitted.dylib",sources,(output,production))
    rows=evaluate(library,tuple(case["cell_size"]),backdrop,reference,output)
    result={"status":"passed" if all(r["differing_pixels"]==0 and r["repeat_byte_identical"] for r in rows) else "failed",
            "name":case["name"],"reference_sha256":digest(reference),"elapsed_seconds":time.monotonic()-started,
            "fixture_sha256":sha256(fixture.read_bytes()).hexdigest(),"input_sha256":case["input_sha256"],
            "caption_seed_sha256":sha256(caption_seed.read_bytes()).hexdigest() if caption_seed else None,
            "parameters_sha256":{name:sha256((output/name).read_bytes()).hexdigest() for name in ("color_caption.h","color_parameters.h")},
            "caption":fitted_caption,"caption_remaining_diff":metrics(remaining,255-ink),
            "profiles":profiles,"scales":rows}
    write_json(output/"fit-receipt.json",result)
    return result
