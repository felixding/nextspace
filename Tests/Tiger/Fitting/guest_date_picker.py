"""Exercise stock NSDatePicker/NSDatePickerCell through the installed desktop seat."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import time
import traceback

from guest_cancel import (Accessibility, Probe, Seat, SCALES, environment,
                          resolve_appkit_modifier, wait_until)
from guest_slider import compile_probes
from measurements import native_device_rect, rgb_layer_capture
from PIL import Image


SEED=1139912494  # 2006-02-14 10:21:34 UTC
DECEMBER=1167609599
VALUE='org.a11y.atspi.Value'
PROPERTIES='org.freedesktop.DBus.Properties'
ACCESSIBLE='org.a11y.atspi.Accessible'
COMPONENT='org.a11y.atspi.Component'


def review(root,work):
    seat=Seat(root,work)
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text())
    runtime['tiger_binary_sha256']=sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe=json.loads((work/'recipe.json').read_text())
    cases={case['id']:case for case in recipe['cases']}
    records=[];app=None;reader=None

    def theme(value=None):
        result=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and result.get('theme')!=value:raise RuntimeError(f'Cannot select {value}')
        return result

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation,scale,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=scale,status=status,**evidence))
        save();print(f'{scale} {operation}: {status}',flush=True)

    def keyboard(value=None):
        arguments=[] if value is None else [value]
        return json.loads(subprocess.check_output([str(work/'theme'),'--keyboard-access',*arguments],env=env,text=True,timeout=15))

    original=theme();original_scale=seat.head()['scale'];original_keyboard=keyboard()
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    scales=[(tag,ticks) for tag,ticks in SCALES if tag in recipe['qualification']['scale_cases']]
    try:
        theme('tiger');seat.scale(120)
        ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale,'screen_reader':reader,'keyboard':original_keyboard})+'\n')
        app=Probe(work,[str(work/'probe-native')],env,'date-picker');app.send('full-keyboard')

        def win():return wait_until(lambda:seat.window('Date Picker Qualification GNUstep'),12)
        def state():return app.state(timeout=12)
        def info(index=0):
            snapshot=state()
            return dict(snapshot['controls'][index],presentation=snapshot['presentation'])
        def config(index=0,**values):
            app.send('config '+json.dumps(dict(index=index,**values),separators=(',',':')))
            return info(index)
        def send_config(index=0,**values):app.send('config '+json.dumps(dict(index=index,**values),separators=(',',':')))
        def reset_actions():app.send('reset-actions');assert not state()['actions']
        def actions(index):return [a for a in state()['actions'] if a['index']==index]
        def screen(box):return seat.rect(win(),dict(zip(('x','y','w','h'),box)))
        def centre(box):x,y,w,h=screen(box);return x+w/2,y+h/2
        def click(box,modifier=None,button=272):
            seat.pointer(*centre(box))
            if modifier is not None:
                seat.yes(f'key {modifier} 1');time.sleep(.08)
            try:
                seat.mouse(button)
                if modifier is not None:time.sleep(.08)
            finally:
                if modifier is not None:seat.yes(f'key {modifier} 0')
            time.sleep(.08)
        def field(row,letters):return next(f for f in row['fields'] if f['pattern'][0] in letters)
        def select(letters):
            target=field(info(),letters);click(target['rect']);row=info()
            assert row['focused'] and row['selected']==target['index'],(target,row)
            return row
        def stamp(name,tag):return seat.capture(name+'-'+tag)
        def capture_presented(stem,ticks,expected,window):
            bounds=screen([637,407,6,4]);left,top,width,height=native_device_rect(bounds,ticks,window)
            for attempt in range(30):
                image=seat.capture(stem+'-screen')
                if image.getpixel((left+width//2,top+height//2))[:3]==tuple(expected):
                    return image
                time.sleep(.06)
            raise RuntimeError(f'AppKit presentation marker was not displayed for {stem}: {expected}')
        def render_pending(stem):
            path=work/(stem+'-presentation.rgba')
            render=app.query('render '+json.dumps({'rect':[635,405,10,8],'path':str(path)},separators=(',',':')),
                'native-render',timeout=12)
            assert render['ok'],render
            path.unlink()

        def entered(keys):
            for key in keys:seat.key(key);time.sleep(.04)
        def native_accessible(index):
            return wait_until(lambda:next(((s,p) for s,p,name,role in ax.nodes(app.proc.pid)
                if role=='date editor' and name==f'Qualification date {index}'),None),8)
        def call(target,interface,method,signature=None,values=()):
            return ax.call(ax.bus,*target,interface,method,ax.GLib.Variant(signature,values) if signature else None)

        frames=([148,18,280,28],[32,90,277,148],[350,90,139,148],[509,90,122,123],[32,272,250,26])
        styles=(0,1,1,1,2);flags=(0xee,0xee,0xe0,0xe,0xe0)

        def standard():
            app.send('focus-entry');app.send('paper 237 237 237')
            for i in range(5):
                send_config(i,style=styles[i],elements=flags[i],mode=0,interval=0,empty=False,
                    locale='en_US',calendar='gregorian',zone=0,enabled=True,editable=False,min=None,max=None,delegate=0,menu=False,
                    bezel=True,border=False,draws=False,ink=True,tint=False,controlSize=0,
                    font=13,alignment=0,frame=frames[i],hidden=False,value=SEED+60)
                send_config(i,value=SEED)
            app.send('focus-entry')
            return state()

        @contextmanager
        def check(operation,tag,**evidence):
            """Retain independent evidence even if one fixture process exits."""
            nonlocal app
            try:
                yield
            except Exception as error:
                record(operation,tag,'failed',error=str(error),traceback=traceback.format_exc(limit=6),**evidence)
                for button in (272,273):
                    seat.mouse(button,False)
                seat.key(1)
                seat.capture('failure-'+str(evidence.get('fixture',operation))+'-'+tag)
                if app.proc.poll() is not None or str(error).startswith('Probe exit'):
                    app.close();theme('tiger')
                    app=Probe(work,[str(work/'probe-native')],env,'date-picker-restart-'+str(len(records)))
                    app.send('full-keyboard');seat.keep_visible(win())
                else:
                    if theme()['theme']!='tiger':theme('tiger')
                standard()

        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            with check('natural_geometry',tag):
                initial=standard();controls=initial['controls']
                assert [controls[i]['natural'] for i in (1,2,3)]==[[276.5,148],[138.5,148],[122,123]],controls
                assert controls[0]['stepper'][2:]==[19,27] and controls[0]['focusable'],controls[0]
                assert abs(controls[0]['natural'][0]-189.337)<.02 and controls[0]['natural'][1]==27,controls[0]
                assert not any(controls[i]['focusable'] for i in (1,2,3)),controls
                assert not controls[4]['themed'],controls[4]
                assert config(2,elements=0xc0)['elements']==0xe0
                config(2,elements=0xe0)
                defaults=app.query('defaults','defaults')
                assert defaults['view']=={'value':978307200,'bezeled':True,'drawsBackground':False,'elements':0xee,'style':0},defaults
                assert defaults['cell']['value']==978307200 and not defaults['cell']['bezeled'] and not defaults['cell']['drawsBackground'],defaults
                stamp('stock-geometry',tag);record('natural_geometry',tag,defaults=defaults,natural=[r['natural'] for r in controls])

            with check('keyboard_editing',tag):
                # The cell's editable subfields retain ordinary first-click focus.
                config(0,value=DECEMBER);select('m');reset_actions();seat.key(103)
                row=info();assert row['components']['minute']==0 and row['components']['hour']==23 and row['components']['day']==31,row
                assert len(actions(0))==1;stamp('minute-wrapped',tag)
                seat.key(108);assert info()['components']['minute']==59 and len(actions(0))==2
                config(0,value=DECEMBER);select('ML');reset_actions();seat.key(103)
                row=info();assert row['components']['month']==1 and row['components']['year']==2006 and row['components']['day']==31,row
                assert len(actions(0))==1;stamp('month-wrapped',tag)
                config(0,value=DECEMBER);select('d');reset_actions();seat.key(103)
                row=info();assert row['components']['month']==12 and row['components']['day']==1,row
                assert len(actions(0))==1
                config(0,value=SEED);select('yYu');reset_actions();entered((3,11,3))
                assert info()['value']==SEED and field(info(),'yYu')['text']=='202' and not actions(0)
                stamp('year-pending',tag);seat.key(5)
                row=info();assert row['components']['year']==2024 and len(actions(0))==1,row;stamp('year-committed',tag)
                config(0,value=SEED);select('yYu');reset_actions();entered((3,11,2));seat.key(14)
                assert field(info(),'yYu')['text']=='20' and info()['value']==SEED
                entered((11,8));assert info()['components']['year']==2007 and len(actions(0))==1
                record('keyboard_editing',tag,year=info()['components']['year'],field_actions=True)

            with check('focus_traversal',tag):
                app.send('focus-entry');assert state()['first']=='entry'
                seat.key(15);row=wait_until(lambda:(r if (r:=info())['focused'] and r['selected']==0 else None),8)
                for index in range(1,len(row['fields'])):
                    seat.key(15);wait_until(lambda:info()['selected']==index,8)
                seat.key(15);wait_until(lambda:state()['first']=='next',8)
                seat.shortcut(42,15);row=wait_until(lambda:(r if (r:=info())['focused'] and r['selected']==len(r['fields'])-1 else None),8)
                stamp('tab-focus',tag);record('focus_traversal',tag,fields=len(row['fields']))

            with check('stepper_tracking',tag):
                config(0,value=SEED);row=select('m');reset_actions();x,y,w,h=screen(row['stepper'])
                seat.pointer(x+w/2,y+h*.25);seat.mouse(272,True);time.sleep(.12)
                stamp('stepper-held',tag);seat.mouse(272,False)
                row=info();assert row['components']['minute']==22 and len(actions(0))==1,row
                stamp('stepper-released',tag)
                seat.pointer(x+w/2,y+h*.75);seat.mouse(272,True)
                try:time.sleep(.72);seat.pointer(x+w+30,y+h*.75);time.sleep(.22)
                finally:seat.mouse(272,False)
                row=info();assert len(actions(0))>=3 and row['components']['minute']<22,row
                stamp('stepper-repeat-cancel',tag);record('stepper_tracking',tag,actions=actions(0))

            with check('calendar_navigation',tag):
                # Modifier keys are measured at the native event boundary, avoiding
                # assumptions about the user's Command/Option remapping.
                app.send('focus-entry');state()
                option,opt_evidence=resolve_appkit_modifier(seat,app,'alternate_key','Super_L',1<<19)
                command,cmd_evidence=resolve_appkit_modifier(seat,app,'command_key','Alt_L',1<<20)
                row=config(1,value=SEED);nav=row['navigation'];reset_actions()
                click(nav[1]);click(nav[2]);row=info(1)
                assert row['display']['month']==3 and row['value']==SEED and not actions(1),row;stamp('next-month',tag)
                click(nav[0]);assert info(1)['display']['month']==2
                click(nav[2],option);row=info(1);assert row['display']['year']==2007 and row['display']['month']==2,row
                click(nav[0],command);row=info(1);assert row['display']['year']==1997,row
                seat.yes(f'key {option} 1');seat.yes(f'key {command} 1');time.sleep(.08)
                try:click(nav[2]);time.sleep(.08)
                finally:seat.yes(f'key {command} 0');seat.yes(f'key {option} 0')
                assert info(1)['display']['year']==1997 and not actions(1)
                click(nav[1]);assert info(1)['display']['year']==2006
                x,y=centre(nav[2]);seat.pointer(x,y);seat.mouse(272,True)
                try:time.sleep(.12);stamp('calendar-nav-held',tag);seat.pointer(x+150,y+60);time.sleep(.1)
                finally:seat.mouse(272,False)
                assert info(1)['display']['month']==2 and not actions(1)
                click(nav[2]);row=info(1);selected=next(d for d in row['days'] if d['day']==18)
                click(selected['rect']);row=info(1)
                assert row['components']=={'year':2006,'month':3,'day':18,'hour':10,'minute':21,'second':34} and len(actions(1))==1,row
                stamp('calendar-day',tag);record('calendar_navigation',tag,option=opt_evidence,command=cmd_evidence,selection=row['components'])

            with check('date_range',tag):
                row=config(2,mode=1,interval=86400*3,value=SEED);reset_actions()
                day=next(d for d in row['days'] if d['day']==16);other=next(d for d in row['days'] if d['day']==19)
                seat.pointer(*centre(day['rect']));seat.mouse(272,True)
                try:time.sleep(.08);seat.pointer(*centre(other['rect']));time.sleep(.1)
                finally:seat.mouse(272,False)
                row=info(2);assert row['components']['day']==16 and row['interval']==86400*3 and len(actions(2))==1,row
                stamp('graphical-range',tag);record('date_range',tag,selected=row['components'],interval=row['interval'])

            with check('clock_tracking',tag):
                row=config(1,value=SEED);click(row['navigation'][2]);row=info(1);reset_actions()
                cx,cy,cw,ch=screen(row['clock']);cx+=cw/2;cy+=ch/2
                def hand(degrees,radius=37):return cx+radius*math.sin(math.radians(degrees)),cy-radius*math.cos(math.radians(degrees))
                angle=21*6+34/10
                seat.pointer(*hand(angle));seat.mouse(272);assert info(1)['value']==SEED and not actions(1)
                seat.pointer(*hand(angle));seat.mouse(272,True)
                try:time.sleep(.1);seat.pointer(*hand(angle+20));time.sleep(.18);stamp('clock-drag',tag)
                finally:seat.mouse(272,False)
                row=info(1);assert row['value']==SEED+180 and row['display']['month']==3 and len(actions(1))>=1,row
                stamp('clock-released',tag);click(row['meridiem']);row=info(1)
                assert row['value']==SEED+180+12*3600 and row['display']['month']==3,row
                stamp('clock-meridiem',tag)
                tracked=actions(1)
                # At :00:11 the minute hand is 1.1 degrees clockwise from twelve.
                # Press one point to the other side of the pivot, then reverse
                # the experiment at :59:49. Stay clear of the other two hands.
                crossings=[]
                for direction in (-1,1):
                    seed=SEED-21*60-34-11*direction
                    clock=config(3,value=seed)
                    cx,cy=centre(clock['clock'])
                    reset_actions()
                    start=(round(cx)+direction,round(cy-37))
                    seat.pointer(*start)
                    seat.mouse(272,True)
                    try:
                        time.sleep(.1)
                        seat.pointer(*map(round,hand(20*direction)))
                        time.sleep(.16)
                        stamp('twelve-'+('forward' if direction>0 else 'backward'),tag)
                    finally:
                        seat.mouse(272,False)
                    after=info(3)['value']
                    assert after==seed+direction*180 and actions(3),(start,after,seed,actions(3))
                    crossings.append(dict(center=[cx,cy],press=start,before=seed,after=after))
                config(3,value=SEED)
                record('clock_tracking',tag,value=row['value'],actions=tracked,crossings=crossings)

            with check('localized_elements',tag):
                config(0,value=SEED,locale='de_DE',zone=3600,elements=0xfe)
                row=info();assert row['value']==SEED and row['components']['hour']==11 and row['locale']=='de_DE',row
                stamp('locale-zone',tag)
                # The time-zone flag is stored, while Tiger's text parser omits
                # a zone subfield. The zone still changes the actual date and time shown.
                without_zone=config(0,elements=0xee)
                assert without_zone['string']==row['string'],(without_zone,row)
                japanese=config(0,locale='ja_JP',zone=9*3600,elements=0xe0)
                row=config(0,elements=0x1e0)
                assert row['value']==SEED and row['elements']==0x1e0 and row['string']==japanese['string'],(row,japanese)
                stamp('era-japanese',tag)
                combined=config(0,locale='en_US',zone=0,elements=0xee)
                assert '2006' in combined['string'] and '10:21:34' in combined['string'] and ',' not in combined['string'],combined
                config(4,empty=True,value=None);assert info(4)['value'] is None and not info(4)['themed']
                config(4,elements=0x200,value=SEED);assert info(4)['elements']==0x200 and info(4)['value']==SEED
                calendar=config(2,locale='de_DE',calendar='gregorian',firstWeekday=7,
                    mode=0,interval=0,elements=0xe0,value=SEED)
                day=next(day for day in calendar['days'] if day['day']==1)
                # February 1, 2006 is a Wednesday, column four for a Saturday-first week.
                assert abs(day['rect'][0]-calendar['calendar'][0]-(4.5+4*18.5))<.01,calendar
                calendar=config(2,locale='en_US')
                day=next(day for day in calendar['days'] if day['day']==1)
                assert abs(day['rect'][0]-calendar['calendar'][0]-(4.5+4*18.5))<.01,calendar
                stamp('explicit-first-weekday',tag)
                record('localized_elements',tag,locale=row['locale'],elements=row['elements'],text=row['string'],
                    custom_first_weekday=7,first_day=day)

            with check('accessibility_value',tag):
                config(0,locale='en_US',zone=0,elements=0xee,value=SEED,min=1139912400,max=1139912520)
                node=native_accessible(0);props,=call(node,PROPERTIES,'GetAll','(s)',(VALUE,))
                interfaces,=call(node,ACCESSIBLE,'GetInterfaces')
                assert props['CurrentValue']==SEED and props['MinimumValue']==1139912400 and props['MaximumValue']==1139912520,props
                assert VALUE in interfaces and 'org.a11y.atspi.Action' not in interfaces,interfaces
                attr,=call(node,ACCESSIBLE,'GetAttributes');assert attr['date-time-components']==str(0xee),attr
                assert info()['axRole']=='AXDateTimeArea' and info()['axValue']==SEED and info()['axSettable']
                reset_actions();call(node,PROPERTIES,'Set','(ssv)',(VALUE,'CurrentValue',ax.GLib.Variant('d',1139912600.)))
                assert info()['value']==1139912520 and len(actions(0))==1
                call(node,PROPERTIES,'Set','(ssv)',(VALUE,'CurrentValue',ax.GLib.Variant('d',1139912520.)))
                assert len(actions(0))==2,'Unchanged valid original AX write must dispatch one action'
                illegal=app.query('invalid-ax','invalid-ax')
                assert illegal['name']=='NSAccessibilityException' and illegal['code']==-25201,illegal
                config(0,enabled=False);assert not info()['axSettable'];before=len(actions(0))
                try:call(node,PROPERTIES,'Set','(ssv)',(VALUE,'CurrentValue',ax.GLib.Variant('d',SEED)))
                except ax.GLib.Error:pass
                else:raise RuntimeError('Disabled date editor accepted an assistive write')
                click(info()['stepper']);assert info()['value']==1139912520 and len(actions(0))==before
                graph=native_accessible(2);assert not call(graph,COMPONENT,'GrabFocus')[0]
                record('accessibility_value',tag,properties=props,interfaces=interfaces,attributes=attr)

            with check('date_validation',tag):
                config(0,enabled=True,min=None,max=None,delegate=2,mode=1,value=SEED,interval=1800)
                node=native_accessible(0)
                reset_actions();call(node,PROPERTIES,'Set','(ssv)',(VALUE,'CurrentValue',ax.GLib.Variant('d',SEED+30.)))
                s=state();assert s['controls'][0]['value']==SEED+31 and s['controls'][0]['interval']==3600 and len(s['validations'])==1 and len(s['actions'])==1,s
                config(0,delegate=0,min=SEED-60,max=SEED+60);archive=app.query('archive','archive')
                assert archive['copy']==archive['decoded']==SEED+31 and archive['copyInterval']==archive['decodedInterval']==3600,archive
                assert archive['decodedMin']==SEED-60 and archive['decodedMax']==SEED+60,archive
                assert archive['originalAfterCopy']==SEED+31 and archive['originalTarget'],archive
                assert archive['copyDetached'] and archive['decodedTargetConditional'] and archive['decodedAction'],archive
                record('date_validation',tag,validation=s['validations'],archive=archive)

            with check('context_menu',tag):
                row=config(0,menu=False,enabled=True,delegate=0,mode=0,interval=0,min=None,max=None,value=SEED);reset_actions()
                def menu_snapshot():
                    return seat.command('popups'),{w['id'] for w in seat.command('windows') if w.get('visible')}
                prior=menu_snapshot();click(row['textArea'],button=273);time.sleep(.2)
                assert not seat.menu_surfaces(*prior) and not actions(0) and not info()['axActions']
                config(0,menu=True);row=info();x,y=centre(row['textArea']);prior=menu_snapshot()
                assert row['axActions']==[row['axShowMenuConstant']],row
                seat.pointer(x,y);seat.mouse(273,True)
                try:
                    menu=wait_until(lambda:seat.menu_surfaces(*prior),8)[0]
                    stamp('date-custom-menu',tag)
                    # The single action is centered inside client-side shadows.
                    # Include the ordinary held highlight before release.
                    seat.pointer(menu['x']+menu['width']/2,menu['y']+menu['height']/2)
                    stamp('date-menu-selection',tag)
                finally:seat.mouse(273,False)
                wait_until(lambda:not seat.menu_surfaces(*prior),5)
                def menu_dispatched():
                    sample=state()
                    return sample if sample['menuActions']==1 else None
                s=wait_until(menu_dispatched,5)
                assert s['menuActions']==1 and not s['actions'],s
                menu_accessible=native_accessible(0);interfaces,=call(menu_accessible,ACCESSIBLE,'GetInterfaces')
                assert 'org.a11y.atspi.Action' in interfaces,interfaces
                menu_actions,=call(menu_accessible,'org.a11y.atspi.Action','GetActions')
                assert [action[0] for action in menu_actions]==['show menu'],menu_actions
                prior=menu_snapshot()
                assert call(menu_accessible,'org.a11y.atspi.Action','DoAction','(i)',(0,))[0]
                wait_until(lambda:seat.menu_surfaces(*prior),8);stamp('date-accessible-menu',tag)
                seat.key(1);wait_until(lambda:not seat.menu_surfaces(*prior),5)
                s=state();assert s['menuActions']==1 and not s['actions'],s
                row=config(0,menu=False);assert not row['axActions']
                interfaces,=call(menu_accessible,ACCESSIBLE,'GetInterfaces')
                assert 'org.a11y.atspi.Action' not in interfaces,interfaces
                record('context_menu',tag,stock_absent=True,application_action=True,accessible_action=menu_actions,
                    original_action='AXShowMenu',native_action_constant=row['axShowMenuConstant'])

            with check('theme_roundtrip',tag):
                standard();row=info();identity=row['identity'];cell_identity=row['cellIdentity'];bounds=seat.rect(win(),row)
                baseline=seat.crop(stamp('tiger-before',tag),bounds).tobytes()
                theme('nextstep');wait_until(lambda:not info()['themed'],8)
                assert seat.crop(stamp('nextstep',tag),bounds).tobytes()!=baseline
                theme('tiger');wait_until(lambda:info()['themed'],8);time.sleep(.35)
                assert seat.crop(stamp('tiger-restored',tag),bounds).tobytes()==baseline
                row=info();assert row['identity']==identity and row['cellIdentity']==cell_identity and row['value']==SEED,row
                config(0,frame=[148,18,140,28]);stamp('constrained-date',tag)
                config(0,hidden=True);stamp('hidden-date',tag);config(0,hidden=False,frame=frames[0]);stamp('resized-restored',tag)
                assert info()['identity']==identity and info()['value']==SEED
                record('theme_roundtrip',tag,identity=identity,model=SEED)

            # Complete stock controls are drawn normally by AppKit. Retain
            # both its generated physical backing and the compositor capture.
            for state_case in recipe.get('complete_framebuffers',[]):
                with check(state_case['operation'],tag,fixture=state_case['id']):
                    ref=state_case['reference'];fixture=state_case['fixture']
                    app.send('focus-entry')
                    for i in range(5):send_config(i,hidden=True)
                    app.send('paper '+' '.join(map(str,ref['background'])))
                    index=fixture.get('index',0)
                    row=config(index,**dict(fixture['configuration'],hidden=False))
                    if fixture.get('focus'):
                        app.send('focus-entry')
                        assert state()['first']=='entry'
                        seat.key(15)
                        row=wait_until(lambda:(r if (r:=info(index))['focused'] else None),8)
                    local=fixture['crop']
                    stem=state_case['id']+'-'+tag
                    path=work/(stem+'-generated.rgba')
                    render=app.query('render '+json.dumps({'rect':local,'path':str(path)},separators=(',',':')),
                                     'native-render',timeout=12)
                    assert render['ok'] and render['scale']==ticks/120,render
                    generated=Image.frombytes('RGBA',tuple(map(int,render['size'])),path.read_bytes())
                    if generated.getchannel('A').getextrema()!=(255,255):
                        raise RuntimeError('Full control backing is not opaque')
                    generated=generated.convert('RGB');generated.save(work/(stem+'-generated.png'))
                    (work/(stem+'-generated.rgb')).write_bytes(generated.tobytes());path.unlink()
                    window=win();bounds=screen(local);backing=screen([4,248,local[2],local[3]])
                    seat.pointer(*centre([600,400,1,1]))
                    image=capture_presented(stem,ticks,row['presentation'],window)
                    crop,meta=rgb_layer_capture(image,bounds,ticks,backing,window)
                    crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                    meta.update(window=window,capture=stem,generated=render)
                    (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')

            with check('graphical_appearance',tag):
                for label in ('calendar','clock','combined'):
                    baseline=(work/(f'complete-{label}-{tag}-crop.rgb')).read_bytes()
                    disabled=(work/(f'complete-{label}-disabled-{tag}-crop.rgb')).read_bytes()
                    graphite=(work/(f'complete-{label}-graphite-{tag}-crop.rgb')).read_bytes()
                    assert baseline==disabled,(label,tag,'Graphical disablement changed the framebuffer')
                    assert baseline==graphite,(label,tag,'Graphite changed the graphical framebuffer')
                record('graphical_appearance',tag,enabled_disabled_byte_identical=True,blue_graphite_byte_identical=True)

            # Registered optical cases use the very same native fixture, with
            # the original material's allocation and measured backing. A full
            # reference comparison is supplied by the common installed adapter.
            for material in recipe.get('installed_layer',{}).get('states',[]):
                with check(material['operation'],tag,fixture=material['id']):
                    reference=cases[material['case']]['reference'];settings=material['fixture']
                    app.send('focus-entry')
                    for index in range(5):send_config(index,hidden=True)
                    app.send('paper '+' '.join(map(str,reference['background'])))
                    index=settings.get('index',0)
                    for before in settings.get('before',[]):send_config(index,**before)
                    values=dict(settings['configuration'],hidden=False)
                    if settings['rect']=='textArea':values['clipAfterText']=True
                    row=config(index,**values)
                    if settings.get('focus'):
                        seat.key(15);row=info(index);assert row['focused'],row
                    box=row[settings['rect']] if settings['rect']!='frame' else [row[k] for k in ('x','y','w','h')]
                    if 'part' in settings:box=box[settings['part']]
                    margin=settings.get('margin',0);bw,bh=cases[material['case']]['cell_size']
                    if 'body' in settings:assert all(abs(a-b)<.01 for a,b in zip(box[2:],settings['body'])),(material,box)
                    x,y,_,_=screen(box);bounds=(x-margin,y-margin,bw,bh)
                    backing=screen([350,250,bw,bh]);window=win();stem=material['id']+'-'+tag
                    render_pending(stem)
                    if settings.get('held'):
                        seat.pointer(*centre(box))
                        before=capture_presented(stem+'-unheld',ticks,row['presentation'],window)
                        baseline,_=rgb_layer_capture(before,bounds,ticks,backing,window,bottom_origin=not row['flipped'])
                        seat.mouse(272,True);time.sleep(.12)
                    try:
                        image=capture_presented(stem,ticks,row['presentation'],window)
                        crop,meta=rgb_layer_capture(image,bounds,ticks,backing,window,bottom_origin=not row['flipped'])
                        if settings.get('held'):
                            previous=None
                            for attempt in range(24):
                                current=crop.tobytes()
                                if current!=baseline.tobytes() and current==previous:break
                                previous=current;time.sleep(.06)
                                image=capture_presented(stem,ticks,row['presentation'],window)
                                crop,meta=rgb_layer_capture(image,bounds,ticks,backing,window,bottom_origin=not row['flipped'])
                            else:raise RuntimeError(f'The held material did not reach a stable pressed frame for {stem}')
                        crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                        meta.update(window=window,capture=stem,presentation=row['presentation']);(work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
                    finally:
                        if settings.get('held'):
                            seat.pointer(x+160,y+48);seat.mouse(272,False);time.sleep(.15)
        app.send('restore-keyboard');app.close();app=None
        review_real_date_pane(seat,ax,work,scales,record,env)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        try:
            if app:
                try:
                    if app.proc.poll() is None:app.send('restore-keyboard')
                finally:app.close()
        finally:
            try:
                if reader is not None:ax.screen_reader_enabled(reader)
            finally:
                try:
                    mode=original_keyboard['mode']
                    restored_keyboard=keyboard('unset' if mode is None else str(mode))
                finally:
                    seat.scale(original_scale);theme(original['theme'])
                    (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale'],
                        'screen_reader':ax.screen_reader_enabled() if reader is not None else None,
                        'keyboard':keyboard()})+'\n');save()
                assert restored_keyboard==original_keyboard,(original_keyboard,restored_keyboard)


def review_real_date_pane(seat,ax,work,scales,record,env):
    """Use the installed Date & Time pane, reverting every pending time edit."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def settings():
        output=subprocess.check_output(['timedatectl','show','--property=Timezone','--property=NTP'],text=True,env=env)
        return dict(line.split('=',1) for line in output.splitlines() if '=' in line)
    initial=settings()
    def bounds(service,path):
        (x,bottom,w,h),=ax.call(ax.bus,service,path,COMPONENT,'GetExtents',ax.GLib.Variant('(u)',(0,)))
        return x,seat.head()['height']-bottom-h,w,h
    def visible_nodes():
        for service,path,name,role in ax.nodes(window('Date & Time')['pid']):
            try:states,=ax.call(ax.bus,service,path,ACCESSIBLE,'GetState')
            except ax.GLib.Error:continue
            if states[0]&(1<<25):yield service,path,name,role
    def button(name):return wait_until(lambda:ax.find(window('Date & Time')['pid'],name),8)
    def hit(target):
        x,y,w,h=bounds(*target[:2]);click(x+w/2,y+h/2)
    def state(name):return ax.button(window('Date & Time')['pid'],name)
    def lock_click():
        w=window('Date & Time');click(w['x']+w.get('frame_left',0)+34,w['y']+w['frame_height']-37)
    def date_nodes():
        return [(s,p,n,bounds(s,p)) for s,p,n,r in visible_nodes() if r=='date editor']
    def current_tab():
        nodes=list(visible_nodes())
        names={name for _,_,name,_ in nodes}
        if sum(role=='date editor' for _,_,_,role in nodes)==4:return 'Date & Time'
        if 'Set time zone automatically using current location' in names:return 'Time Zone'
        if 'Show date and time in the Dock' in names:return 'Clock'
        return None
    def select_tab(name,*,repeat=False):
        if not repeat and current_tab()==name:return
        target=next(((s,p) for s,p,n,r in visible_nodes() if n==name and r=='page tab'),None)
        if target:hit(target)
        else:
            # The stock tabs have no AT-SPI labels in the current bridge.
            # Their normal layout is the one measured in the cumulative
            # Date & Time pane review.
            w=window('Date & Time')
            click(w['x']+w['frame_width']/2+{'Date & Time':-71,'Time Zone':19,'Clock':91}[name],
                  w['y']+w.get('frame_top',23)+70)
        wait_until(lambda:current_tab()==name,10)
    def value(node):
        return ax.call(ax.bus,*node[:2],PROPERTIES,'Get',ax.GLib.Variant('(ss)',(VALUE,'CurrentValue')))[0]
    def capture(name):
        w=seat.keep_visible(window('Date & Time'));image=seat.capture(name)
        seat.crop(image,(w['x'],w['y'],w['frame_width'],w['frame_height'])).save(work/(name+'-window.png'))
    seat.scale(120);overview=seat.keep_visible(window('System Preferences'))
    click(overview['x']+overview['frame_width']*.75,overview['y']+overview['frame_height']-58)
    destination=ax.find(overview['pid'],'Date & Time') or ax.find(overview['pid'],'Date & Time Preferences')
    if destination:hit(destination)
    else:click(overview['x']+128,overview['y']+410)
    seat.keep_visible(window('Date & Time'))
    original_tab=wait_until(current_tab,10)
    capture('real-date-before')
    select_tab('Date & Time')
    if state('Save')['enabled'] or state('Revert')['enabled']:
        raise RuntimeError('Date & Time has a preexisting pending edit')
    opened_unlocked=False;automatic='Set date and time automatically:';changed_ntp=False;owns_pending=False
    try:
        if not state(automatic)['enabled']:
            unlock=ax.find(window('Date & Time')['pid'],'Unlock…')
            if unlock:hit(unlock)
            else:lock_click()
            wait_until(lambda:state(automatic)['enabled'],8);opened_unlocked=True
        if initial['NTP']=='yes':
            hit(button(automatic));changed_ntp=True;wait_until(lambda:settings()['NTP']=='no',12)
        assert not state('Save')['enabled'] and not state('Revert')['enabled'], 'Date & Time has preexisting pending edits'
        for tag,ticks in scales:
            try:
                seat.scale(ticks);seat.keep_visible(window('Date & Time'));seat.wait_native_backing(lambda:window('Date & Time'),ticks,timeout=15)
                # Clicking the current tab enters keyboard focus drawing.
                # A stale tab implementation can leave the model live but
                # freeze the whole window, including the moving clock.
                select_tab('Date & Time',repeat=True)
                capture('real-date-reselected-'+tag)
                assert not state('Revert')['enabled'] and not state('Save')['enabled']
                nodes=wait_until(lambda:(rows if len(rows:=date_nodes())==4 else None),10)
                text_date=next(n for n in nodes if n[2]=='Date' and n[3][3]<40)
                x,y,w,h=text_date[3];before=value(text_date)
                owns_pending=True;click(x+w-9,y+h*.4)
                wait_until(lambda:state('Revert')['enabled'],8)
                pending=[value(n) for n in nodes];assert max(pending)-min(pending)<.5 and abs(pending[0]-before)>.5,pending
                capture('real-date-stepper-'+tag);hit(button('Revert'));wait_until(lambda:not state('Revert')['enabled'],8);owns_pending=False
                nodes=date_nodes();calendar=next(n for n in nodes if n[2]=='Date' and n[3][3]>=100)
                x,y,w,h=calendar[3]
                # The original pane's first graphical click starts a manual
                # edit before forwarding month browsing to the stock picker.
                before=value(calendar);owns_pending=True;click(x+35,y+11)
                wait_until(lambda:state('Revert')['enabled'],8)
                frozen=[value(n) for n in nodes]
                assert max(frozen)-min(frozen)<.5 and abs(frozen[0]-before)<=2.,frozen
                capture('real-date-calendar-nav-'+tag)
                time.sleep(1.3)
                assert [value(n) for n in nodes]==frozen, 'Calendar navigation lost the paused model'
                click(x+70,y+84);changed=[value(n) for n in nodes]
                assert max(changed)-min(changed)<.5 and abs(changed[0]-frozen[0])>=86400.,changed
                capture('real-date-day-'+tag);hit(button('Revert'));wait_until(lambda:not state('Revert')['enabled'],8);owns_pending=False

                clock=next(n for n in date_nodes() if n[2]=='Time' and n[3][3]>=100)
                x,y,w,h=clock[3];cx=x+61;cy=y+h-61.5
                def hand_date():
                    now=datetime.fromtimestamp(value(clock),ZoneInfo(initial['Timezone']))
                    angle=now.minute*6+now.second/10
                    return (angle,now) if abs((angle-now.second*6+180)%360-180)>10 else None
                angle,now=wait_until(hand_date,12)
                def hand(degrees):
                    angle=math.radians(degrees)
                    return round(cx+37*math.sin(angle)),round(cy-37*math.cos(angle))
                clock_before=value(clock)
                hand_interior=(cx-24,cy-24,48,48)
                def observe_clock_drag(start_angle,delta,name):
                    seat.pointer(*hand(start_angle))
                    seat.mouse(272,True)
                    try:
                        time.sleep(.09)
                        held=seat.capture(name+'-held')
                        frame,sample=seat.measure_frame_change(
                            lambda:seat.pointer(*hand(start_angle+delta)),held,hand_interior,name)
                        elapsed=(time.monotonic_ns()-sample['input_ns'])/1e9
                        time.sleep(max(0.,.18-elapsed))
                    finally:
                        seat.mouse(272,False)
                    frame.save(work/(name+'-first-frame.png'))
                    return sample
                owns_pending=True
                first=observe_clock_drag(angle,24,'real-date-clock-drag-'+tag)
                def changed_clock():
                    current=value(clock)
                    return current if abs(current-clock_before)>30 else None
                clock_after=wait_until(changed_clock,8)
                clock_drag_model_seconds=(time.monotonic_ns()-first['input_ns'])/1e9
                moved=datetime.fromtimestamp(clock_after,ZoneInfo(initial['Timezone']))
                second=observe_clock_drag(moved.minute*6+moved.second/10,-18,'real-date-clock-repeat-'+tag)
                def repeated_clock():
                    v=value(clock)
                    return v if abs(v-clock_after)>30 else None
                repeated=wait_until(repeated_clock,8)
                assert abs(repeated-clock_after)>30
                wait_until(lambda:state('Revert')['enabled'],8);capture('real-date-clock-'+tag)
                hit(button('Revert'));wait_until(lambda:not state('Revert')['enabled'],8);owns_pending=False
                capture('real-date-reverted-'+tag)
                record('real_application',tag,reselected=True,pending=pending,graphical_first_click_frozen=frozen,
                    graphical_day=changed,clock_change_seconds=clock_after-clock_before,
                    clock_drag_model_seconds=clock_drag_model_seconds,clock_drag_first_observed_frame_ms=first['first_changed_frame_ms'],
                    drag_frames=[first,second],repeated_clock_change_seconds=repeated-clock_after,
                    all_controls=len(nodes),initial_tab=original_tab,reverted=True)
            except Exception as error:
                record('real_application',tag,'failed',error=str(error),traceback=traceback.format_exc(limit=6))
                capture('failure-real-date-'+tag)
                if owns_pending and state('Revert')['enabled']:
                    hit(button('Revert'))
                    wait_until(lambda:not state('Revert')['enabled'],8)
                owns_pending=False
    finally:
        if seat.window('Date & Time'):
            if owns_pending and state('Revert')['enabled']:hit(button('Revert'));wait_until(lambda:not state('Revert')['enabled'],8)
            if changed_ntp and settings()['NTP']!=initial['NTP']:hit(button(automatic));wait_until(lambda:settings()['NTP']==initial['NTP'],12)
            if opened_unlocked:
                lock=ax.find(window('Date & Time')['pid'],'Lock')
                if lock:hit(lock)
                else:lock_click()
                wait_until(lambda:not state(automatic)['enabled'],8)
            select_tab(original_tab)
            capture('real-date-restored');hit(button('Show All'));window('System Preferences')
        if settings()!=initial:raise RuntimeError(f'Date & Time settings were not restored: {settings()} vs {initial}')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('compile','review'))
    parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path)
    parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.action=='compile':compile_probes(args.work,'date-picker-native.m')
    else:review(args.session,args.work)


if __name__=='__main__':main()
