"""Shared independent vector outline fitting for AppKit control captions."""
import ctypes
import math

import numpy as np
import torch

from . import caption
from .common import DOUBLE, UINT8

def initialize_caption(font, text, glyph_ink):
    points, contours = [], []
    for (outline, on, ends), ink in zip(caption.font_outlines(font, text),glyph_ink):
        y,x=np.nonzero(ink)
        if not len(x):raise ValueError("An original glyph has no measured coverage")
        lo=np.array([x.min(),y.min()],float)+.13
        hi=np.array([x.max()+1,y.max()+1],float)-.13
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


def contour_segments(contour):
    result=[];index=0
    while index<len(contour)-1:
        a=contour[index][0];b,line=contour[index+1]
        c=b if line else contour[index+2][0]
        result.append((a,a if line else b,c,line))
        index+=1 if line else 2
    return result


def segment_point(segment,t):
    a,b,c,line=segment
    return a+(c-a)*t if line else (1-t)**2*a+2*t*(1-t)*b+t*t*c


def sampled_edges(segments):
    start=[];end=[];locations=[]
    for index,segment in enumerate(segments):
        # Match the independent C caption rasterizer's sampling resolution.
        count=1 if segment[3] else 32
        for step in range(count):
            start.append(segment_point(segment,step/count))
            end.append(segment_point(segment,(step+1)/count))
            locations.append((index,step/count,(step+1)/count))
    return np.asarray(start),np.asarray(end),locations


def cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def crossing_pairs(a,b):
    d=b-a
    # Check one edge at a time to avoid allocating a quadratic-size matrix.
    for i in range(len(a)-1):
        q=a[i+1:]-a[i];r=b[i+1:]-a[i]
        side1=cross(d[i],q);side2=cross(d[i],r)
        q2=a[i]-a[i+1:];r2=b[i]-a[i+1:];other=d[i+1:]
        side3=cross(other,q2);side4=cross(other,r2)
        for j in np.flatnonzero((side1*side2< -1e-12)&(side3*side4< -1e-12)):
            yield i,i+1+int(j)


def outline_crossings(points,topology):
    """Count proper intersections between independent, subdivided vector edges."""
    edges=[sampled_edges(contour_segments(contour)) for contour in
           caption.expanded_contours(np.asarray(points),topology["on"],topology["ends"])]
    a=np.concatenate([v[0] for v in edges]);b=np.concatenate([v[1] for v in edges])
    return sum(1 for _ in crossing_pairs(a,b))


def split_segment(segment,t,point):
    a,b,c,line=segment
    if line:return (a,a,point,True),(point,point,c,True)
    return (a,(1-t)*a+t*b,point,False),(point,(1-t)*b+t*c,c,False)


def contour_area(segments):
    points=np.asarray([segment_point(s,t) for s in segments for t in
                       (np.arange(8)/8 if not s[3] else [0])])
    return abs(cross(points,np.roll(points,-1,axis=0)).sum())


def remove_outline_loops(points,topology):
    """Remove small self-intersecting loops from a fitted independent contour.

    Split its own line or quadratic segments at the intersection, retain
    the larger contour, then let the area fitter recover the lost coverage.
    Crossing different contours is left to a fresh independent-font fit.
    """
    result=[];on=[];ends=[]
    for contour in caption.expanded_contours(np.asarray(points),topology["on"],topology["ends"]):
        segments=contour_segments(contour)
        for _ in range(8):
            a,b,locations=sampled_edges(segments)
            pair=next(crossing_pairs(a,b),None)
            if pair is None:break
            i,j=pair;u,v=b[i]-a[i],b[j]-a[j]
            denominator=cross(u,v)
            t=cross(a[j]-a[i],v)/denominator;s=cross(a[j]-a[i],u)/denominator
            point=a[i]+t*u
            k,lo,hi=locations[i];l,lo2,hi2=locations[j]
            if k==l:break
            left,right=split_segment(segments[k],lo+t*(hi-lo),point)
            left2,right2=split_segment(segments[l],lo2+s*(hi2-lo2),point)
            one=[right]+segments[k+1:l]+[left2]
            two=segments[:k]+[left,right2]+segments[l+1:]
            segments=one if contour_area(one)>contour_area(two) else two
        for a,b,c,line in segments:
            result.append(a.tolist());on.append(1)
            if not line:result.append(b.tolist());on.append(0)
        ends.append(len(result)-1)
    return result,{"on":on,"ends":ends}


def glyph_model(points,topology,ink):
    y,x=np.nonzero(ink);vertices=np.asarray(points)
    # Include a fixed margin around the measured and independent extents.
    bounds=(max(0,math.floor(min(x.min(),vertices[:,0].min()))-4),
            max(0,math.floor(min(y.min(),vertices[:,1].min()))-4),
            min(ink.shape[1],math.ceil(max(x.max()+1,vertices[:,0].max()))+4),
            min(ink.shape[0],math.ceil(max(y.max()+1,vertices[:,1].max()))+4))
    return caption.model(topology["on"],topology["ends"],bounds)


def glyph_score(points,topology,ink,gamma):
    model=glyph_model(points,topology,ink)
    with torch.no_grad():
        area=caption.coverage(caption.t(points),model,ink.shape,signed=True)
        rendered=(area.abs().clamp(0,1).pow(gamma)*255).round().numpy().astype(int)
    delta=rendered-ink.astype(int)
    return int(np.count_nonzero(delta)),int(np.square(delta).sum()),int(abs(delta).max())


def fit_glyph(points,topology,ink,gamma,maximum_iterations=(150,200,200),regularization=1.):
    """Optimize signed geometric area before applying the rasterizer's clamp.

    The clamp has zero derivative outside [0,1]. Optimizing it directly can
    strand an invalid overlap in a fully covered pixel. The original
    coverage is an evaluation target for the independent outline only.
    """
    p=caption.t(points).requires_grad_(True)
    start=p.detach().clone();model=glyph_model(points,topology,ink)
    sign=float(torch.sign(caption.coverage(p,model,ink.shape,signed=True).sum()))
    if sign==0:raise ValueError("Independent glyph has zero oriented area")
    desired=caption.t((ink.astype(float)/255)**(1/gamma))
    measured=caption.t(ink)

    def raster():
        return sign*caption.coverage(p,model,ink.shape,signed=True)

    def score():
        with torch.no_grad():
            delta=(raster().abs().clamp(0,1).pow(gamma)*255).round()-measured
            return (int(torch.count_nonzero(delta)),int(delta.square().sum()),int(delta.abs().max()))

    def regularity():
        displacement=p-start;smooth=0;first=0
        for last in topology["ends"]:
            segment=displacement[first:last+1]
            smooth+=(segment-torch.roll(segment,1,0)).square().sum()
            first=last+1
        return regularization*(.00001*displacement.square().sum()+.00003*smooth)

    previous=None
    best=(score(),p.detach().clone())
    for iterations,penalty in zip(maximum_iterations,(1.,.02,.001)):
        optimizer=torch.optim.LBFGS([p],lr=.8,max_iter=iterations,history_size=25,
            line_search_fn="strong_wolfe",tolerance_grad=1e-10,tolerance_change=1e-12)
        def closure():
            optimizer.zero_grad();delta=raster()-desired
            blur=torch.nn.functional.avg_pool2d(delta[None,None],3,1,1)[0,0]
            loss=delta.square().sum()+.15*blur.square().sum()+penalty*regularity()
            loss.backward();return loss
        optimizer.step(closure)
        current=score()
        if current<best[0]:best=(current,p.detach().clone())
        if current[0]==0 or (previous is not None and current>=previous):break
        previous=current
    result=best[1].numpy()
    return result.tolist(),best[0],outline_crossings(result,topology)


def split_crossing_edges(points,topology):
    """Normalize a signed vector outline at its own segment intersections.

    The C painter integrates its subdivided polygon edges. Splitting those
    edges at their intersections keeps their oriented area and winding intact.
    The resulting paths share vertices instead of crossing in their interiors.
    """
    matrix,links=caption.polygon_matrices(topology['on'],topology['ends'],32)
    vertices=matrix@np.asarray(points);following=vertices[links]
    cuts=[[] for _ in vertices]
    for i,j in crossing_pairs(vertices,following):
        u=following[i]-vertices[i];v=following[j]-vertices[j]
        denominator=cross(u,v)
        t=cross(vertices[j]-vertices[i],v)/denominator
        q=cross(vertices[j]-vertices[i],u)/denominator
        intersection=(vertices[i]+t*u).tolist()
        cuts[i].append((t,intersection));cuts[j].append((q,intersection))
    if not any(cuts):return points,topology
    result=[];ends=[]
    for i,vertex in enumerate(vertices):
        result.append(vertex.tolist())
        for _,intersection in sorted(cuts[i]):
            if intersection!=result[-1]:result.append(intersection)
        if links[i]<=i:ends.append(len(result)-1)
    return result,{'on':[1]*len(result),'ends':ends}


def normalize_caption(seed):
    """Split any residual intersections of the fitted independent contours."""
    points=[];topology=[]
    for p,t in zip(seed['points'],seed['contours']):
        p,t=split_crossing_edges(p,t)
        points.append(p);topology.append(t)
    return dict(seed,points=points,contours=topology)


def recover_outline(points, topology, ink, gamma, recover_saturation=False):
    """Escape a saturated area derivative and remove small loops after refitting."""
    points=np.asarray(points)
    model=glyph_model(points,topology,ink)
    area=caption.coverage(caption.t(points),model,ink.shape).numpy()
    # A wholly covered pixel can also have no derivative when its original
    # coverage is just below saturation. Move the nearby boundary toward it
    # so the area optimizer can refine the missing sliver as usual.
    missing=(area<1e-8)&(ink>0)
    if recover_saturation:
        missing|=(area>1-1e-8)&(ink<255)&(ink>0)
    residuals=np.argwhere(missing)
    candidates=[points]
    for y,x in residuals:
        center=np.array([x+.5,y+.5])
        distance=np.linalg.norm(points-center,axis=1)
        closest=points[np.argmin(distance)]
        direction=center-closest
        if np.linalg.norm(direction)<1e-8:continue
        direction/=np.linalg.norm(direction)
        for radius in (.8,1.3,2.):
            influence=np.exp(-.5*(distance/radius)**2)[:,None]
            for step in (.9,1.5):
                candidates.append(points+step*influence*direction)
    score=glyph_score(points,topology,ink,gamma)
    crossings=outline_crossings(points,topology)
    best=((score[0],crossings,score[1],score[2]),points.tolist(),topology,score,crossings)
    for candidate in candidates:
        fitted,score,crossings=fit_glyph(candidate,topology,ink,gamma,
            maximum_iterations=(140,180,200),regularization=.1)
        current_topology=topology
        if crossings:
            clean,clean_topology=remove_outline_loops(fitted,topology)
            clean_score=glyph_score(clean,clean_topology,ink,gamma)
            clean_crossings=outline_crossings(clean,clean_topology)
            if (clean_score[0],clean_crossings,clean_score[1])<(score[0],crossings,score[1]):
                fitted,current_topology,score,crossings=clean,clean_topology,clean_score,clean_crossings
        key=(score[0],crossings,score[1],score[2])
        if key<best[0]:best=(key,fitted,current_topology,score,crossings)
        if best[0][:2]==(0,0):break
    return best[1:]


def fit_caption(font,text,glyph_ink,settings,seed=None):
    """Fit each independent glyph against its own private evaluation coverage."""
    independent=initialize_caption(font,text,glyph_ink)
    gamma=seed["gamma"] if seed is not None else independent["gamma"]
    result={"points":[],"contours":[],"gamma":gamma,"glyph_fits":[]}
    spacing=settings.get("preferred_contour_spacing",[.75]*len(text))
    recover_saturation=settings.get("recover_saturation",False)
    if len(spacing)!=len(text) or any(not .4<=v<=1.1 for v in spacing):
        raise ValueError("Invalid independent glyph contour spacing")
    for index,(character,ink) in enumerate(zip(text,glyph_ink)):
        # A warm exact outline is reusable only if its geometry remains
        # simple. Repair a prior independent contour through the same
        # signed-area solver before drawing a new starting contour.
        best=None
        if seed is not None:
            points=seed["points"][index];topology=seed["contours"][index]
            score=glyph_score(points,topology,ink,gamma)
            crossings=outline_crossings(points,topology)
            if score[0] or crossings:
                points,topology,score,crossings=recover_outline(points,topology,ink,gamma,recover_saturation)
            if recover_saturation and score[0]==0 and crossings:
                clean,clean_topology=split_crossing_edges(points,topology)
                clean_score=glyph_score(clean,clean_topology,ink,gamma)
                clean_crossings=outline_crossings(clean,clean_topology)
                if (clean_score[0],clean_crossings,clean_score[1])<(score[0],crossings,score[1]):
                    points,topology,score,crossings=clean,clean_topology,clean_score,clean_crossings
            if score[0]==0 and crossings==0:
                result["points"].append(points);result["contours"].append(topology)
                result["glyph_fits"].append({"glyph":character,"source":"verified-seed","score":score,"crossings":crossings})
                continue
            if crossings:
                points,topology=remove_outline_loops(points,topology)
            points,score,crossings=fit_glyph(points,topology,ink,gamma)
            if crossings:
                clean,clean_topology=remove_outline_loops(points,topology)
                if outline_crossings(clean,clean_topology)<crossings:
                    fixed,fixed_score,fixed_crossings=fit_glyph(clean,clean_topology,ink,gamma)
                    if (fixed_score[0],fixed_crossings,fixed_score[1])<(score[0],crossings,score[1]):
                        points,topology,score,crossings=fixed,clean_topology,fixed_score,fixed_crossings
            print(f"Re-fit independent seed {character!r}: {score[0]} differences, {crossings} crossings",flush=True)
            if score[0]==0 and crossings==0:
                result["points"].append(points);result["contours"].append(topology)
                result["glyph_fits"].append({"glyph":character,"source":"signed-area-seed-fit","score":score,"crossings":crossings})
                continue
            best=((score[0],crossings,score[1],score[2]),points,topology,None,score,crossings)
        # Subdivision adds geometric degrees of freedom to the same licensed
        # outline. Try alternate subdivisions when the first fit gets stuck.
        for density in dict.fromkeys((spacing[index],.75,.6,1.,.48)):
            glyph=refine_contours({"points":[independent["points"][index]],
                "contours":[independent["contours"][index]],"gamma":gamma},density)
            topology=glyph["contours"][0]
            points,score,crossings=fit_glyph(glyph["points"][0],topology,ink,gamma)
            if crossings and score[0]==0:
                clean,clean_topology=split_crossing_edges(points,topology)
                clean_score=glyph_score(clean,clean_topology,ink,gamma)
                clean_crossings=outline_crossings(clean,clean_topology)
                if (clean_score[0],clean_crossings,clean_score[1])<(score[0],crossings,score[1]):
                    points,topology,score,crossings=clean,clean_topology,clean_score,clean_crossings
            if score[0] or crossings:
                points,topology,score,crossings=recover_outline(points,topology,ink,gamma,recover_saturation)
            print(f"Signed glyph {character!r}, contour spacing {density:g}: {score[0]} differences, {crossings} crossings",flush=True)
            if crossings and score[0]<=3:
                clean,clean_topology=remove_outline_loops(points,topology)
                if outline_crossings(clean,clean_topology)<crossings:
                    fixed,fixed_score,fixed_crossings=fit_glyph(clean,clean_topology,ink,gamma)
                    print(f"  Refit simple outline: {fixed_score[0]} differences, {fixed_crossings} crossings",flush=True)
                    if (fixed_score[0],fixed_crossings,fixed_score[1])<(score[0],crossings,score[1]):
                        points,topology,score,crossings=fixed,clean_topology,fixed_score,fixed_crossings
            if crossings and score[0]==0:
                clean,clean_topology=split_crossing_edges(points,topology)
                clean_score=glyph_score(clean,clean_topology,ink,gamma)
                clean_crossings=outline_crossings(clean,clean_topology)
                if (clean_score[0],clean_crossings,clean_score[1])<(score[0],crossings,score[1]):
                    points,topology,score,crossings=clean,clean_topology,clean_score,clean_crossings
            key=(score[0],crossings,score[1],score[2])
            if best is None or key<best[0]:best=(key,points,topology,density,score,crossings)
            if score[0]==0 and crossings==0:break
        _,points,topology,density,score,crossings=best
        result["points"].append(points);result["contours"].append(topology)
        result["glyph_fits"].append({"glyph":character,"source":"signed-area-font-fit","spacing":density,"score":score,"crossings":crossings})
    return result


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
        if best[1]==0:break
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
