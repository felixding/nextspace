"""Original NSTokenField material registration for the common fitter."""
from functools import lru_cache
import runpy
import numpy as np
from .sprite_reference import compose, screenshot, recover_premultiplied


@lru_cache(maxsize=1)
def original(task):
    for name in ('stock-token-field/replay.py','stock-token-field/quartz.py',
                 'pane-caption-proof/machine.py','pane-caption-proof/trace.py',
                 'checkbox-draw-trace/focus.py','checkbox-draw-trace/appkit.py',
                 'tiger-square-field-provider/source_replay.py','text-field-trace/native.py'):
        task.verify_pin('.aqua-tab-input/'+name)
    native=runpy.run_path(str(task.EVIDENCE/'stock-token-field/quartz.py'))
    return native['OriginalSurface'](task.REFERENCE)


def compact(array,left,right):
    image=np.asarray(array,np.uint8)
    center=image[:,left:left+1]
    if not np.array_equal(image[:,left:image.shape[1]-right],np.repeat(center,image.shape[1]-left-right,axis=1)):
        raise ValueError('Token material has a nonuniform center')
    return np.ascontiguousarray(np.concatenate((image[:,:left],center,image[:,-right:]),axis=1))


def rectangle_parts(image,cap):
    material=compact(image,cap,cap)
    middle=material[cap:cap+1]
    if not np.array_equal(material[cap:-cap],np.repeat(middle,material.shape[0]-2*cap,axis=0)):
        raise ValueError('Field material has a nonuniform vertical center')
    return {'top':material[:cap].copy(),'middle':middle.copy(),'bottom':material[-cap:].copy()}


@lru_cache(maxsize=8)
def measured_round_strokes(task, capture_spec):
    """Recover the two analytic stroke coverages from three native ink states.

    Original instruction replay provides an independent shape prior. The actual
    framebuffer establishes all three colors at the real attachment allocation.
    """
    import json
    observations=json.loads(capture_spec)
    source=original(task)
    frames=[screenshot(task,entry['path'],entry['crop']) for entry in observations]
    if len(frames)!=3 or any(frame.shape!=frames[0].shape for frame in frames):
        raise ValueError('A rounded token requires normal, hover and selected framebuffers')
    height,width=frames[0].shape[:2]
    _,strokes,_=source.paint(width,height,0,3,[255]*3)
    prior=np.stack([np.frombuffer(mask,np.uint8).reshape(height,width) for mask,_ in strokes],axis=2)
    inks=[]
    for state in range(3):
        _,layers,_=source.paint(width,height,state,3,[255]*3)
        inks.append([source.inks[color] for _,color in layers])
    coverage=np.arange(256,dtype=np.int32)[:,None]
    outer=[(np.asarray(list(colors[0]))*coverage+255*(255-coverage))//255 for colors in inks]
    combinations=[(np.asarray(list(inks[state][1]))*coverage[None,:,:]+
        outer[state][:,None,:]*(255-coverage[None,:,:]))//255 for state in (0,1)]
    recovered=np.empty((height,width,2),np.uint8)
    for y in range(height):
        for x in range(width):
            candidate_outer=np.flatnonzero((outer[2]==frames[2][y,x]).all(axis=1))
            options=np.argwhere((combinations[0][candidate_outer]==frames[0][y,x]).all(axis=2)&
                                (combinations[1][candidate_outer]==frames[1][y,x]).all(axis=2))
            if not len(options):
                raise ValueError(f'Native token optical states disagree at {x},{y}')
            options[:,0]=candidate_outer[options[:,0]]
            deviation=np.square(options-prior[y,x].astype(int)).sum(axis=1)
            recovered[y,x]=options[np.argmin(deviation)]
    materials={}
    for index,part in enumerate(('outer','inner')):
        layer=np.zeros((height,width,4),np.uint8)
        layer[:,:,3]=recovered[:,:,index]
        materials[f'token_{height}_{part}_round']=compact(layer,16,16)
    return materials


@lru_cache(maxsize=4)
def small_menu_primitive(task,capture_spec,round_spec):
    # The original 14-point token places the 9x6 shared arrow at a half
    # point, so register the actual resampled image on its two native inks.
    import json
    spec=json.loads(capture_spec)
    surface=original(task)
    captures=[];papers=[]
    for entry in spec:
        width=entry['width'];height=14;state=entry['state']
        body,_,_=token_measure(surface,dict(width=width,height=height,state=state,joined=3,
            menu=False,background=entry['background'],round_observations=json.loads(round_spec)),task)
        observed=screenshot(task,entry['path'],entry['crop'])
        if observed.shape!=body.shape:raise ValueError('Original small token allocation changed')
        left=width-15;top=5
        mask=np.ones(body.shape[:2],bool);mask[top:top+7,left:left+9]=False
        if not np.array_equal(observed[mask],body[mask]):
            raise ValueError('Original small menu crop differs outside the arrow material')
        captures.append(observed[top:top+7,left:left+9])
        papers.append(body[top:top+7,left:left+9])
    # The original image is used only as a private half-point interpolation
    # prior. The two actual framebuffer observations must reproduce exactly.
    atlas=np.frombuffer(surface.arrow,np.uint8).reshape(6,9,4).astype(np.uint16)
    above=np.pad(atlas,((0,1),(0,0),(0,0)))
    below=np.pad(atlas,((1,0),(0,0),(0,0)))
    prior=((above+below+1)//2).astype(np.uint8)
    return recover_premultiplied(papers,captures,prior)


def token_measure(surface,settings,task=None):
    w,h=settings['width'],settings['height']
    state,joined,menu=settings['state'],settings['joined'],settings['menu']
    half=menu and state and joined==3 and h==14
    paper,strokes,arrow=surface.paint(w,h,state,joined,settings['background'],menu and not half)
    events=[row for row in surface.app.events if row[0]=='stroke']
    import json
    round_spec=json.dumps(settings.get('round_observations',[]),sort_keys=True)
    # The original draw events are retained before obtaining the independent
    # native coverage calibration from the same original replay object.
    observed=measured_round_strokes(task,round_spec) if task is not None and 'round_observations' in settings else {}
    if half:
        if task is None or 'small_arrow_captures' not in settings:
            raise ValueError('Half-point menu image requires pinned native original captures')
        _,arrow=surface.stroke_layers(w,h,state,joined,True)
        if arrow!=(w-15,5.5):raise ValueError('Original half-point arrow allocation changed')
        import json
        small=small_menu_primitive(task,json.dumps(settings['small_arrow_captures'],sort_keys=True),round_spec)
    assert len(events)==len(strokes)
    layers=[];materials={}
    for (_,cap,thickness,points),(mask,ink) in zip(events,strokes):
        edge='outer' if thickness==h-1 else 'inner'
        kind='round' if cap==1 else 'square' if joined==0 else 'left' if points[0]==0 else 'right'
        name=f'token_{h}_{edge}_{kind}'
        optical=np.zeros((h,w,4),np.uint8)
        optical[:,:,3]=np.frombuffer(mask,np.uint8).reshape(h,w)
        materials[name]=observed[name] if name in observed else compact(optical,16,16)
        layers.append(dict(profile=name,origin=[0,0],width=w,cap_widths=[16,1,16],
                           smooth_uniform_fill=True,ink=list(surface.inks[ink])))
    if arrow:
        name='token_menu_arrow_small' if half else 'token_menu_arrow'
        materials[name]=small if half else np.frombuffer(surface.arrow,np.uint8).reshape(6,9,4).copy()
        layers.append(dict(profile=name,origin=list(map(int,arrow)),width=9,cap_widths=[0,9,0]))
    background=np.empty((h,w,3),np.uint8);background[:]=settings['background']
    image=compose(background,layers,materials)
    if not observed:
        replay=np.frombuffer(paper,np.uint8).reshape(h,w,4)[:,:,:3].copy()
        if half:replay=composite_cached_image(surface,replay,small,w-15,5)
        if not np.array_equal(image,replay):raise ValueError('Original stroke composition changed')
    return image,layers,materials


def field_measure(surface,settings):
    width,height=settings['width'],settings['height']
    enabled,editable,tint=settings['enabled'],settings['editable'],settings['tint']
    image=surface.field_paint(width,height,enabled,editable,tint,settings['background'])
    material=rectangle_parts(surface.field_face(width,height,enabled,editable),2)
    name='field_normal' if enabled and editable else 'field_dim'
    layers=[];materials={}

    def add_parts(prefix,parts,x,y,w,h,cap):
        first=parts['top'].shape[0];last=parts['bottom'].shape[0]
        for suffix,part in parts.items():materials[f'{prefix}_{suffix}']=part
        layers.append(dict(profile=prefix+'_top',origin=[x,y],width=w,cap_widths=[cap,1,cap],smooth_uniform_fill=True))
        for row in range(first,h-last):
            layers.append(dict(profile=prefix+'_middle',origin=[x,y+row],width=w,cap_widths=[cap,1,cap],smooth_uniform_fill=True))
        layers.append(dict(profile=prefix+'_bottom',origin=[x,y+h-last],width=w,cap_widths=[cap,1,cap],smooth_uniform_fill=True))

    add_parts(name,material,3,3,width,height,2)
    if tint:
        add_parts('field_focus_blue' if tint==1 else 'field_focus_graphite',
                  rectangle_parts(surface.field_ring(tint),5),0,0,width+6,height+6,5)
    if settings.get('caret_height'):
        materials['field_caret']=np.array([[[0,0,0,255]]],np.uint8)
        x,y,h=settings['caret_x'],settings['caret_y'],settings['caret_height']
        image.paste((0,0,0,255),(x,y,x+1,y+h))
        for row in range(h):
            layers.append(dict(profile='field_caret',origin=[x,y+row],width=1,cap_widths=[0,1,0]))
    return np.asarray(image,np.uint8)[:,:,:3].copy(),layers,materials


@lru_cache(maxsize=16)
def caption_coverage(task,title,width,height,capture_spec=""):
    from .token_caption_reference import prepare_reference
    points={17:13,14:11,11:9}[height]
    case={'title':title,'caption':title.replace(' ',''),'cell_size':[width,height],
          'reference':{'point_size':points,'baseline':points,'text_start':0}}
    if capture_spec:
        import json
        case['reference']['capture_pairs']=json.loads(capture_spec)
    return prepare_reference(case,task)['ink']


def composite_cached_image(surface,body,rgba,left,top):
    """Use the pinned original CoreGraphics premultiplied image compositor."""
    h,w=rgba.shape[:2]
    if not (0<=left and 0<=top and left+w<=body.shape[1] and top+h<=body.shape[0]):
        raise ValueError('Original cached image exceeds token allocation')
    ink=rgba[:,:,3]
    original=np.ascontiguousarray(body[top:top+h,left:left+w])
    argb=np.empty((h,w,4),np.uint8);argb[:,:,0]=255;argb[:,:,1:]=original
    source=surface.coverage.allocate(rgba.nbytes);destination=surface.coverage.allocate(argb.nbytes)
    surface.coverage.cpu.mem_write(source,rgba.tobytes())
    surface.coverage.cpu.mem_write(destination,argb.tobytes())
    surface.coverage.call_cg('_CGSBlendRGBA8888toARGB8888',source,4*w,destination,4*w,w,h,1)
    output=np.frombuffer(surface.coverage.cpu.mem_read(destination,argb.nbytes),np.uint8).reshape(h,w,4)
    assert np.all(output[:,:,0]==255)
    expected=rgba[:,:,:3].astype(np.uint16)+(original.astype(np.uint16)*(255-ink[:,:,None].astype(np.uint16))//255)
    if not np.array_equal(output[:,:,1:],expected.astype(np.uint8)):
        raise ValueError('Original cached text composition changed')
    result=body.copy();result[top:top+h,left:left+w]=output[:,:,1:]
    return result


def composite_caption(surface,body,ink,left,top,white):
    rgba=np.zeros(ink.shape+(4,),np.uint8)
    rgba[:,:,3]=ink
    if white:rgba[:,:,:3]=ink[:,:,None]
    return composite_cached_image(surface,body,rgba,left,top)


def measure(surface,settings,task=None):
    mode=settings['mode']
    actual,layers,materials=(token_measure(surface,settings,task) if mode in (1,2) else field_measure(surface,settings))
    background=np.empty_like(actual);background[:]=settings['background']
    if not np.array_equal(compose(background,layers,materials),actual):
        raise ValueError('Registered layers differ from the original AppKit/Quartz composition')
    if mode==2:
        if task is None:raise ValueError('The original caption replay requires a pinned reference task')
        import json
        captures=json.dumps(settings['caption_observations'],sort_keys=True) if 'caption_observations' in settings else ''
        ink=caption_coverage(task,settings.get('caption','Alpha'),settings['width']-32,settings['height'],captures)
        actual=composite_caption(surface,actual,ink,18,0,settings['state']==2)
        return dict(reference=actual,backdrop=background),[]
    return dict(reference=actual,backdrop=background,**materials),layers


def prepare_reference(case,task):
    settings=case['reference'];arrays,layers=measure(original(task),settings,task)
    if 'layers' in case and layers!=case['layers']:
        raise ValueError('Original token material placement differs from the recipe')
    if 'path' in settings:
        captured=screenshot(task,settings['path'],settings['crop'])
        if not np.array_equal(captured,arrays['reference']):
            raise ValueError('Original framebuffer differs from original binary token replay')
        arrays['reference']=captured
    if case.get('model')=='native-raster':
        return {key:arrays[key] for key in ('reference','backdrop')}
    return arrays
