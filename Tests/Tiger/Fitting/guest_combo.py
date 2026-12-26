"""Stock NSComboBox through the ordinary installed preview seat and AT-SPI bus."""
import argparse
import json
import math
import subprocess
import time
from hashlib import sha256
from pathlib import Path
from statistics import median

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_command_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root, work):
    seat=Seat(root,work)
    recipe=json.loads((work/'recipe.json').read_text())
    cases={case['id']:case['reference'] for case in recipe['cases']}
    scales=[(tag,ticks) for tag,ticks in SCALES if tag in recipe['qualification']['scale_cases']]
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text());stage=Path(runtime['stage'])
    runtime['tiger_binary_sha256']=sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    records=[];app=None;reader=None

    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return reply

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation,tag,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save();print(f'{tag} {operation}: {status}',flush=True)

    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'combo');title='Combo Qualification GNUstep'
        def win():return wait_until(lambda:seat.window(title),10)
        seat.keep_visible(win())

        def state(timeout=6,**expected):
            last=None
            def ready():
                nonlocal last
                last=app.state();info=last['combo']
                return last if all(info.get(k,last.get(k))==v for k,v in expected.items()) else None
            try:return wait_until(ready,timeout)
            except RuntimeError as error:
                actual={key:(last['combo'].get(key,last.get(key)) if last else None) for key in expected}
                raise RuntimeError(f'Ordinary combo state timed out. Expected {expected}, observed {actual}') from error

        def configure(case='regular_idle',**changes):
            settings=dict(cases[case],**changes)
            app.send('configure '+json.dumps(settings,separators=(',',':')))
            row=state(value=settings.get('value',''),focused=False,expanded=False,size=settings['size'],w=settings['width'],h=settings['height'],
                enabled=settings['enabled'],editable=settings['editable'],bordered=settings['bordered'],held=settings['held'],
                active=settings['active'],globalTint=settings['focus_tint'],tint=settings['tint'],themed=True)
            if not settings['active']:
                # A real key-window transfer can finish after the initial AppKit notification.
                app.send('inactive');wait_until(lambda:not win()['focused'],8);time.sleep(.15)
                row=state(active=False,held=settings['held'])
            return row

        def pointer(part='text'):
            row=state()['combo'];x,y,w,h=seat.rect(win(),row)
            if part=='button':offset=(row['button'][0]+row['button'][2]/2,h/2)
            elif part=='hit-leading':offset=(row['button'][0]+1,1)
            else:offset=(12,h/2)
            seat.pointer(x+offset[0],y+offset[1])

        def click(part='text',code=272):
            pointer(part);seat.mouse(code)

        def outside():
            window=win();seat.pointer(window['x']+300,window['y']+200);seat.mouse(272)

        def snapshot():
            return seat.command('popups'),{w['id'] for w in seat.command('windows') if w.get('visible')}

        def popup_rect(before):
            def ready():
                row=state(expanded=True);surfaces=seat.menu_surfaces(*before)
                if not surfaces:return None
                width,height=row['list'][2:]
                return min(surfaces,key=lambda item:abs(item['width']-width)+abs(item['height']-height))
            return wait_until(ready,8)

        def open_list(part='button',hold=False):
            before=snapshot();row=state(expanded=False);pointer(part)
            if hold:seat.mouse(272,True)
            else:seat.mouse(272)
            expanded=state(expanded=True)
            assert expanded['willOpen']==row['willOpen']+1,(row,expanded)
            surface=popup_rect(before);assert surface['width']>20 and surface['height']>10,surface
            return before,surface

        def closed(before,value=None):
            values={'expanded':False}
            if value is not None:values['value']=value
            row=state(**values);wait_until(lambda:not seat.menu_surfaces(*before),8);return row

        def row_point(surface,index):
            row=state(expanded=True);x,y,w,h=row['list'];rx,ry,rw,rh=row['rows'][index]
            assert rw>0 and rh>0,row
            head=seat.head()
            return rx+rw/2,head['y']+head['height']-ry-rh/2

        def capture(name,ticks,settings):
            row=state();window=win();x,y,w,h=seat.rect(window,row['combo']);bounds=(x-3,y-3,w+6,h+6)
            assert bool(row['active'])==settings['active'] and bool(window['focused'])==settings['active'],(name,row,window)
            label=name
            def shot():
                image=seat.capture(label+'-screen')
                crop,meta=rgb_layer_capture(image,bounds,ticks,(bounds[0]+max(244,bounds[2]+12),bounds[1],bounds[2],bounds[3]),window)
                if settings['focused']:
                    s=ticks/120
                    # Only the empty title interior is inspected for the blinking insertion point.
                    inner=crop.crop((math.ceil(5*s),math.ceil((settings['caret_y']+2)*s),math.floor(13*s),
                        math.floor((settings['caret_y']+settings['caret_height']-1)*s)))
                    dark=inner.getextrema()[0][0]<100
                    if dark!=settings['caret']:return None
                return crop,meta
            crop,meta=wait_until(shot,9)
            crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            expected=tuple(settings['background']);colors={tuple(pixel) for line in meta['backing_rgb'] for pixel in line}
            assert colors=={expected},(label,colors,expected)
            meta.update(window=window,active=row['active'],focused=row['combo']['focused'],enabled=row['combo']['enabled'],
                editable=row['combo']['editable'],bordered=row['combo']['bordered'],held=row['combo']['held'],tint=row['combo']['tint'],
                focus_tint=row['globalTint'],control_size=row['combo']['size'])
            (work/(label+'-rect.json')).write_text(json.dumps(meta,separators=(',',':'))+'\n')

        command_modifier,modifier_attempts=resolve_command_modifier(seat,app)
        def shortcut(code):
            seat.yes(f'key {command_modifier} 1');time.sleep(.06)
            try:seat.key(code);time.sleep(.06)
            finally:seat.yes(f'key {command_modifier} 0')

        def atspi(service,path,interface,method,signature=None,values=()):
            return ax.call(ax.bus,service,path,'org.a11y.atspi.'+interface,method,ax.GLib.Variant(signature,values) if signature else None)

        def watch(service,path):
            events=[]
            def observed(connection,sender,object_path,interface,member,parameters):
                detail,first,second,value,_=parameters.unpack()
                events.append(dict(member=member,detail=detail,first=first,second=second,value=str(value)))
            subscription=ax.bus.signal_subscribe(service,'org.a11y.atspi.Event.Object',None,path,None,ax.Gio.DBusSignalFlags.NONE,observed)
            return events,subscription

        def await_event(events,member,detail,first=None):
            def ready():
                context=ax.GLib.MainContext.default()
                while context.pending():context.iteration(False)
                return next((event for event in events if event['member']==member and event['detail']==detail and (first is None or event['first']==first)),None)
            return wait_until(ready,8)

        def combo_node():
            return wait_until(lambda:next(((s,p) for s,p,name,role in ax.nodes(app.proc.pid) if name=='Qualification combo' and role=='combo box'),None),10)

        def find_role(service,path,role,name=None):
            queue=ax.children(service,path)
            while queue:
                s,p=queue.pop(0)
                if atspi(s,p,'Accessible','GetRoleName')[0]==role and (name is None or ax.property(s,p,'Name')==name):return s,p
                queue+=ax.children(s,p)
            return None

        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            geometry=[]
            for size,name in enumerate(('regular','small','mini')):
                row=configure(name+'_idle');info=row['combo'];h=(26,22,18)[size];top=(2,1,1)[size];width=(100,102,105)[size];button=(17,16,15)[size]
                vertical=(4,3,3)[size]
                assert info['natural'][1]==h and info['h']==h and info['visibleItems']==5 and info['itemHeight']==(17,14,11)[size],info
                assert info['title']==[2,top+3,width-4,h-vertical-5],info
                assert info['button']==[width,0,button,h],info
                click();row=state(focused=True,value='');assert row['combo']['clip']==info['title'],row
                before,pop=open_list('hit-leading');listing=state(expanded=True)
                assert listing['list'][2:]==[width+(15,11,15)[size]-2,5*((17,14,11)[size]+2)],listing
                assert all(row[3]==(19,16,13)[size] for row in listing['rows'][:5]) and listing['rows'][5][3]==0,listing
                seat.capture('size-'+name+'-popup-'+tag);click('button');closed(before,'')
                geometry.append(dict(size=name,natural=info['natural'],editor=row['combo']['clip'],button=info['button'],leading_hit=True,list=pop))
            record('natural_geometry',tag,sizes=geometry)
            for name,settings in cases.items():
                configure(name)
                if settings['focused']:
                    click();state(focused=True,value='')
                if settings['held']:
                    app.send('held');state(held=True,active=settings['active'])
                seat.pointer(win()['x']+260,win()['y']+190)
                time.sleep(.09);capture(name+'-'+tag,ticks,settings)
            configure();timing=app.query('timing','timing')['milliseconds'];record('drawing_timing',tag,median_milliseconds=median(timing),samples=timing)

            # Full native editing path, selection, clipboard, undo and traversal.
            configure();click();state(focused=True,value='')
            seat.key(30);seat.key(48);state(value='ab');seat.key(105);seat.key(45);state(value='axb',selection=[2,0])
            seat.shortcut(42,105);state(value='axb',selection=[1,1]);seat.key(21);state(value='ayb',selection=[2,0]);record('keyboard_editing',tag)
            shortcut(30);state(value='ayb',selection=[0,3]);shortcut(46);shortcut(106);shortcut(47);state(value='aybayb')
            record('clipboard',tag,modifier=command_modifier,modifier_events=modifier_attempts)
            shortcut(44);state(value='ayb');record('undo',tag)
            seat.key(15);state(sinkFocused=True,focused=False);seat.shortcut(42,15);state(focused=True);record('tab_traversal',tag)

            configure(value='Alpha');click();initial=state(focused=True,value='Alpha')
            before,surface=open_list(hold=True);seat.capture('actual-held-'+tag);seat.mouse(272,False)
            state(expanded=True);seat.capture('actual-open-'+tag)
            click('button');row=closed(before,'Alpha');assert row['willClose']==initial['willClose']+1 and row['actions']==initial['actions'],row
            before,surface=open_list('hit-leading');seat.capture('actual-reopened-'+tag)
            x,y=row_point(surface,1);seat.pointer(x,y);seat.mouse(272);row=closed(before,'Beta')
            assert row['combo']['selected']==1 and row['combo']['selection']==[0,4],row
            assert row['actions']==initial['actions']+1,row
            seat.capture('actual-selection-'+tag);action_count=row['actions']-initial['actions']
            before,pop=open_list(hold=True)
            try:
                seat.pointer(*row_point(pop,2));time.sleep(.2);seat.capture('actual-drag-'+tag)
            finally:seat.mouse(272,False)
            closed(before,'Gamma');seat.capture('actual-drag-selected-'+tag)
            configure('regular_borderless',value='Alpha');before,pop=open_list('hit-leading');click('button');closed(before,'Alpha')
            record('pointer_actions',tag,first_click_held=True,repeated_arrow=True,chosen='Beta',action_count=action_count,drag_selected='Gamma',borderless=True)

            configure(value='custom');click();initial=state(focused=True,value='custom');before=snapshot();seat.key(108)
            state(expanded=True);surface=popup_rect(before);seat.key(108);seat.key(108);seat.key(103);seat.key(1)
            row=closed(before,'custom');assert row['actions']==initial['actions'],row
            before,surface=open_list();outside();closed(before,'custom');seat.capture('outside-cancel-'+tag)
            before,surface=open_list();seat.key(1);closed(before,'custom')
            before,surface=open_list();head=seat.head();seat.pointer(head.get('work_x',head['x'])+3,head.get('work_y',head['y'])+head.get('work_height',head['height'])/2);seat.mouse(272);closed(before,'custom')
            record('list_cancel',tag,escape=True,outside=True,desktop=True,typed_value='custom')
            configure(value='Alpha');click();initial=state(focused=True,value='Alpha');before=snapshot();seat.key(108);state(expanded=True);popup_rect(before)
            seat.key(108);seat.key(28);row=closed(before,'Beta');assert row['actions']==initial['actions'],row
            record('list_selection',tag,keyboard='Beta',pointer='Beta',return_actions=row['actions']-initial['actions'])

            configure(value='custom');before=state()['actions'];app.send('source-on');state(usesDataSource=True,itemCount=7)
            app.send('visible 3');app.send('row-height 18');state(visibleItems=3,itemHeight=18)
            app.send('select 2');row=state(value='Gamma',selected=2);assert row['actions']==before,row
            snap,surface=open_list();assert state(expanded=True)['list'][3]==60,state()
            seat.pointer(surface['x']+surface['width']/2,surface['y']+surface['height']/2);seat.yes('scroll 7')
            wait_until(lambda:state(expanded=True)['rows'][6][3]>0,6);seat.capture('list-scrolled-'+tag)
            seat.pointer(*row_point(surface,6));seat.mouse(272);closed(snap,'Eta')
            app.send('source-off');state(usesDataSource=False,itemCount=7);app.send('visible 5');app.send('row-height 17');state(visibleItems=5,itemHeight=17)
            record('list_model',tag,internal_items=7,data_source_items=7,visible_rows=3,row_height=18,scrolled_item='Eta')
            configure();app.send('complete-on');click();state(focused=True);seat.shortcut(42,30)
            state(value='Alpha',selection=[1,4]);record('completion',tag)

            configure('regular_disabled');before=state();click('button');seat.key(108);time.sleep(.15);row=state(expanded=False,focused=False)
            assert row['actions']==before['actions'] and row['willOpen']==before['willOpen'],row
            service,path=combo_node();assert not atspi(service,path,'Action','DoAction','(i)',(0,))[0]
            record('disabled_action',tag)
            configure('regular_readonly',value='Alpha');click();seat.key(45);state(value='Alpha');before,pop=open_list();seat.pointer(*row_point(pop,1));seat.mouse(272);closed(before,'Beta')
            record('read_only_action',tag,typed_value='Alpha',selected='Beta')

            configure(value='Alpha');click();state(focused=True);before=snapshot();pointer();seat.mouse(273,True)
            try:menu=wait_until(lambda:seat.menu_surfaces(*before),8);seat.capture('context-field-'+tag);seat.key(1)
            finally:seat.mouse(273,False)
            if seat.menu_surfaces(*before):seat.key(1)
            wait_until(lambda:not seat.menu_surfaces(*before),8);state(value='Alpha')
            app.send('focus-sink');state(focused=False);before=snapshot();click('button',273);time.sleep(.2);assert not seat.menu_surfaces(*before)
            app.send('custom-menu');prior=state();before=snapshot();pointer('button');seat.mouse(273,True)
            try:
                custom=wait_until(lambda:seat.menu_surfaces(*before),8);seat.capture('context-custom-'+tag);surface=custom[0]
                # The supplied menu has a title above its single actionable item.
                choice=(surface['x']+surface['width']/2,surface['y']+surface['height']-9);seat.pointer(*choice);time.sleep(.15)
            finally:seat.mouse(273,False)
            time.sleep(.2)
            if seat.menu_surfaces(*before):seat.pointer(*choice);seat.mouse(272)
            wait_until(lambda:not seat.menu_surfaces(*before),8);state(menuActions=prior['menuActions']+1)
            record('context_menu',tag,editor_menu=menu,arrow_default=False,application_menu=custom,custom_action=True)

            configure(value='ayb');click();state(focused=True);service,path=combo_node()
            assert atspi(service,path,'Text','GetText','(ii)',(0,-1))[0]=='ayb'
            assert atspi(service,path,'Text','SetSelection','(iii)',(0,0,2))[0];state(value='ayb',selection=[0,2])
            assert atspi(service,path,'Text','GetSelection','(i)',(0,))==(0,2)
            events,subscription=watch(service,path)
            try:
                assert atspi(service,path,'EditableText','DeleteText','(ii)',(0,2))[0];state(value='b');await_event(events,'TextChanged','delete')
                assert atspi(service,path,'EditableText','InsertText','(isi)',(0,'猫',1))[0];state(value='猫b',selection=[1,0]);await_event(events,'TextChanged','insert')
                extent=atspi(service,path,'Text','GetCharacterExtents','(iu)',(0,0));assert extent[2]>0 and extent[3]>0,extent
            finally:ax.bus.signal_unsubscribe(subscription)
            record('accessibility_text',tag,character_extent=extent,events=events)
            configure(value='Alpha');click();native=state(focused=True)['nativeAX'];assert native['role']=='NSAccessibilityComboBoxRole' and native['settable'] and native['parts']==[{'role':'NSAccessibilityButtonRole','label':'Show choices','children':0}],native
            before=snapshot();app.send('native-open');expanded=state(expanded=True)['nativeAX'];popup_rect(before)
            assert expanded['expanded'] and expanded['parts'][-1]['children']==7,expanded
            app.send('native-close');closed(before,'Alpha');service,path=combo_node();arrow=wait_until(lambda:find_role(service,path,'push button'),8)
            events,subscription=watch(service,path)
            try:
                before=snapshot();assert atspi(*arrow,'Action','DoAction','(i)',(0,))[0];state(expanded=True);popup_rect(before)
                words=atspi(service,path,'Accessible','GetState')[0];assert words[0]&(1<<10),words
                await_event(events,'StateChanged','expanded',1);await_event(events,'ChildrenChanged','add')
                surface=popup_rect(before);seat.pointer(*row_point(surface,1));seat.mouse(272);closed(before,'Beta');seat.capture('atspi-pointer-selected-'+tag)
                await_event(events,'StateChanged','expanded',0);await_event(events,'ChildrenChanged','remove')
                arrow=wait_until(lambda:find_role(service,path,'push button'),8);before=snapshot()
                assert atspi(*arrow,'Action','DoAction','(i)',(0,))[0];state(expanded=True);popup_rect(before)
                listing=wait_until(lambda:find_role(service,path,'list'),8);row=wait_until(lambda:find_role(*listing,'list item','Gamma'),8)
                assert atspi(*row,'Action','DoAction','(i)',(0,))[0];closed(before,'Gamma');seat.capture('atspi-selected-'+tag)
                words=atspi(service,path,'Accessible','GetState')[0];assert not words[0]&(1<<10),words
                await_event(events,'StateChanged','expanded',0);await_event(events,'ChildrenChanged','remove')
            finally:ax.bus.signal_unsubscribe(subscription)
            record('accessibility_expand',tag,role='combo box',arrow_action=True,pointer_after_accessible_open=True,row_action=True,collapsed=True,native_AX=expanded,events=events)

            configure(value='Alpha');row=state();identity=row['combo']['identity'];rect=seat.rect(win(),row['combo'])
            old=seat.crop(seat.capture('theme-tiger-'+tag),rect).tobytes()
            def visual(label,same):return (seat.crop(seat.capture(label+'-'+tag),rect).tobytes()==old)==same
            theme('nextstep');wait_until(lambda:visual('theme-nextstep',False),10);theme('tiger');wait_until(lambda:visual('theme-return',True),10)
            row=state(value='Alpha',identity=identity,themed=True)
            click();shortcut(30);state(focused=True,value='Alpha',selection=[0,5]);app.send('resize')
            wide=state(focused=True,value='Alpha',selection=[0,5],w=197,h=33)['combo'];assert wide['clip']==[2,5,173,24],wide
            seat.capture('live-editor-wide-'+tag);app.send('narrow')
            narrow=state(focused=True,value='Alpha',selection=[0,5],w=62,h=26)['combo'];assert narrow['clip']==[2,5,38,17],narrow
            seat.capture('live-editor-narrow-'+tag);theme('nextstep');state(focused=True,value='Alpha',selection=[0,5],identity=identity)
            theme('tiger');state(focused=True,value='Alpha',selection=[0,5],identity=identity,themed=True)
            record('live_editor_resize',tag,wide=wide['clip'],narrow=narrow['clip']);record('theme_roundtrip',tag,value=row['combo']['value'],identity=identity,attached_editor=True)

        app.close();app=None
        review_date_combo(seat,ax,work,scales,record)
    except Exception as error:
        try:seat.capture('failure-desktop')
        except Exception:pass
        record('installed_fixture',None,'failed',error=repr(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def review_date_combo(seat,ax,work,scales,record):
    """Exercise the real Date & Time pane without writing clock or zone settings."""
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def bounds(service,path):
        rect,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,w,h=rect;return x,seat.head()['height']-bottom-h,w,h
    def settled_date_pane():
        candidate=seat.window('Date & Time')
        return candidate if candidate and candidate['frame_height']>=570 else None
    def choose(title,name):
        w=window(title)
        node=next(((s,p) for s,p,n,r in ax.nodes(w['pid'])
            if n in (name,name+' Preferences') and (r=='page tab' if name=='Time Zone' else r=='push button')),None)
        if node:
            x,y,width,height=bounds(*node);click(x+width/2,y+height/2)
        elif title=='System Preferences' and name=='Date & Time':click(w['x']+128,w['y']+410)
        elif title=='Date & Time' and name=='Time Zone':
            # The stock tab view does not expose its tab labels in this bridge.
            w=wait_until(settled_date_pane,10)
            click(w['x']+146,w['y']+w.get('frame_top',23)+62)
        elif title=='Date & Time' and name in ('Unlock…','Lock'):
            # The pane's image-only lock is at (20,20) in its bottom-left content coordinates.
            w=wait_until(settled_date_pane,10)
            click(w['x']+32,w['y']+w['frame_height']-36)
        else:raise RuntimeError(f'Cannot locate {name} in {title}')
    def popup_snapshot():return seat.command('popups'),{w['id'] for w in seat.command('windows') if w.get('visible')}
    def state(node):return ax.call(ax.bus,*node,'org.a11y.atspi.Accessible','GetState')[0]
    def get_text(node):return ax.call(ax.bus,*node,'org.a11y.atspi.Text','GetText',ax.GLib.Variant('(ii)',(0,-1)))[0]
    def city():
        w=window('Date & Time')
        def visible_city():
            for s,p,n,r in ax.nodes(w['pid']):
                if r!='combo box' or not state((s,p))[0]&(1<<25):continue
                _,_,width,height=bounds(s,p)
                # The Time Zone city has a 290×25 allocation; the other tab's server is 279×26.
                if abs(width-290)<=1 and abs(height-25)<=1:return (s,p)
        return wait_until(visible_city,10)
    seat.scale(120);overview=seat.keep_visible(window('System Preferences'))
    click(overview['x']+overview['frame_width']*.75,overview['y']+overview['frame_height']-58);time.sleep(.25)
    choose('System Preferences','Date & Time');seat.keep_visible(window('Date & Time'))
    choose('Date & Time','Time Zone');node=city();initial=get_text(node);seat.capture('date-time-zone-selected')
    initially_enabled=bool(state(node)[0]&(1<<8));unlocked=False
    try:
        if not initially_enabled:
            choose('Date & Time','Unlock…')
            wait_until(lambda:state(city())[0]&(1<<8),10);unlocked=True
            seat.capture('date-time-zone-unlocked')
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window('Date & Time'));seat.wait_native_backing(lambda:window('Date & Time'),ticks,timeout=15)
            node=city();x,y,w,h=bounds(*node);before=popup_snapshot()
            click(x+w-10,y+h/2);surface=wait_until(lambda:seat.menu_surfaces(*before),8);seat.capture('date-combo-open-'+tag)
            click(x+w-10,y+h/2);wait_until(lambda:not seat.menu_surfaces(*before),8);assert get_text(city())==initial
            before=popup_snapshot();click(x+w-10,y+h/2);opened=wait_until(lambda:seat.menu_surfaces(*before),8)[0]
            pointer=(int(opened['x']+opened['width']/2),int(opened['y']+opened['height']/2))
            wait_until(lambda:seat.command(f'hit {pointer[0]} {pointer[1]}').get('popup'),5)
            seat.pointer(*pointer)
            rows=(opened['x']+12,opened['y']+12,opened['width']-40,opened['height']-28)
            before_scroll=seat.crop(seat.capture('date-combo-before-scroll-'+tag),rows).tobytes()
            started=time.monotonic();seat.yes('scroll 7')
            try:
                # The popup can present its next frame after the wheel event returns.
                wait_until(lambda:seat.crop(seat.capture('date-combo-scrolled-'+tag),rows).tobytes()!=before_scroll,5)
            except RuntimeError as error:
                raise AssertionError(('City list did not scroll after its first wheel event',tag)) from error
            scroll_seconds=time.monotonic()-started
            seat.key(1);wait_until(lambda:not seat.menu_surfaces(*before),8);assert get_text(city())==initial
            seat.capture('date-combo-restored-'+tag);record('real_application',tag,application='Date & Time',value=initial,opened=True,repeated_cancel=True,scrolled=True,first_wheel_seconds=scroll_seconds,escaped=True,list=surface)
    finally:
        if seat.command('popups'):
            seat.key(1);wait_until(lambda:not seat.command('popups'),8)
        if unlocked:choose('Date & Time','Lock')
        if seat.window('Date & Time'):
            choose('Date & Time','Show All');window('System Preferences')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'combo-native.m')
    else:review(args.session,args.work)

if __name__=='__main__':main()
