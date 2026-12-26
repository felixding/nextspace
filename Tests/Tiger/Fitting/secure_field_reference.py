"""Secure square fields measured from Intel AppKit, text layout and Quartz.

Original glyph observations stay private. The common cap and native-raster
models fit and check independently authored renderer parameters.
"""
from functools import lru_cache
from importlib.util import module_from_spec,spec_from_file_location
from math import ceil, floor
from struct import unpack_from
import os
import sys

import numpy as np
import runpy

from .framebuffer_reference import crop
from .sprite_reference import compose


@lru_cache(maxsize=1)
def reference_inputs(reference):
    evidence=reference/'.aqua-tab-input'
    os.environ.setdefault('LIBUNICORN_PATH',str(evidence/'scroller-trace'))
    sys.path[:0]=[str(evidence/path) for path in ('tiger-square-field-provider','text-field-trace',
        'brushed-metal/unfocused-shadow/packages','gtk4/pane-allocation/.build/pillow')]
    from plain_glyphs import PlainField,layout_inputs,raster_inputs
    inputs=layout_inputs()
    quartz,place,(phases,masks)=raster_inputs(inputs[0])
    # The relocated closed-popup and square-field reference modules both
    # use the historical module name "native" for different libraries.
    caption_native=sys.modules.pop('native',None)
    sys.path.insert(0,str(evidence/'text-field-trace'))
    try:
        spec=spec_from_file_location("nxt_secure_square_reference",evidence/"tiger-square-field-provider/source_replay.py")
        square=module_from_spec(spec);spec.loader.exec_module(square)
        original=square.Original()
    finally:
        if caption_native is not None:sys.modules['native']=caption_native
    assert phases==3
    return square,original,PlainField,inputs,quartz,place,masks


def pins(task):
    for path in ('tiger-square-field-provider/source_replay.py','text-field-trace/plain_glyphs.py',
                 'text-field-trace/marked_glyphs.py','shared-caption-scale/verify.py',
                 'shared-general-caption/container_layout.py','pane-caption-proof/trace.py',
                 'pane-caption-proof/machine.py','stock-secure-field/replay.py','stock-secure-field/caps_reference.py'):
        task.verify_pin('.aqua-tab-input/'+path)
    task.verify_pin('src/tiger/caption-glyphs.bin')


def bullet_material(task,phase,dim):
    _,_,_,_,quartz,_,masks=reference_inputs(task.REFERENCE)
    tile=masks[135,phase] # Actual original glyph selected by AppKit's 13-point layout.
    dx,dy,w,h=unpack_from('<bbBB',tile)
    assert dy==-6 and h==5 and 1<=dx<=2 and dx+w<=7
    # The inherited original color selector returns calibrated gray 1/3,
    # at full opacity, when the square field is disabled.
    raw=quartz.mask([0xffffffff]*(w*h),tile[4:],85 if dim else 0,w,h)
    image=np.zeros((5,6,4),np.uint8)
    image[:,dx-1:dx-1+w,3]=255-(np.array(raw,np.uint32).reshape(h,w)&255).astype(np.uint8)
    return image


@lru_cache(maxsize=1)
def caps_coverage(reference):
    base=reference/'.aqua-tab-input/stock-secure-field'
    # The caption and field providers use different historical modules named
    # native; isolate the original secure-view replay's import.
    previous=sys.modules.pop('native',None)
    try:
        return runpy.run_path(str(base/'caps_reference.py'))['caps_mask'](base/'replay.py')
    finally:
        sys.modules.pop('native',None)
        if previous is not None:sys.modules['native']=previous


@lru_cache(maxsize=1)
def caps_rip_context(reference):
    square,original,*_=reference_inputs(reference)
    quartz=original.quartz
    header=[]
    def capture_color():
        if not header:header.extend(quartz.read(quartz.args(7)[4],'4I'))
    quartz.hook_at(quartz.rip.symbols['_ripl_BltShape'],capture_color)
    quartz.composite(square.Image.new('RGBA',(50,30),(255,255,255,255)),
                     original.styles[1],(4,4,42,22))
    assert len(header)==4
    return quartz,header,quartz.reserve()


def caps_composite(task,paper,coverage):
    # Enter original RIP shape source-over with the measured Caps Lock color.
    # The glyph mask copy primitive is defined for opaque text and does not
    # perform the color-alpha blend of the original Bezier indicator.
    quartz,header,color=caps_rip_context(task.REFERENCE)
    height,width=paper.shape[:2];bounds=(0,0,width,height)
    rgba=np.full((height,width,4),255,np.uint8);rgba[:,:,:3]=paper
    quartz.width,quartz.height=width,height
    quartz.write(quartz.bounds,'4i',*bounds)
    quartz.write(quartz.source+8,'4i',*bounds)
    quartz.write(quartz.source+0x1c,'I',quartz.alpha_depth)
    quartz.write(quartz.source+0x28,'2I',width,quartz.buffer)
    quartz.cpu.mem_write(quartz.buffer,bytes(coverage))
    quartz.write(quartz.parameters,'4If',2,0,1,0,.4)
    quartz.write(quartz.target+8,'4i',*bounds)
    quartz.write(quartz.target+0x1c,'I',quartz.cg.symbols['_RGBA32_depth'])
    quartz.write(quartz.target+0x28,'2I',4*width,quartz.target_pixels)
    quartz.cpu.mem_write(quartz.target_pixels,rgba.tobytes())
    quartz.write(color,'4I4f',*header,0.,0.,0.,.4)
    assert quartz.call_in(quartz.rip,'_ripl_BltShape',quartz.target,0,quartz.bounds,quartz.source,color,0,quartz.parameters)
    result=np.frombuffer(bytes(quartz.cpu.mem_read(quartz.target_pixels,4*width*height)),np.uint8).reshape(height,width,4)
    assert np.all(result[:,:,3]==255)
    return result[:,:,:3].copy()


def caps_material(task):
    pixels=caps_composite(task,np.full((17,17,3),255,np.uint8),caps_coverage(task.REFERENCE))
    image=np.zeros((17,17,4),np.uint8)
    image[:,:,3]=255-pixels[:,:,0]
    return image


@lru_cache(maxsize=4)
def echo_strike(reference,points):
    """Run the existing private caption replay at the stock font size."""
    reference_inputs(reference)
    loader=runpy.run_path(str(reference/'.aqua-tab-input/shared-caption-scale/verify.py'))
    if points==17:
        # The historical caption atlas stops at the regular control size.
        # Run the original raster service for a single larger echo character.
        import tempfile
        with tempfile.TemporaryDirectory(prefix='secure-echo-') as temp:
            from pathlib import Path
            painter=loader['TitleRaster']('\u2022',Path(temp))
            painter.phases=painter.engine.set_size(points)
            painter.cache.clear()
            assert painter.phases==2
            return tuple(painter.glyph('\u2022',i) for i in range(painter.phases))
    glyphs,atlas=loader['read_atlas']((reference/'src/tiger/caption-glyphs.bin').read_bytes())
    phases,records=atlas[4*points]
    tiles=records[glyphs.index(135)*phases:(glyphs.index(135)+1)*phases]
    return tuple((*unpack_from('<bbBB',tile),tile[4:]) for tile in tiles)


def echo_material(task,points,phase):
    _,_,_,_,quartz,_,_=reference_inputs(task.REFERENCE)
    x,y,w,h,mask=echo_strike(task.REFERENCE,points)[phase]
    width,height,left,top={9:(5,4,0,5),11:(6,5,1,6),17:(8,7,1,8)}[points]
    assert 0<=x-left<=width-w and -y==top and h==height
    paint=quartz.mask([0xffffffff]*(w*h),mask,0,w,h)
    alpha=255-(np.array(paint,np.uint32).reshape(h,w)&255).astype(np.uint8)
    trace=np.zeros((height,width,4),np.uint8)
    trace[:,x-left:x-left+w,3]=alpha
    return trace


def material(task,name):
    square,original,*_=reference_inputs(task.REFERENCE)
    if name=='graphite':
        square.HEIGHT=22
        face=np.array(original.artwork(13,tint=6),np.uint8)
        return np.concatenate((face[:,:6],face[:,-5:]),axis=1)
    if name in ('round_mini_aqua','round_mini_graphite'):
        return miniature_ring(task, 1 if name.endswith('aqua') else 6)
    if name in ('line_focus','paper_focus'):
        # The border owns the ring. Fill the one-point frame before the
        # optical composite so the client can choose its own opaque paper.
        from PIL import Image
        canvas=Image.new('RGBA',(19,28))
        if name=='line_focus':
            canvas.paste((0,0,0,255),(3,3,16,25))
            canvas.paste((0,0,0,0),(4,4,15,24))
        rgba=original.quartz.composite(canvas,original.styles[1],(3,3,13,22))
        face=np.array(rgba,np.uint8)
        assert np.all(face[:,5:-5]==face[:,5:6])
        return np.concatenate((face[:,:5],face[:,-6:]),axis=1)
    if name=='caps_lock':
        return caps_material(task)
    if name.startswith('bullet_') and name[7].isdigit():
        _,size,phase=name.split('_')
        return echo_material(task,int(size),int(phase))
    if name.startswith('bullet_'):
        _,mode,phase=name.split('_')
        return bullet_material(task,int(phase),mode=='dim')
    raise ValueError(f'Unknown secure field optical primitive {name}')


@lru_cache(maxsize=32)
def bullet_layout(reference,count,scroll):
    _,_,PlainField,inputs,_,place,masks=reference_inputs(reference)
    field=PlainField(inputs,'\u2022'*count,'en')
    run,=field.glyph_runs(scroll)
    assert run['font']=='LucidaGrande' and run['glyphs']==(135,)*count and run['baseline'][1]==17.
    assert run['advances']==(7.287109375,)*count and run['vertical_advances']==(0.,)*count
    request,positions=place(13,1.,(run['baseline'][0],-run['baseline'][1]),run['glyphs'],
                            tuple(zip(run['advances'],run['vertical_advances'])))
    assert request[:2]==(3,1)
    tiles=[]
    for (x,y),(phase,row,glyph) in zip(zip(positions[::2],positions[1::2]),request[2]):
        assert row==0 and glyph==135
        image=masks[glyph,phase];dx,dy,w,h=unpack_from('<bbBB',image)
        tiles.append((int(x)+dx,-int(y)+dy,w,h,image[4:]))
    return tiles,field.selection_box()


def miniature_ring(task, tint):
    """Replay the 19-point bezel clipped by the mini editing frame.

    The original field clips the outline to the edit bounds *before* the
    Quartz convolution. Clipping the final halo would cut off its shoulders.
    """
    from . import search_reference as search
    native = sys.modules.pop('native', None)
    try:
        width = 120
        bezel = search.expanded_bezel(task, 260, width)
        height = len(bezel)
        replay, blit, Image = search.ring_replay(task.REFERENCE)
        ring = type(replay)()
        quartz = ring.quartz
        coverage = np.zeros((height + 13, width + 13), np.uint8)
        coverage[4:4 + height, 5:5 + width] = bezel[:, :, 3]

        def input_mask():
            quartz.cpu.mem_write(quartz.buffer, coverage.tobytes())

        def clip_outline():
            # The mini control loses the outer scan line at each end
            # of the optical mask, before expansion into the margins.
            stride = coverage.shape[1]
            quartz.cpu.mem_write(quartz.buffer, bytes(5 * stride))
            quartz.cpu.mem_write(quartz.buffer + (height + 4) * stride, bytes(9 * stride))

        quartz.hook_at(quartz.rip.symbols['_rips_f_DrawRing'], input_mask)
        quartz.hook_at(quartz.rip.symbols['_RIPLayerSymmetricConvolve'], clip_outline)
        backing = Image.new('RGBA', (width + 13, height + 13))
        layer = np.array(quartz.composite(backing, ring.original.styles[tint], (5, 4, width, height)))
        assert tuple(ring.calls) == blit
        layer = layer[:height + 8, 1:width + 9]
        assert np.all(layer[:, 19:-19] == layer[:, 19:20])
        return np.concatenate((layer[:, :19], layer[:, -20:]), axis=1)
    finally:
        if native is not None:
            sys.modules['native'] = native


def stock_bezel(task,ref,backdrop):
    """Replay the transparent paper, border and cell bezel in painter order."""
    reference_inputs(task.REFERENCE)
    from PIL import Image
    w,h=ref['width'],ref['height']
    border=ref['edge']
    square,original,*_=reference_inputs(task.REFERENCE)
    square.HEIGHT=h
    background=Image.fromarray(backdrop).convert('RGBA')
    if border==1:
        # The secure cell uses the same optical ends as NSSearchField.
        from . import search_reference as search
        native=sys.modules.pop('native',None)
        try:
            part=60 if ref['points']==13 else 260
            face=search.expanded_bezel(task,part,w)
            y=3+(h-len(face))//2
            def apply(paper,allocation,x,y,extent):
                return compose(paper,[dict(profile='optical',origin=[x,y],width=extent,
                    cap_widths=[0,extent,0])],{'optical':allocation})
            result=apply(backdrop,face,3,y,w)
            inset=10 if part==60 else 9
            if part==60:result[5:-5,3+inset:-3-inset]=255
            if h==19:result[6:-5,3+inset:-3-inset]=255
            result[:3]=backdrop[:3];result[-3:]=backdrop[-3:]
            if ref['focused']:
                tint=6 if ref['graphite'] else 1
                if part==260 and h==16:
                    plane=miniature_ring(task,tint)
                    result=compose(result,[dict(profile='ring',origin=[-1,y-4],width=w+8,
                       cap_widths=[19,1,19])],{'ring':plane})
                else:
                    plane=search.focus_plane(task,part,w,tint)
                    result=apply(result,plane,-1,y-4,w+8)
            return result
        finally:
            if native is not None:sys.modules['native']=native
    if border:
        result=backdrop.copy()
        if border==2:
            result[3:-3,3:-3]=0
            result[4:-4,4:-4]=backdrop[4:-4,4:-4]
        if border==3:result[3:-3,3:-3]=255
        if ref['focused'] and border!=3:
            result=np.array(original.quartz.composite(Image.fromarray(result).convert('RGBA'),
                original.styles[6 if ref['graphite'] else 1],(3,3,w,h)).convert('RGB'))

        if border==2:result[5:-5,5:-5] = 255
        if border==2 and not ref['focused']:result[4:-4,4:-4] = 255
        return result
    result=np.array(original.paint(background,(3,3),w,enabled=ref['enabled'],editable=ref['editable'],
       tint=(6 if ref['graphite'] else 1) if ref['focused'] else None).convert('RGB'))
    if ref['fill']>=0:result[5:-5,5:-5]=list(ref['fill'].to_bytes(3,'big'))
    return result


def styled_composition(case,task,backdrop):
    ref=case['reference']
    w,h,size,edge,count=(ref[k] for k in ('width','height','points','edge','count'))
    face=stock_bezel(task,ref,backdrop)
    if not ref['echo'] or count==0:return face
    _,_,_,_,quartz,place,_=reference_inputs(task.REFERENCE)
    advance=287*size/512
    height,baseline={9:(11,9),11:(14,11),13:(17,14),17:(21,17)}[size]
    left,top=4,2 if h in (15,16,21) else 3
    if edge==1:left,top=(12 if size==13 else 11),(3 if h==19 else 2)
    if edge==2:left,top=(4,2) if ref['selected'] else (3,1)
    if edge>=3:left,top=2,0
    room=max(0.,w-2*left-count*advance)
    x=left+room*ref['align']/2-ref['scroll']
    right=w+3-(left-2)
    bottom=3+min(h-(2 if edge<3 else 0),top+height)
    if ref['selected']:
        face[3+top:bottom,3+floor(x):3+ceil(x+advance*count)]=(181,213,255)
    request,positions=place(size,1.,(x,-(top+baseline)),(135,)*count,((advance,0.),)*count)
    strike=echo_strike(task.REFERENCE,size)
    assert len(strike)==request[0]
    color=list(ref['ink'].to_bytes(3,'big'))
    for (gx,gy),(phase,row,glyph) in zip(zip(positions[::2],positions[1::2]),request[2]):
        assert row==0 and glyph==135
        dx,dy,gw,gh,mask=strike[phase]
        a,b=3+int(gx)+dx,3-int(gy)+dy
        region=face[b:b+gh,a:a+gw]
        for channel,value in enumerate(color):
            pixels=np.ascontiguousarray(region[:,:,channel],dtype=np.uint32)
            old=(0xff000000+0x010101*pixels).ravel().tolist()
            region[:,:,channel]=(np.array(quartz.mask(old,mask,value,gw,gh),np.uint32)&255).reshape(gh,gw)
    return face


def original_composition(case,task,backdrop):
    if case["reference"].get("presentation"):
        return styled_composition(case,task,backdrop)
    ref=case['reference'];w,h=ref['width'],ref['height'];count=ref['count']
    square,original,_,_,quartz,*_=reference_inputs(task.REFERENCE)
    square.HEIGHT=h
    target=square.Image.fromarray(backdrop,'RGB').convert('RGBA')
    base=original.paint(target,(3,3),w,enabled=ref['enabled'],editable=ref['editable'],
                        tint=(6 if ref['graphite'] else 1) if ref['focused'] else None)
    result=np.array(base.convert('RGB'),dtype=np.uint8);top=2 if h==21 else 3
    # AppKit's stock line is 17 points high inside the square clip. The
    # allocation can be taller without changing the regular font's line height.
    line_top=3+top;clip_bottom=3+min(h-2,top+17);clip_left,clip_right=5,w+1
    advance=7.287109375 if ref['echo'] else 0.
    start=7-ref['scroll'];end=start+count*advance
    if ref['selected'] and ref['echo'] and count:
        _,box=bullet_layout(task.REFERENCE,count,0)
        assert box[0]==4 and box[1]==3 and box[2]==ceil(count*advance) and box[3]==17
        a,b=max(clip_left,start),min(clip_right,start+box[2]);color=(181,213,255) if ref['active'] else (212,212,212)
        if a<b:result[line_top:clip_bottom,a:b]=color
    if ref['echo'] and count:
        tiles,_=bullet_layout(task.REFERENCE,count,ref['scroll'])
        for x,y,tw,th,mask in tiles:
            x+=3;y+=top # baseline relative to the line plus the outer margin
            a,b=max(clip_left,x),min(clip_right,x+tw);c,d=max(line_top,y),min(clip_bottom,y+th)
            if a>=b or c>=d:continue
            region=result[c:d,a:b];old=(0xff000000|region[:,:,0].astype(np.uint32)<<16|
                  region[:,:,1].astype(np.uint32)<<8|region[:,:,2].astype(np.uint32)).ravel().tolist()
            coverage=np.frombuffer(mask,np.uint8).reshape(th,tw)[c-y:d-y,a-x:b-x].copy()
            pixels=np.array(quartz.mask(old,coverage.tobytes(),0 if ref['enabled'] else 85,b-a,d-c),np.uint32).reshape(d-c,b-a)
            region[:]=np.stack(((pixels>>16)&255,(pixels>>8)&255,pixels&255),axis=2)
    if ref['caret']:
        x=floor(end+.5)
        if clip_left<=x<clip_right:result[line_top:clip_bottom,x]=0
    if ref.get('caps_x',-1)>=0:
        left=ref['caps_x'];top=line_top;right=min(left+17,clip_right);bottom=min(top+17,clip_bottom)
        if right>left and bottom>top:
            region=result[top:bottom,left:right]
            coverage=np.frombuffer(caps_coverage(task.REFERENCE),np.uint8).reshape(17,17)[:bottom-top,:right-left].copy()
            region[:]=caps_composite(task,region,coverage.tobytes())
    return result


def prepare_reference(case,task):
    pins(task)
    ref=case['reference'];w,h=case['cell_size'];backdrop=np.empty((h,w,3),np.uint8)
    backdrop[:]=ref['background']
    if 'material' in ref:
        name=ref['material'];profile=material(task,name)
        return {'reference':compose(backdrop,case['layers'],{name:profile}), 'backdrop':backdrop,name:profile}
    result=original_composition(case,task,backdrop)
    for capture in ([ref] if 'path' in ref else [])+ref.get('backdrop_captures',[]):
        expected=result if capture is ref else original_composition(case,task,np.full_like(backdrop,capture['background']))
        actual=crop(task,capture)
        if not np.array_equal(actual,expected):
            raise ValueError(f"Secure field original framebuffer differs: {case.get('id',case.get('name','secure field'))}, {int(np.any(actual!=expected,axis=2).sum())} pixels")
        if capture is ref:result=actual
    return {'reference':result,'backdrop':backdrop}
