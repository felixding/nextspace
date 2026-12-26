"""Native NSScroller reference geometry and ordered independent fitting primitives."""
import sys
import numpy as np

_original=None


def original_model(reference_root):
    global _original
    if _original is None:
        sys.path.insert(0,str(reference_root/'.aqua-tab-input/scroller-trace'))
        from replay import Scroller,atlas_from_dvd,dvd_inputs
        from pixels import frame
        atlas_data=atlas_from_dvd();app=Scroller(dvd_inputs('AppKit','Foundation'),atlas_data)
        _original=(app,atlas_data,frame)
    return _original


def compose_source(atlas_data,atlas,read_frame,operations,width,height):
    """Execute the measured original premultiplied layer placements at 1x."""
    output=np.full((height,width,3),255,np.uint8)
    for kind,destination,reference,*args in operations:
        if kind=='three-piece':continue
        sw,sh,data=read_frame(atlas_data,atlas,reference)
        sprite=np.frombuffer(data,np.uint8).reshape(sh,sw,4)
        if kind=='composite':
            flipped,crop,mode,alpha=args
            assert (flipped,mode,alpha)==(1,2,1.)
            sx,sy,w,h=map(int,crop) if any(crop) else (0,0,sw,sh)
            x,y=map(int,destination);y-=h
            source=sprite[sh-sy-h:sh-sy,sx:sx+w]
        elif kind=='tile':
            flipped,phase,mode,alpha=args
            assert (flipped,mode,alpha)==(1,2,1.)
            x,y,w,h=map(int,destination);px,py=map(int,phase)
            source=sprite[(np.arange(h)+py)%sh][:,(np.arange(w)+px)%sw]
        else:raise ValueError(kind)
        left,top=max(x,0),max(y,0);right,bottom=min(x+w,width),min(y+h,height)
        if left>=right or top>=bottom:continue
        patch=source[top-y:bottom-y,left-x:right-x].astype(np.int32);dest=output[top:bottom,left:right]
        dest[:]=np.minimum(255,patch[:,:,:3]+dest.astype(np.int32)*(255-patch[:,:,3:])//255)
    return output

def measure(settings,reference_root):
    app,atlas_data,read_frame=original_model(reference_root)
    horizontal=settings['horizontal'];prefix='h' if horizontal else 'v';length=settings['length']
    enabled=settings.get('enabled',True);active=settings.get('active',True)
    app.configure(horizontal=horizontal,length=float(length),enabled=enabled,active=active,
                  variant=3,value=settings['value'],proportion=settings['proportion'])
    app.method('drawRect:',*app.rect)
    ops=list(app.draw_ops)
    if settings.get('arrow_frame') is not None:
        end_id=334 if horizontal else 324
        ops=[(op[:2]+((end_id,settings['arrow_frame']),)+op[3:]) if op[0]=='composite' and op[2][0]==end_id else op for op in ops]
    w,h=(length,15) if horizontal else (15,length)
    raw=compose_source(atlas_data,app.atlas,read_frame,ops,w,h)
    def orient(a):return np.ascontiguousarray(a if horizontal else a.transpose(1,0,2))
    reference=orient(raw)
    def sprite(ident,index):
        sw,sh,data=read_frame(atlas_data,app.atlas,(ident,index));return orient(np.frombuffer(data,np.uint8).reshape(sh,sw,4))
    profiles={};layers=[]
    def add(name,face,start,width,caps):
        name=prefix+'_'+name;profiles[name]=np.ascontiguousarray(face)
        layers.append({'profile':name,'origin':[int(start),0],'width':int(width),'cap_widths':list(caps)})
    if not enabled:
        add('disabled',sprite(2032 if horizontal else 2040,1),0,length,(0,8,0))
        return reference,profiles,layers
    slot=app.method('rectForPart:',6,rect=True);knob=app.method('rectForPart:',2,rect=True)
    start,width=(slot[0],slot[2]) if horizontal else (slot[1],slot[3]);pos,size=(knob[0],knob[2]) if horizontal else (knob[1],knob[3]);pos=int(pos)
    track_caps=sprite(2031 if horizontal else 2039,0);track_fill=sprite(2032 if horizontal else 2040,0)
    add('track',np.concatenate((track_caps[:,:11],track_fill,track_caps[:,11:]),axis=1),start,width,(11,8,11))
    add('start',sprite(335 if horizontal else 325,0),0,18,(0,18,0))
    arrow_frame=settings.get('arrow_frame',0 if active else 3)
    add('end_'+str(arrow_frame),sprite(334 if horizontal else 324,arrow_frame),length-44,44,(0,44,0))
    if active:
        phase=pos%16;caps=sprite(2033 if horizontal else 2041,phase)
        tile=np.roll(sprite(2036 if horizontal else 2044,0),-(pos+13)%16,axis=1)
        name=f'thumb_{phase:02d}';period=16
    else:
        caps=sprite(2106 if horizontal else 2138,0);tile=sprite(2123 if horizontal else 2045,0)
        name='thumb_inactive';period=8
    add(name,np.concatenate((caps[:,:13],tile,caps[:,13:]),axis=1),pos,size,(13,period,13))
    return reference,profiles,layers


def prepare_reference(case,task):
    for name in ('replay.py','pixels.py'):
        task.verify_pin('.aqua-tab-input/scroller-trace/'+name)
    settings=case['reference'];reference,profiles,layers=measure(settings,task.REFERENCE)
    if layers!=case['layers']:raise ValueError('Original scroller drawing geometry changed')
    if settings.get('path'):
        path=settings['path'];task.verify_pin(path);sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
        from PIL import Image
        image=np.asarray(Image.open(task.REFERENCE/path).convert('RGB'),np.uint8);x,y,w,h=settings['crop'];actual=image[y:y+h,x:x+w].copy()
        if not settings['horizontal']:actual=np.ascontiguousarray(actual.transpose(1,0,2))
        if not np.array_equal(reference,actual):raise ValueError('Original scroller binary replay differs from its native framebuffer')
        reference=actual
    return {'reference':reference,'backdrop':np.full_like(reference,255),**profiles}
