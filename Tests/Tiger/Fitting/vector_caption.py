"""Shared independent vector outline fitting for AppKit control captions."""
import ctypes
import math

import numpy as np
import torch
from scipy import sparse
from scipy.optimize import least_squares, linprog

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


def simplify_sampled_outline(points,topology,tolerance=.02):
    """Condense a normalized sampled contour before a new independent fit.

    Only already polygonized outlines are simplified. The result is a seed,
    and the complete original coverage and crossing tests still run.
    """
    if not all(topology['on']):return points,topology
    def simplify_open(vertices):
        if len(vertices)<=2:return vertices
        direction=vertices[-1]-vertices[0];length=float(direction@direction)
        if length<1e-16:distance=np.linalg.norm(vertices-vertices[0],axis=1)
        else:
            fraction=np.clip((vertices-vertices[0])@direction/length,0,1)
            distance=np.linalg.norm(vertices-(vertices[0]+fraction[:,None]*direction),axis=1)
        index=int(np.argmax(distance))
        if distance[index]<tolerance:return vertices[[0,-1]]
        return np.concatenate([simplify_open(vertices[:index+1])[:-1],simplify_open(vertices[index:])])
    vertices=np.asarray(points);output=[];ends=[];first=0
    for last in topology['ends']:
        contour=vertices[first:last+1]
        keep=np.r_[True,np.linalg.norm(np.diff(contour,axis=0),axis=1)>1e-8]
        contour=contour[keep]
        if len(contour)>1 and np.linalg.norm(contour[0]-contour[-1])<1e-8:contour=contour[:-1]
        if len(contour)>3:
            contour=np.roll(contour,-int(np.argmin(contour[:,0])),axis=0)
            other=int(np.argmax(np.linalg.norm(contour-contour[0],axis=1)))
            a=simplify_open(contour[:other+1]);b=simplify_open(np.concatenate([contour[other:],contour[:1]]))
            simplified=np.concatenate([a[:-1],b[:-1]])
            if len(simplified)>=3:contour=simplified
        output.extend(contour.tolist());ends.append(len(output)-1);first=last+1
    return output,{'on':[1]*len(output),'ends':ends}


def area_derivatives(points, topology, bounds):
    """Return oriented pixel areas and their exact boundary derivatives.

    Intersect each sampled quadratic edge with the pixel and integrate the
    linear vertex displacement against its normal. This avoids differentiating
    the entire pixel-by-edge tensor separately for each rounding constraint.
    """
    matrix, links = caption.polygon_matrices(topology["on"],topology["ends"],32)
    vertices=matrix@np.asarray(points)
    following=vertices[links]
    x,y=vertices.T
    dx,dy=(following-vertices).T
    x0,y0,x1,y1=bounds
    X,Y=np.meshgrid(np.arange(x0,x1),np.arange(y0,y1))
    X=X.ravel()[:,None];Y=Y.ravel()[:,None]

    def clip_axis(position,delta,pixel):
        nonzero=abs(delta)>1e-10
        safe=np.where(nonzero,delta,1.)
        start=(pixel-position)/safe;end=(pixel+1-position)/safe
        inside=(position>=pixel)&(position<=pixel+1)
        return (np.where(nonzero,np.minimum(start,end),np.where(inside,0.,1.)),
                np.where(nonzero,np.maximum(start,end),np.where(inside,1.,0.)))

    ylow,yhigh=clip_axis(y,dy,Y)
    low=np.clip(ylow,0,1);high=np.clip(yhigh,0,1)
    interval=np.maximum(0.,high-low)
    a=x+dx*low-X;b=x+dx*high-X;span=b-a
    def primitive(value):return .5*np.clip(value,0,1)**2+np.maximum(value-1.,0.)
    average=np.divide(primitive(b)-primitive(a),span,out=np.clip((a+b)/2,0,1),where=abs(span)>1e-7)
    area=np.sum(dy*interval*average,axis=1)

    xlow,xhigh=clip_axis(x,dx,X)
    low=np.maximum(0,np.maximum(xlow,ylow));high=np.minimum(1,np.minimum(xhigh,yhigh))
    interval=np.maximum(0,high-low)
    weight_b=np.where(interval>0,interval*(high+low)*.5,0.)
    weight_a=interval-weight_b
    derivative_x=(weight_a*dy)@matrix+(weight_b*dy)@matrix[links]
    derivative_y=-(weight_a*dx)@matrix-(weight_b*dx)@matrix[links]
    return area,np.stack([derivative_x,derivative_y],axis=2).reshape(len(area),-1)


def fit_rounding_intervals(points,topology,ink,gamma,passes=12):
    """Repair a nearly exact independent outline using the rounding intervals.

    The fitting constraints move vector vertices, preserve the contour's
    topology, and use the same continuous signed area as the native painter.
    """
    p=np.asarray(points,dtype=float).copy()
    _,_,_,_,_,_,x0,x1,y0,y1=glyph_model(points,topology,ink)
    bounds=x0,y0,x1,y1
    target=ink[y0:y1,x0:x1].ravel().astype(float)
    area,_=area_derivatives(p,topology,bounds)
    orientation=np.sign(area.sum())
    if orientation==0:return points,glyph_score(points,topology,ink,gamma),outline_crossings(points,topology)
    lower=(np.clip(target-.49,0,255)/255)**(1/gamma)
    upper=(np.clip(target+.49,0,255)/255)**(1/gamma)
    lower[target==0]=-upper[target==0];upper[target==255]=1.01

    def measure(outline):
        area,jacobian=area_derivatives(outline,topology,bounds)
        delta=np.abs(np.floor(np.clip(abs(area),0,1)**gamma*255+.5)-target)
        score=(int(np.count_nonzero(delta)),int(np.square(delta).sum()),int(delta.max()))
        return score,orientation*area,orientation*jacobian

    def residual(area):
        return np.maximum(np.maximum(lower-area,area-upper),0).sum()

    current,area,J=measure(p)
    best=(current,p.copy())
    crossings=outline_crossings(p,topology)
    if crossings:return points,current,crossings
    for _ in range(passes):
        if current[0]==0:break
        # A missing edge can be separated from a pixel by a fraction of a
        # point. Move the nearest portion of the existing contour into contact
        # before forming the local linear constraints.
        gaps=np.flatnonzero((target>0)&(area<lower)&(np.max(abs(J),axis=1)<1e-8))
        for index in gaps[:3]:
            y,x=divmod(index,x1-x0)
            center=np.array([x+x0+.5,y+y0+.5]);distance=np.linalg.norm(p-center,axis=1)
            nearest=p[np.argmin(distance)];direction=center-nearest
            if np.linalg.norm(direction)<1e-8:continue
            direction/=np.linalg.norm(direction)
            candidates=[]
            for radius in (.45,.8,1.2):
                influence=np.exp(-.5*(distance/radius)**2)[:,None]
                for movement in (.08,.15,.27,.45,.7):
                    q=p+direction*influence*movement
                    score,a,j=measure(q)
                    if abs(j[index]).max()>1e-8 and not outline_crossings(q,topology):
                        candidates.append((residual(a),score,q,a,j))
            if candidates:
                _,current,p,area,J=min(candidates,key=lambda candidate:candidate[:2])
        active=np.max(abs(J),axis=1)>1e-9
        if not np.any(active):break
        derivative=sparse.csr_matrix(J[active]);n,dimensions=derivative.shape
        I=sparse.eye(n);U=sparse.eye(dimensions)
        Z=sparse.csr_matrix((n,dimensions));ZZ=sparse.csr_matrix((dimensions,n))
        constraints=sparse.bmat([[derivative,-I,Z],[-derivative,-I,Z],
            [U,ZZ,-U],[-U,ZZ,-U]],format="csr")
        rhs=np.r_[upper[active]-area[active],area[active]-lower[active],np.zeros(dimensions*2)]
        cost=np.r_[np.zeros(dimensions),np.ones(n),np.full(dimensions,.00015)]
        solution=linprog(cost,A_ub=constraints,b_ub=rhs,
            bounds=[(-.13,.13)]*dimensions+[(0,None)]*(n+dimensions),method="highs")
        if solution.x is None:break
        move=solution.x[:dimensions].reshape(p.shape)
        accepted=False;loss=residual(area)
        for fraction in (1.,.5,.25,.125):
            q=p+fraction*move;score,a,j=measure(q)
            if (score<current or residual(a)<loss-1e-8) and not outline_crossings(q,topology):
                p,current,area,J=q,score,a,j;accepted=True;break
        if current<best[0]:best=(current,p.copy())
        if not accepted:break
    # Check the original signed-area evaluator. The derivative solver is a
    # fitting accelerator, never an alternate acceptance rasterizer.
    fitted=best[1].tolist()
    return fitted,glyph_score(fitted,topology,ink,gamma),outline_crossings(fitted,topology)


def repair_rounding_intervals(points,topology,ink,gamma,score,crossings):
    if crossings and score[0]<=6:
        clean,clean_topology=split_crossing_edges(points,topology)
        clean_score=glyph_score(clean,clean_topology,ink,gamma)
        if not outline_crossings(clean,clean_topology):
            points,topology,score,crossings=clean,clean_topology,clean_score,0
    if score[0]>0 and (score[0]<=12 or score[2]<=48) and not crossings:
        fitted,after,crossings_after=fit_rounding_intervals(points,topology,ink,gamma)
        if (after[0],crossings_after,after[1])<(score[0],crossings,score[1]):
            points,score,crossings=fitted,after,crossings_after
            print(f"  Refined vector rounding intervals: {score[0]} differences",flush=True)
    return points,topology,score,crossings


def fit_glyph_analytic(points,topology,ink,gamma):
    """Fit the independent contour with the analytic signed-area Jacobian.

    The bounded least-squares solve handles geometric displacements before
    the same exact rounding-interval and contour verification.
    """
    start=np.asarray(points,dtype=float)
    initial=start.ravel()
    _,_,_,_,_,_,x0,x1,y0,y1=glyph_model(start,topology,ink)
    bounds=x0,y0,x1,y1
    desired=(ink[y0:y1,x0:x1].ravel().astype(float)/255)**(1/gamma)
    area,_=area_derivatives(start,topology,bounds)
    orientation=np.sign(area.sum())
    if orientation==0:return points,topology,glyph_score(points,topology,ink,gamma),outline_crossings(points,topology)
    dimensions=initial.size
    rows=[];first=0
    for last in topology['ends']:
        for index in range(first,last+1):
            previous=last if index==first else index-1
            for axis in (0,1):
                row=np.zeros(dimensions)
                row[2*index+axis]=1.;row[2*previous+axis]=-1.
                rows.append(row*np.sqrt(.00003))
        first=last+1
    regular=np.concatenate([np.eye(dimensions)*np.sqrt(.00001),np.array(rows)],axis=0)
    cache={}
    def measure(values):
        if 'values' not in cache or not np.array_equal(values,cache['values']):
            area,J=area_derivatives(values.reshape(-1,2),topology,bounds)
            cache.update(values=values.copy(),area=orientation*area,jacobian=orientation*J)
        return cache['area'],cache['jacobian']
    def residual(values):
        area,_=measure(values)
        return np.r_[area-desired,regular@(values-initial)]
    def jacobian(values):
        _,J=measure(values)
        return np.concatenate([J,regular],axis=0)
    result=least_squares(residual,initial,jac=jacobian,max_nfev=60,ftol=1e-8,gtol=1e-9,xtol=1e-8,
        bounds=(initial-1.25,initial+1.25),tr_solver='lsmr')
    fitted=result.x.reshape(-1,2).tolist()
    score=glyph_score(fitted,topology,ink,gamma);crossings=outline_crossings(fitted,topology)
    fitted,topology,score,crossings=repair_rounding_intervals(fitted,topology,ink,gamma,score,crossings)
    return fitted,topology,score,crossings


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
    analytic=settings.get("analytic_area_fit",False)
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
            if analytic and (score[0] or crossings) and len(points)<=320:
                fitted,fit_topology,fit_score,fit_crossings=fit_glyph_analytic(points,topology,ink,gamma)
                if (fit_score[0],fit_crossings,fit_score[1])<(score[0],crossings,score[1]):
                    points,topology,score,crossings=fitted,fit_topology,fit_score,fit_crossings
            if analytic:
                points,topology,score,crossings=repair_rounding_intervals(points,topology,ink,gamma,score,crossings)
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
        if analytic:
            densities=tuple(dict.fromkeys((spacing[index],.75,.6,1.,.48)))
            gammas=(gamma,.95,1.05) if len(text)==1 else (gamma,)
            exact=False
            for trialGamma in gammas:
                for density in densities:
                    glyph=refine_contours({'points':[independent['points'][index]],
                        'contours':[independent['contours'][index]],'gamma':trialGamma},density)
                    points,topology,score,crossings=fit_glyph_analytic(glyph['points'][0],glyph['contours'][0],ink,trialGamma)
                    if score[0]==0 and crossings==0:
                        result['points'].append(points);result['contours'].append(topology);result['gamma']=trialGamma
                        result['glyph_fits'].append({'glyph':character,'source':'analytic-area-font-fit','spacing':density,'score':score,'crossings':crossings})
                        print(f"Analytic glyph {character!r}, contour spacing {density:g}: exact independent outline",flush=True)
                        exact=True;break
                if exact:break
            if exact:continue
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
