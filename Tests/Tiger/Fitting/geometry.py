"""Fit a continuous rounded cap, fill, rim and contact-shadow model."""
import math
import torch
from .common import scale_matrices

DTYPE = torch.float64


def t(value):
    return torch.tensor(value, dtype=DTYPE)


def bernstein(x, values):
    return sum(math.comb(len(values)-1,i)*x**i*(1-x)**(len(values)-1-i)*values[i]
               for i in range(len(values)))


def smooth(x):
    x=x.clamp(0,1)
    return x*x*(3-2*x)


def field(x,y,width,G,L,U,D,C):
    shoulder,cy,rx,rt,rb,power,aa,shift,st,sb,sp,opacity,op_top,op_side,tail,tail_scale,soft_upper,soft_side=G
    rw,rf,rimtop,rimside,lowergate,fade,ip,iw,is_,bt,bc,bb,bpow,seam,seamw=L
    contact,contact_d,contact_w,reflection_d,reflection_w,reflection_strength,reflection_span,side_d,side_w,side_strength,side_color,side_span=C
    capx=torch.minimum(x,width-x)
    nx=(shoulder-capx).clamp_min(0)/rx

    def distance(yy):
        ry=torch.where(yy<cy,rt,rb)
        ny=(yy-cy).abs()/ry
        norm=(nx.pow(power)+ny.pow(power)+1e-12).pow(1/power)
        grad=torch.sqrt(nx.clamp_min(1e-6).pow(2*power-2)/(rx*rx)+ny.clamp_min(1e-6).pow(2*power-2)/(ry*ry))/norm.clamp_min(1e-6).pow(power-1)
        return ((1-norm)/grad.clamp_min(.08)).clamp(-40.,15.)

    d=distance(y)
    sd=distance(y-shift)
    bottom=smooth((y-cy)/rb)
    upper=smooth((cy-y)/rt)
    cap_phase=(nx/.9).clamp(0,1)
    edge_width=aa+cap_phase*(soft_upper*upper+soft_side*(1-upper-bottom))
    face=smooth(.5+d/edge_width)
    spread=st+(sb-st)*bottom
    gap=sd.neg().clamp_min(0)
    gate=op_top*upper+op_side*(1-upper-bottom)+bottom
    sh=opacity*gate*((1-tail)*torch.exp(-.5*(gap/spread).pow(sp))+tail*torch.exp(-.5*(gap/(spread*tail_scale)).square()))
    sh=sh+(1-sh)*contact*bottom*torch.exp(-.5*((gap-contact_d)/contact_w).square())
    alpha=face+(1-face)*sh
    cap=(nx/.98).clamp(0,1)
    topgate=smooth((cy-y+1.)/fade)
    rimfade=lowergate+(1-lowergate)*topgate
    rim=(1-smooth((d-rw+rf*.5)/rf))*rimfade
    rimcolor=rimtop+(rimside-rimtop)*cap*(1-upper)
    topfill=bernstein(((y-6.5)/7.).clamp(0,1),U)
    lowerfill=bernstein(((y-14.5)/9.0).clamp(0,1),D)
    switch=smooth((y-seam+seamw*.5)/seamw)
    fill=topfill+(lowerfill-topfill)*switch
    bevel=bt*upper+bc*(1-upper-bottom)+bb*bottom
    shade=(fill-bevel*cap.pow(bpow)).clamp(0,1)
    glow=is_*torch.exp(-.5*((d-ip)/iw).square())*topgate
    glint=reflection_strength*cap*torch.exp(-.5*((d-reflection_d)/reflection_w).square())*torch.exp(-.5*((y-cy)/reflection_span).square())
    shade=shade+(1-shade)*(glow+(1-glow)*glint)
    shade=shade+(rimcolor-shade)*rim
    side_rim=side_strength*cap*torch.exp(-.5*((d-side_d)/side_w).square())*torch.exp(-.5*((y-cy)/side_span).square())*(1-topgate)
    shade=shade+(side_color-shade)*side_rim
    return torch.minimum((face*shade).clamp_min(0),alpha),alpha


def contrast_seed():
    return [.20,.10,.27,1.6,.58,.40,5.6,.28,.32,.45,.28,4.8]


def fit_geometry(rgba, old_rgba2, backdrop, cell_size, seed):
    """Refine an independently drawn geometry against 1x coverage and native contrast.

    The second target is a previously drawn procedural 2x layer. The actual
    1x anchor is qualified against Tiger before this fit is used.
    """
    H,W=backdrop.shape
    A=t(rgba[:,:,3]/255.)
    PT=t(rgba[:,:,0]/255.)
    B=t(backdrop/255.)
    A2=t(old_rgba2[:,:,3]/255.)
    P2=t(old_rgba2[:,:,0]/255.)
    B2=t(scale_matrices(backdrop,2.)[2]/255.)
    target1=PT+B*(1-A)
    target2=P2+B2*(1-A2)

    G,L,U,D,C=[t(v).requires_grad_() for v in
               (seed["geometry"],seed["appearance"],seed["upper"],seed["lower"],contrast_seed())]
    raw=[G,L,U,D,C]
    GL=[15.5,14.7,8.7,9.3,9.3,1.85,.06,.05,.25,.35,1.3,.4,0.,.15,0.,1.05,0.,0.]
    GH=[17.7,15.5,10.8,10.5,10.5,2.25,.65,1.0,1.3,1.6,3.8,.90,.12,1.,.45,2.5,1.8,.8]
    LL=[.35,.06,.15,.15,0.,1.5,.7,.25,0.,0.,0.,-.01,.6,13.7,.035]
    LH=[1.35,.5,.45,.8,.25,6.,3.0,1.6,.25,.22,.22,.18,2.2,14.3,.5]
    CL=[0.,0.,.10,.65,.20,0.,2.0,.01,.10,0.,.12,2.]
    CH=[.58,.65,.85,3.2,1.2,.9,9.,.90,.8,.95,.65,8.]
    limits=[(t(GL),t(GH)),(t(LL),t(LH)),(t([.75]*5),t([1.02]*5)),
            (t([.75]*5),t([1.08]*5)),(t(CL),t(CH))]
    with torch.no_grad():
        for v,(lo,hi) in zip(raw,limits):
            v.clamp_(lo,hi)
    Y,X=torch.meshgrid((torch.arange(H*4,dtype=DTYPE)+.5)/4-3,
                       (torch.arange(W*4,dtype=DTYPE)+.5)/4-3,indexing="ij")

    def get():
        p,a=field(X,Y,cell_size[0],G,L,U,D,C)
        return (p.reshape(H,4,W,4).mean((1,3)),a.reshape(H,4,W,4).mean((1,3)),
                p.reshape(2*H,2,2*W,2).mean((1,3)),a.reshape(2*H,2,2*W,2).mean((1,3)))

    def grad_error(img,target):
        return ((torch.diff(img,dim=0)-torch.diff(target,dim=0)).square().mean()+
                (torch.diff(img,dim=1)-torch.diff(target,dim=1)).square().mean())

    weight=torch.where(A>.01,1.,.3)
    opt=torch.optim.Adam(raw,lr=.004)
    best=None
    for i in range(600):
        opt.zero_grad()
        p,a,pp,aa=get()
        g1,g2=p+B*(1-a),pp+B2*(1-aa)
        loss=((p-PT).square()*weight).mean()+1.1*((a-A).square()*weight).mean()+1.0*(g1-target1).square().mean()+1.2*grad_error(g1,target1)+.8*(g2-target2).square().mean()+1.8*grad_error(g2,target2)+.00008*(torch.diff(U,n=2).square().sum()+torch.diff(D,n=2).square().sum())
        loss.backward()
        opt.step()
        with torch.no_grad():
            for v,(lo,hi) in zip(raw,limits):
                v.clamp_(lo,hi)
            if i in (300,475,550):
                for group in opt.param_groups:
                    group["lr"]*=.4
            if i%100==0 or i==599:
                value=float(loss)
                if best is None or value<best[0]:
                    best=(value,[v.detach().clone() for v in raw])
                print(f"Geometry iteration {i}: {value:.8g}",flush=True)
    with torch.no_grad():
        for v,b in zip(raw,best[1]):
            v.copy_(b)
        p,a,_,_=get()
        return {"geometry":G.tolist(),"appearance":L.tolist(),"upper":U.tolist(),"lower":D.tolist(),
                "contrast":C.tolist(),"premul_mae":float((p-PT).abs().mean()*255),
                "alpha_mae":float((a-A).abs().mean()*255)}


def variant(result, settings):
    """Apply a recorded, independently reviewable contrast-candidate recipe."""
    import copy
    candidate=copy.deepcopy(result)
    candidate["lower"][-1]+=settings["white_endpoint"]
    candidate["lower"][-2]+=settings["white_shoulder"]
    candidate["contrast"][0]+=settings["contact_strength"]
    candidate["contrast"][2]+=settings["contact_width"]
    candidate["contrast"][9]+=settings["side_strength"]
    candidate["contrast"][5]+=settings["glint_strength"]
    return candidate
