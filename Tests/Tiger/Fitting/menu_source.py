"""Source-layer and logical reconstruction checks for composed repeating menus."""
from fractions import Fraction
import numpy as np
from .common import box_average,reconstruct


def original_menu_layer(arrays,selected,highlighted):
    """Compose original measured optical fields and coverage privately."""
    width,height=94,141
    target=np.zeros((height+32,width+32,4),np.uint8)
    for y,x in np.ndindex(target.shape[:2]):
        xx=x-16;yy=y-8
        if 0<=xx<width and 0<=yy<height:
            under=arrays['fill::layer'][(height-1-yy)%8,0].astype(int)
            if 4+highlighted*19<=yy<4+(highlighted+1)*19:
                over=arrays['selection::layer'][(highlighted*19+5-yy)%8,0].astype(int)
                under=over+under*(255-over[3])//255
            target[y,x]=under
    for i in range(7):
        y=12+i*19;left=36;ink=255 if i==highlighted else 0
        box=target[y:y+19,left:left+54].astype(int)
        for glyph in arrays[f'text-{i}::glyph_ink']:
            box=(box*(255-glyph[:,:,None])+np.array([ink,ink,ink,255])*glyph[:,:,None])//255
        target[y:y+19,left:left+54]=box
    alpha=arrays['mark::ink'].astype(int)
    if selected==highlighted:
        response=np.zeros(256,np.uint8)
        response[arrays['transfer::coverage'].ravel()]=arrays['transfer::reference'][:,:,0].ravel()
        color=np.repeat(response[alpha][:,:,None],3,axis=2)
    else:
        color=alpha[:,:,None]*np.array([89,89,90])//255
    source=np.concatenate((color,alpha[:,:,None]),axis=2)
    y=12+selected*19+4;x=21
    box=target[y:y+12,x:x+12].astype(int)
    target[y:y+12,x:x+12]=source+box*(255-alpha[:,:,None])//255
    return target


def compare_logical_surface(rendered,repeat,anchor,reference,scale):
    """Use the existing scale reconstruction for all four layer channels."""
    layout=np.zeros(reference.shape[:2],np.uint8)
    if Fraction(scale).denominator==1:
        logical=np.stack([box_average(rendered[:,:,c],layout,scale) for c in range(4)],axis=2)
    else:
        logical=np.stack([reconstruct(rendered[:,:,c],repeat[:,:,c],anchor[:,:,c],layout,scale)
                          for c in range(4)],axis=2)
    difference=np.abs(logical.astype(int)-reference.astype(int))
    return {'differing_pixels':int(np.any(difference,axis=2).sum()),
            'maximum_channel_error':int(difference.max()),
            'repeat_byte_identical':bool(np.array_equal(rendered,repeat))}
