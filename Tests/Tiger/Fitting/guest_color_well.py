"""Exercise the installed stock NSColorWell through the normal desktop seat."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_appkit_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture, native_device_rect


def review(root, work):
    seat=Seat(root,work)
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text())
    runtime['tiger_binary_sha256']=sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe=json.loads((work/'recipe.json').read_text());cases={c['id']:c for c in recipe['cases']}
    rows=[];app=None;reader=None
    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return reply
    def save():
        (work/'installed.json').write_text(json.dumps({'checks':rows,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')
    def record(operation,tag,status='passed',**evidence):
        rows.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence));save()
        print(f'{tag} {operation}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'color-wells');app.send('full-keyboard')
        def window():return wait_until(lambda:seat.window('Color Well Qualification GNUstep'),10)
        def panel():return seat.window('Colors')
        def info(index=0):return app.state()['controls'][index]
        def paper(rgb):app.send('paper '+' '.join(map(str,rgb)))
        def slot(index,ref):
            fields=('width','height','bordered','enabled','active','graphite')
            values=[str(int(ref[k])) for k in fields]+[str(ref[k]) for k in ('red','green','blue','alpha')]+[str(int(ref['deviceMark']))]
            app.send('slot '+str(index)+' '+' '.join(values))
        def clear():app.send('clear');app.send('reset-actions');app.state()
        def texture(textured):
            before=app.state()['textured']
            if before!=textured:
                app.send(f'texture {int(textured)}');assert app.state()['textured']==textured
                seat.keep_visible(window());seat.wait_native_backing(window,seat.head()['scale'],timeout=15)
        def configure(name):
            ref=cases[name]['reference'];clear();texture(ref['textured']);paper(ref['background']);slot(0,ref)
            result=info();verify(result,ref,False);return result
        def make_pair():
            clear();texture(False);paper((237,237,237))
            ref=dict(cases['idle_wide']['reference'],red=43,green=121,blue=201,alpha=255)
            slot(0,ref);slot(1,dict(ref,red=214,green=42,blue=88))
            app.send('reset-actions');return app.state()
        def verify(well,ref,focused):
            assert [well['w'],well['h']]==[ref['width'],ref['height']],(well,ref)
            assert well['rgba']==[int(ref[k]+.5) for k in ('red','green','blue','alpha')],(well,ref)
            assert bool(well['deviceMark'])==bool(ref['deviceMark']),(well,ref)
            assert all(bool(well[k])==bool(ref[k]) for k in ('bordered','enabled','active')),(well,ref)
            assert not well['hidden'] and bool(well['focused'])==focused,(well,ref)
        def capture(image,label,stem,ticks,well,w,focused=False):
            x,y,ww,hh=seat.rect(w,well);pad=4 if focused and well['bordered'] else 0
            bounds=(x-pad,y-pad,ww+2*pad,hh+2*pad)
            backing=seat.rect(w,dict(x=well['x']-pad,y=254,w=bounds[2],h=bounds[3]))
            crop,meta=rgb_layer_capture(image,bounds,ticks,backing,w,bottom_origin=not well['flipped'])
            crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=w,capture=label);(work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
        def focus_entry():
            x,y,w,h=seat.rect(window(),{'x':24,'y':4,'w':140,'h':22})
            seat.pointer(x+w/2,y+h/2);seat.mouse(272)
            wait_until(lambda:(r:=app.state())['first']=='entry' and r['windowKey'],6)
        def focus():
            focus_entry();seat.key(15)
            return wait_until(lambda:r if (r:=info())['focused'] else None,6)
        def drag_between(first,second):
            start=point(first);destination=point(second);seat.pointer(*start);seat.mouse(272,True)
            try:
                time.sleep(.11);seat.pointer(start[0]+12,start[1]);time.sleep(.16)
                seat.pointer(*destination);time.sleep(.25)
            finally:seat.mouse(272,False)
        def paper_after_motion(image,bounds,ticks,w,flipped):
            x,y,ww,hh=native_device_rect(bounds,ticks,w,bottom_origin=not flipped)
            crop=image.crop((x,y,x+ww,y+hh))
            assert set(crop.getdata())=={(237,237,237)},set(crop.getdata())
        def close_panel():
            app.send('panel-close');wait_until(lambda:not app.state()['panelVisible'],8)
        def separate_panel():
            if not panel():return
            head=seat.head();left=head.get('work_x',head['x']);top=head.get('work_y',head['y'])
            width=head.get('work_width',head['width']);height=head.get('work_height',head['height'])
            w=window();tool=panel()
            if w['frame_width']+tool['frame_width']<=width:
                seat.yes(f"move {w['id']} {left} {top+max(0,(height-w['frame_height'])//2)}")
                seat.yes(f"move {tool['id']} {left+width-tool['frame_width']} {top+max(0,(height-tool['frame_height'])//2)}")
                time.sleep(.12)
            else:
                seat.yes(f"move {tool['id']} {left+width-tool['frame_width']} {top+height-tool['frame_height']}")
                time.sleep(.12)
        def point(well,dx=.5,dy=.5):
            x,y,w,h=seat.rect(window(),well);return x+w*dx,y+h*dy
        def click(well,button=272,shift=False,dx=.5,dy=.5):
            seat.pointer(*point(well,dx,dy));time.sleep(.08)
            if shift:seat.yes('key 42 1')
            try:
                seat.mouse(button,True);time.sleep(.07);seat.mouse(button,False)
            finally:
                if shift:seat.yes('key 42 0')
            time.sleep(.1);return app.state()
        def locate_color(index=0,pid=None,name=None):
            expected=name or f'Qualification color well {index}'
            return next(((s,p) for s,p,n,r in ax.nodes(pid or app.proc.pid) if n==expected and r=='color chooser'),None)
        def ax_call(service,path,interface,method,signature=None,args=()):
            return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
        def choose_palette(rgba):
            return choose_panel_palette(seat,ax,app.proc.pid,rgba)
        selected=[item for item in SCALES if item[0] in recipe['qualification']['scale_cases']]
        for tag,ticks in selected:
            seat.scale(ticks);seat.keep_visible(window());record('native_backing',tag,**seat.wait_native_backing(window,ticks,timeout=12))
            defaults=app.query('stock-defaults','defaults');before,after=defaults['before'],defaults['after']
            assert before['rgba']==[255,255,255,255] and before['bordered'] and before['enabled'] and before['continuous'] and not before['active'],defaults
            assert [after['w'],after['h']]==[44,23],defaults
            record('stock_defaults',tag,defaults=defaults)
            clear();archive=app.query('archive-roundtrip','archive',timeout=12)
            assert all(archive['before'][key]==archive['after'][key] for key in
                       ('rgba','enabled','bordered','continuous','active','w','h')),archive
            assert archive['after']['active'] and not archive['after']['enabled'] and not archive['after']['continuous']
            assert not archive['panelVisible'] and archive['deactivated'],archive
            record('archive_roundtrip',tag,archive=archive)

            well=configure('idle_wide');r=click(well);assert r['controls'][0]['active'] and r['panelVisible'] and not r['actions'],r
            separate_panel();seat.capture('first-click-'+tag)
            r=click(info());assert not r['controls'][0]['active'] and r['panelVisible'] and not r['actions'],r
            seat.capture('same-well-panel-open-'+tag);close_panel()
            well=configure('idle_wide');x,y=point(well,dx=.035);seat.pointer(x,y);seat.mouse(272,True)
            try:
                time.sleep(.14);seat.capture('held-'+tag);seat.pointer(x-12,y+38);time.sleep(.14);seat.capture('drag-out-'+tag)
                seat.pointer(x,y);time.sleep(.14);seat.capture('drag-back-'+tag)
            finally:seat.mouse(272,False)
            assert app.state()['controls'][0]['active'];close_panel()
            well=configure('idle_wide');x,y=point(well,dx=.035);seat.pointer(x,y);seat.mouse(272,True)
            seat.pointer(x-13,y+38);time.sleep(.1);seat.mouse(272,False)
            assert not app.state()['controls'][0]['active'] and not panel()
            well=configure('disabled_wide');r=click(well);assert not r['controls'][0]['active'] and not r['panelVisible'] and not r['actions'],r
            record('pointer_activation',tag,first=True,repeated=True,drag_out=True,drag_back=True,cancelled=True,disabled=True)

            r=make_pair();r=click(r['controls'][0]);assert r['controls'][0]['active'];separate_panel()
            r=click(r['controls'][1],shift=True);assert all(w['active'] for w in r['controls'][:2]) and r['controls'][0]['rgba']==r['controls'][1]['rgba'] and not r['actions'],r
            r=click(r['controls'][0],shift=True);assert not r['controls'][0]['active'] and r['controls'][1]['active'],r
            r=click(r['controls'][0]);assert r['controls'][0]['active'] and not r['controls'][1]['active'],r
            record('exclusive_and_shift',tag,exclusive=True,group=True,actions=r['actions']);close_panel()

            well=configure('idle_color');r=click(well);separate_panel()
            assert choose_palette([255,0,0,255]),'Native color-panel red palette swatch unavailable'
            r=wait_until(lambda:r if (r:=app.state())['controls'][0]['rgba']==[255,0,0,255] else None,8)
            assert len(r['actions'])==1 and r['actions'][0]['index']==0,r
            seat.capture('palette-choice-'+tag)
            app.send('reset-actions');app.send('color 0 255 0 255');r=app.state()
            assert r['panelColor']==[0,255,0,255] and not r['actions'],r
            app.send('continuous 0');app.send('panel-continuous 1');app.send('panel-color 0 0 255 255');r=app.state()
            assert r['controls'][0]['rgba']==[0,0,255,255] and not r['actions'],r
            app.send('panel-continuous 0');app.send('panel-color 0 255 255 255');r=app.state()
            assert r['controls'][0]['rgba']==[0,255,255,255] and len(r['actions'])==1,r
            close_panel();record('color_panel',tag,palette=True,programmatic=True,continuous=True,actions=r['actions'])

            r=make_pair();drag_between(*r['controls'][:2])
            r=wait_until(lambda:r if (r:=app.state(timeout=8))['controls'][1]['rgba']==[43,121,201,255] else None,8)
            assert not r['controls'][0]['active'] and not r['controls'][1]['active'] and len(r['actions'])==1 and r['actions'][0]['index']==1,r
            seat.capture('bordered-color-drop-'+tag)
            # An ordinary borderless well starts a drag from its swatch and
            # drops through the same native pasteboard path.
            clear();texture(False);paper((237,237,237));slot(0,cases['flat_normal_color']['reference'])
            target=dict(cases['idle_wide']['reference'],red=214,green=42,blue=88,alpha=255)
            slot(1,target);app.send('reset-actions');r=app.state();drag_between(*r['controls'][:2])
            r=wait_until(lambda:r if (r:=app.state(timeout=8))['controls'][1]['rgba']==[43,121,201,255] else None,8)
            assert len(r['actions'])==1 and r['actions'][0]['index']==1,r
            seat.capture('flat-color-drop-'+tag);record('drag_color',tag,bordered=True,borderless=True,actions=r['actions'])

            configure('idle_wide');app.send('restricted-keyboard');app.state();focus_entry();seat.key(15)
            assert not info()['focused'],'Restricted traversal incorrectly entered color well'
            app.send('full-keyboard');app.state();focus()
            app.send('enabled 0');assert not info()['focused']
            app.send('enabled 1');app.state();focus()
            alternate,modifiers=resolve_appkit_modifier(seat,app,'alternate_key','Super_L',1<<19)
            seat.key(57);r=app.state();assert r['controls'][0]['active'] and r['panelVisible'],r;separate_panel()
            app.send('panel-hide');app.state();focus();seat.key(57);assert not info()['active'];close_panel()
            focus();seat.key(15);wait_until(lambda:app.state()['first']=='next',6)
            seat.shortcut(42,15);wait_until(lambda:info()['focused'],6)
            r=make_pair();r=click(r['controls'][1]);assert r['controls'][1]['active'],r
            separate_panel();app.send('panel-hide');app.state();focus();seat.shortcut(42,57)
            r=app.state();assert all(w['active'] for w in r['controls'][:2]),r
            app.send('panel-hide');app.state();focus();seat.shortcut(alternate,57)
            r=app.state();assert not r['controls'][0]['active'] and r['controls'][1]['active'],r
            close_panel();record('keyboard_focus',tag,restricted=True,tab=True,space=True,reverse=True,
                                shift_space=True,option_space=True,disabled_focus_cleared=True,modifier_observations=modifiers)

            well=configure('idle_wide');w=window();old=seat.rect(w,well)
            seat.pointer(w['x']+w['frame_width']+10,w['y']+10)
            seat.capture('before-resize-'+tag)
            app.send('move-size 76 115 68 36');well=info();assert [well['x'],well['y'],well['w'],well['h']]==[76,115,68,36],well
            time.sleep(.1);w=window();moved=seat.capture('after-resize-'+tag)
            paper_after_motion(moved,old,ticks,w,well['flipped'])
            bounds=seat.rect(w,well);app.send('hide 1');assert info()['hidden']
            time.sleep(.1);hidden=seat.capture('after-hide-'+tag)
            paper_after_motion(hidden,bounds,ticks,w,well['flipped'])
            app.send('hide 0');assert not info()['hidden']
            time.sleep(.1);shown=seat.capture('after-remap-'+tag)
            assert seat.crop(shown,bounds).tobytes()==seat.crop(moved,bounds).tobytes()
            record('resize_remap',tag,resized=True,old_backing_cleared=True,hidden_backing_cleared=True,shown=True)

            well=configure('idle_wide');assert app.query('menu-query','menu-query')['title']==''
            click(well,273);assert not panel() and not seat.command('popups')
            app.send('menu-view');app.send('menu-cell');r=app.query('menu-query','menu-query');assert r['title']=='Cell choice' and r['actions'] in (['AXPress'],['NSAccessibilityPressAction']),r
            before=seat.command('popups');known={w['id'] for w in seat.command('windows') if w['visible']}
            # AppKit tracks contextual menus from right-button down through release.
            seat.pointer(*point(info()));seat.mouse(273,True)
            try:
                menus=wait_until(lambda:seat.menu_surfaces(before,known),8)
                seat.capture('context-menu-'+tag)
                menu=menus[-1]
                seat.pointer(menu['x']+menu['width']/2,menu['y']+3*menu['height']/4)
                time.sleep(.1)
            finally:
                seat.mouse(273,False)
            r=wait_until(lambda:r if (r:=app.state())['menus']==1 else None,8);assert not r['controls'][0]['active'],r
            app.send('menu-clear');record('context_menu',tag,stock_empty=True,cell_precedence=True,action=r['menus'])

            configure('idle_color');service,path=wait_until(locate_color,8)
            native=info();assert native['axRole'] in ('AXColorWell','NSAccessibilityColorWellRole') and not native['axValueSettable'],native
            attrs,=ax_call(service,path,'org.a11y.atspi.Accessible','GetAttributes');assert attrs['value']==native['axValue'],attrs
            ax_actions,=ax_call(service,path,'org.a11y.atspi.Action','GetActions');assert [v[0] for v in ax_actions]==['press'],ax_actions
            interfaces,=ax_call(service,path,'org.a11y.atspi.Accessible','GetInterfaces')
            assert 'org.a11y.atspi.Value' not in interfaces,interfaces
            assert ax_call(service,path,'org.a11y.atspi.Action','DoAction','(i)',(0,))[0];assert app.state()['panelVisible'];close_panel()
            app.send('color 3 129 218 255');app.state();time.sleep(.3)
            updated,=ax_call(service,path,'org.a11y.atspi.Accessible','GetAttributes');assert updated['value']==info()['axValue'] and updated!=attrs,updated
            app.send('cmyk');cmyk=info()['axValue'].split()
            assert cmyk[0]=='cmyk' and len(cmyk)==6 and all(abs(float(v)-a)<.00001 for v,a in zip(cmyk[1:],(.2,.4,.6,.1,.75))),cmyk
            app.send('color 3 129 218 255');app.state();app.send('enabled 0');assert not info()['focusable']
            states,=ax_call(service,path,'org.a11y.atspi.Accessible','GetState');assert not states[0]&(1<<8)
            # The original direct accessibility Press selector toggles even
            # when the color well is disabled for physical input.
            assert ax_call(service,path,'org.a11y.atspi.Action','DoAction','(i)',(0,))[0]
            assert app.state()['panelVisible'] and info()['active'];close_panel()
            record('accessibility',tag,role=native['axRole'],before=attrs,after=updated,actions=ax_actions,cmyk=cmyk,disabled_direct_press=True)

            configure('idle_wide');w=window();well=info();seat.pointer(w['x']+w['frame_width']+10,w['y']+10)
            target=seat.crop(seat.capture('tiger-'+tag),seat.rect(w,well)).tobytes()
            def matches(label,expected):return (seat.crop(seat.capture(label+'-'+tag),seat.rect(window(),info())).tobytes()==target)==expected
            theme('nextstep');wait_until(lambda:matches('nextstep',False),8)
            theme('tiger');wait_until(lambda:matches('tiger-return',True),8)
            assert info()['identity']==well['identity'] and info()['rgba']==well['rgba'];record('theme_roundtrip',tag)
            bench=app.query('benchmark','benchmark',timeout=30)
            assert bench['draws']==30 and bench['seconds']>0 and bench['repeatSeconds']>0 and abs(bench['scale']-ticks/120)<.01 and info()['rgba']==well['rgba'],bench
            record('benchmark',tag,draws=bench['draws'],seconds=bench['seconds'],milliseconds_per_draw=bench['seconds']*1000/bench['draws'],
                   repeat_seconds=bench['repeatSeconds'],repeat_milliseconds_per_draw=bench['repeatSeconds']*1000/bench['draws'])

            # Inactive wells can be displayed in one real native window. Active
            # wells share panel color, so each active well retains its own live
            # independently configured capture rather than a substituted bitmap.
            states=recipe['installed_layer']['states'];idle=[s for s in states if not cases[s['case']]['reference']['active'] and not cases[s['case']]['reference']['focused']]
            for rgb,textured in dict.fromkeys((tuple(cases[s['case']]['reference']['background']),cases[s['case']]['reference']['textured']) for s in idle):
                batch=[s for s in idle if tuple(cases[s['case']]['reference']['background'])==rgb and cases[s['case']]['reference']['textured']==textured]
                for pos in range(0,len(batch),12):
                    clear();texture(textured);paper(rgb);subset=batch[pos:pos+12]
                    for i,state in enumerate(subset):slot(i,cases[state['case']]['reference'])
                    result=app.state(timeout=12);w=window()
                    seat.pointer(w['x']+w['frame_width']+12,w['y']+10);time.sleep(.12)
                    label=f'well-grid-{rgb[0]}-{int(textured)}-{pos}-{tag}';image=seat.capture(label+'-screen')
                    for i,state in enumerate(subset):
                        well=result['controls'][i];verify(well,cases[state['case']]['reference'],False)
                        capture(image,label,state['id']+'-'+tag,ticks,well,w)
            for state in states:
                ref=cases[state['case']]['reference']
                if not ref['active'] and not ref['focused']:continue
                well=configure(state['case'])
                if ref['focused']:
                    # Match the original isolated backing: leave room between
                    # the preceding field's painted exterior and the well halo.
                    app.send(f"move-size 24 44 {well['w']} {well['h']}");app.state()
                    well=focus()
                verify(well,ref,ref['focused'])
                w=window();seat.pointer(w['x']+w['frame_width']+12,w['y']+10);time.sleep(.12)
                stem=state['id']+'-'+tag;image=seat.capture(stem+'-screen')
                capture(image,stem,stem,ticks,well,w,ref['focused'])
                clear()

        app.send('restore-keyboard');app.close();app=None
        # The real application route is qualified by its ordinary Preferences handler below.
        real_application(seat,ax,work,selected,record,env)
    except Exception as error:
        try:seat.capture('failure-desktop')
        except Exception:pass
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:
            try:app.send('restore-keyboard')
            finally:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def accessible_rect(seat,ax,service,path):
    rect,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
    x,bottom,w,h=rect
    return x,seat.head()['height']-bottom-h,w,h


def choose_panel_palette(seat,ax,pid,rgba):
    def locate():
        tool=seat.window('Colors')
        if not tool:return None
        matches=[]
        for service,path,name,role in ax.nodes(pid):
            if role!='color chooser' or name.startswith('Qualification'):continue
            try:
                attrs,=ax.call(ax.bus,service,path,'org.a11y.atspi.Accessible','GetAttributes')
                parts=attrs.get('value','').split()
                if parts[:1]!=['rgb'] or len(parts)!=5:continue
                actual=[round(float(v)*255) for v in parts[1:]]
                x,y,w,h=accessible_rect(seat,ax,service,path)
                if (actual==rgba and 0<w<=24 and 0<h<=24 and
                    tool['x']<=x<=tool['x']+tool['frame_width'] and tool['y']<=y<=tool['y']+tool['frame_height']):
                    matches.append((y,x,w,h))
            except (ax.GLib.Error,ValueError):continue
        return max(matches) if matches else None
    y,x,w,h=wait_until(locate,8)
    seat.pointer(x+w/2,y+h/2);seat.mouse(272)
    return True


def real_application(seat,ax,work,scales,record,env):
    # Preserve the installed Desktop Preferences color and wallpaper settings
    # while exercising the native picker through ordinary physical clicks.
    def prefs_window():
        return next((w for w in seat.command('windows') if w.get('visible') and w.get('title','').startswith('Desktop')),None)
    def click(service,path):
        x,y,w,h=accessible_rect(seat,ax,service,path)
        seat.pointer(x+w/2,y+h/2);seat.mouse(272);time.sleep(.2)
    def request(action,**values):
        return json.loads(subprocess.check_output([str(work/'probe-native'),'--settings-request',
            json.dumps(dict(action=action,**values))],env=env,text=True,timeout=15))
    seat.scale(120);output=seat.head()['name']
    def wallpaper(**changes):
        return request('wallpaper',output=output,**({'changes':changes} if changes else {}))
    initial=wallpaper();(work/'desktop-wallpaper-before.json').write_text(json.dumps(initial,indent=2)+'\n')
    assert {'source','file','placement','color','rotate'}<=initial.keys(),initial
    started_in_desktop=prefs_window() is not None
    try:
        # Prepare a visible stock background swatch if the user has selected
        # a solid color or another placement. Restore the exact snapshot.
        temporary={}
        if initial['placement'] not in ('Fit to Screen','Center') or initial['source']=='Solid Colors':temporary['placement']='Fit to Screen'
        if initial['rotate']:temporary['rotate']=False
        if initial['source']=='Solid Colors':
            library=Path(request('wallpaper-library')['directory'])
            picture=library/'Earthrise.jpg'
            if not picture.is_file():picture=next(p for p in sorted(library.iterdir()) if p.is_file() and p.suffix.lower() in ('.jpg','.jpeg','.png'))
            temporary.update(source='Desktop Pictures',file=picture.name)
        settings=wallpaper(**temporary)
        assert settings['placement'] in ('Fit to Screen','Center') and not settings['rotate'],settings
        if not started_in_desktop:
            overview=seat.keep_visible(wait_until(lambda:seat.window('System Preferences'),12))
            seat.pointer(overview['x']+overview['frame_width']*.75,overview['y']+overview['frame_height']-58);seat.mouse(272);time.sleep(.2)
            pid=overview['pid'];desktop=next(((s,p) for s,p,n,r in ax.nodes(pid) if n in ('Desktop','Desktop Preferences') and r in ('push button','button')),None)
            if desktop:click(*desktop)
            else:
                seat.pointer(overview['x']+128,overview['y']+108);seat.mouse(272);time.sleep(.3)
        pid=wait_until(prefs_window,12)['pid']
        def showing(s,p):
            bits,=ax.call(ax.bus,s,p,'org.a11y.atspi.Accessible','GetState');return bool(bits[0]&(1<<25))
        def well():
            return next(((s,p) for s,p,n,r in ax.nodes(pid) if n=='Background Color' and r=='color chooser' and showing(s,p)),None)
        def panel_well():
            tool=seat.window('Colors')
            if not tool:return None
            matches=[]
            for s,p,n,r in ax.nodes(pid):
                if r!='color chooser':continue
                x,y,w,h=accessible_rect(seat,ax,s,p)
                if (w>=40 and h>=14 and tool['x']<=x<=tool['x']+tool['frame_width'] and
                    tool['y']<=y<=tool['y']+tool['frame_height']):
                    matches.append((w*h,s,p))
            return max(matches)[1:] if matches else None
        def visible_color(frame,node,expected):
            x,y,w,h=accessible_rect(seat,ax,*node);density=seat.head()['scale']/120
            return frame.getpixel((round((x+w/2)*density),round((y+h/2)*density)))==tuple(expected[:3])
        def capture_colors(label,nodes,expected):
            def painted():
                frame=seat.capture(label)
                return all(visible_color(frame,node,expected) for node in nodes)
            wait_until(painted,15)
        def separate_panel():
            w=wait_until(prefs_window,8);panel=wait_until(lambda:seat.window('Colors'),8);head=seat.head()
            x,y=head.get('work_x',head['x']),head.get('work_y',head['y'])
            ww,hh=head.get('work_width',head['width']),head.get('work_height',head['height'])
            if w['frame_width']+panel['frame_width']<=ww:
                seat.yes(f"move {w['id']} {x} {y+max(0,(hh-w['frame_height'])//2)}")
                seat.yes(f"move {panel['id']} {x+ww-panel['frame_width']} {y+max(0,(hh-panel['frame_height'])//2)}")
            else:
                seat.yes(f"move {panel['id']} {x+ww-panel['frame_width']} {y+max(0,hh-panel['frame_height'])}")
            time.sleep(.2)
        target='0000ff' if settings['color'].lower()=='ff0000' else 'ff0000'
        rgba=[int(target[i:i+2],16) for i in (0,2,4)]+[255]
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(wait_until(prefs_window,12));seat.wait_native_backing(prefs_window,ticks,timeout=15)
            service,path=wait_until(well,8)
            before=ax.property(service,path,'Description')
            click(service,path);wait_until(lambda:seat.window('Colors'),8);separate_panel();seat.capture('desktop-color-panel-'+tag)
            sample=wait_until(panel_well,8)
            choose_panel_palette(seat,ax,pid,rgba)
            wait_until(lambda:wallpaper()['color'].lower()==target,10)
            # Applying the wallpaper involves a synchronous request and its
            # repaint may arrive after the compositor has changed the desktop.
            # Observe the actual two native swatches before restoring the value.
            capture_colors('desktop-color-selected-'+tag,[(service,path),sample],rgba)
            click(service,path);wait_until(lambda:not seat.window('Colors'),8)
            capture_colors('desktop-color-panel-closed-'+tag,[(service,path)],rgba)
            restored=wallpaper(color=settings['color']);assert restored['color']==settings['color'],restored
            wait_until(lambda:ax.property(service,path,'Description')==before,8)
            previous=[int(settings['color'][i:i+2],16) for i in (0,2,4)]+[255]
            capture_colors('desktop-color-restored-'+tag,[(service,path)],previous)
            record('real_application',tag,application='Desktop Preferences',first_click=True,repeated_click=True,
                   physical_color_selection=target,displayed_color=target,color_restored=True)
    finally:
        try:
            # If an interaction failed while the panel was open, close it
            # before applying the original state through the session service.
            tool=seat.window('Colors')
            if tool and prefs_window():
                seat.pointer(tool['x']+9,tool['y']+10);seat.mouse(272);time.sleep(.15)
            restored=wallpaper(**initial)
            assert restored==initial,(initial,restored)
            (work/'desktop-wallpaper-restored.json').write_text(json.dumps(restored,indent=2)+'\n')
        finally:
            if not started_in_desktop and prefs_window():
                w=prefs_window();pid=w['pid']
                show=next(((s,p) for s,p,n,r in ax.nodes(pid) if n=='Show All' and r in ('push button','button')),None)
                if show:click(*show)
                else:
                    seat.pointer(w['x']+35,w['y']+55);seat.mouse(272)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'color-well-native.m')
    else:review(args.session,args.work)

if __name__=='__main__':main()
