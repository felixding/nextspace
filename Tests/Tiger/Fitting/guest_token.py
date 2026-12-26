"""Exercise the installed stock NSTokenField with real seat and accessibility input."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import time

from PIL import Image, ImageChops
from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_command_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def changed_pixels(first,second):
    """Count locations with at least one changed device color channel."""
    assert first.size==second.size
    red,green,blue=ImageChops.difference(first,second).split()
    delta=ImageChops.lighter(ImageChops.lighter(red,green),blue)
    return delta.width*delta.height-delta.histogram()[0]


def review(root, work):
    seat=Seat(root,work)
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text())
    gui=Path(runtime['stage'])/'native-ui/libgnustep-gui.so.0.32.0'
    runtime['gui_binary_sha256']=sha256(gui.read_bytes()).hexdigest()
    runtime['tiger_binary_sha256']=sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe=json.loads((work/'recipe.json').read_text())
    cases={case['id']:case for case in recipe['cases']}
    rows=[];app=reader=None

    def theme(value=None):
        result=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and result.get('theme')!=value:raise RuntimeError(f'Could not select {value}')
        return result

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':rows,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation,tag,status='passed',**evidence):
        rows.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save();print(f'{tag} {operation}: {status}',flush=True)

    original_theme=theme();original_scale=seat.head()['scale']
    ax=Accessibility(env);reader=ax.screen_reader_enabled()
    (work/'initial.json').write_text(json.dumps({'appearance':original_theme,'scale':original_scale,'screen_reader':reader})+'\n')
    try:
        theme('tiger');seat.scale(120);ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'token-field')
        title='Token Field Qualification GNUstep'
        def win():
            def visible():
                return seat.window(title)
            try:
                return wait_until(visible,8)
            except RuntimeError:
                save()
                raise RuntimeError(f'Cold client did not present {title}, exit={app.proc.poll()}')


        def state(value=None,focused=None,selection=None,field='field',count=None,hovered=None):
            def ready():
                result=app.state();info=result[field]
                return result if ((value is None or info['value']==value) and
                    (focused is None or bool(info['focused'])==focused) and
                    (selection is None or info['selection']==selection) and
                    (count is None or len(info['attachments'])==count) and
                    (hovered is None or info['hovered']==hovered)) else None
            return wait_until(ready,5)

        def configure(**settings):
            values=dict(width=300,height=54,size=0,enabled=True,editable=True,tint=0,style=0,population=0,menus=True)
            values.update(settings)
            # The key-window notification is asynchronous across processes.
            # A showing, inactive client may be behind a different application.
            # Never count a click on its obscured rectangle as an editor click.
            app.send('active')
            wait_until(lambda:win()['focused'] and app.state()['active'])
            names=('width','height','size','enabled','editable','tint','style','population','menus')
            app.send('configure '+' '.join(str(int(values[key])) for key in names))
            info=state(focused=False)['field']
            assert [info['w'],info['h']]==[values['width'],values['height']],info
            assert info['enabled']==values['enabled'] and info['editable']==values['editable']
            return info

        def click(point,button=272):
            seat.pointer(*point);seat.mouse(button);time.sleep(.08)

        def center(info):
            x,y,w,h=seat.rect(win(),info);return x+w/2,y+h/2

        def attachment(info,index=0):
            return info['attachments'][index]

        def tail(info):
            x,y,w,h=seat.rect(win(),info);return x+w-8,y+min(10,h/2)

        def focus_tail(info):
            click(tail(info));return state(focused=True)['field']

        def outside():
            window=win();seat.pointer(window['x']+310,window['y']+148)

        def key_text(text):
            keycodes=dict(zip('abcdefghijklmnopqrstuvwxyz',[30,48,46,32,18,33,34,35,23,36,37,38,50,49,24,25,16,19,31,20,22,47,17,45,21,44]))
            keycodes.update({',':51,';':39,' ':57})
            for char in text:
                if char.isupper():seat.shortcut(42,keycodes[char.lower()])
                else:seat.key(keycodes[char])

        def trace(before,event):
            app.state()
            return [row for row in app.rows[before:] if row.get('event')==event]

        def surfaces():
            return {w['id'] for w in seat.command('windows') if w.get('visible')},seat.command('popups')

        def menu_after(before):
            # The fixture's single-line tooltips share the popup window
            # level. The native two-row menu or completion list is taller.
            return [popup for popup in seat.menu_surfaces(before[1],before[0]) if popup['height']>=28]

        def popup_backing(before,ticks):
            def ready():
                for candidate in menu_after(before):
                    popup=dict(candidate)
                    if 'buffer_width' not in popup:
                        for window in seat.command('windows'):
                            if window['id'] not in before[0] and window.get('visible') and (
                                window['x'],window['y'])==(popup['x'],popup['y']):
                                popup.update(buffer_width=window.get('buffer_width'),buffer_height=window.get('buffer_height'))
                                break
                    scale=ticks/120
                    if all(popup.get('buffer_'+axis) is not None and
                           abs(popup['buffer_'+axis]-popup[axis]*scale)<=1 for axis in ('width','height')):
                        return popup
                return None
            return wait_until(ready,8)

        def popup_layers(stem,ticks,popup,geometry=None):
            rect=[popup[k] for k in ('x','y','width','height')]
            x,y,_,_=seat.native_device_rect(rect,ticks)
            w,h=popup['buffer_width'],popup['buffer_height']
            bounds=(x,y,x+w,y+h)
            images=[('-screen','-crop'),('-substrate','-backdrop'),('-closed','-backdrop-closed')]
            if (work/(stem+'-matched.png')).is_file():images.append(('-matched','-backdrop-matched'))
            for source,suffix in images:
                image=Image.open(work/(stem+source+'.png')).convert('RGB')
                if x<0 or y<0 or bounds[2]>image.width or bounds[3]>image.height:
                    raise ValueError('Native popup framebuffer is clipped')
                crop=image.crop(bounds)
                crop.save(work/(stem+suffix+'.png'));(work/(stem+suffix+'.rgb')).write_bytes(crop.tobytes())
            meta=dict(rect=rect,scale=ticks,pixel_size=[w,h],crop_origin=[x,y],
                      popup=popup,backdrop_device=True,capture=stem)
            if geometry:
                fx,fy,_,_=geometry['frame'];px,py,pw,ph=geometry['panel']
                body=[px-fx,py-fy,pw,ph]
                def aligned(value):return math.floor(value*ticks/120+.5)
                meta.update(geometry=geometry,body=body,body_device=[
                    aligned(body[0]),aligned(body[1]),aligned(body[0]+pw),aligned(body[1]+ph)])
            (work/(stem+'-rect.json')).write_text(json.dumps(meta,indent=2)+'\n')
            return meta

        def completion_capture(stem,geometry):
            # Reveal the retained field without cancelling its preview string,
            # then restore precisely the same window and selection for capture.
            before=app.state()['field'];seat.capture(stem+'-screen')
            try:
                faded=app.query('completion-capture-backdrop','completion-alpha')
                assert faded['available'] and faded['alpha']==0,faded
                time.sleep(.18);seat.capture(stem+'-matched')
            finally:
                restored=app.query('completion-capture-restore','completion-alpha')
                assert restored['available'] and abs(restored['alpha']-.88)<.001,restored
            shown=app.query('completion-geometry','completion-geometry');after=app.state()['field']
            assert all(shown[key]==geometry[key] for key in ('frame','panel','visible','selected')),shown
            assert all(before[key]==after[key] for key in ('raw','selection','value','focused')),after

        def dismiss(before):
            seat.key(1);wait_until(lambda:not menu_after(before),5)
            outside()

        def first_popup_frame(name,before,ticks,started):
            popup=popup_backing(before,ticks)
            ready=time.monotonic()
            frames=[]
            def sample(phase):
                frame=seat.capture(name+'-'+phase,on_frame=lambda:frames.append(time.monotonic()))
                bounds=[popup[k] for k in ('x','y','width','height')]
                x,y,_,_=seat.native_device_rect(bounds,ticks)
                w,h=popup['buffer_width'],popup['buffer_height']
                assert x>=0 and y>=0 and x+w<=frame.width and y+h<=frame.height,popup
                crop=frame.crop((x,y,x+w,y+h))
                crop.save(work/(name+'-'+phase+'-crop.png'))
                return crop
            first=sample('opening')
            time.sleep(.25)
            final=sample('settled')
            assert menu_after(before) and first.size==final.size
            assert final.convert('L').getextrema()[1]-final.convert('L').getextrema()[0]>90,popup
            return dict(popup=popup,backing_ms=round(1000*(ready-started),2),
                        frame_ms=[round(1000*(t-started),2) for t in frames],
                        first_to_final_pixels=changed_pixels(first,final),
                        first_sha256=sha256(first.tobytes()).hexdigest(),
                        settled_sha256=sha256(final.tobytes()).hexdigest(),
                        opening=name+'-opening-crop.png',settled=name+'-settled-crop.png')

        def open_token_menu(substrate=None,**settings):
            info=configure(population=1,**settings)
            token=attachment(info);click(center(token));info=state(selection=[0,1],focused=True)['field']
            token=attachment(info);x,y,w,h=seat.rect(win(),token)
            before=surfaces();seat.pointer(x+w-10,y+h/2)
            if substrate:seat.capture(substrate)
            seat.mouse(272)
            visible=wait_until(lambda:menu_after(before),5)
            return before,visible[0]

        def capture(stem,ticks,info,ref,token=None,adjacent=None):
            window=win()
            if token is None:
                x,y,w,h=seat.rect(window,info)
                bounds=(x-3,y-3,w+6,h+6)
                paper=seat.rect(window,{'x':29,'y':112,'w':w+6,'h':h+6})
                if ref['tint']:
                    wanted=bool(ref.get('caret_height'))
                    def caret_phase():
                        rect=app.state()['field']['caret']
                        if bool(rect[2])!=wanted:return False
                        if wanted:
                            assert list(map(round,rect))==[ref['caret_x']-3,ref['caret_y']-3,1,ref['caret_height']],rect
                        return True
                    wait_until(caret_phase,6)
            else:
                bounds=seat.rect(window,token)
                # The field's own exposed fill has the same vertical phase.
                # At fractional scale its first rows can include the bezel.
                paper=seat.rect(window,{'x':info['x']+info['w']-token['w']-8,
                    'y':token['y'],'w':token['w'],'h':token['h']})
            assert list(map(round,bounds[2:]))==[ref['width']+(6 if token is None else 0),
                ref['height']+(6 if token is None else 0)],(bounds,ref)
            time.sleep(.10)
            def shot():
                frame=seat.capture(stem+'-screen')
                crop,meta=rgb_layer_capture(frame,bounds,ticks,paper,window)
                if token is None and ref['tint']:
                    scale=ticks/120
                    # The exact independent renderer comparison follows. Here
                    # sample only a genuine matching blink interval.
                    inside=crop.crop((round(4*scale),round(4*scale),round((bounds[2]-4)*scale),round((bounds[3]-4)*scale)))
                    if (inside.getextrema()[0][0]<80)!=bool(ref.get('caret_height')):return None
                return crop,meta
            crop,meta=wait_until(shot,6) if token is None and ref['tint'] else shot()
            crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            if adjacent is not None:
                nx,ny,nw,nh=seat.native_device_rect(seat.rect(window,adjacent),ticks,window)
                left,top=meta['crop_origin'];width,height=meta['pixel_size']
                assert ny==top and (nw,nh)==(width,height) and nx-left in (width-1,width),(adjacent,meta)
                meta['right_adjacent_offset']=nx-left
            meta.update(window=window,capture=stem+'-screen')
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')

        seat.keep_visible(win());configure();focus_tail(state()['field'])
        command,modifier_attempts=resolve_command_modifier(seat,app)
        configure()

        for tag,ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:continue
            seat.scale(ticks);seat.keep_visible(win())
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            def check(operation,exercise):
                try:
                    evidence=exercise() or {}
                    record(operation,tag,**evidence)
                except Exception as error:
                    try:seat.capture(operation+'-failed-'+tag)
                    except Exception:pass
                    record(operation,tag,'failed',error=str(error) or 'Native assertion failed')
                    if app.proc.poll() is not None:
                        raise
                    # Every following operation starts with independent configuration.
                    seat.key(1)

            def cold_focus():
                nonlocal app
                # Cold client launch, without configure() or any editor request.
                app.close()
                wait_until(lambda:not seat.window(title),8)
                started=time.monotonic()
                app=Probe(work,[str(work/'probe-native')],env,'cold-token-'+tag)
                seat.keep_visible(win())
                backing=seat.wait_native_backing(win,ticks)
                initial=app.state()
                assert not initial['field']['focused'] and not initial['peer']['focused']
                x,y,w,h=seat.rect(win(),initial['field'])
                clicked=time.monotonic()
                click((x+w-10,y+h/2))
                first=state(focused=True)['field']
                assert first['windowOwnsEditor'] and first['selection']==[0,0],first
                assert win()['focused'] and app.state()['active']
                first_click_ms=round((time.monotonic()-clicked)*1000,2)
                seat.capture('cold-first-click-'+tag)
                key_text('fresh,')
                state(value=['fresh'],count=1,focused=True)

                # Display changes reflow all clients. First place the two
                # windows so each click lands on an exposed surface. Moving a
                # surface never grants its field editor keyboard ownership.
                screen=seat.head()
                left=screen.get('work_x',screen['x'])
                top=screen.get('work_y',screen['y'])
                right=left+screen.get('work_width',screen['width'])
                bottom=top+screen.get('work_height',screen['height'])
                target=wait_until(lambda:seat.window('System Preferences'),8)
                original_origin=(win()['x'],win()['y'])
                layout={}
                def position(window,x,y):
                    x=int(x);y=int(y)
                    if (window['x'],window['y'])!=(x,y):
                        seat.yes(f"move {window['id']} {x} {y}")
                    def settled():
                        mapped=seat.window(window['title'])
                        return mapped if mapped and (mapped['x'],mapped['y'])==(x,y) else None
                    return wait_until(settled)
                try:
                    # Move only the fixture and restore its starting frame.
                    # Only move the fixture. Preferences has an exposed right
                    # title strip even when the terminal overlaps its center.
                    owner=position(win(),left+16,top+min(192,bottom-top-280))
                    seat.wait_native_backing(win,ticks)
                    info=state(value=['fresh'],focused=True,count=1)['field']
                    fx,fy,fw,fh=seat.rect(owner,info)
                    point=(fx+fw-10,fy+fh/2)
                    target=seat.window('System Preferences')
                    if not target or not owner['focused']:raise RuntimeError('Unexpected application switch while placing guest clients')
                    order=[r for r in seat.command('windows') if r.get('visible')]
                    tx,ty=target['x'],target['y']
                    def contains(w,pt):
                        return (w['x']<=pt[0]<w['x']+w['frame_width'] and
                                w['y']<=pt[1]<w['y']+w['frame_height'])
                    assert not contains(target,point),(point,owner,target)
                    # Use the exposed title bar of Preferences and verify that
                    # this ordinary desktop click really leaves our application.
                    higher=order[:next(i for i,w in enumerate(order) if w['id']==target['id'])]
                    title_point=next(((x,ty+11) for x in range(min(right-1,tx+target['frame_width']-28),tx+26,-9)
                        if top<=ty+11<bottom and not any(contains(w,(x,ty+11)) for w in higher)),None)
                    assert title_point,(target,higher)
                    layout=dict(frame=[owner['x'],owner['y']],return_point=point,alternate_point=title_point)
                    seat.capture('focus-before-transfer-'+tag)
                    click(title_point)
                    wait_until(lambda:seat.window('System Preferences')['focused'] and not win()['focused'])
                    wait_until(lambda:not app.state()['active'])
                    seat.capture('focus-away-'+tag)
                    click(point)
                    r=state(focused=True,value=['fresh'],count=1)
                    assert r['active'] and win()['focused'] and r['field']['windowOwnsEditor'],r
                    seat.capture('focus-first-return-'+tag)
                    key_text('test,')
                    state(value=['fresh','test'],count=2,focused=True)
                finally:
                    # Do not proceed to menu checks behind another app.
                    current=win()
                    if not current['focused']:
                        click((current['x']+84,current['y']+11))
                        wait_until(lambda:win()['focused'] and app.state()['active'])
                    position(win(),*original_origin)
                    seat.wait_native_backing(win,ticks)
                return dict(pid=app.proc.pid,first_click_ms=first_click_ms,
                            launch_to_first_click_ms=round((clicked-started)*1000,2),
                            launch_backing=backing,first_click_selection=first['selection'],
                            transfer_points=layout,regained_from=target['title'],typed_after_return=['fresh','test'])
            check('cold_editor_focus',cold_focus)

            def opening_samples():
                info=configure(population=2)
                click(center(attachment(info)))
                current=state(focused=True,selection=[0,1])['field']
                x,y,w,h=seat.rect(win(),attachment(current))
                seat.pointer(x+w-10,y+h/2)
                before=surfaces()
                start=time.monotonic()
                seat.mouse(272)
                try:
                    menu=first_popup_frame('token-transition-'+tag,before,ticks,start)
                finally:
                    dismiss(before)
                assert state(value=['AlphaMenu'],focused=True)['field']['selection']==[0,1]

                info=configure()
                app.send('completion')
                focus_tail(info)
                outside()
                before=surfaces()
                start=time.monotonic()
                key_text('a')
                try:
                    suggestions=first_popup_frame('completion-transition-'+tag,before,ticks,start)
                    panel=app.query('completion-geometry','completion-geometry')
                    assert panel['available'] and panel['rows']==3 and panel['selected']==1,panel
                finally:
                    dismiss(before)
                assert state(focused=True)['field']['raw']=='a'
                return dict(token=menu,completion=suggestions,comparison='observed opening to steady frame')
            check('popup_presentation',opening_samples)

            def client_captions():
                # Two independent allocations with actual delegate titles.
                # No registered title, guessed original or generated glyph
                # raster serves as ground truth for this device repeat check.
                samples=[]
                for size,height in enumerate((17,14,11)):
                    for population,label in enumerate(('Quito 17','Québec 42','München & Co.'),12):
                        images=[]
                        for turn in ('initial','recreated'):
                            info=configure(population=population,size=size,menus=False)
                            assert info['value']==[label] and len(info['attachments'])==1,info
                            token=attachment(info)
                            assert token['h']==height and token['w']==token['natural'][0],token
                            assert token['w']<info['w']-6 and token['w']>34,token
                            outside()
                            stem=f'client-caption-{size}-{population}-{turn}-{tag}'
                            window=win()
                            x,y,w,h=seat.native_device_rect(seat.rect(window,token),ticks,window)
                            time.sleep(.12)
                            rgb=seat.capture(stem+'-desktop').crop((x,y,x+w,y+h))
                            rgb.save(work/(stem+'.png'))
                            images.append(rgb)
                            if turn=='initial':
                                click(center(token))
                                state(value=[label],selection=[0,1],focused=True)
                        a,b=images
                        assert a.size==b.size and a.tobytes()==b.tobytes(),(label,size)
                        s=ticks/120
                        core=a.crop((round(15*s),round(s),w-round(12*s),h-round(s)))
                        ink=sum(max(c)<144 for c in core.getdata())
                        assert ink>=max(5,len(label)),(label,ink)
                        samples.append(dict(label=label,control_size=size,pixels=list(a.size),
                            attachment=token,ink_pixels=ink,repeat_differing_pixels=0,
                            device_sha256=sha256(a.tobytes()).hexdigest(),capture=stem+'.png'))
                assert len(set(x['device_sha256'] for x in samples))==len(samples)
                return dict(samples=samples,comparison='native repeat')
            check('client_captions',client_captions)

            def encoding():
                info=configure(population=6);r=app.query('encoded-values','encoding')
                assert r['copy']==info['value'] and r['decoded']==info['value'] and r['style']==0 and r['delay']==0,r
                assert r['legacy']==dict(cell='NSTokenFieldCell',value=['legacy text'],size=1,font=11,tag=37,
                    placeholder='Archived hint',imports=True,endAction=True,stringDrag=True),r
                return dict(archive=r)
            check('encoding_copy',encoding)

            def natural():
                defaults=app.query('defaults','defaults')
                assert defaults['style']==0 and defaults['delay']==0 and defaults['comma'] and defaults['fontSize']==13,defaults
                sizes=[]
                for size,height,width in ((0,17,51),(1,14,48),(2,11,46)):
                    info=configure(size=size,population=1);token=attachment(info)
                    assert token['natural']==[width,height] and token['baseline']==[0,-3],token
                    sizes.append(token['natural'])
                return dict(defaults=defaults,sizes=sizes)
            check('natural_geometry',natural)

            def ownership():
                info=configure(population=1);first=focus_tail(info)
                assert first['windowOwnsEditor'] and first['editorClass']=='GSTokenTextView',first
                click(center(app.state()['peer']));peer=state(focused=True,field='peer')['peer']
                assert peer['windowOwnsEditor'] and peer['editorIdentity']==first['editorIdentity'],(first,peer)
                click(center(attachment(app.state()['field'])));again=state(focused=True)['field']
                assert again['editorIdentity']==first['editorIdentity'] and again['value']==['@blankMenu']
                app.send('end-editor-reenter');reentered=state(value=['Destination'],focused=True,field='peer',count=1)['peer']
                assert reentered['windowOwnsEditor'] and reentered['editorIdentity']==again['editorIdentity'],reentered
                assert state(value=['@blankMenu'],focused=False)['field']['value']==['@blankMenu']
                info=configure(population=4);click(center(attachment(info)));state(selection=[0,1])
                app.send('paste-write-reenter');state();before=len(app.rows)
                seat.shortcut(command,45)
                cut=state(value=['Destination'],focused=True,field='peer',selection=[0,1],count=1)
                assert cut['field']['value']==info['value'] and trace(before,'write'),cut
                info=configure(population=4);click(center(attachment(info)));state(selection=[0,1])
                app.send('paste-read-reenter');state();before=len(app.rows)
                seat.shortcut(command,47)
                pasted=state(value=['Destination'],focused=True,field='peer',selection=[0,1],count=1)
                assert pasted['field']['value']==info['value'] and trace(before,'read'),pasted
                return dict(editor=again['editorIdentity'],class_name=again['editorClass'],
                            reentrant_destination=reentered['value'],
                            reentrant_cut=cut['field']['value'],reentrant_paste=pasted['field']['value'])
            check('native_editor_ownership',ownership)

            def pointer_selection():
                info=configure(population=4);click(center(attachment(info,1)))
                first=state(focused=True,selection=[1,1])['field']
                click(center(attachment(first,0)));state(selection=[0,1])
                click(tail(first));last=state(focused=True)['field']
                assert last['selection'][1]==0
                seat.capture('pointer-selection-'+tag)
                return dict(first=first['selection'],last=last['selection'])
            check('pointer_selection',pointer_selection)

            def keyboard_selection():
                info=configure(population=4);focus_tail(info);seat.shortcut(command,106);state(selection=[3,0])
                seat.key(105);state(selection=[2,0]);seat.shortcut(42,105)
                selected=state(selection=[1,1])['field'];seat.shortcut(command,30);state(selection=[0,3])
                return dict(selected=selected['selection'])
            check('keyboard_selection',keyboard_selection)

            def deletion_return():
                info=configure(population=4);focus_tail(info);seat.shortcut(command,106);state(selection=[3,0])
                app.send('reject-begin-editing');state();before=len(app.rows);seat.key(14)
                state(value=['AlphaMenu','Beta','Gamma'],selection=[3,0]);assert trace(before,'editing-denied')
                app.send('allow-begin-editing');state()
                seat.key(14);state(value=['AlphaMenu','Beta','Gamma'],selection=[2,1])
                seat.key(14);state(value=['AlphaMenu','Beta'],count=2)
                info=configure();focus_tail(info);before=app.state()['actions'];key_text('alpha')
                state(count=0);seat.key(28);r=state(value=['alpha'],count=1)
                assert r['actions']==before,r
                seat.key(28);wait_until(lambda:app.state()['actions']>before,5)
                return dict(vetoed_delete='unchanged',first_delete='selected',second_delete='removed',return_actions=app.state()['actions']-before)
            check('deletion_and_return',deletion_return)

            def tokenization():
                info=configure();focus_tail(info);before=len(app.rows);key_text('alpha,beta,')
                r=state(value=['alpha','beta'],count=2)
                represented_rows=trace(before,'represented');added=trace(before,'add')
                assert [row['string'] for row in represented_rows][-2:]==['alpha','beta'],represented_rows
                assert [row['index'] for row in added][-2:]==[0,1],added
                app.send('semicolon');state();key_text('gamma;Reject;');state(value=['alpha','beta','gamma'],count=3)
                info=configure();focus_tail(info);before=len(app.rows);key_text('Unmapped,')
                rejected=state(value=['Unmapped,'],count=0)['field']
                assert rejected['raw']=='Unmapped,'
                assert trace(before,'represented')[-1]['string']=='Unmapped' and not trace(before,'add')
                return dict(represented=represented_rows,added=added,nil_object=rejected['raw'])
            check('tokenization_and_delegate',tokenization)

            def represented_objects():
                info=configure();app.send('represented');focus_tail(info);key_text('alpha,')
                r=state(value=[{'label':'alpha','kind':'Qualified'}],count=1)['field']
                assert r['raw']=='\ufffc'
                return dict(objects=r['value'])
            check('represented_objects',represented_objects)

            def styles():
                fresh=app.query('fresh-styles','fresh-styles')
                assert fresh['plainRaw']=='rawOnerawTwo' and fresh['plainValues']==['rawOnerawTwo'],fresh
                assert fresh['mixedRaw']=='rawOnerawTwo\ufffc' and fresh['mixedValues']==['rawOnerawTwo','Beta'],fresh
                ordinary=configure(style=0,population=4);outside()
                default_pixels=seat.crop(seat.capture('default-token-style-'+tag),seat.rect(win(),ordinary)).tobytes()
                rounded=configure(style=2,population=4);outside()
                assert rounded['style']==2 and rounded['value']==ordinary['value'] and len(rounded['attachments'])==3
                rounded_pixels=seat.crop(seat.capture('rounded-token-style-'+tag),seat.rect(win(),rounded)).tobytes()
                assert rounded_pixels==default_pixels
                info=configure();focus_tail(info);key_text('a,');state(value=['a'],count=1)
                info=configure(style=1,population=4);assert not info['attachments'] and '\ufffc' not in info['raw']
                assert info['raw']=='Alpha,Beta,Gamma,' and info['value']==['Alpha,','Beta,','Gamma,'],info
                mixed=configure(style=0,population=5)
                assert len(mixed['attachments'])==1 and mixed['value']==['rawOne,','rawTwo,','Beta'],mixed
                seat.capture('plain-and-rounded-'+tag)
                typed=configure(style=1);focus_tail(typed);before=len(app.rows);key_text(' rawOne ,')
                value=state(value=[' rawOne ,'],count=0)['field'];assert value['raw']==' rawOne ,',value
                events=trace(before,'represented')
                assert [event['string'] for event in events]==['rawOne',' rawOne '],events
                return dict(fresh=fresh,plain=info['raw'],mixed=mixed['raw'],rounded=rounded['raw'],
                            typed=value['raw'],plain_callbacks=events)
            check('plain_and_rounded_style',styles)

            def wrapping():
                blank=configure(width=94,height=22)
                x,y,w,h=seat.rect(win(),blank)
                bands=((x-3,y+h+4,306,28),(x+w+4,y-3,300-w,h+6))
                def guard(image):
                    pixels=[]
                    for band in bands:
                        bx,by,bw,bh=seat.native_device_rect(band,ticks,win())
                        pixels.append(image.crop((bx,by,bx+bw,by+bh)).tobytes())
                    return pixels
                backing=guard(seat.capture('clipped-backing-'+tag))

                def settled(stem):
                    return wait_until(lambda:guard(seat.capture(stem+'-'+tag))==backing,3)
                info=configure(width=300,height=54,population=4);focus_tail(info);app.send('narrow')
                narrow=state(value=info['value'],focused=True)['field']
                assert narrow['w']==94 and len({round(a['y']) for a in narrow['attachments']})>=2,narrow
                seat.capture('wrapped-'+tag)
                app.send('clipped');clipped=state(value=info['value'],focused=True,count=3)['field']
                assert clipped['h']==22 and 0<clipped['clip'][3]<=22,clipped
                settled('clipped-editing')
                click(center(app.state()['peer']))
                idle=state(value=info['value'],focused=False,count=3)['field']
                settled('clipped-idle')
                click(tail(idle));state(focused=True)
                app.send('wide');wide=state(value=info['value'],focused=True)['field']
                assert wide['w']==300 and len({round(a['y']) for a in wide['attachments']})==1,wide
                seat.capture('wide-'+tag)
                return dict(narrow=narrow['attachments'],clipped=clipped['attachments'],
                            clipped_editor=clipped['clip'],outside_clip_pixels=0,wide=wide['attachments'])
            check('wrapping_resize',wrapping)

            def disabled():
                info=configure(population=4,enabled=False,editable=False);click(center(attachment(info)));seat.key(14)
                state(value=info['value'],focused=False)
                info=configure(population=4,enabled=True,editable=False);click(center(attachment(info)))
                seat.key(14);state(value=info['value']);return dict(disabled=True,readonly=True)
            check('disabled_readonly',disabled)

            def menu_action():
                stem='token-menu-'+tag;before,popup=open_token_menu(stem+'-substrate');seat.capture(stem)
                old=len(app.rows)
                seat.pointer(popup['x']+min(40,popup['width']/2),popup['y']+17);seat.mouse(272)
                wait_until(lambda:not menu_after(before),5)
                events=trace(old,'menu-choice')
                assert events and events[-1]['title']=='Inspect Token',events
                return dict(callback=events[-1],popup=popup,capture=stem+'.png',substrate=stem+'-substrate.png')
            check('token_menu_action',menu_action)

            def menu_dismissal():
                before,_=open_token_menu();dismiss(before);r=state(value=['@blankMenu'],focused=True)
                before,_=open_token_menu();dismiss(before);seat.capture('menu-dismissed-'+tag)
                assert r['field']['selection']==[0,1],r
                optics=[]
                try:
                    for paper in ('neutral','colored'):
                        app.send('paper-colored' if paper=='colored' else 'paper-standard')
                        stem='token-menu-optics-'+paper+'-'+tag
                        before,_=open_token_menu(stem+'-substrate',height=22)
                        popup=popup_backing(before,ticks);seat.capture(stem+'-screen')
                        dismiss(before);seat.capture(stem+'-closed')
                        meta=popup_layers(stem,ticks,popup)
                        optics.append(dict(paper=paper,popup=popup,capture=stem+'-screen.png',
                            substrate=stem+'-substrate.png',closed=stem+'-closed.png',layers=meta))
                finally:app.send('paper-standard')
                return dict(selection=r['field']['selection'],optics=optics)
            check('token_menu_dismissal',menu_dismissal)

            def completion(delayed=False,cancel=False):
                info=configure();app.send('completion-delay' if delayed else 'completion')
                focus_tail(info);outside()
                stem=('completion-delay-' if delayed else 'completion-cancel-' if cancel else 'completion-list-')+tag
                seat.capture(stem+'-substrate')
                before=surfaces();old=len(app.rows);start=time.monotonic()
                key_text('a')
                if delayed:
                    assert not menu_after(before)
                popup=wait_until(lambda:menu_after(before),5)
                elapsed=time.monotonic()-start
                geometry=app.query('completion-geometry','completion-geometry')
                assert geometry['available'] and abs(geometry['alpha']-.88)<.001 and geometry['shadow'],geometry
                assert (geometry['rows'],geometry['columns'],geometry['selected'],geometry['vertical_scroller'])==(3,1,1,True),geometry
                assert geometry['row_height']==18 and geometry['spacing']==[3,2],geometry
                assert geometry['first_row']==[0,0,88,18],geometry
                assert geometry['first_cell']==geometry['title_rect']==[1,1,85,16],geometry
                assert geometry['font_points']==13,geometry
                assert geometry['panel'][2:]==[100,56],geometry
                seat.capture(stem)
                if cancel:
                    dismiss(before);r=state()['field'];assert r['raw']=='a' and not r['attachments'],r
                else:
                    seat.key(108);seat.key(28);wait_until(lambda:not menu_after(before),5)
                    r=state(value=['Albatross'],count=1)['field']
                events=trace(old,'completion')
                assert events and events[0]['index']==0 and events[0]['selection']==1,events
                if delayed:assert elapsed>=.30,elapsed
                return dict(callbacks=events,elapsed=elapsed,popup=popup[0],geometry=geometry,
                            capture=stem+'.png',substrate=stem+'-substrate.png')
            def complete_with_tab():
                returned=completion()
                info=configure();app.send('completion');focus_tail(info);before=surfaces();key_text('a')
                wait_until(lambda:menu_after(before),5);seat.key(15);wait_until(lambda:not menu_after(before),5)
                result=state(value=['Alpine'],focused=False,count=1)
                assert result['peer']['focused'],result
                return dict(return_selection=returned,tab_value=result['field']['value'],tab_focus='peer')
            def complete_with_pointer():
                info=configure();app.send('completion');focus_tail(info);outside()
                before=surfaces();key_text('a');wait_until(lambda:menu_after(before),5)
                geometry=app.query('completion-geometry','completion-geometry')
                panel=geometry['panel'];x,y,_,_=seat.rect(win(),dict(zip(('x','y','w','h'),panel)))
                click((x+20,y+8))
                def first_suggestion():
                    observed=app.query('completion-geometry','completion-geometry')
                    return observed if observed.get('selected')==0 else None
                preview=wait_until(first_suggestion,5)
                seat.capture('completion-pointer-preview-'+tag)
                seat.pointer(x+20,y+44);seat.mouse(272);seat.mouse(272)
                wait_until(lambda:not menu_after(before),5)
                final=state(value=['Albatross'])['field']
                return dict(preview=preview,raw=final['raw'],attachment_count=len(final['attachments']))
            def completion_list():
                evidence=complete_with_tab()
                evidence['pointer']=complete_with_pointer()
                info=configure();app.send('completion-nested');focus_tail(info);outside()
                before=surfaces();key_text('a');time.sleep(.45)
                assert not menu_after(before),'Original Tiger cannot display nested completion rows'
                nested=state()['field'];assert nested['raw']=='a' and not nested['attachments'],nested
                evidence['nested_rows_retained_as_input']=True
                info=configure();app.send('completion-long');focus_tail(info);outside()
                stem='completion-long-'+tag;seat.capture(stem+'-substrate');before=surfaces();key_text('a')
                wait_until(lambda:menu_after(before),5);geometry=app.query('completion-geometry','completion-geometry')
                assert geometry['available'] and geometry['rows']==24 and geometry['columns']==1,geometry
                assert geometry['panel'][2:]==[100,362] and geometry['selected']==1,geometry
                seat.capture(stem)
                for _ in range(22):seat.key(108)
                def last_suggestion():
                    observed=app.query('completion-geometry','completion-geometry')
                    return observed if observed.get('selected')==23 and observed['visible'][1]>0 else None
                scrolled=wait_until(last_suggestion,5)
                seat.capture(stem+'-scrolled');seat.key(28);wait_until(lambda:not menu_after(before),5)
                state(value=['Alpha 23'],count=1)
                evidence['scrolling']={'geometry':geometry,'scrolled':scrolled,'accepted':'Alpha 23'}
                optics=[]
                try:
                    for paper in ('neutral','colored'):
                        app.send('paper-colored' if paper=='colored' else 'paper-standard')
                        info=configure(height=22);app.send('completion-optics');focus_tail(info);outside()
                        stem='completion-optics-'+paper+'-'+tag;before=surfaces()
                        key_text('a');seat.capture(stem+'-substrate')
                        popup=popup_backing(before,ticks)
                        geometry=app.query('completion-geometry','completion-geometry')
                        assert geometry['available'] and abs(geometry['alpha']-.88)<.001,geometry
                        completion_capture(stem,geometry);dismiss(before);seat.capture(stem+'-closed')
                        meta=popup_layers(stem,ticks,popup,geometry)
                        optics.append(dict(paper=paper,geometry=geometry,popup=popup,capture=stem+'-screen.png',
                            substrate=stem+'-substrate.png',closed=stem+'-closed.png',layers=meta))
                        # Use repeated qualified caption titles so the long-list
                        # paint and scrolling can be compared independently of
                        # the separate distinct-string behavior replay above.
                        info=configure(height=22);app.send('completion-long-optics');focus_tail(info);outside()
                        stem='completion-long-optics-'+paper+'-'+tag;before=surfaces()
                        key_text('a');seat.capture(stem+'-substrate')
                        popup=popup_backing(before,ticks);geometry=app.query('completion-geometry','completion-geometry')
                        assert geometry['rows']==24 and geometry['selected']==1,geometry
                        completion_capture(stem,geometry)
                        for _ in range(22):seat.key(108)
                        scrolled=wait_until(last_suggestion,5)
                        end='completion-long-scrolled-optics-'+paper+'-'+tag
                        completion_capture(end,scrolled);dismiss(before);seat.capture(stem+'-closed')
                        for suffix in ('-substrate.png','-closed.png'):
                            (work/(end+suffix)).write_bytes((work/(stem+suffix)).read_bytes())
                        for name,measured in ((stem,geometry),(end,scrolled)):
                            meta=popup_layers(name,ticks,popup,measured)
                            optics.append(dict(paper=paper,geometry=measured,popup=popup,capture=name+'-screen.png',
                                substrate=name+'-substrate.png',closed=name+'-closed.png',layers=meta))
                finally:app.send('paper-standard')
                evidence['optics']=optics
                return evidence
            check('completion_list',completion_list)
            def completion_delay():
                evidence=completion(delayed=True)
                info=configure();app.send('completion-disabled');focus_tail(info)
                before=surfaces();old=len(app.rows);key_text('a');time.sleep(.55)
                assert not menu_after(before) and not trace(old,'completion')
                assert state()['field']['raw']=='a'
                return dict(delayed=evidence,negative_delay_disabled=True)
            check('completion_delay',completion_delay)
            def completion_cancel():
                evidence=completion(cancel=True)
                info=configure();app.send('completion');focus_tail(info)
                before=surfaces();key_text('a');wait_until(lambda:menu_after(before),5)
                click(tail(app.state()['peer']));wait_until(lambda:not menu_after(before),5)
                result=state(field='peer',focused=True)
                assert result['field']['value']==['a'],result
                key_text('x,');peer=state(field='peer',value=['x'],count=1)['peer']
                seat.capture('completion-outside-focus-'+tag)
                evidence['outside_focus']=dict(source=result['field']['value'],peer=peer['value'])
                return evidence
            check('completion_cancel',completion_cancel)

            def edit_token():
                info=configure(population=4);app.send('editing')
                point=center(attachment(info,1));seat.pointer(*point);seat.mouse(272);time.sleep(.06);seat.mouse(272)
                r=state(focused=True,count=2)['field'];assert 'Beta' in r['raw'],r
                seat.capture('double-click-token-'+tag);seat.key(28);state(value=info['value'],count=3)
                return dict(raw=r['raw'])
            check('edit_token_double_click',edit_token)

            def clipboard(custom=False,object_values=False,undo=False,coded=False):
                info=configure(population=7 if coded else 6 if object_values else 4)
                if custom:app.send('custom-paste')
                click(center(attachment(info,0)));state(selection=[0,1]);before=len(app.rows)
                seat.shortcut(command,46)
                peer=app.state()['peer'];click(tail(peer));seat.shortcut(command,47)
                value=info['value'][0]
                copied=state(value=[value],field='peer',count=1)['peer']
                if object_values and not custom:
                    # The original default clipboard deserializes its object
                    # archive, so equality is retained across a new identity.
                    assert copied['objectIdentities'][0]!=info['objectIdentities'][0],copied
                    if coded:assert copied['objectClasses'][0]=='TokenQualifiedValue',copied
                if custom:
                    writes=trace(before,'write')
                    assert writes and trace(before,'read'),writes
                    assert writes[0]['defaultString'] is None and writes[0]['defaultArchiveBytes']==0,writes
                    assert 'NSTokenFieldPboardType' not in writes[0]['types'],writes
                if undo:
                    # A paste into an empty peer must be undone by one command.
                    # Undo passes through the same validation as a user deletion.
                    seat.shortcut(command,44)
                    undone=state(value=[],selection=[0,0],field='peer',count=0)['peer']
                    assert not undone['raw'] and not undone['canUndo'],undone
                    click(center(attachment(app.state()['field'],1)));state(selection=[1,1])
                    seat.shortcut(command,45);state(value=[info['value'][0],info['value'][2]],count=2)
                    seat.shortcut(command,44);state(value=info['value'],count=3)
                return dict(value=value,custom=custom,undo=undo,empty_peer_after_paste_undo=undone["value"] if undo else None)
            check('clipboard_undo',lambda:clipboard(undo=True))
            check('represented_clipboard',lambda:dict(dictionary=clipboard(object_values=True),coded=clipboard(object_values=True,coded=True)))
            check('custom_pasteboard',lambda:clipboard(custom=True,object_values=True))

            def drag_between(cross=False):
                info=configure(population=4);click(center(attachment(info)));info=state(selection=[0,1])['field']
                origin=center(attachment(info));dest=tail(app.state()['peer']) if cross else tail(info)
                seat.pointer(*origin);seat.mouse(272,True)
                try:
                    time.sleep(.15)
                    seat.pointer(origin[0]+10,origin[1]);time.sleep(.12)
                    seat.pointer(*dest);time.sleep(.24);seat.capture(('cross-drag-' if cross else 'local-drag-')+tag)
                finally:seat.mouse(272,False)
                if cross:
                    r=state(value=['AlphaMenu'],field='peer',count=1)
                else:r=state(value=['Beta','Gamma','AlphaMenu'],count=3)
                return dict(field=r['field']['value'],peer=r['peer']['value'])
            check('token_drag_move',lambda:drag_between())
            check('token_drag_between_fields',lambda:drag_between(cross=True))

            def editing_popup():
                # Compare two independently opened, fully settled desktop
                # surfaces. Both are guest measurements, never Tiger targets.
                observations=[]
                for turn in range(2):
                    info=configure(population=4)
                    focus_tail(info)
                    before=surfaces()
                    name=f'editor-menu-{turn}-{tag}'
                    seat.pointer(*tail(info))
                    substrate=seat.capture(name+'-backdrop')
                    start=time.monotonic()
                    seat.mouse(273)
                    try:
                        sample=first_popup_frame(name,before,ticks,start)
                        popup=sample['popup']
                        rect=[popup[k] for k in ('x','y','width','height')]
                        x,y,_,_=seat.native_device_rect(rect,ticks)
                        w,h=popup['buffer_width'],popup['buffer_height']
                        with Image.open(work/sample['settled']) as settled:
                            diff=changed_pixels(substrate.crop((x,y,x+w,y+h)),settled)
                            assert diff>w*h//4,(name,diff)
                            sample['visible_over_paper']=diff
                    finally:
                        dismiss(before)
                    assert state(value=info['value'],focused=True)['active']
                    observations.append(sample)
                with Image.open(work/observations[0]['settled']) as a, Image.open(work/observations[1]['settled']) as b:
                    delta=changed_pixels(a,b)
                    assert delta==0,(observations,delta)
                return dict(observations=observations,settled_repeat_pixels=delta,comparison='native repeat')
            check('editing_popup_frames',editing_popup)

            def context():
                info=configure(population=4);focus_tail(info)
                before=surfaces();click(center(attachment(info)),273)
                wait_until(lambda:menu_after(before),5);seat.capture('stock-token-context-'+tag);dismiss(before)
                token_context=state()['field']
                info=configure(population=4);focus_tail(info)
                before=surfaces();click(tail(info),273)
                wait_until(lambda:menu_after(before),5);seat.capture('stock-context-'+tag);dismiss(before)
                app.send('custom-context');state();before=surfaces();old=len(app.rows);click(tail(info),273)
                wait_until(lambda:menu_after(before),5);seat.capture('application-menu-editor-context-'+tag);dismiss(before)
                assert not trace(old,'menu-choice'), 'The original field editor retains its own context menu'
                state(value=info['value'],focused=True)
                before=surfaces();click(tail(info),273);wait_until(lambda:menu_after(before),5);dismiss(before)
                optics=[]
                try:
                    for paper in ('neutral','colored'):
                        app.send('paper-colored' if paper=='colored' else 'paper-standard')
                        info=configure(height=22,population=1);focus_tail(info)
                        before=surfaces();stem='stock-context-optics-'+paper+'-'+tag
                        seat.pointer(*tail(info));seat.capture(stem+'-substrate')
                        seat.mouse(273);wait_until(lambda:menu_after(before),5)
                        seat.capture(stem+'-screen');dismiss(before);seat.capture(stem+'-closed')
                        optics.append(dict(paper=paper,kind='stock',capture=stem+'-screen.png'))
                finally:app.send('paper-standard')
                return dict(stock=True,stock_token_context=token_context,editor_context_retained=True,repeat_dismissed=True,optics=optics)
            check('context_menu',context)

            def tab():
                configure(population=4);app.send('focus-sink');state();seat.key(15);state(focused=True)
                seat.key(15);state(focused=True,field='peer');seat.shortcut(42,15);state(focused=True)
                return dict(modifier_attempts=modifier_attempts)
            check('tab_focus',tab)

            def caret():
                info=configure();focus_tail(info)
                visible=wait_until(lambda:(lambda r:r if r['caret'][2]>0 else None)(app.state()['field']),5)
                assert visible['caret'][2]==1 and visible['caret'][3]>0,visible
                seat.capture('caret-on-'+tag)
                wait_until(lambda:app.state()['field']['caret'][2]==0,5);seat.capture('caret-off-'+tag)
                return dict(rect=visible['caret'])
            check('caret_geometry',caret)

            def accessibility(edit=False):
                info=configure(population=4);s,p,role=wait_until(lambda:next(((service,path,role) for service,path,name,role in ax.nodes(app.proc.pid)
                    if name=='Qualification token field' and role=='entry'),None),6)
                def call(interface,method,signature=None,args=()):
                    return ax.call(ax.bus,s,p,interface,method,ax.GLib.Variant(signature,args) if signature else None)
                interface='org.a11y.atspi.Text'
                text,=call(interface,'GetText','(ii)',(0,-1));assert text=='\ufffc'*3,text
                extents=call(interface,'GetCharacterExtents','(iu)',(0,0));assert extents[2]>=40 and extents[3]>0,extents
                result,=call(interface,'SetSelection','(iii)',(0,1,2))
                assert result;state(selection=[1,1],focused=True)
                if edit:
                    accepted,=call('org.a11y.atspi.EditableText','SetTextContents','(s)',('ax,',))
                    assert accepted;state(value=['ax'],count=1)
                return dict(role=role,text=text,extents=extents,edited=edit)
            check('accessibility_text',lambda:accessibility())
            check('accessibility_edit',lambda:accessibility(edit=True))

            def roundtrip():
                info=configure(population=4);click(center(attachment(info,1)));r=state(selection=[1,1],focused=True)['field']
                outside();time.sleep(.2);rect=seat.rect(win(),r);old=seat.capture('token-tiger-'+tag)
                theme('nextstep');time.sleep(.4);middle=state(value=r['value'],focused=True,selection=[1,1])['field']
                native=seat.capture('token-nextstep-'+tag)
                theme('tiger');time.sleep(.4);again=state(value=r['value'],focused=True,selection=[1,1])['field']
                restored=seat.capture('token-tiger-return-'+tag)
                assert r['identity']==middle['identity']==again['identity'] and r['editorIdentity']==again['editorIdentity']
                assert seat.crop(old,rect).tobytes()!=seat.crop(native,rect).tobytes()
                assert seat.crop(old,rect).tobytes()==seat.crop(restored,rect).tobytes()
                return dict(identity=r['identity'],editor=r['editorIdentity'])
            check('theme_roundtrip',roundtrip)
            if theme()['theme']!='tiger':theme('tiger')

            for visual in recipe['installed_layer']['states']:
                case=cases[visual['case']];ref=case['reference'];fixture=case['fixture']
                try:
                    info=configure(**{k:fixture[k] for k in ('width','height','size','enabled','editable','tint','style','population','menus')})
                    outside()
                    if fixture.get('focus'):info=focus_tail(info)
                    token=None
                    if ref['mode'] in (1,2):
                        token=attachment(info,fixture.get('attachment',0))
                        if fixture.get('select'):
                            click(center(token))
                            if fixture.get('select_all'):seat.shortcut(command,30)
                            info=state(focused=True,selection=[0,len(info['attachments'])] if fixture.get('select_all') else [token['index'],1])['field']
                            token=attachment(info,fixture.get('attachment',0));outside()
                        if fixture.get('hover'):
                            time.sleep(.10)
                            seat.pointer(*center(token))
                            info=state(focused=False,hovered=token['index'])['field']
                            token=attachment(info,fixture.get('attachment',0))
                    if fixture.get('inactive'):
                        app.send('inactive');wait_until(lambda:not app.state()['active'])
                    adjacent=attachment(info,fixture.get('attachment',0)+1) if visual.get('right_adjacent_case') else None
                    capture(visual['id']+'-'+tag,ticks,info,ref,token,adjacent)
                except Exception as error:
                    seat.capture(visual['id']+'-invalid-'+tag)
                    record(visual['operation'],tag,'failed',error=str(error) or 'Native allocation or state differs')
                    if app.proc.poll() is not None:
                        raise
            configure()
        app.close();app=None
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original_theme['theme'])
        restored={'appearance':theme(),'scale':seat.head()['scale'],'screen_reader':ax.screen_reader_enabled()}
        (work/'restored.json').write_text(json.dumps(restored)+'\n');save()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append')
    args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'token-native.m')
    else:review(args.session,args.work)


if __name__=='__main__':main()
