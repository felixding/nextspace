"""Qualify stock NSImageView in the ordinary desktop session."""

import argparse
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, resolve_command_modifier, wait_until
from guest_slider import compile_probes
from measurements import rgb_layer_capture


MINIMUM = ((0,0), (6,6), (18,21), (4,4), (4,4))
INSETS = ((0,0,0,0), (1,2,2,1), (8,8,8,8), (2,2,2,2), (2,2,2,2))
IMAGE_SIZE = {1:(23,17), 2:(103,67), 3:(31,21), 4:(35,19)}
MAGENTA = [255,0,255]
GREEN = [17,205,87]


def original_image_rect(style, width, height, code, alignment, scaling, flipped=False):
    """Independent image geometry from the original 1× AppKit replay."""
    l,b,r,t = INSETS[style]; iw,ih = IMAGE_SIZE[code]
    cw,ch = width-l-r,height-b-t
    if cw <= 0 or ch <= 0:
        return (0,0,0,0)
    if scaling == 1:
        iw,ih = cw,ch
    elif scaling == 0:
        ratio = min(1,cw/iw,ch/ih); iw,ih = iw*ratio,ih*ratio
    fx = 0 if alignment in (2,4,6) else 1 if alignment in (3,7,8) else .5
    fy = 1 if alignment in (1,2,3) else 0 if alignment in (5,6,7) else .5
    x = math.floor(l+(cw-iw)*fx+.5)
    left,right = max(l,x),min(width-r,x+iw)
    if flipped:
        y=math.floor(t+(ch-ih)*(1-fy)+ih+.5)-ih
        top,bottom=max(t,y),min(height-b,y+ih)
        return (left,top,max(0,right-left),max(0,bottom-top))
    y = math.floor(b+(ch-ih)*fy+.5)
    bottom,top = max(b,y),min(height-t,y+ih)
    return (left,height-top,max(0,right-left),max(0,top-bottom))


def image_bounds(image):
    # A generated opaque magenta image is distinguishable from every frame,
    # focus and paper material. Keep any antialiased fringe out of the mask.
    points = [(i%image.width,i//image.width) for i,(r,g,b) in enumerate(image.getdata())
              if r>=250 and g<=5 and b>=250]
    if not points:return None
    x,y = zip(*points)
    return min(x),min(y),max(x)+1,max(y)+1


# Application-owned GIF89a fixtures. Write one clear/literal pair per pixel
# so every LZW code has fixed width, independent of third-party encoders.
def write_gif(path, size, frames, palette, loops=None):
    from struct import pack
    assert len(palette)==4
    data=bytearray(b'GIF89a'+pack('<HHBBB',*size,0xf1,0,0)+bytes(sum(palette,[])))
    if loops is not None:
        data.extend(b'!\xff\x0bNETSCAPE2.0\x03\x01'+pack('<H',loops)+bytes([0]))
    for spec in frames:
        x,y,w,h=spec.get('rect',[0,0,*size])
        transparent=spec.get('transparent')
        if 'delay' in spec:
            data.extend(b'!\xf9\x04'+pack('<BHB',spec['disposal']*4+(transparent is not None),spec['delay'],transparent or 0)+bytes([0]))
        local=spec.get('palette')
        data.extend(b','+pack('<HHHHB',x,y,w,h,(0x81 if local else 0)|(64 if spec.get('interlace') else 0)))
        if local:data.extend(bytes(sum(local,[])))
        data.append(2)
        # Every value comes from a palette index in this fixture's geometry.
        rows=list(range(h))
        if spec.get('interlace'):rows=[i for start,step in ((0,8),(4,8),(2,4),(1,2)) for i in range(start,h,step)]
        raw=bytearray();bits=n=0
        for row in rows:
            for col in range(w):
                value=spec['index']
                if spec.get('holes') and (col+row)%2:value=transparent
                bits|=(4|(value<<3))<<n
                n+=6
                if n>=8:
                    raw.append(bits&255);bits>>=8;n-=8
        bits|=5<<n
        raw.extend(bits.to_bytes((n+10)//8,'little'))
        for start in range(0,len(raw),255):
            block=raw[start:start+255]
            data.append(len(block));data.extend(block)
        data.append(0)
    path.write_bytes(data+b';')


def animation_inputs(work, recipe):
    fixture=recipe['caller_animation']
    colors=fixture['palette']
    for mode in ('finite','forever','once','still'):
        loop={'finite':2,'forever':0}.get(mode)
        frames=fixture['playback'] if mode!='still' else [{'index':2}]
        write_gif(work/(mode+'.gif'),(72,52),frames,colors,loop)
    write_gif(work/'composite.gif',(8,8),fixture['composite'],colors,2)
    for ticks in (120,150,180,210,240):
        inputs=[dict(frame,rect=[n*ticks//120 for n in frame['rect']]) if 'rect' in frame
                else frame for frame in fixture['patches']]
        write_gif(work/f'patches-{ticks}.gif',(72*ticks//120,52*ticks//120),inputs,colors)
    write_gif(work/'viewer.gif',(280,190),fixture['playback'],colors,0)
    write_gif(work/'metadata.gif',(8,8),fixture['metadata'],colors)
    write_gif(work/'long.gif',(8,8),[dict(delay=i%4,disposal=1,index=i%3+1) for i in range(100)],colors,0)
    (work/'truncated.gif').write_bytes((work/'composite.gif').read_bytes()[:-3])
    damaged=bytearray((work/'composite.gif').read_bytes())
    damaged[6:10]=bytes([255])*4
    (work/'excessive.gif').write_bytes(damaged)


def verify_decoder(work, recipe, app, record):
    fixture=recipe['caller_animation']
    reports={}
    for name in ('finite','once','forever','composite','metadata','still','long','truncated','excessive'):
        row=app.query('decode '+str(work/(name+'.gif')),'decoded')
        reports[name]=row
        if name in ('truncated','excessive'):
            assert not row['readable'],(name,row)
            continue
        assert row['readable'] and row['independent'] and row['bounded'],(name,row)
        if name=='still':
            assert row['count']==1 and row['samples']==3
        elif name=='long':
            assert row['count']==100
        else:
            specs=fixture.get(name,fixture['playback'])
            assert row['count']==len(specs) and row['samples']==4,(name,row)
            assert row['delays']==[s.get('delay',0)/100 for s in specs],(name,row)
            assert row['loops']=={'forever':0,'finite':2,'composite':2}.get(name,1),(name,row)

    # Ground truth in logical pixels, independent of either the LZW stream or
    # the compositor. Check every sample and alpha after every disposal.
    red,blue,green=[bytes(c+[255]) for c in fixture['palette'][1:]]
    clear=bytes(4)
    bases=[[red]*64 for _ in range(4)]
    for y in range(2,8):
        for x in range(1,5):
            if (x+y)%2:bases[1][8*y+x]=blue
    for y in range(1,5):
        for x in range(2,6):
            bases[2][8*y+x]=green
            bases[3][8*y+x]=clear
    for y in range(5):
        for x in range(6,8):bases[3][8*y+x]=bytes([232,211,42,255])
    tests={'composite':bases,'metadata':[[blue if 2<=x<6 and 1<=y<3 else clear for y in range(8) for x in range(8)],[green]*64]}
    facts=[]
    for kind,frames in tests.items():
        for i,pixels in enumerate(frames):
            expected=b''.join(pixels)
            observed=(work/f'{kind}.gif-{i}.raw').read_bytes()
            assert observed==expected,(kind,i,len(observed))
            facts.append(dict(fixture=kind,frame=i,sha256=sha256(observed).hexdigest(),differing_bytes=0))
    record('animated_bitmap',None,properties=reports,compositing=facts)


def verify_playback(app, seat, work, controls, tag, ticks, win, capture, record, recipe):
    fixture=recipe['caller_animation']
    palette=[tuple(v) for v in fixture['palette'][1:]]
    assert controls['stockDefaults']['animates']
    def load(name,playing=True):
        app.send(f'movie {work}/{name}.gif {int(playing)} {int(name.startswith("patches-"))}')
        info=app.state()['controls'][0]
        assert info['animates']==playing and info['imageSize']==[72,52] and info['axImageRole'],info
        return info

    info=load('forever',False);window=win();area=seat.rect(window,info)
    serial=0
    def shot(label):
        nonlocal serial
        serial+=1
        start=time.monotonic()
        name=f'animation-{label}-{serial}-{tag}'
        delivered=[]
        screenshot=seat.capture(name+'-screen',on_frame=lambda:delivered.append(time.monotonic()))
        bounds=seat.crop(screenshot,area)
        color=bounds.getpixel((bounds.width//2,bounds.height//2))
        return dict(time=delivered[0],label=name,rgb=color,latency=delivered[0]-start),screenshot

    def observed(label,expected=None):
        info,_=shot(label)
        if expected is not None:assert tuple(info['rgb'])==palette[expected],(tag,expected,info)
        return info

    def watch(name,n,expected_indices,registered=False):
        start=time.monotonic();changes=[];previous=None
        while time.monotonic()-start<9 and len(changes)<n:
            item,full=shot(name)
            rgb=item['rgb']
            if rgb not in palette:
                raise AssertionError((tag,'unexpected frame color',item,area))
            index=palette.index(rgb)
            if index==previous:
                (work/(item['label']+'-screen.png')).unlink()
                continue
            item['frame']=index
            if registered and not any(row['frame']==index for row in changes):
                declaration=fixture['observations'][index]
                capture(full,item['label'],declaration['id']+'-'+tag,ticks,info,window)
            changes.append(item);previous=index
        assert [item['frame'] for item in changes]==expected_indices,(name,tag,changes)
        return changes

    time.sleep(.15);paused=observed('paused',0)
    time.sleep(.44);observed('pause-hold',0)
    for index in [2,1,0]:
        app.send(f'seek {index}')
        time.sleep(.12);observed(f'manual-{index}',index)
    # Four project-authored composited frames. The caller provides native
    # imagery at each density and declares the same logical dimensions.
    load('patches-'+str(ticks),False)
    for j,observation in enumerate(fixture['observations'][3:]):
        app.send('seek '+str(j));time.sleep(.12)
        row,frame=shot('composited')
        capture(frame,row['label'],observation['id']+'-'+tag,ticks,info,window)
    load('forever',False)
    app.send('play 1')
    live=watch('live',7,[0,1,2,0,1,2,0],True)
    # Sampling brackets a transition by one capture. Verify two full passes
    # and each distinct delay between adjacent observed changes.
    elapsed=[b['time']-a['time'] for a,b in zip(live[1:],live[2:])]
    seconds=[fixture['playback'][a['frame']]['delay']/100 for a in live[1:-1]]
    assert all(abs(a-b)<.25 for a,b in zip(elapsed,seconds)),(tag,elapsed,seconds)
    assert abs(live[-1]['time']-live[3]['time']-sum(s['delay'] for s in fixture['playback'])/100)<.32
    app.send('play 0');time.sleep(.1)
    stopped=observed('stopped')
    time.sleep(.77);assert observed('held')['rgb']==stopped['rgb']
    app.send('play 1')
    watch('resumed',2,[palette.index(stopped['rgb']),(palette.index(stopped['rgb'])+1)%3])
    app.send('hidden 1');time.sleep(.85)
    blank=observed('hidden');assert blank['rgb'] not in palette
    app.send('hidden 0');time.sleep(.1)
    visible=observed('shown');assert visible['rgb'] in palette
    app.send('detach');time.sleep(.85);assert observed('removed')['rgb']==blank['rgb']
    app.send('attach');time.sleep(.12);assert observed('reattached')['rgb'] in palette
    app.send('resize 88 68')
    grown=app.state()['controls'][0];assert [grown['w'],grown['h']]==[88,68]
    time.sleep(.13);assert observed('resized')['rgb'] in palette
    app.send('resize 72 52')
    load('finite')
    finite=watch('finite',6,[0,1,2,0,1,2])
    time.sleep(.98);observed('finite-end',2)
    app.send('play 0');app.send('play 1');time.sleep(.09);observed('restarted',0)
    load('once');single=watch('single',3,[0,1,2])
    time.sleep(.94);observed('single-end',2)
    load('forever');time.sleep(.08);app.send('image 1')
    time.sleep(.78);static=observed('replaced')
    assert list(static['rgb'])==MAGENTA,static
    assert not app.state()['actions']
    lifetime=app.query('lifetime '+str(work/'forever.gif'),'lifetime',timeout=8)
    assert lifetime['owners']==1,lifetime
    record('animated_playback',tag,live=live,durations=elapsed,pause=paused,finite=finite,once=single,
           infinite=True,manual_seeking=True,hidden=blank,offscreen=True,resumed=visible,resize=True,
           replacement=static,lifetime=lifetime,no_spurious_actions=True)


def review_movie(seat,work,scales,record,env,runtime,modifier,recipe):
    """Invoke the same Review application included with this installed runtime."""
    movie=work/'viewer.gif'
    exe=Path(runtime['stage'])/'Applications/Review.app/Review'
    colors=[tuple(c) for c in recipe['caller_animation']['palette'][1:]]
    with (work/'viewer-movie.log').open('w') as log:
        proc=subprocess.Popen([str(exe),'-GSFilePath',str(movie),'-NSUseRunningCopy','NO'],cwd=work,env=env,stdout=log,stderr=log)
        try:
            def window():
                return wait_until(lambda:next((w for w in seat.command('windows') if w['pid']==proc.pid and movie.name in w['title'] and w.get('visible')),None),12)
            seat.scale(120);seat.keep_visible(window())
            assert Path(f'/proc/{proc.pid}/exe').resolve()==exe.resolve()
            lib=Path(runtime['stage'])/'native-ui/libgnustep-gui.so.0'
            assert str(lib) in Path(f'/proc/{proc.pid}/maps').read_text()
            for tag,ticks in scales:
                seat.scale(ticks);seat.keep_visible(window())
                seat.wait_native_backing(window,ticks,timeout=12)
                w=window()
                seat.pointer(w['x']+w['frame_width']-11,w['y']+7)
                frames=[]
                for i in range(26):
                    label=f'real-viewer-movie-{tag}-{i}'
                    image=seat.capture(label)
                    region=seat.crop(image,(w['x'],w['y'],w['frame_width'],w['frame_height']))
                    color=region.getpixel((region.width//2,region.height//2))
                    assert color in colors,(tag,color,label)
                    if not frames or color!=tuple(frames[-1]['color']):
                        frames.append(dict(color=color,index=colors.index(color),capture=label+'.png'))
                    else:(work/(label+'.png')).unlink()
                    if len(frames)>=4:break
                    time.sleep(.04)
                sequence=[x['index'] for x in frames]
                assert len(sequence)==4 and all((a+1)%3==b for a,b in zip(sequence,sequence[1:])),(tag,frames)
                record('real_animated_image_viewer',tag,application='Review',sha256=sha256(exe.read_bytes()).hexdigest(),
                       gui=sha256(lib.read_bytes()).hexdigest(),frames=frames)
        finally:
            if proc.poll() is None:
                seat.shortcut(modifier,16)
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate();proc.wait(timeout=5)
            assert proc.poll() is not None


def review(root, work):
    seat = Seat(root,work)
    env = wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime = json.loads((root/'runtime-install.json').read_text())
    runtime['tiger_binary_sha256'] = sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe = json.loads((work/'recipe.json').read_text())
    animation_inputs(work,recipe)
    cases = {c['id']:c for c in recipe['cases']}
    records = []; app = reader = None

    def theme(value=None):
        result = json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and result.get('theme')!=value:raise RuntimeError(f'Cannot select {value}')
        return result

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation, tag, status='passed', **evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save(); print(f'{tag} {operation}: {status}',flush=True)

    original = theme(); original_scale = seat.head()['scale']
    ax=Accessibility(env);reader=ax.screen_reader_enabled()
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale,'screen_reader':reader})+'\n')
    try:
        theme('tiger');seat.scale(120)
        ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'image-well')
        app.send('full-keyboard')
        verify_decoder(work,recipe,app,record)

        def win():return wait_until(lambda:seat.window('Image Well Qualification GNUstep'),10)
        def paper(color):app.send('paper '+' '.join(map(str,color)))

        def slot(index, spec):
            values=[spec[k] for k in ('style','width','height','editable','enabled','highlighted','allows','graphite','image','alignment','scaling')]
            values.append(spec.get('flipped',False))
            values.append(spec.get('windowY',0))
            app.send('slot '+str(index)+' '+' '.join(str(int(v)) for v in values))

        def config(style=2, width=72, height=52, editable=True, enabled=True, highlighted=False,
                   allows=True, graphite=False, image=0, alignment=0, scaling=0, background=(237,237,237), index=0,flipped=False):
            spec=dict(style=style,width=width,height=height,editable=editable,enabled=enabled,highlighted=highlighted,
                      allows=allows,graphite=graphite,image=image,alignment=alignment,scaling=scaling,background=background,flipped=flipped)
            app.send('active');app.send('focus-entry');app.send('clear');paper(background);slot(index,spec)
            return app.state()['controls'][index]

        def check(info, ref, focused=False):
            for key in ('style','enabled','editable','allows','highlighted','alignment','scaling'):
                assert info[key]==ref[key],(key,info,ref)
            assert [info['w'],info['h']]==[ref['width'],ref['height']],(info,ref)
            assert bool(info['flipped'])==ref['flipped'],info
            if ref['style']==1:assert info['windowY']%4==ref['windowY']%4,(info,ref)
            assert bool(info['focused'])==focused and not info['hidden'],info
            assert bool(info['hasImage'])==bool(ref['image']),info

        def configure(ref):
            app.send('active');app.send('focus-entry');app.send('clear');paper(ref['background']);slot(0,ref)
            info=app.state()['controls'][0];check(info,ref);return info

        def focus():
            app.send('focus-entry');assert app.state()['first']=='entry'
            seat.key(15)
            return wait_until(lambda: (r if (r:=app.state()['controls'][0])['focused'] else None),5)

        def point(info,rx=.5,ry=.5):
            x,y,w,h=seat.rect(win(),info);return x+w*rx,y+h*ry

        def click(info,button=272):
            seat.pointer(*point(info));time.sleep(.04);seat.mouse(button);time.sleep(.09)

        def state():return app.state(timeout=8)
        def reset():app.send('reset-actions');assert not state()['actions']

        def expect(image, actions):
            result=state();info=result['controls'][0]
            assert bool(info['hasImage'])==bool(image),result
            if image:
                assert info['imageSize']==list(IMAGE_SIZE[image]),result
                if image in (1,2,3):assert info['sample']==(GREEN if image==3 else MAGENTA),result
            assert len(result['actions'])==actions,result
            return result

        def away():
            window=win();seat.pointer(window['x']+window['frame_width']-10,window['y']+8)

        def capture(frame, label, stem, ticks, info, window, focused=False):
            x,y,w,h=seat.rect(window,info);pad=4 if focused else 0
            rect=(x-pad,y-pad,w+2*pad,h+2*pad)
            backing=seat.rect(window,{'x':info['x']-pad,'y':175,'w':rect[2],'h':rect[3]})
            crop,meta=rgb_layer_capture(frame,rect,ticks,backing,window,bottom_origin=not info['flipped'])
            crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=window,capture=label)
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            return crop

        def drag(info, name, accept, mode=0, mask=1, leave=False):
            app.send(f'source {mode} {mask}'); source=state()['source']
            source_point=point(dict(zip(('x','y','w','h'),source)))
            target=point(info);outside=point(info,1.3,1.3)
            rect=seat.rect(win(),info)
            strip=rect[0],rect[1],6,rect[3]
            baseline=seat.crop(seat.capture(name+'-before'),strip).tobytes()
            should_highlight=info['style']==2 and info['editable'] and mode!=1 and bool(mask&5)
            seat.pointer(*source_point);time.sleep(.06);seat.mouse(272,True)
            try:
                # Start the native drag before entering the destination.
                seat.pointer(source_point[0]-20,source_point[1]-12);time.sleep(.22)
                seat.pointer(*target);time.sleep(.3)
                entered=seat.crop(seat.capture(name+'-entered'),strip).tobytes()
                assert (entered!=baseline)==should_highlight,(name,'drop-highlight')
                if leave:
                    seat.pointer(*outside);time.sleep(.25)
                    exited=seat.crop(seat.capture(name+'-exited'),strip).tobytes()
                    assert exited==baseline,(name,'drop-highlight-exit')
                    if accept:seat.pointer(*target);time.sleep(.25);seat.capture(name+'-reentered')
            finally:seat.mouse(272,False)
            time.sleep(.4);result=state()
            assert not result['controls'][0]['highlighted'],result
            if accept:assert result['controls'][0]['imageSize']==list(IMAGE_SIZE[3]) and result['controls'][0]['sample']==GREEN,result
            return result

        def menus(before, windows):
            # A tooltip is a small transient surface too. Wait for the actual
            # context menu, whose title and item occupy separate rows.
            return [menu for menu in seat.menu_surfaces(before,windows) if menu['height']>=24]

        def menu_before():return seat.command('popups'),{w['id'] for w in seat.command('windows') if w.get('visible')}

        def open_context(info,label,select=False):
            away();time.sleep(.15);before,windows=menu_before();seat.pointer(*point(info));seat.mouse(273,True)
            try:
                menu=wait_until(lambda:next(iter(menus(before,windows)),None),8)
                seat.capture(label)
                if select:seat.pointer(menu['x']+menu['width']/2,menu['y']+3*menu['height']/4)
                else:away()
                time.sleep(.15)
            finally:seat.mouse(273,False)
            if menus(before,windows):seat.key(1)
            wait_until(lambda:not menus(before,windows),8)

        def check_accessibility(tag):
            info=config(image=1);reset();assert info['axImageRole'] and info['axTitle']=='Qualification picture',info
            assert info['axTitleAttribute'] and not info['axTitleSettable'] and not info['axHasValue'] and not info['axValueSettable'] and not info['axActions'],info
            node=wait_until(lambda:next(((s,p) for s,p,n,r in ax.nodes(app.proc.pid)
                                        if n=='Qualification picture' and r=='image'),None),8)
            service,path=node
            def call(interface,method,sig=None,args=()):
                return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(sig,args) if sig else None)
            accessible='org.a11y.atspi.Accessible';action='org.a11y.atspi.Action';component='org.a11y.atspi.Component';image='org.a11y.atspi.Image'
            interfaces,=call(accessible,'GetInterfaces')
            assert image in interfaces and component in interfaces and 'org.a11y.atspi.Value' not in interfaces,interfaces
            assert not call(action,'GetActions')[0]
            extents,=call(image,'GetImageExtents','(u)',(0,))
            assert list(extents[2:])==[72,52],extents
            assert list(call(image,'GetImagePosition','(u)',(0,)))==list(extents[:2]),extents
            assert list(call(image,'GetImageSize'))==[72,52],extents
            properties,=call('org.freedesktop.DBus.Properties','GetAll','(s)',(image,))
            assert properties['ImageDescription']=='Qualification picture' and properties['ImageLocale'],properties
            assert call(component,'GrabFocus')[0] and state()['controls'][0]['focused']
            states,=call(accessible,'GetState');assert states[0]&(1<<12),states
            app.send('image 2');wait_until(lambda:ax.property(service,path,'Name')=='Large qualification picture')
            app.send('menu');with_menu=state()['controls'][0]
            assert with_menu['axShowMenu'] and len(with_menu['axActions'])==1,with_menu
            actions,=call(action,'GetActions');assert [a[0] for a in actions]==['show menu'],actions
            before,windows=menu_before();assert call(action,'DoAction','(i)',(0,))[0]
            wait_until(lambda:menus(before,windows));seat.capture('ax-menu-'+tag);seat.key(1)
            wait_until(lambda:not menus(before,windows));assert not state()['menuActions']
            before,windows=menu_before();assert call(action,'DoAction','(i)',(0,))[0]
            menu=wait_until(lambda:next(iter(menus(before,windows)),None),8)
            seat.pointer(menu['x']+menu['width']/2,menu['y']+3*menu['height']/4)
            time.sleep(.12);seat.mouse(272)
            wait_until(lambda:not menus(before,windows));assert state()['menuActions']==1
            app.send('focus-entry');app.send('enabled 0');info=state()['controls'][0]
            assert not info['focusable'] and not call(component,'GrabFocus')[0],info
            disabled,=call(accessible,'GetState');assert not disabled[0]&(1<<8),disabled
            record('image_accessibility',tag,role=info['axRole'],interfaces=interfaces,extents=extents,actions=actions,
                   image_properties=properties,focused_state=states,disabled_state=disabled,menu_cancel=True,menu_action=True)

        for tag,ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:continue
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))

            config(style=0,editable=False);away();reset()
            verify_playback(app,seat,work,state(),tag,ticks,win,capture,record,recipe)
            sizes={}
            stock=state()['stockDefaults']
            expected=recipe['stock_defaults']
            assert all(stock[k]==v for k,v in expected.items()),(stock,expected)
            for style in range(5):
                info=config(style=style,image=1)
                assert info['natural']==list(MINIMUM[style]),info
                l,b,r,t=INSETS[style]
                assert info['drawing']==[l,b,72-l-r,52-b-t] and info['imageBounds']==[0,0,72,52],info
                assert bool(info['opaque'])==(style in (3,4)),info
                app.send('natural');actual=state()['controls'][0]
                assert [actual['w'],actual['h']]==list(MINIMUM[style]),actual
                sizes[str(style)]=actual['natural']
            record('natural_geometry',tag,minimum_sizes=sizes,stock_defaults=stock)

            info=config();reset();click(info);first=expect(0,0)['controls'][0];assert first['focused'],first
            click(first);assert expect(0,0)['controls'][0]['focused']
            seat.capture('ordinary-first-click-'+tag)
            seat.key(15);assert state()['first']=='next'
            focused=focus();away();area=seat.rect(win(),focused)
            def focus_pixels(name):return seat.crop(seat.capture(name+'-'+tag),area,4).tobytes()
            active_pixels=focus_pixels('focus-active')
            app.send('allows 0');state();assert focus_pixels('focus-clipboard-disabled')!=active_pixels
            app.send('allows 1');state();assert focus_pixels('focus-clipboard-restored')==active_pixels
            app.send('show-inactive');other=wait_until(lambda:seat.window('Image Well Inactive'))
            # Position the auxiliary fixture outside its owning window and
            # away from the desktop's other applications after a density change.
            main=win();head=seat.head();left=head.get('work_x',head['x']);top=head.get('work_y',head['y'])
            right=left+head.get('work_width',head['width']);bottom=top+head.get('work_height',head['height'])
            ox=main['x']+main['frame_width']+24
            if ox+other['frame_width']>right:ox=main['x']-other['frame_width']-24
            oy=max(top,min(main['y']+24,bottom-other['frame_height']))
            assert ox>=left and ox+other['frame_width']<=right,(main,other,head)
            seat.yes(f"move {other['id']} {ox} {oy}")
            other=wait_until(lambda:row if (row:=seat.window('Image Well Inactive')) and row['x']==ox and row['y']==oy and row['presented'] else None,8)
            seat.wait_native_backing(lambda:seat.window('Image Well Inactive'),ticks,timeout=8)
            seat.capture('focus-inactive-target-'+tag)
            seat.pointer(other['x']+other['frame_width']/2,other['y']+other['frame_height']-12);time.sleep(.12);seat.mouse(272)
            wait_until(lambda:not state()['active']);assert focus_pixels('inactive')!=active_pixels
            window=win();seat.pointer(window['x']+window['frame_width']/2,window['y']+8);seat.mouse(272)
            wait_until(lambda:state()['active']);app.send('active');state();away();assert focus_pixels('reactivated')==active_pixels
            # Shrinking a focused view must erase the old exterior ring and
            # image area. Hiding it must expose the original complete paper.
            app.send('resize 51 37');resized=state()['controls'][0];assert [resized['w'],resized['h']]==[51,37]
            frame=seat.capture('focus-resized-'+tag);x,y,w,h=area
            exposed=seat.crop(frame,(x+60,y-3,14,h+6));paper_pixel=exposed.getpixel((0,0))
            assert all(px==paper_pixel for px in exposed.getdata()),(tag,'stale resize damage')
            app.send('hidden 1');state();hidden=seat.crop(seat.capture('focus-hidden-'+tag),area,4)
            assert all(px==paper_pixel for px in hidden.getdata()),(tag,'stale hide damage')
            info=config(editable=False,image=1);click(info);assert not expect(1,0)['controls'][0]['focused']
            info=config(enabled=False,image=1);click(info);assert not expect(1,0)['controls'][0]['focused']
            record('pointer_focus',tag,first_click=True,repeated_click=True,tab=True,inactive=True,disabled=True,
                   noneditable=True,clipboard_focus_guard=True,resize_damage=True,hide_damage=True)

            info=config(image=1);focus();reset();modifier,attempts=resolve_command_modifier(seat,app)
            app.send('clipboard 0');assert expect(1,0)['controls'][0]['validation']==[True,True,False,True]
            seat.shortcut(modifier,46);s=expect(1,0);assert s['clipboardImage'] and s['clipboardSize']==[23,17],s
            seat.shortcut(modifier,45);s=expect(0,1);assert s['clipboardSize']==[23,17],s
            seat.shortcut(modifier,47);expect(1,2);seat.key(14);expect(0,3)
            seat.key(111);expect(0,3);app.send('clipboard 0');s=state()
            assert not s['clipboardImage'] and not s['controls'][0]['validation'][2],s
            seat.shortcut(modifier,47);expect(0,3)
            app.send('clipboard 2');s=state();assert s['clipboardSize']==[103,67],s
            seat.shortcut(modifier,47);expect(2,4);seat.key(111);expect(0,5)
            app.send('clipboard-file');assert state()['controls'][0]['validation'][2]
            seat.shortcut(modifier,47);assert expect(3,6)['controls'][0]['axTitle']=='image-well-caller'
            app.send('clipboard 1');app.send('image 1');expect(1,6)
            info=config(editable=False,image=1);reset();app.send('clipboard 0');app.send('invoke copy');s=expect(1,0)
            assert s['clipboardSize']==[23,17] and s['controls'][0]['validation']==[True,False,False,False],s
            for command in ('cut','delete','paste'):app.send('invoke '+command);expect(1,0)
            info=config(image=1,allows=False);reset();assert not state()['controls'][0]['respondsCopy']
            for command in ('copy','cut','delete','paste'):app.send('invoke '+command);expect(1,0)
            info=config(enabled=False,image=1);reset()
            app.send('invoke cut');expect(0,1)
            app.send('invoke paste');expect(1,2)
            app.send('invoke delete');expect(0,3)
            record('clipboard_keyboard',tag,modifier=modifier,modifier_attempts=attempts,editable_actions=6,
                   noneditable_copy=True,allow_guard=True,invalid_paste=True,file_paste=True,disabled_direct_commands=True)

            info=config();reset();result=drag(info,'drop-valid-'+tag,True,leave=True)
            assert len(result['actions'])==1,result;expect(3,1)
            info=config();reset();drag(info,'drop-cancel-'+tag,False,leave=True);expect(0,0)
            info=config();reset();drag(info,'drop-invalid-'+tag,False,mode=1);expect(0,0)
            info=config(editable=False);reset();drag(info,'drop-noneditable-'+tag,False);expect(0,0)
            info=config();reset();drag(info,'drop-move-only-'+tag,False,mask=16);expect(0,0)
            info=config(allows=False);reset();result=drag(info,'drop-copy-without-clipboard-'+tag,True);expect(3,1)
            info=config(enabled=False);reset();drag(info,'drop-disabled-editable-'+tag,True);expect(3,1)
            info=config();reset();drag(info,'drop-file-'+tag,True,mode=2);assert expect(3,1)['controls'][0]['axTitle']=='image-well-caller'
            info=config(style=1);reset();drag(info,'drop-photo-'+tag,True);expect(3,1)
            record('drag_drop',tag,copy=True,leave_reentry=True,cancel=True,invalid=True,noneditable=True,move_only=True,
                   allow_guard=True,disabled_editable=True,file_drop=True,gray_hover=True,photo_no_hover=True)

            info=config(image=1);reset();before,windows=menu_before();click(info,273)
            assert not menus(before,windows);expect(1,0)
            app.send('menu');assert state()['controls'][0]['axShowMenu']
            open_context(info,'context-open-'+tag);assert not state()['menuActions']
            open_context(info,'context-select-'+tag,select=True);assert state()['menuActions']==1
            record('context_menu',tag,default_absent=True,supplied_menu=True,cancel=True,action=True)
            check_accessibility(tag)

            # Images are supplied by the caller. Every frame/scaling mode and
            # each alignment is exercised without substituting a painted image.
            measurements=[]
            specs=[(style,2,scaling,1 if scaling==2 else 2,True,False) for style,scaling in product(range(5),range(3))]
            specs.extend((2,a,2,code,True,False) for a,code in product(range(9),(1,2)))
            specs.extend((style,8,0,1,False,False) for style in range(5))
            specs.extend((style,6,0,2,True,True) for style in range(5))
            for offset in range(0,len(specs),6):
                batch=specs[offset:offset+6];app.send('focus-entry');app.send('clear');paper((237,237,237))
                for i,(style,alignment,scaling,code,enabled,flipped) in enumerate(batch):
                    slot(i,dict(style=style,width=72,height=52,editable=False,enabled=enabled,highlighted=False,
                                allows=True,graphite=False,image=code,alignment=alignment,scaling=scaling,flipped=flipped))
                controls=state()['controls'];away();time.sleep(.1);label=f'geometry-{offset}-{tag}'
                frame=seat.capture(label+'-screen');window=win()
                for i,(style,alignment,scaling,code,enabled,flipped) in enumerate(batch):
                    area=capture(frame,label,f'{label}-{i}',ticks,controls[i],window)
                    bounds=image_bounds(area);expected=original_image_rect(style,72,52,code,alignment,scaling,flipped)
                    assert bounds, (tag,style,alignment,scaling,expected)
                    x,y,w,h=expected;scale=ticks/120
                    target=[x*scale,y*scale,(x+w)*scale,(y+h)*scale]
                    assert all(abs(a-b)<=2 for a,b in zip(bounds,target)),(tag,style,alignment,scaling,bounds,target)
                    measurements.append(dict(style=style,alignment=alignment,scaling=scaling,code=code,enabled=enabled,flipped=flipped,bounds=bounds,expected=target))
            info=config(image=4,style=2);away();frame=seat.capture('caller-image-'+tag+'-screen')
            crop=capture(frame,'caller-image-'+tag,'caller-image-'+tag,ticks,info,win())
            palette=set(crop.getdata());assert all(c in palette for c in ((231,42,32),(231,208,32),(21,42,217),(21,208,217))),(tag,len(palette))
            record('user_image_geometry',tag,measurements=measurements,pattern_colors=True)

            # These are separately photographed stock image draws from the
            # original native fixture, using the same generated caller images.
            observations=recipe['image_observations'];observed=[]
            for offset in range(0,len(observations),6):
                batch=observations[offset:offset+6]
                app.send('focus-entry');app.send('clear');paper(batch[0]['reference']['background'])
                for i,case in enumerate(batch):slot(i,case['reference'])
                controls=state()['controls'];window=win();away();time.sleep(.1)
                label=f'original-image-grid-{offset}-{tag}';frame=seat.capture(label+'-screen')
                for i,case in enumerate(batch):
                    ref=case['reference'];check(controls[i],ref)
                    stem=case['id']+'-'+tag;crop=capture(frame,label,stem,ticks,controls[i],window)
                    bounds=image_bounds(crop)
                    x,y,w,h=original_image_rect(ref['style'],ref['width'],ref['height'],ref['image'],ref['alignment'],ref['scaling'],ref['flipped'])
                    scale=ticks/120;expectation=[x*scale,y*scale,(x+w)*scale,(y+h)*scale]
                    assert bounds and all(abs(a-b)<=2 for a,b in zip(bounds,expectation)),(tag,case['id'],bounds,expectation)
                    if ticks==120:assert list(bounds)==ref['original_image_bounds'],(tag,case['id'],bounds,ref['original_image_bounds'])
                    actual=sha256(crop.tobytes()).hexdigest()
                    observed.append(dict(case=case['id'],crop=stem+'-crop.png',native_sha256=actual,
                                         original_1x_match=actual==ref['sha256'] if ticks==120 else None,bounds=bounds))
            matched=ticks!=120 or all(row['original_1x_match'] for row in observed)
            record('original_user_image',tag,status='passed' if matched else 'failed',observations=observed)

            info=config(image=1);focus();away();rect=seat.rect(win(),info)
            before=seat.crop(seat.capture('theme-tiger-'+tag),rect,4).tobytes()
            theme('nextstep');wait_until(lambda:seat.crop(seat.capture('theme-nextstep-'+tag),rect,4).tobytes()!=before,8)
            theme('tiger');wait_until(lambda:seat.crop(seat.capture('theme-return-'+tag),rect,4).tobytes()==before,8)
            assert state()['controls'][0]['identity']==info['identity'];expect(1,0)
            assert state()['controls'][0]['focused'];record('theme_roundtrip',tag,image_preserved=True,focus_preserved=True)

            # Qualify all declaratively registered optical allocations from
            # the native stock views. Each focused view is entered by Tab.
            states=recipe['installed_layer']['states']
            colors=tuple(dict.fromkeys(tuple(cases[s['case']]['reference']['background']) for s in states))
            for color in colors:
                selections=[s for s in states if tuple(cases[s['case']]['reference']['background'])==color and not cases[s['case']]['reference']['focused']]
                for offset in range(0,len(selections),6):
                    batch=selections[offset:offset+6];app.send('focus-entry');app.send('clear');paper(color)
                    for i,s in enumerate(batch):slot(i,cases[s['case']]['reference'])
                    controls=state()['controls'];window=win();away();time.sleep(.1)
                    label=f'grid-{color[0]}-{color[1]}-{offset}-{tag}';frame=seat.capture(label+'-screen')
                    for i,s in enumerate(batch):
                        check(controls[i],cases[s['case']]['reference'])
                        capture(frame,label,s['id']+'-'+tag,ticks,controls[i],window)
            for state_row in (s for s in states if cases[s['case']]['reference']['focused']):
                ref=cases[state_row['case']]['reference'];configure(ref);info=focus();check(info,ref,True)
                away();time.sleep(.1);stem=state_row['id']+'-'+tag
                capture(seat.capture(stem+'-screen'),stem,stem,ticks,info,win(),True)
                app.send('focus-entry');assert not state()['controls'][0]['focused']

        restoration=app.query('restore','restored')
        assert restoration['clipboardRestored'] and restoration['keyboardRestored'],restoration
        record('fixture_state_restored',None,**restoration)
        app.close();app=None
        scales=[(t,s) for t,s in SCALES if t in recipe['qualification']['scale_cases']]
        review_wallpaper_preview(seat,ax,work,scales,record)
        review_image_viewer(seat,ax,work,scales,record,env,runtime,modifier)
        review_movie(seat,work,scales,record,env,runtime,modifier,recipe)
    except Exception as error:
        record('installed_fixture',None,'failed',error=repr(error));raise
    finally:
        try:
            if app:
                try:
                    restored=app.query('restore','restored')
                    assert restored['clipboardRestored'] and restored['keyboardRestored'],restored
                finally:app.close()
        finally:
            if reader is not None:ax.screen_reader_enabled(reader)
            seat.scale(original_scale);theme(original['theme'])
            (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale'],
                                                          'screen_reader':ax.screen_reader_enabled()})+'\n');save()


def review_wallpaper_preview(seat,ax,work,scales,record):
    """Use the actual Desktop Preferences pane and its stock NSImageCell."""
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def foreground(title):
        w=seat.keep_visible(window(title))
        # The preview opens several real applications. Click the exposed
        # title bar before using an overview tile or an image control.
        if not w.get('focused'):
            # The Terminal can overlap the right title edge after the density
            # round trip. Use the exposed overview paper, then the normal
            # Preferences launcher if another client still covers the pane.
            if title=='System Preferences':
                click(w['x']+.75*w['frame_width'],w['y']+w['frame_height']-58)
            else:
                click(w['x']+w['frame_width']/2,w['y']+w['frame_top']/2)
            time.sleep(.2)
            if not window(title).get('focused'):
                seat.capture('desktop-preferences-activation')
                tile=wait_until(lambda:next((v for v in seat.command('windows') if v.get('visible')
                                and v['title']=='Preferences' and not v['server_decorated']
                                and v['width']==v['height']),None),6)
                seat.pointer(tile['x']+tile['width']/2,tile['y']+tile['height']/2)
                seat.yes('clicks 272 2')
            wait_until(lambda:window(title).get('focused'),8)
        return window(title)
    def pane_image():
        pid=window('Desktop')['pid'];candidate=[]
        for service,path,name,role in ax.nodes(pid):
            if role!='image':continue
            frame,=ax.call(ax.bus,service,path,'org.a11y.atspi.Image','GetImageExtents',ax.GLib.Variant('(u)',(0,)))
            if frame[2]>=90 and frame[3]>=55:candidate.append((frame[2]*frame[3],frame,name))
        return max(candidate,default=None,key=lambda row:row[0])
    def show_all():
        w=foreground('Desktop');hit=wait_until(lambda:ax.find(w['pid'],'Show All'),8)
        service,path,_=hit;box,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,width,height=box;click(x+width/2,seat.head()['height']-bottom-height/2)
        return window('System Preferences')
    started_on_desktop=bool(seat.window('Desktop'))
    if started_on_desktop:show_all()
    overview=foreground('System Preferences')
    # The custom overview tiles are opened by ordinary clicks. Their images
    # need not be represented as accessibility actions.
    hit=wait_until(lambda:ax.find(overview['pid'],'Desktop'),8)
    service,path,_=hit;box,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
    x,bottom,width,height=box
    click(x+width/2,seat.head()['height']-bottom-height/2);window('Desktop')
    try:
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window('Desktop'));seat.wait_native_backing(lambda:window('Desktop'),ticks,timeout=12)
            _,frame,name=wait_until(pane_image,10);x,bottom,w,h=frame;top=seat.head()['height']-bottom-h
            seat.pointer(x+w+8,top+h+8)
            shot=seat.capture('real-desktop-preview-'+tag);crop=seat.crop(shot,(x,top,w,h))
            crop.save(work/('real-desktop-preview-'+tag+'-crop.png'))
            # The existing wallpaper remains the user's image. Its populated
            # region and one-point Photo frame are visible in the real pane.
            assert len(crop.getcolors(crop.width*crop.height))>2,(frame,name)
            click(x+w/2,top+h/2);time.sleep(.15)
            seat.pointer(x+w+8,top+h+8)
            again=seat.crop(seat.capture('real-desktop-preview-clicked-'+tag),(x,top,w,h))
            assert again.tobytes()==crop.tobytes(),(tag,name)
            record('real_application',tag,app='System Preferences / Desktop',image_extent=frame,image_name=name,noneditable_click=True)
    finally:
        if not started_on_desktop and seat.window('Desktop'):show_all()


def review_image_viewer(seat,ax,work,scales,record,env,runtime,modifier):
    """Exercise Review's actual unframed stock image view and zoom popup."""
    from PIL import Image,ImageDraw
    executable=Path(runtime['stage'])/'Applications/Review.app/Review'
    if not executable.is_file():
        for tag,_ in scales:record('real_image_viewer',tag,'absent',reason='Review was unavailable in this preview')
        return
    source=work/'image-well-viewer.png';image=Image.new('RGB',(280,190),(252,211,42));paint=ImageDraw.Draw(image)
    paint.rectangle((0,0,139,94),fill=(187,43,70));paint.rectangle((140,0,279,94),fill=(27,111,194))
    paint.rectangle((0,95,139,189),fill=(41,167,92));paint.rectangle((24,25,100,80),fill=(244,244,244))
    image.save(source)
    with (work/'real-viewer.log').open('w') as log:
        proc=subprocess.Popen([str(executable),'-GSFilePath',str(source),'-NSUseRunningCopy','NO'],cwd=work,env=env,stdout=log,stderr=log)
        def win():return wait_until(lambda:next((w for w in seat.command('windows') if w['pid']==proc.pid and source.name in w['title'] and w.get('visible')),None),12)
        def crop(label):
            w=win();seat.pointer(w['x']+w['frame_width']-10,w['y']+8);time.sleep(.12)
            screen=seat.capture(label);area=seat.crop(screen,(w['x'],w['y'],w['frame_width'],w['frame_height']))
            area.save(work/(label+'-window.png'));return area
        def popup(title):return wait_until(lambda:next(((s,p) for s,p,n,r in ax.nodes(proc.pid) if n==title and r=='combo box'),None),8)
        def image_size():
            s,p=wait_until(lambda:next(((s,p) for s,p,n,r in ax.nodes(proc.pid) if r=='image'),None),8)
            return tuple(ax.call(ax.bus,s,p,'org.a11y.atspi.Image','GetImageSize'))
        def zoom(title,next_title,tag,original_size):
            s,p=popup(title);box,=ax.call(ax.bus,s,p,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
            x,bottom,w,h=box;y=seat.head()['height']-bottom-h
            before=seat.command('popups');windows={w['id'] for w in seat.command('windows') if w.get('visible')}
            seat.pointer(x+w-8,y+h/2);seat.mouse(272,True)
            try:
                menu=wait_until(lambda:next(iter(seat.menu_surfaces(before,windows)),None),8)
                seat.capture(f'real-viewer-menu-{title[:-1]}-{tag}')
                # The stock Aqua pop-up has an eight-point top shadow, a
                # four-point inset and nineteen-point rows. Holding the
                # button allows ordinary selection even when the menu moves
                # upward to fit the visible desktop.
                index=['10%','20%','30%','40%','50%','60%','70%','80%','90%','100%','200%','300%','400%','500%','600%','700%'].index(next_title)
                seat.pointer(menu['x']+menu['width']/2,menu['y']+12+(index+.5)*19);time.sleep(.15)
            finally:seat.mouse(272,False)
            wait_until(lambda:not seat.menu_surfaces(before,windows),8);popup(next_title)
            target=original_size if next_title=='100%' else (560,380)
            wait_until(lambda:image_size()==target,10);time.sleep(.2)
        try:
            seat.scale(120);seat.keep_visible(win())
            paths=sorted({line.split()[-1] for line in Path(f'/proc/{proc.pid}/maps').read_text().splitlines()
                          if '/Tiger.theme/Tiger' in line or '/libgnustep-gui.so' in line})
            expected=Path(runtime['stage'])/'native-ui'
            assert any(p.endswith('/Tiger.theme/Tiger') and sha256(Path(p).read_bytes()).hexdigest()==runtime['tiger_binary_sha256'] for p in paths),paths
            gui_hash=sha256((expected/'libgnustep-gui.so.0.32.0').read_bytes()).hexdigest()
            assert any(Path(p).parent==expected and Path(p).name.startswith('libgnustep-gui.so')
                       and sha256(Path(p).read_bytes()).hexdigest()==gui_hash for p in paths),paths
            for tag,ticks in scales:
                seat.scale(ticks);seat.keep_visible(win());seat.wait_native_backing(win,ticks,timeout=12)
                popup('100%');original_size=image_size();initial=crop('real-viewer-original-'+tag)
                colors=set(initial.getdata());assert all(c in colors for c in ((187,43,70),(27,111,194),(41,167,92),(252,211,42))),(tag,len(colors))
                zoom('100%','200%',tag,original_size);enlarged=crop('real-viewer-zoomed-'+tag);assert enlarged.tobytes()!=initial.tobytes()
                def scroll(amount):
                    w=win();seat.pointer(w['x']+w['frame_width']/2,w['y']+w['frame_height']/2)
                    seat.yes(f'scroll {amount}');time.sleep(.24)
                direction=-1;scroll(direction);scrolled=crop('real-viewer-scrolled-'+tag)
                if scrolled.tobytes()==enlarged.tobytes():
                    direction=1;scroll(direction);scrolled=crop('real-viewer-scrolled-'+tag)
                assert scrolled.tobytes()!=enlarged.tobytes(),(tag,'Review scroll movement')
                scroll(-direction);returned=crop('real-viewer-scroll-return-'+tag)
                assert returned.tobytes()==enlarged.tobytes(),(tag,'Review repaint after reverse scroll')
                zoom('200%','100%',tag,original_size);restored=crop('real-viewer-zoom-return-'+tag)
                assert restored.tobytes()==initial.tobytes(),(tag,'Review repaint at original zoom')
                record('real_image_viewer',tag,application='Review',zoom=['100%','200%','100%'],scroll_restored=True,
                       frame_restored=True,scroll_direction=direction,runtime_gui_sha256=gui_hash)
        finally:
            if proc.poll() is None:
                seat.shortcut(modifier,16)
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate();proc.wait(timeout=5)
            assert proc.poll() is not None


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=('compile','review'))
    parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path)
    parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'image-well-native.m')
    else:review(args.session,args.work)


if __name__=='__main__':main()
