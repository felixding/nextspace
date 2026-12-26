"""Qualify native NSLevelIndicator drawings and original control services."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility,Probe,Seat,SCALES,environment,wait_until
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root,work):
    seat=Seat(root,work);env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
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
    def record(op,tag,status='passed',**evidence):
        rows.append(dict(toolkit='GNUstep',operation=op,scale_case=tag,status=status,**evidence));save()
        print(f'{tag} {op}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'levels');app.send('full-keyboard')
        def win():return wait_until(lambda:seat.window('Level Indicator Qualification GNUstep'),8)
        def paper(rgb):app.send('paper '+' '.join(map(str,rgb)))
        def slot(index,ref):
            keys=('style','width','height','minimum','maximum','value','warning','critical','ticks','major','above','highlighted','windowX','graphite')
            values=[int(ref[k]) if isinstance(ref[k],bool) else ref[k] for k in keys]
            app.send('slot '+str(index)+' '+' '.join(map(str,values)))
        def configure(name):
            case=cases[name];ref=case['reference']
            app.send('focus-entry');app.send('clear');paper(ref['background']);slot(0,ref)
            info=app.state()['controls'][0];verify(info,ref,False);return info
        def command(line):
            app.send(line);return app.state()['controls'][0]
        def verify(info,ref,focused):
            assert [info['w'],info['h']]==[ref['width'],ref['height']],info
            assert info['style']==ref['style'] and info['value']==ref['value'] and bool(info['highlighted'])==ref['highlighted'],info
            assert not info['hidden'] and info['enabled'] and bool(info['focused'])==focused,info
            assert int(info['windowX'])%2==ref['windowX']%2,(info,ref)
        def focus():
            app.send('focus-entry');assert app.state()['first']=='entry'
            for _ in range(4):
                seat.key(15);time.sleep(.09)
                info=app.state()['controls'][0]
                if info['focused']:return info
            raise RuntimeError('Ordinary Tab traversal did not enter the level indicator')
        def near(value,target):return abs(value-target)<.2
        def reset_actions():
            app.send('reset-actions');assert not app.state()['actions']
        def click(info,fraction=.5,button=272):
            x,y,w,h=seat.rect(win(),info);seat.pointer(x+w*fraction,y+h/2);time.sleep(.06);seat.mouse(button,True)
            try:time.sleep(.09)
            finally:seat.mouse(button,False)
            return app.state()
        def capture(frame,screen,stem,ticks,info,window,focused=False):
            x,y,w,h=seat.rect(window,info);pad=4 if focused else 0
            bounds=(x-pad,y-pad,w+2*pad,h+2*pad)
            backing=seat.rect(window,{'x':info['x']-pad,'y':370,'w':bounds[2],'h':bounds[3]})
            crop,meta=rgb_layer_capture(frame,bounds,ticks,backing,window,bottom_origin=not info['flipped'])
            crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=window,capture=screen);(work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            return crop
        def accessible_level():return next(((s,p) for s,p,name,role in ax.nodes(app.proc.pid) if name=='Qualification level 0' and role=='slider'),None)
        for tag,ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:continue
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            values={}
            for name,expected in [('relevance_neutral_4',[120,12]),('continuous_neutral_4',[120,16]),
              ('discrete_neutral_4',[119,18]),('rating_neutral_4',[130,13])]:
                info=configure(name);assert info['natural']==expected,info
                measured=command('natural');assert [measured['w'],measured['h']]==expected,measured;values[name]=expected
            info=configure('continuous_neutral_height17');assert info['natural']==[120,23] and [v['value'] for v in info['ticks']]==[0,2.5,5,7.5,10],info
            record('natural_geometry',tag,geometry=values,major_ticks=info['ticks'])

            info=configure('continuous_neutral_4');app.send('tracking 0');reset_actions()
            s=click(info,.25);assert near(s['controls'][0]['value'],2.5) and len(s['actions'])==1,s
            app.send('tracking 1');reset_actions();x,y,w,h=seat.rect(win(),info)
            seat.pointer(x+w*.25,y+h/2);time.sleep(.05);seat.mouse(272,True)
            try:
                time.sleep(.12);seat.pointer(x+w*.75,y+h/2);time.sleep(.12);seat.pointer(x+w+12,y+h/2);time.sleep(.1)
            finally:seat.mouse(272,False)
            s=app.state();actions=s['actions'];assert near(s['controls'][0]['value'],10) and len(actions)>=3,actions
            assert near(actions[0]['value'],2.5) and near(actions[-1]['value'],10),actions
            record('input_tracking',tag,actions=actions)
            info=configure('continuous_neutral_4');focus();reset_actions()
            for key,value in [(106,5),(104,6),(107,10),(102,0),(103,1),(108,0)]:
                seat.key(key);time.sleep(.07);s=app.state();assert s['controls'][0]['value']==value,(key,s)
            assert len(s['actions'])==6,s
            seat.key(15);wait_until(lambda:app.state()['first']=='next',5)
            record('keyboard_focus',tag,actions=s['actions'])
            info=configure('continuous_neutral_4');reset_actions();s=click(info,.5,273)
            assert s['controls'][0]['value']==4 and not s['actions'],s
            record('context_click',tag)

            info=configure('continuous_neutral_4');service,path=wait_until(accessible_level,8)
            props_iface='org.freedesktop.DBus.Properties';value_iface='org.a11y.atspi.Value';action_iface='org.a11y.atspi.Action';accessible='org.a11y.atspi.Accessible'
            def call(interface,method,signature=None,args=()):
                return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
            props,=call(props_iface,'GetAll','(s)',(value_iface,))
            assert props['MinimumValue']==0 and props['MaximumValue']==10 and props['CurrentValue']==4 and props['MinimumIncrement']==1,props
            assert info['axValueSettable'] and info['axRole'] in ('AXSlider','NSAccessibilitySliderRole'),info
            interfaces,=call(accessible,'GetInterfaces');assert value_iface in interfaces and action_iface in interfaces,interfaces
            actions,=call(action_iface,'GetActions');assert [a[0] for a in actions]==['increment','decrement'],actions
            reset_actions();call(props_iface,'Set','(ssv)',(value_iface,'CurrentValue',ax.GLib.Variant('d',7.5)))
            assert app.state()['controls'][0]['value']==7.5
            assert call(action_iface,'DoAction','(i)',(0,))[0] and app.state()['controls'][0]['value']==8.5
            assert call(action_iface,'DoAction','(i)',(1,))[0] and app.state()['controls'][0]['value']==7.5
            call(props_iface,'Set','(ssv)',(value_iface,'CurrentValue',ax.GLib.Variant('d',15.)))
            assert app.state()['controls'][0]['value']==15.
            assert call(action_iface,'DoAction','(i)',(0,))[0] and app.state()['controls'][0]['value']==10.
            app.send('enabled 0');info=app.state()['controls'][0];assert not info['axValueSettable']
            try:call(props_iface,'Set','(ssv)',(value_iface,'CurrentValue',ax.GLib.Variant('d',5.)))
            except ax.GLib.Error:pass
            else:raise RuntimeError('Disabled level accepted an accessibility write')
            assert not call(action_iface,'DoAction','(i)',(1,))[0]
            assert click(info,.5)['controls'][0]['value']==10.
            record('accessibility_value',tag,properties=props,actions=actions)
            configure('rating_neutral_4');info=command('custom');assert [info['w'],info['h']]==[90,9],info
            window=win();frame=seat.capture('custom-'+tag+'-screen');im=capture(frame,'custom-'+tag,'custom-'+tag,ticks,info,window,False)
            magenta=sum(1 for pixel in im.getdata() if tuple(pixel)==(255,0,255))
            assert magenta>=4*int(8*ticks/120)**2,(magenta,ticks)
            record('custom_rating_image',tag,magenta_pixels=magenta,natural=[90,9])
            info=configure('continuous_neutral_4');bounds=seat.rect(win(),info);seat.pointer(bounds[0]+bounds[2]+20,bounds[1])
            original_pixels=seat.crop(seat.capture('tiger-'+tag),bounds).tobytes()
            def visual(name,match):return (seat.crop(seat.capture(name+'-'+tag),bounds).tobytes()==original_pixels)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),8);theme('tiger');wait_until(lambda:visual('tiger-return',True),8)
            assert app.state()['controls'][0]['identity']==info['identity'];record('theme_roundtrip',tag)

            # Capture the same real control class under every registered optical state.
            states=recipe['installed_layer']['states']
            colors=tuple(dict.fromkeys(tuple(cases[s['case']]['reference']['background']) for s in states))
            for color in colors:
                selections=[s for s in states if tuple(cases[s['case']]['reference']['background'])==color and not cases[s['case']]['reference']['focused']]
                capacity=8 if ticks>=210 else 16
                for offset in range(0,len(selections),capacity):
                    batch=selections[offset:offset+capacity];app.send('focus-entry');app.send('clear');paper(color)
                    for i,s in enumerate(batch):slot(i,cases[s['case']]['reference'])
                    controls=app.state(timeout=20)['controls'];window=win()
                    for i,s in enumerate(batch):verify(controls[i],cases[s['case']]['reference'],False)
                    seat.pointer(window['x']+window['frame_width']+12,window['y']+10);time.sleep(.12)
                    label=f'grid-{color[0]}-{offset}-{tag}';frame=seat.capture(label+'-screen')
                    for i,s in enumerate(batch):capture(frame,label,s['id']+'-'+tag,ticks,controls[i],window)
            for state in (s for s in states if cases[s['case']]['reference']['focused']):
                ref=cases[state['case']]['reference'];configure(state['case']);info=focus();verify(info,ref,True)
                window=win();seat.pointer(window['x']+window['frame_width']+12,window['y']+10)
                stem=state['id']+'-'+tag;frame=seat.capture(stem+'-screen');capture(frame,stem,stem,ticks,info,window,True)
                app.send('focus-entry');wait_until(lambda:not app.state()['controls'][0]['focused'],5)
        app.send('restore-keyboard');app.close();app=None
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:
            try:app.send('restore-keyboard')
            finally:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'level-native.m')
    else:review(args.session,args.work)

if __name__=='__main__':main()
