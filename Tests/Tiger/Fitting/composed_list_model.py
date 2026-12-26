"""Compose native list paper from shared caption, scroller and shadow primitives."""
import ctypes as C
from math import ceil, floor

import numpy as np

from .common import UINT8
from .compositor_pixels import rectangular_shadow_mask, shadow_profile, shadow_mask
from .rectangular_shadow_model import native_mask
from .menu_installed import render_composed_surface as render_menu


class CaptionGeometry(C.Structure):
    _fields_=[('title',C.c_char_p),('width',C.c_int),('height',C.c_int)]


class CaptionPlacement(C.Structure):
    _fields_=[('model',C.c_void_p),('x',C.c_int),('y',C.c_int),('ink',C.c_uint8)]


def render_composed_surface(library,observation,metadata,ratio):
    if observation['kind']=='menu':return render_menu(library,observation,metadata,ratio)
    if observation['kind']!='list':raise ValueError('Unknown composed control kind')
    paint=observation['paint'];geometry=metadata['geometry'];p,q=ratio.numerator,ratio.denominator
    if len(observation['titles'])!=geometry['rows']:
        raise ValueError('Native list row count differs from the registered titles')
    if geometry['selected']!=observation['selected']:
        raise ValueError('Native list selection differs from the registered state')
    for name,expected in paint.get('layout_contract',{}).items():
        if not np.allclose(geometry[name],expected,rtol=0,atol=paint.get('geometry_tolerance',.0625)):
            raise ValueError('Measured original list geometry differs for '+name)
    width,height=metadata['pixel_size'];left,top,right,bottom=metadata['body_device']
    bx,by,_,_=metadata['body']
    if not(0<=left<right<=width and 0<=top<bottom<=height):raise ValueError('Clipped native menu body')
    body=(left,top,right,bottom);surface=np.zeros((height,width,4),np.uint8)
    surface[top:bottom,left:right,:3]=paint['paper_rgb'];surface[top:bottom,left:right,3]=255

    def aligned(value):return floor(value*ratio+.5)
    def bounds(rect):
        x,y,w,h=rect
        return aligned(bx+x),aligned(by+y),aligned(bx+x+w),aligned(by+y+h)
    def intersect(first,second):
        return max(first[0],second[0]),max(first[1],second[1]),min(first[2],second[2]),min(first[3],second[3])
    def fill(rect,ink,clip):
        x0,y0,x1,y1=intersect(bounds(rect),clip)
        if x0<x1 and y0<y1:surface[y0:y1,x0:x1,:3]=ink

    viewport=geometry['viewport'];visible=geometry['visible']
    clip=intersect(body,bounds(viewport));vx,vy=viewport[:2];sx,sy=visible[:2]
    row=geometry['first_row'];title=geometry['title_rect'];pitch=paint['row_pitch']
    selected=geometry['selected']
    if selected>=0:
        selection_y=vy-sy+row[1]+selected*pitch+paint.get('selection_dy',0)
        fill((vx-sx+row[0],selection_y,row[2],paint['selection_height']),paint['selection_rgb'],clip)

    def paint_model(x,y,lw,lh,raster,clip):
        x0,y0=aligned(bx+x),aligned(by+y);w=(lw*p+q-1)//q;h=(lh*p+q-1)//q
        px=np.clip(x0+np.floor((np.arange(lw)+.5)*float(ratio)).astype(int),left,right-1)
        py=np.clip(y0+np.floor((np.arange(lh)+.5)*float(ratio)).astype(int),top,bottom-1)
        backing=np.ascontiguousarray(surface[py[:,None],px[None,:],:3]);rgb=np.empty((h,w,3),np.uint8)
        if not raster(backing,rgb):raise RuntimeError('Shared native list primitive rejected its allocation')
        a,b,c,d=intersect((x0,y0,x0+w,y0+h),clip)
        if a<c and b<d:surface[b:d,a:c,:3]=rgb[b-y0:d-y0,a-x0:c-x0]

    lookup=getattr(library,paint['caption_entry']);lookup.argtypes=(C.c_char_p,C.c_int)
    lookup.restype=C.POINTER(CaptionGeometry)
    draw=library.NXTTigerRasterCapLayersWithCaptions
    draw.argtypes=(C.c_void_p,C.c_size_t,C.POINTER(CaptionPlacement),C.c_size_t,
                   C.c_int,C.c_int,C.c_int,C.c_int,UINT8,UINT8);draw.restype=C.c_bool
    for index,text in enumerate(observation['titles']):
        ty=vy-sy+title[1]+index*pitch
        text_clip=intersect(clip,bounds((vx-sx+title[0],ty,title[2],title[3])))
        if text_clip[2]<=text_clip[0] or text_clip[3]<=text_clip[1]:continue
        model=lookup(text.encode('utf8'),paint['caption_height'])
        if not model:raise RuntimeError('Unqualified list caption '+text)
        lw,lh=model.contents.width,model.contents.height
        if lw>title[2]:raise ValueError('Registered list caption is truncated')
        x=vx-sx+floor(title[0]+.5)+paint.get('caption_dx',0)
        y=vy-sy+floor(title[1]+index*pitch+title[3]/2.-lh/2.+.5)+paint.get('caption_dy',0)
        placement=CaptionPlacement(C.cast(model,C.c_void_p),0,0,255 if index==selected else 0)
        def raster(backing,rgb):
            return draw(None,0,C.byref(placement),1,lw,lh,p,q,backing.ctypes.data_as(UINT8),rgb.ctypes.data_as(UINT8))
        paint_model(x,y,lw,lh,raster,text_clip)

    lane=geometry['lane_frame'];scroller=geometry['scroller'];style=paint['scroller']
    if style!='none':
        lw,lh=round(lane[2]),round(lane[3]);active=paint['scroller_active']
        values=(scroller['enabled'],active,scroller['value'],scroller['proportion'],0,p,q)
        if style=='regular' and lw==15:
            draw_lane=library.NXTTigerRasterScroller
            draw_lane.argtypes=(C.c_int,C.c_bool,C.c_bool,C.c_bool,C.c_float,C.c_float,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
            lane_arguments=(lh,False,*values)
        elif style=='compact' and lw==11:
            draw_lane=library.NXTTigerRasterCompactScroller
            draw_lane.argtypes=(C.c_int,C.c_bool,C.c_bool,C.c_int,C.c_float,C.c_float,C.c_int,C.c_int,C.c_int,UINT8,UINT8)
            lane_arguments=(lh,*values[:2],paint.get('scroller_tint',1),*values[2:])
        else:raise ValueError('Unsupported measured list scroller allocation')
        draw_lane.restype=C.c_bool
        def raster(backing,rgb):return draw_lane(*lane_arguments,backing.ctypes.data_as(UINT8),rgb.ctypes.data_as(UINT8))
        paint_model(lane[0],lane[1],lw,lh,raster,body)

    parameters=paint['shadow_profile'];profile=shadow_profile(ratio,parameters['radius'],parameters['offset'],
                                                                parameters['opacity'],parameters['threshold'])
    alpha=np.ascontiguousarray(surface[:,:,3]);faded=observation.get('surface_alpha',geometry.get('alpha',1.))!=1.
    shadow=native_mask(library,alpha,profile,rectangular=not faded)
    independent=shadow_mask if faded else rectangular_shadow_mask
    if not np.array_equal(shadow,independent(alpha,profile)):
        raise RuntimeError('Native list shadow differs from the shared independent mask')
    return surface,shadow
