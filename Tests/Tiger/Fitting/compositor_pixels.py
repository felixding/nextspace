"""Independent optical model for a translucent layer over its captured backdrop."""
from fractions import Fraction
import numpy as np
from scipy.ndimage import correlate1d,maximum_filter


def shadow_profile(scale,radius=16,offset=8,opacity=800,threshold=64):
    ratio=Fraction(scale)
    def aligned(value):
        magnitude=(2*abs(value)*ratio.numerator+ratio.denominator)//(2*ratio.denominator)
        return -magnitude if value<0 else magnitude
    return aligned(radius),aligned(offset),aligned(1),opacity,threshold


def shadow_mask(alpha,profile):
    radius,offset,rim,opacity,threshold=profile
    area=radius*radius;shift=area.bit_length()-2;unit=1<<shift
    kernel=radius-np.abs(np.arange(1-radius,radius))
    plane=alpha.astype(np.int64)
    horizontal=(((correlate1d(plane,kernel,axis=1,mode='constant')>>shift)*unit*opacity+area*500)//(area*1000))
    shifted=np.zeros_like(horizontal)
    if offset>0:shifted[offset:]=horizontal[:-offset]
    elif offset<0:shifted[:offset]=horizontal[-offset:]
    else:shifted=horizontal
    blurred=(((correlate1d(shifted,kernel,axis=0,mode='constant')>>shift)*unit+area//2)//area)
    border=maximum_filter(plane,size=2*rim+1,mode='constant')//4
    return np.maximum(0,np.maximum(blurred,border)-np.maximum(plane-threshold,0)).astype(np.uint8)


def rectangular_shadow_mask(alpha,profile):
    """Evaluate the fixed shadow caps and extend their center samples."""
    ys,xs=np.nonzero(alpha)
    if not len(xs):return np.zeros_like(alpha)
    radius=profile[0];height,width=alpha.shape
    cx,cy=int(xs.min())+radius,int(ys.min())+radius
    removed_width=max(0,int(xs.max()-xs.min())-2*radius)
    removed_height=max(0,int(ys.max()-ys.min())-2*radius)
    x=np.arange(width-removed_width);y=np.arange(height-removed_height)
    compact=alpha[np.ix_(y+(y>cy)*removed_height,x+(x>cx)*removed_width)]
    blurred=shadow_mask(compact,profile)
    x=np.arange(width);y=np.arange(height)
    return blurred[np.ix_(np.where(y<=cy,y,np.maximum(cy,y-removed_height)),
                          np.where(x<=cx,x,np.maximum(cx,x-removed_width)))]


def faded_shadow_spans(alpha,shadow,radius):
    """The non-unit-opacity rectangular layer clips in device four-pixel bands."""
    height,width=alpha.shape;spans=np.zeros((height,3),np.int32)
    ys,xs=np.nonzero(alpha)
    if not len(xs):return spans
    left,right=int(xs.min())-radius,int(xs.max())+1+radius
    top,bottom=int(ys.min()),int(ys.max())+1
    occupied=(alpha!=0)|(shadow!=0)
    groups=[(top,bottom)]
    groups.extend((max(0,y-4),y) for y in range(top,0,-4))
    groups.extend((y,min(height,y+4)) for y in range(bottom,height,4))
    for first,last in groups:
        rows,cols=np.nonzero(occupied[first:last])
        if not len(cols):continue
        a=max(0,left+max(0,int(cols.min())-left)//4*4)
        b=min(width,right-max(0,right-1-int(cols.max()))//4*4)
        spans[first+int(rows.min()):first+int(rows.max())+1]=(a,b,left-a)
    return spans


def faded_composite(surface,shadow,background,ranks,origin,surface_alpha,shadow_radius):
    # Use Q13 channels and Q16 opacity. Conversion to a Q10 channel followed
    # by the original ordered rank is independent of the source application.
    opacity=int(np.floor(np.float32(surface_alpha)*np.float32(65536)+.5))
    if not opacity:return background.copy()
    def expand(v):return (v.astype(np.uint32)*8192+127)//255
    paper=expand(surface)*opacity>>16
    shade=expand(shadow)*opacity>>16
    behind=expand(background)*(8192-shade[:,:,None])>>13
    v=paper[:,:,:3]+(behind*(8192-paper[:,:,3:])>>13)
    y,x=np.indices(shadow.shape)
    if shadow_radius is not None:
        spans=faded_shadow_spans(surface[:,:,3],shadow,shadow_radius)
        active=(x>=spans[:,0,None])&(x<spans[:,1,None])
        x=x+spans[:,2,None]
    else:active=(surface[:,:,3]!=0)|(shadow!=0)
    phase=np.asarray(ranks).reshape(16,16)[(y+origin[1])%16,(x+origin[0])%16]
    samples=np.minimum(255,(((v>>3)*255//4)+phase[:,:,None])>>8).astype(np.uint8)
    return np.where(active[:,:,None],samples,background)


def composite(surface,shadow,background,ranks,origin,*,surface_alpha=1.,shadow_radius=None):
    if surface.shape[:2]!=background.shape[:2] or shadow.shape!=surface.shape[:2]:
        raise ValueError('Surface, shadow and device backdrop have different sizes')
    rgba=surface.astype(np.uint32)
    if not 0<=surface_alpha<=1:raise ValueError('Surface alpha must be between zero and one')
    if surface_alpha!=1:
        return faded_composite(surface,shadow,background,ranks,origin,surface_alpha,shadow_radius)
    Y,X=np.indices(shadow.shape)
    phase=np.asarray(ranks).reshape(16,16)[(Y+origin[1])%16,(X+origin[0])%16].astype(np.uint32)
    product=(256-shadow.astype(np.uint32))*(255-rgba[:,:,3])
    keep=(product+(product>>8)+1)>>8
    result=rgba[:,:,:3]+((background.astype(np.uint32)*keep[:,:,None]+phase[:,:,None])>>8)
    return np.minimum(255,result).astype(np.uint8)


def recover_compositor_surface(backdrops,captures,shadow,ranks,origins,prior):
    """Recover effective premultiplied popup paper from matched opaque backings."""
    from .sprite_reference import recover_premultiplied
    shadow=np.asarray(shadow,dtype=np.int32)
    if np.asarray(backdrops).shape[1:3]!=shadow.shape or len(origins)!=len(backdrops):
        raise ValueError('Popup observations and shadow have different allocations')
    Y,X=np.indices(shadow.shape)
    ranks=np.asarray(ranks,dtype=np.int32).reshape(16,16)
    phase=np.stack([ranks[(Y+y)%16,(X+x)%16] for x,y in origins])

    def attenuate(paper,alpha):
        product=(256-shadow)*(255-np.asarray(alpha,dtype=np.int32))
        keep=(product+(product>>8)+1)>>8
        return (paper.astype(np.int32)*keep[...,None]+phase[:,:,:,None])>>8

    surface=recover_premultiplied(backdrops,captures,prior,attenuate)
    for backdrop,capture,origin in zip(backdrops,captures,origins):
        if not np.array_equal(composite(surface,shadow,backdrop,ranks,origin),capture):
            raise ValueError('Recovered popup paper differs from original compositor observation')
    return surface
