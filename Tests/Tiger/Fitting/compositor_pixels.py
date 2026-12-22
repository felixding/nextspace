"""Independent optical model for a translucent layer over its captured backdrop."""
from fractions import Fraction
import numpy as np
from scipy.ndimage import correlate1d,maximum_filter


def shadow_profile(scale,radius=16,offset=8,opacity=800,threshold=64):
    ratio=Fraction(scale)
    aligned=lambda value:(2*value*ratio.numerator+ratio.denominator)//(2*ratio.denominator)
    return aligned(radius),aligned(offset),aligned(1),opacity,threshold


def shadow_mask(alpha,profile):
    radius,offset,rim,opacity,threshold=profile
    area=radius*radius;shift=area.bit_length()-2;unit=1<<shift
    kernel=radius-np.abs(np.arange(1-radius,radius))
    plane=alpha.astype(np.int64)
    horizontal=(((correlate1d(plane,kernel,axis=1,mode='constant')>>shift)*unit*opacity+area*500)//(area*1000))
    shifted=np.zeros_like(horizontal)
    if offset:shifted[offset:]=horizontal[:-offset]
    else:shifted=horizontal
    blurred=(((correlate1d(shifted,kernel,axis=0,mode='constant')>>shift)*unit+area//2)//area)
    border=maximum_filter(plane,size=2*rim+1,mode='constant')//4
    return np.maximum(0,np.maximum(blurred,border)-np.maximum(plane-threshold,0)).astype(np.uint8)


def composite(surface,shadow,background,ranks,origin):
    if surface.shape[:2]!=background.shape[:2] or shadow.shape!=surface.shape[:2]:
        raise ValueError('Surface, shadow and device backdrop have different sizes')
    rgba=surface.astype(np.uint32);Y,X=np.indices(shadow.shape)
    phase=np.asarray(ranks).reshape(16,16)[(Y+origin[1])%16,(X+origin[0])%16].astype(np.uint32)
    product=(256-shadow.astype(np.uint32))*(255-rgba[:,:,3])
    keep=(product+(product>>8)+1)>>8
    result=rgba[:,:,:3]+((background.astype(np.uint32)*keep[:,:,None]+phase[:,:,None])>>8)
    return np.minimum(255,result).astype(np.uint8)
