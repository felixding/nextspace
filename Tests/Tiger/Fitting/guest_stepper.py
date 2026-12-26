"""Qualify stock NSStepper geometry, native tracking, and accessibility."""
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
    stage=Path(runtime['stage'])
    runtime['tiger_binary_sha256']=sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe=json.loads((work/'recipe.json').read_text())
    sizes=((19,27),(15,22),(13,15))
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
        app=Probe(work,[str(work/'probe-native')],env,'steppers')

        def win():return wait_until(lambda:seat.window('Stepper Qualification GNUstep'),8)

        def activate(active):
            app.send('active' if active else 'inactive')
            wait_until(lambda:bool(app.state()['active'])==active,6)

        def set_control(index=0,value=4,enabled=True,repeat=True,wrap=True):
            app.send(f'set {index} {value} {int(enabled)} {int(repeat)} {int(wrap)}')
            info=app.state()['controls'][index]
            assert info['value']==value and bool(info['enabled'])==enabled,info
            return info

        def point(info,down=False):
            x,y,w,h=seat.rect(win(),info)
            return x+w/2,y+h*(.75 if down else .25)

        def click(info,down=False):
            seat.pointer(*point(info,down));time.sleep(.04)
            seat.mouse(272,True)
            try:time.sleep(.07)
            finally:seat.mouse(272,False)
            app.state()

        def actions(before,index=0):
            app.state()
            return [r for r in app.rows[before:] if r.get('event')=='action' and r['index']==index]

        def values(before,index=0):return [r['value'] for r in actions(before,index)]

        def capture(stem,ticks,info,extended=False,held=False):
            window=win();x,y,w,h=seat.rect(window,info)
            if extended:x+=21;y+=9;w,h=sizes[0]
            bounds=(x,y,w,h)
            if not held:seat.pointer(x+80,y+h+14)
            frame=seat.capture(stem+'-screen')
            crop,meta=rgb_layer_capture(frame,bounds,ticks,(x+36,y,w,h),window,bottom_origin=not info['flipped'])
            crop.save(work/(stem+'-crop.png'))
            (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta['window']=window
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')

        for tag,ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:continue
            seat.scale(ticks);seat.keep_visible(win());activate(True)
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            controls=app.state()['controls']
            for index,info in enumerate(controls):
                expected=list(sizes[index//2])
                assert info['natural']==info['constrained']==expected and [info['w'],info['h']]==expected,info
                assert abs(info['delay']-.5)<1e-5 and abs(info['interval']-.1)<1e-5 and not info['focusable'],info
            record('natural_geometry',tag,sizes=[c['natural'] for c in controls])
            info=set_control();before=len(app.rows)
            click(info);click(info,True)
            assert values(before)==[6,4],app.rows[before:]
            record('pointer_actions',tag,values=[6,4])
            for size in range(1,3):
                i=size*2;info=set_control(i);before=len(app.rows)
                click(info);click(info,True)
                assert values(before,i)==[6,4],app.rows[before:]
            info=set_control(value=9);before=len(app.rows);click(info)
            assert values(before)==[0]
            info=set_control(value=1);before=len(app.rows);click(info,True)
            assert values(before)==[10]
            info=set_control(value=9,wrap=False);before=len(app.rows);click(info)
            assert values(before)==[10]
            info=set_control(value=1,wrap=False);before=len(app.rows);click(info,True)
            assert values(before)==[0]
            record('native_range',tag)

            info=set_control(value=0,wrap=False)
            before=len(app.rows)
            x,y=point(info)
            seat.pointer(x,y);seat.mouse(272,True)
            try:
                time.sleep(.20)
                seat.pointer(*point(info,True))
                time.sleep(.58)
                seat.pointer(x+50,y);time.sleep(.20)
                seat.pointer(x,y);time.sleep(.32)
            finally:seat.mouse(272,False)
            trace=actions(before)
            observed=[r['value'] for r in trace]
            assert len(observed)>=6 and observed[:3]==[2,2,2] and observed[-1]>2,trace
            times=[b['time']-a['time'] for a,b in zip(trace,trace[1:])]
            assert .35<=times[0]<=.8 and all(0<t<=.35 for t in times[1:]),times
            # The event queue can deliver a delayed tick and the next tick
            # close together. Verify the sustained cadence, as well as the
            # public nominal delay and interval above.
            cadence=sum(times[1:])/len(times[1:])
            assert .075<=cadence<=.125,(times,cadence)
            info=set_control(repeat=False);before=len(app.rows)
            seat.pointer(*point(info));seat.mouse(272,True)
            try:seat.pointer(*point(info,True));time.sleep(.2)
            finally:seat.mouse(272,False)
            assert not values(before)
            before=len(app.rows);click(info)
            assert values(before)==[6]
            record('repeat_cancel_reentry',tag,trace=trace,intervals=times)

            info=set_control(enabled=False);before=len(app.rows);click(info);click(info,True)
            assert not values(before)
            record('disabled_action',tag)
            info=set_control();before=len(app.rows)
            seat.pointer(*point(info));seat.mouse(273);time.sleep(.1)
            assert not values(before)
            record('context_click',tag)
            app.send('focus-number');assert app.state()['first']=='number'
            before=len(app.rows);seat.key(15)
            wait_until(lambda:app.state()['first']=='entry',3)
            assert not values(before)
            record('keyboard_focus',tag,focus='next editable text field')
            info=set_control();before=len(app.rows);click(info)
            assert values(before)==[6] and app.state()['number']==6
            record('compound_control',tag,value=6)

            info=set_control()
            def target():
                nodes=list(ax.nodes(app.proc.pid))
                (work/('stepper-accessibility-'+tag+'.json')).write_text(json.dumps(nodes))
                return next(((s,p) for s,p,name,role in nodes if role=='spin button' and name=='Qualification stepper 0'),None)
            service,path=wait_until(target,8)
            def call(interface,method,signature=None,args=(),child=None):
                return ax.call(ax.bus,service,child or path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
            accessible='org.a11y.atspi.Accessible';action='org.a11y.atspi.Action'
            component='org.a11y.atspi.Component';properties='org.freedesktop.DBus.Properties'
            props,=call(properties,'GetAll','(s)',('org.a11y.atspi.Value',))
            assert props['MinimumValue']==0 and props['MaximumValue']==10 and props['MinimumIncrement']==2 and props['CurrentValue']==4,props
            assert not call(component,'GrabFocus')[0]
            assert not call(accessible,'GetState')[0][0]&(1<<11)
            children=ax.children(service,path)
            assert len(children)==2,children
            child_geometry=[]
            for direction,(_,child) in enumerate(children):
                role,=call(accessible,'GetRoleName',child=child)
                name=ax.property(service,child,'Name')
                assert role=='push button' and name==('Increment' if direction==0 else 'Decrement'),(role,name)
                assert not call(component,'GrabFocus',child=child)[0]
                assert not call(accessible,'GetState',child=child)[0][0]&(1<<11)
                child_geometry.append(call(component,'GetExtents','(u)',(1,),child=child)[0])
            assert child_geometry[0][1]>child_geometry[1][1] and all(g[2]==19 and g[3]==13 for g in child_geometry),child_geometry
            before=len(app.rows)
            assert call(action,'DoAction','(i)',(0,))[0] and call(action,'DoAction','(i)',(1,),child=None)[0]
            assert call(action,'DoAction','(i)',(0,),child=children[0][1])[0] and call(action,'DoAction','(i)',(0,),child=children[1][1])[0]
            assert values(before)==[6,4,6,4]
            before=len(app.rows)
            call(properties,'Set','(ssv)',('org.a11y.atspi.Value','CurrentValue',ax.GLib.Variant('d',8.)))
            assert values(before)==[8]
            set_control(enabled=False);before=len(app.rows)
            assert not call(action,'DoAction','(i)',(0,))[0] and not call(action,'DoAction','(i)',(0,),child=children[0][1])[0]
            assert not values(before)
            record('accessibility_value',tag,properties=props,children=child_geometry)

            info=set_control();activate(True);bounds=seat.rect(win(),info)
            seat.pointer(bounds[0]+36,bounds[1]);time.sleep(.12)
            old=seat.crop(seat.capture('tiger-'+tag),bounds).tobytes()
            def visual(label,match):
                actual=seat.crop(seat.capture(label+'-'+tag),bounds).tobytes()
                return (actual==old)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),8)
            theme('tiger');wait_until(lambda:visual('tiger-return',True),8)
            assert app.state()['controls'][0]['identity']==info['identity']
            record('theme_roundtrip',tag)

            active=True
            for case in recipe['cases']:
                ref=case['reference'];index=ref['size']*2+int(ref['graphite'])
                if active!=ref['active']:activate(ref['active']);active=ref['active']
                info=set_control(index,enabled=ref['state']!=3,repeat=False)
                if ref.get('extended'):
                    app.send('extend %d %d'%tuple(ref['extended']))
                    info=app.state()['controls'][0]
                time.sleep(.08)
                stem=case['id']+'-'+tag
                if ref['state'] in (1,2):
                    seat.pointer(*point(info,ref['state']==2));seat.mouse(272,True)
                    try:time.sleep(.15);capture(stem,ticks,info,held=True)
                    finally:seat.mouse(272,False)
                    app.state()
                else:capture(stem,ticks,info,extended=bool(ref.get('extended')))
                if ref.get('extended'):set_control()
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
    if args.command=='compile':compile_probes(args.work,'stepper-native.m')
    else:review(args.session,args.work)


if __name__=='__main__':main()
