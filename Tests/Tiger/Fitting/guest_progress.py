"""Exercise stock NSProgressIndicator styles and capture all registered phases."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root, work):
    seat=Seat(root,work)
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text())
    runtime['tiger_binary_sha256']=sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe=json.loads((work/'recipe.json').read_text())
    cases={case['id']:case for case in recipe['cases']}
    registrations=recipe['installed_layer']['states']
    spinning=recipe['installed_layer'].get('spinning',False)
    regular='regular_active' if spinning else 'regular_blue_empty'
    small='small_active' if spinning else 'small_blue_empty'
    full=regular if spinning else 'regular_blue_full'
    busy=regular if spinning else 'regular_blue_busy'
    partial=regular if spinning else 'regular_blue_partial'
    rows=[]
    app=reader=None

    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return reply

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':rows,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation,tag,status='passed',**evidence):
        rows.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save()
        print(f'{tag} {operation}: {status}',flush=True)

    original=theme()
    original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120)
        ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'progress')

        def win():return wait_until(lambda:seat.window('Progress Qualification GNUstep'),8)

        def activate(active):
            app.send('active' if active else 'inactive')
            wait_until(lambda:bool(app.state()['active'])==active,6)

        def slot(index,ref,phase=0):
            height=ref.get('height',12 if ref['size']==1 else 20)
            app.send(f"slot {index} {ref['size']} {int(ref.get('graphite',False))} "
                f"{int(ref.get('busy',spinning))} {ref.get('fraction',0)} {phase} "
                f"{ref['width']} {height} {int(spinning)}")

        def configure(name,phase=0):
            app.send('clear');slot(0,cases[name]['reference'],phase)
            info=app.state()['controls'][0]
            assert info['phase']==phase and not info['hidden'],info
            return info

        def command(line):
            app.send(line)
            return app.state()['controls'][0]

        def click(rect,button=272):
            x,y,w,h=seat.rect(win(),rect)
            seat.pointer(x+w/2,y+h/2);time.sleep(.04)
            seat.mouse(button,True)
            try:time.sleep(.07)
            finally:seat.mouse(button,False)

        def capture(frame,screen_name,stem,ticks,info,window):
            bounds=seat.rect(window,info)
            x,y,w,h=bounds
            paper=seat.rect(window,{'x':info['x'],'y':340,'w':w,'h':h})
            crop,meta=rgb_layer_capture(frame,bounds,ticks,paper,window,bottom_origin=not info['flipped'])
            crop.save(work/(stem+'-crop.png'))
            (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=window,capture=screen_name)
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            return crop.tobytes()

        def visible_image(stem,ticks,info):
            window=win()
            frame=seat.capture(stem)
            return capture(frame,stem,stem,ticks,info,window)

        def verify_geometry(info,ref,phase):
            assert [info['w'],info['h']]==[ref['width'],ref.get('height',12 if ref['size']==1 else 20)],info
            assert info['phase']==phase and not info['hidden'] and not info['focusable'],info
            assert bool(info['spinning'])==spinning,info
            assert bool(info['indeterminate'])==ref.get('busy',spinning) and info['value']==ref.get('fraction',0)*100,info

        def find_accessible():
            nodes=list(ax.nodes(app.proc.pid))
            return next(((s,p) for s,p,name,role in nodes
                if role=='progress bar' and name=='Qualification progress 0'),None)

        for tag,ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:continue
            seat.scale(ticks);seat.keep_visible(win());activate(True)
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            geometry={}
            sizes=(regular,small,'mini_active','regular18_active','small18_active') if spinning else (regular,small)
            for case_id in sizes:
                info=configure(case_id);verify_geometry(info,cases[case_id]['reference'],0)
                geometry[case_id]=[info['w'],info['h']]
            record('natural_geometry',tag,geometry=geometry)
            if not spinning:
                configure(regular)
                r=command('value 25');assert r['value']==25 and r['running'],r
                r=command('value 75');assert r['value']==75 and r['running'],r
                r=command('value 120');assert r['value']==100 and not r['running'],r
                r=command('value -20');assert r['value']==0 and not r['running'],r
                r=command('range -10 10');assert r['minimum']==-10 and r['maximum']==10,r
                r=command('value 4');assert r['value']==4 and r['running'] and r['axValue']==.2,r
                r=command('value 10');assert r['value']==10 and not r['running'],r
                record('range_transitions',tag)
            info=configure(regular)
            app.send('focus-entry');assert app.state()['first']=='entry'
            click(info);assert app.state()['first']=='entry'
            visited=[]
            for _ in range(5):
                seat.key(15);time.sleep(.08)
                visited.append(app.state()['first'])
                assert visited[-1]!='progress',visited
                if visited[-1]=='next':break
            assert visited[-1]=='next',visited
            record('keyboard_focus',tag,focus=visited)
            info=configure(full)
            before=app.state()['controls'][0]['value'];click(info,273)
            assert app.state()['controls'][0]['value']==before
            record('context_click',tag)

            # A real accessibility client observes the read-only native range.
            info=configure(partial)
            service,path=wait_until(find_accessible,8)
            accessible='org.a11y.atspi.Accessible';component='org.a11y.atspi.Component'
            properties='org.freedesktop.DBus.Properties';value_interface='org.a11y.atspi.Value'
            def call(interface,method,signature=None,args=()):
                return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
            props,=call(properties,'GetAll','(s)',(value_interface,))
            initial_value=0. if spinning else .5
            assert props['MinimumValue']==0 and props['MaximumValue']==1 and props['CurrentValue']==initial_value,props
            assert info['axRoleKind']==('busy' if spinning else 'progress') and info['axValue']==initial_value and not info['axSettable'],info
            interfaces,=call(accessible,'GetInterfaces')
            assert value_interface in interfaces and 'org.a11y.atspi.Action' not in interfaces,interfaces
            assert not call(component,'GrabFocus')[0]
            try:
                call(properties,'Set','(ssv)',(value_interface,'CurrentValue',ax.GLib.Variant('d',70.)))
            except ax.GLib.Error:pass
            else:raise RuntimeError('Progress value was writable by accessibility')
            assert app.state()['controls'][0]['value']==(0 if spinning else 50)
            events=[]
            def changed(*args):
                result=args[5].unpack()
                if result[0]=='accessible-value':events.append(result)
            subscription=ax.bus.signal_subscribe(service,'org.a11y.atspi.Event.Object','PropertyChange',
                path,None,ax.Gio.DBusSignalFlags.NONE,changed)
            try:
                if spinning:
                    click(app.state()['start'])
                    wait_until(lambda:app.state()['controls'][0]['running'],5)
                else:command('value 75')
                def notified():
                    context=ax.GLib.MainContext.default()
                    while context.pending():context.iteration(False)
                    return events
                wait_until(notified,5)
                assert call(properties,'GetAll','(s)',(value_interface,))[0]['CurrentValue']==(1. if spinning else .75)
                if spinning:
                    click(app.state()['stop'])
                    wait_until(lambda:not app.state()['controls'][0]['running'],5)
                    assert call(properties,'GetAll','(s)',(value_interface,))[0]['CurrentValue']==0.
            finally:ax.bus.signal_unsubscribe(subscription)
            record('accessibility_value',tag,properties=props,events=events)

            # Click ordinary Start and Stop controls in the stock window.
            # Every captured clock frame is compared with its independently
            # generated phase by the same installed comparator.
            clock_captures={}
            live_cases=tuple(dict.fromkeys(state['case'] for state in registrations if 'phase_candidates' in state))
            for case_id in live_cases:
                info=configure(case_id)
                before=app.state()
                click(before['start'])
                wait_until(lambda:app.state()['controls'][0]['running'],5)
                digests=[]
                for sample in range(3):
                    time.sleep(.12)
                    stem=f'{case_id}_clock_{sample}-{tag}'
                    frame=seat.capture(stem+'-screen')
                    crop=capture(frame,stem,stem,ticks,info,win())
                    digests.append(sha256(crop).hexdigest())
                assert len(set(digests))>=2,(case_id,digests)
                after=app.state()
                assert after['starts']==before['starts']+1
                expected_role='busy' if spinning or cases[case_id]['reference']['busy'] else 'progress'
                assert after['controls'][0]['axRoleKind']==expected_role,after['controls'][0]
                click(after['stop'])
                wait_until(lambda:not app.state()['controls'][0]['running'],5)
                clock_captures[case_id]=digests
            record('timer_animation',tag,captures=clock_captures)
            info=configure(busy)
            assert command('hide-stopped')['hidden']
            stem='stopped-hidden-'+tag
            window=win();hidden=seat.capture(stem+'-screen')
            x,y,w,h=seat.rect(window,info)
            blank,_=rgb_layer_capture(hidden,(x,y,w,h),ticks,seat.rect(window,{'x':info['x'],'y':340,'w':w,'h':h}),window)
            assert blank.getextrema()==((255,255),(255,255),(255,255)),blank.getextrema()
            assert not command('show-stopped')['hidden']
            record('stopped_visibility',tag)

            # Verify switching the session drawing theme does not rebuild the control.
            info=configure(full);bounds=seat.rect(win(),info)
            seat.pointer(bounds[0]+220,bounds[1]+22)
            original_pixels=seat.crop(seat.capture('tiger-'+tag),bounds).tobytes()
            def visual(label,match):
                pixels=seat.crop(seat.capture(label+'-'+tag),bounds).tobytes()
                return (pixels==original_pixels)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),8)
            theme('tiger');wait_until(lambda:visual('tiger-return',True),8)
            assert app.state()['controls'][0]['identity']==info['identity']
            record('theme_roundtrip',tag)

            # Capture a complete grid of real stock controls in one framebuffer
            # rather than transferring a full desktop separately for every phase.
            static=[state for state in registrations if 'phase' in state]
            for active in (True,False):
                activate(active)
                selection=[state for state in static if cases[state['case']]['reference']['active']==active]
                capacity=8 if ticks>=210 else 16
                for offset in range(0,len(selection),capacity):
                    batch=selection[offset:offset+capacity]
                    app.send('clear')
                    for index,state in enumerate(batch):slot(index,cases[state['case']]['reference'],state['phase'])
                    controls=app.state(timeout=20)['controls']
                    for index,state in enumerate(batch):
                        verify_geometry(controls[index],cases[state['case']]['reference'],state['phase'])
                    window=win()
                    seat.pointer(window['x']+window['frame_width']+12,window['y']+10)
                    time.sleep(.12)
                    screen_name=f'grid-{int(active)}-{offset}-{tag}'
                    frame=seat.capture(screen_name+'-screen')
                    for index,state in enumerate(batch):
                        capture(frame,screen_name,state['id']+'-'+tag,ticks,controls[index],window)
                app.send('clear')
        app.close();app=None
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n')
        save()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['compile','review'])
    parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path)
    parser.add_argument('--toolkit',action='append')
    parser.add_argument('--operation',action='append')
    args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'progress-native.m')
    else:review(args.session,args.work)


if __name__=='__main__':main()
