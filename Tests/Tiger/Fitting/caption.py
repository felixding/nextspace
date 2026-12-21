"""Vector outline fitting using independent licensed TrueType contours."""
import struct
from pathlib import Path
import numpy as np
import torch
from scipy import sparse
from scipy.optimize import linprog

from .common import roi

DTYPE = torch.float64


def t(value):
    return torch.tensor(value, dtype=DTYPE)


def font_outlines(path, text):
    data = Path(path).read_bytes()
    u16 = lambda b, o: struct.unpack_from(">H", b, o)[0]
    i16 = lambda b, o: struct.unpack_from(">h", b, o)[0]
    u32 = lambda b, o: struct.unpack_from(">I", b, o)[0]
    tables = {}
    for i in range(u16(data, 4)):
        name, _, offset, size = struct.unpack_from(">4sIII", data, 12+16*i)
        tables[name] = data[offset:offset+size]
    upem = u16(tables[b"head"], 18)
    locfmt = i16(tables[b"head"], 50)
    loca, cmap, glyf = tables[b"loca"], tables[b"cmap"], tables[b"glyf"]
    subtables = [cmap[u32(cmap, 4+i*8+4):] for i in range(u16(cmap, 2))]
    cm = next(c for c in subtables if u16(c, 0) == 4)
    nsegments = u16(cm, 6)//2
    ends_at, starts_at = 14, 14+2*nsegments+2
    deltas, offsets = starts_at+2*nsegments, starts_at+4*nsegments

    def index(char):
        code = ord(char)
        for i in range(nsegments):
            if u16(cm, starts_at+2*i) <= code <= u16(cm, ends_at+2*i):
                delta, off = i16(cm, deltas+2*i), u16(cm, offsets+2*i)
                if off == 0:
                    return (code+delta)&65535
                return (u16(cm, offsets+2*i+off+2*(code-u16(cm, starts_at+2*i)))+delta)&65535
        raise ValueError(f"Glyph missing from independent font: {char}")

    def outline(char):
        glyph = index(char)
        start = u32(loca, 4*glyph) if locfmt else 2*u16(loca, 2*glyph)
        buf = glyf[start:]
        ncont = i16(buf, 0)
        if ncont <= 0:
            raise ValueError(f"Expected a simple quadratic outline: {char}")
        ends = [u16(buf, 10+i*2) for i in range(ncont)]
        n = ends[-1]+1
        off = 10+2*ncont
        off += 2+u16(buf, off)
        flags = []
        while len(flags) < n:
            flag = buf[off]; off += 1
            flags.append(flag)
            if flag&8:
                count = buf[off]; off += 1
                flags.extend([flag]*count)
        points = np.zeros((n, 2), float)
        for axis, short, same in ((0, 2, 16), (1, 4, 32)):
            value = 0
            for i, flag in enumerate(flags):
                if flag&short:
                    delta = buf[off]; off += 1
                    value += delta if flag&same else -delta
                elif not flag&same:
                    value += i16(buf, off); off += 2
                points[i, axis] = value
        return points/upem, np.array(flags)&1, ends

    return [outline(char) for char in text]


def expanded_contours(points, on, ends):
    start = 0
    for end in ends:
        ids = list(range(start, end+1))
        expanded = []
        for j, k in zip(ids, ids[1:]+ids[:1]):
            expanded.append((points[j], bool(on[j])))
            if not on[j] and not on[k]:
                expanded.append(((points[j]+points[k])/2, True))
        pos = next(i for i, pair in enumerate(expanded) if pair[1])
        expanded = expanded[pos:]+expanded[:pos]
        expanded.append(expanded[0])
        yield expanded
        start = end+1


def polygon_matrices(on, ends, subdivisions):
    result = []
    for expanded in expanded_contours(np.eye(len(on)), on, ends):
        poly, i = [], 0
        while i < len(expanded)-1:
            a = expanded[i][0]
            poly.append(a)
            if expanded[i+1][1]:
                i += 1
                continue
            b, c = expanded[i+1][0], expanded[i+2][0]
            for j in range(1, subdivisions):
                phase = j/subdivisions
                poly.append((1-phase)**2*a+2*(1-phase)*phase*b+phase*phase*c)
            i += 2
        result.append(np.array(poly))
    return (np.concatenate(result),
            np.concatenate([np.roll(np.arange(len(v)), -1)+sum(len(x) for x in result[:i])
                            for i, v in enumerate(result)]))


def model(on, ends, bounds, subdivisions=32):
    x0, y0, x1, y1 = bounds
    X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
    M, links = polygon_matrices(on, ends, subdivisions)
    return (np.asarray(on), ends, t(M), torch.tensor(links),
            t(X.ravel())[:, None], t(Y.ravel())[:, None], x0, x1, y0, y1)


def coverage(points, m, shape, signed=False):
    _, _, M, links, X, Y, x0, x1, y0, y1 = m
    v = M@points
    w = v[links]
    x, y = v[:, 0][None, :], v[:, 1][None, :]
    vx, vy = (w-v)[:, 0][None, :], (w-v)[:, 1][None, :]
    safe = torch.where(vy.abs()>1e-10, vy, torch.ones_like(vy))
    t0, t1 = (Y-y)/safe, (Y+1-y)/safe
    lo, hi = torch.minimum(t0,t1).clamp(0,1), torch.maximum(t0,t1).clamp(0,1)
    xa, xb = x+vx*lo-X, x+vx*hi-X
    step = xb-xa

    def primitive(z):
        return .5*z.clamp(0,1).square()+(z-1).clamp_min(0)

    good = step.abs()>1e-7
    avg = torch.where(good, (primitive(xb)-primitive(xa))/torch.where(good,step,torch.ones_like(step)),
                      ((xa+xb)*.5).clamp(0,1))
    area = (vy*(hi-lo)*avg).sum(1)
    if not signed:
        area = area.abs().clamp(0,1)
    area = area.reshape(y1-y0,x1-x0)
    h,w = shape
    return torch.nn.functional.pad(area,(x0,w-x1,y0,h-y1))


def fit_exact_caption(reference, background, seed, settings):
    """Fit the remaining exact rounding intervals of the seeded vector glyphs."""
    params, models = [], []
    H,W = reference.shape
    for j, (points, topology) in enumerate(zip(seed["points"], seed["contours"])):
        pts = np.array(points)
        for adjustment in settings.get("outline_adjustments", []):
            if adjustment["glyph"] == j:
                distance = ((pts[:,0]-adjustment["center"][0])**2 +
                            (pts[:,1]-adjustment["center"][1])**2)
                pts[:, adjustment["axis"]] += adjustment["amplitude"]*np.exp(-distance/adjustment["spread_squared"])
        params.append(t(pts).requires_grad_(True))
        bounds = (max(0,int(pts[:,0].min())-3), max(0,int(pts[:,1].min())-3),
                  min(W,int(np.ceil(pts[:,0].max()))+3), min(H,int(np.ceil(pts[:,1].max()))+3))
        models.append(model(topology["on"], topology["ends"], bounds))

    bg = t(background/255)
    gamma = t(seed["gamma"]).requires_grad_(True)
    label = roi(settings["comparison_roi"])

    def render():
        ink = 1-torch.stack([1-coverage(p,m,reference.shape) for p,m in zip(params,models)]).prod(0)
        ink = torch.where(ink>0,ink.clamp_min(1e-10).pow(gamma),torch.zeros_like(ink))
        return bg*(1-ink)

    def exact_score():
        with torch.no_grad():
            pic = render().mul(255).round().numpy().astype(np.uint8)
        diff = np.abs(pic[label].astype(int)-reference[label].astype(int))
        return (int(np.count_nonzero(diff)),int(diff.sum()),int(np.square(diff).sum()),int(diff.max())),pic

    initial, pic = exact_score()
    best = initial
    for iteration in range(settings.get("interval_passes",5)):
        if not best[0]:
            break
        for i,(param,m) in enumerate(zip(params,models)):
            _,_,_,_,_,_,x0,x1,y0,y1 = m
            x0,x1 = max(x0,label[1].start),min(x1,label[1].stop)
            y0,y1 = max(y0,label[0].start),min(y1,label[0].stop)
            if x0>=x1 or y0>=y1 or not np.any(pic[y0:y1,x0:x1]!=reference[y0:y1,x0:x1]):
                continue
            with torch.no_grad():
                other = torch.stack([1-coverage(p,mm,reference.shape) for j,(p,mm) in
                                     enumerate(zip(params,models)) if j!=i]).prod(0)

            def raster(point):
                ink=1-(1-coverage(point,m,reference.shape))*other
                ink=torch.where(ink>0,ink.clamp_min(1e-10).pow(gamma.detach()),torch.zeros_like(ink))
                return (bg*(1-ink)*255)[y0:y1,x0:x1].reshape(-1)

            val=raster(param)
            J=torch.autograd.functional.jacobian(raster,param,vectorize=True).reshape(val.numel(),-1).detach().numpy()
            v=val.detach().numpy()
            target=reference[y0:y1,x0:x1].ravel().astype(float)
            active=(np.max(np.abs(J),axis=1)>1e-8)
            J,v,target=J[active],v[active],target[active]
            if not len(v):
                continue
            D,n=J.shape[1],len(target)
            I,U=sparse.eye(n),sparse.eye(D)
            M,Z,ZZ=sparse.csr_matrix(J),sparse.csr_matrix((n,D)),sparse.csr_matrix((D,n))
            G=sparse.bmat([[M,-I,Z],[-M,-I,Z],[U,ZZ,-U],[-U,ZZ,-U]],format="csr")
            rhs=np.r_[target+.497-v,v-(target-.497),np.zeros(2*D)]
            cost=np.r_[np.zeros(D),np.ones(n),np.full(D,.015)]
            limit=settings.get("interval_step",.08 if iteration<3 else .04)
            solution=linprog(cost,A_ub=G,b_ub=rhs,bounds=[(-limit,limit)]*D+[(0,None)]*(n+D),method="highs")
            if solution.x is None:
                continue
            old=param.detach().clone()
            change=t(solution.x[:D].reshape(param.shape))
            for factor in (1.,.5,.25):
                with torch.no_grad():
                    param.copy_(old+factor*change)
                score,trial=exact_score()
                if score<best:
                    best,pic=score,trial
                    break
            else:
                with torch.no_grad():
                    param.copy_(old)
        print(f"Caption interval pass {iteration}: {best[0]} differences",flush=True)
    if best[0] and settings.get("require_exact",True):
        raise RuntimeError(f"Caption fit has {best[0]} remaining differences")
    return {"initial_score":list(initial),"final_score":list(best),"gamma":float(gamma.detach()),
            "contours":seed["contours"],"points":[p.detach().numpy().tolist() for p in params]}


def fit_visual_caption(reference, background, seed, extent_seed, outlines, settings):
    """Fit continuous visual glyphs with shared optical height constraints."""
    models, bounds = [], []
    for j,(pts,on,ends) in enumerate(outlines):
        oldpts=np.array(extent_seed["points"][j])
        x0,x1=int(oldpts[:,0].min())-3,int(np.ceil(oldpts[:,0].max()))+3
        y0,y1=settings["glyph_y_bounds"]
        if list(on)!=seed["contours"][j]["on"] or ends!=seed["contours"][j]["ends"]:
            raise ValueError("Independent font topology differs from the visual seed")
        models.append(model(on,ends,(x0,y0,x1,y1)))
        y=t(pts[:,1])
        anchored=(y.abs()<.035)|((y-.535).abs()<.035)|((y-.735).abs()<.035)
        bound=torch.full_like(t(seed["points"][j]),.58)
        bound[:,1]=torch.where(anchored,.13,.50)
        bounds.append(bound)
    start_points=[t(v) for v in seed["points"]]
    params=[v.detach().clone().requires_grad_(True) for v in start_points]
    gamma=t(seed["gamma"]).requires_grad_(True)
    b,goal=t(background.astype(float)/255),t(reference.astype(float)/255)
    box=roi(settings["roi"])

    def render():
        ink=1-torch.stack([1-coverage(p,m,reference.shape) for p,m in zip(params,models)]).prod(0)
        ink=torch.where(ink>0,ink.clamp_min(1e-12).pow(gamma),torch.zeros_like(ink))
        return b*(1-ink)

    opt=torch.optim.Adam([{"params":params,"lr":.005},{"params":[gamma],"lr":.001}],foreach=False)
    parameters=params+[gamma]
    best=None
    weight=1+settings["dark_weight"]*(goal[box]<.018).to(DTYPE)

    def regularity():
        fit=torch.zeros((),dtype=DTYPE)
        for j,(p,q) in enumerate(zip(params,start_points)):
            d=p-q
            fit+=.00010*d.square().mean()
            start=0
            for end in models[j][1]:
                delta=d[start:end+1]
                fit+=.00022*(delta-torch.roll(delta,1,0)).square().mean()
                fit+=.00010*(torch.roll(delta,1,0)-2*delta+torch.roll(delta,-1,0)).square().mean()
                start=end+1
        return fit

    for step in range(350):
        if step in (200,300):
            for group in opt.param_groups:
                group["lr"]*=.28
        opt.zero_grad()
        diff=render()[box]-goal[box]
        loss=(weight*diff.square()).mean()+regularity()
        loss.backward()
        opt.step()
        with torch.no_grad():
            for p,q,bound in zip(params,start_points,bounds):
                p.copy_(torch.maximum(torch.minimum(p,q+bound),q-bound))
            gamma.clamp_(.78,1.3)
            if step%25==0 or step==349:
                err=float((weight*(render()[box]-goal[box]).square()).mean())
                key=err+float(regularity())
                if best is None or key<best[0]:
                    best=(key,[p.detach().clone() for p in parameters])
    with torch.no_grad():
        for p,q in zip(parameters,best[1]):
            p.copy_(q)
        result={key:seed[key] for key in ("font","baseline","font_scale","ascender_anchor","xheight_anchor","contours")}
        result.update(gamma=float(gamma),points=[p.tolist() for p in params],
                      logical_rmse=float((render()[box]-goal[box]).square().mean().sqrt()*255))
    return result


def write_caption_header(path, result, exact=False):
    segments, ends = [], []
    for points, topology in zip(result["points"], result["contours"]):
        for expanded in expanded_contours(np.asarray(points), topology["on"], topology["ends"]):
            i=0
            while i<len(expanded)-1:
                a=expanded[i][0]
                b,on=expanded[i+1]
                if on:
                    segments.append((a,a,b,True))
                    i+=1
                else:
                    segments.append((a,b,expanded[i+2][0],False))
                    i+=2
        ends.append(len(segments))

    def point(values):
        return "{"+", ".join(format(v,".17g") for v in values)+"}"

    lines=["/* Fitted vector contours from the independent Go Regular typeface. */"]
    if exact:
        lines.append(f"static const double caption_gamma={result['gamma']:.17g};")
    lines.append("static const Segment segments[]={")
    for a,b,c,line in segments:
        lines.append("    {"+",".join([point(a),point(b),point(c),str(line).lower()])+"},")
    lines+=["};","static const size_t glyph_ends[]={"+",".join(map(str,ends))+"};",""]
    Path(path).write_text("\n".join(lines))


def write_type_metrics(path, result):
    pairs=(("baseline","baseline"),("xheight","xheight_anchor"),("ascender","ascender_anchor"))
    Path(path).write_text("".join(f"static const double type_{n}={result[k]:.17g};\n" for n,k in pairs))
