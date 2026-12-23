"""Exercise real NSScroller allocations, tracking and accessibility in the desktop."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import time
from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_appkit_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root, work, operations=None):
    seat = Seat(root, work)
    env = wait_until(lambda: environment(root, 'Preferences') or environment(root, 'Workspace'), 12)
    runtime = json.loads((root/'runtime-install.json').read_text())
    stage = Path(runtime['stage'])
    runtime['tiger_binary_sha256'] = sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    records = []
    app = reader = None

    def theme(value=None):
        reply = json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),
                                                    env=env, text=True, timeout=15))
        if value and reply.get('theme') != value:
            raise RuntimeError(f'Cannot select theme {value}')
        return reply

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation, tag, status='passed', **evidence):
        records.append(dict(toolkit='GNUstep', operation=operation, scale_case=tag, status=status, **evidence))
        save()
        print(f'{tag} {operation}: {status}', flush=True)

    recipe = json.loads((work/'recipe.json').read_text())
    original = theme()
    original_scale = seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger')
        seat.scale(120)
        ax = Accessibility(env)
        reader = ax.screen_reader_enabled()
        ax.screen_reader_enabled(True)
        from guest_real_application import review_textedit_scrollers
        review_textedit_scrollers(seat,ax,work,SCALES,record,env,stage)
        if operations==["real_application"]:return
        app = Probe(work, [str(work/'probe-native')], env, 'scrollers')

        def win():
            return wait_until(lambda: seat.window('Scroller Qualification GNUstep'), 10)

        def activate(active):
            app.send('active' if active else 'inactive')
            wait_until(lambda: bool(app.state()['active']) == active)

        def set_bar(axis='v', length=180, value=.25, proportion=.25, enabled=True):
            app.send(f'set {axis} {length} {value} {proportion} {int(enabled)}')
            result = app.state()[axis]
            assert abs(result['value']-value)<1e-5 and abs(result['proportion']-proportion)<1e-5 and bool(result['enabled'])==enabled, result
            return result

        def point(axis, info, part):
            x,y,_,_ = seat.rect(win(), info)
            px,py,w,h = info['parts'][part-1]
            return (x+px+w/2,y+py+h/2)

        def action_rows(before, axis):
            app.state()
            return [r['part'] for r in app.rows[before:] if r.get('event')=='action' and r['orientation']==axis]

        def capture(stem,ticks,axis,info,window,normal=None):
            bounds = seat.rect(window, info)
            x,y,w,h = bounds
            paper = (x+25,y,w,h) if axis=='v' else (x,y+30,w,h)
            def fresh():
                frame = seat.capture(stem+'-screen')
                crop,meta = rgb_layer_capture(frame,bounds,ticks,paper,window)
                return (crop,meta) if normal is None or crop.tobytes()!=normal else None
            crop,meta = wait_until(fresh,8)
            crop.save(work/(stem+'-crop.png'))
            (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
            meta['window'] = window
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')

        def geometry(axis, info, length, value, proportion, enabled):
            track = length-34
            span = min(track,max(26,math.floor(track*proportion)))
            start = 4+math.floor((track-span)*value)
            intervals = [(4,start-4),(start,span),(start+span,4+track-start-span),
                         (length-30,14),(length-16,16),(4,track)]
            if not enabled:
                intervals = [(0,0)]*5+[(0,length)]
            intervals = [(offset if extent else 0,extent) for offset,extent in intervals]
            measured = [(p[0],p[2]) if axis=='h' else (p[1],p[3]) for p in info['parts']]
            assert measured == intervals, (axis,measured,intervals)

        for tag,ticks in SCALES:
            seat.scale(ticks)
            seat.keep_visible(win())
            activate(True)
            alternate,modifier_attempts=resolve_appkit_modifier(seat,app,'alternate_key','Super_L',1<<19)
            for axis in ('v','h'):
                info=set_bar(axis)
                before=len(app.rows)
                for part in (4,5):
                    seat.pointer(*point(axis,info,part));seat.mouse(272);app.state()
                assert action_rows(before,axis)==[4,5],app.rows[before:]
                before=len(app.rows)
                seat.pointer(*point(axis,info,5));seat.mouse(272,True)
                try: time.sleep(.79)
                finally: seat.mouse(272,False)
                repeats=action_rows(before,axis)
                assert len(repeats)>=3 and set(repeats)=={5},repeats
            record('arrow_actions',tag,repeats=len(repeats))
            for axis in ('v','h'):
                info=set_bar(axis)
                before=len(app.rows)
                for part in (1,3):
                    seat.pointer(*point(axis,info,part));seat.mouse(272);app.state()
                assert action_rows(before,axis)==[1,3],app.rows[before:]
                before=len(app.rows)
                seat.pointer(*point(axis,info,3))
                seat.yes(f'key {alternate} 1')
                try:
                    time.sleep(.09)
                    app.state()
                    seat.mouse(272)
                    time.sleep(.09)
                finally:
                    seat.yes(f'key {alternate} 0')
                time.sleep(.05)
                parts=action_rows(before,axis);jumped=app.state()[axis]['value']
                assert parts and parts[0]==2 and parts[-1]==6 and jumped>.25,(parts,jumped)
            record('page_actions',tag,option_jump=jumped,modifier_events=modifier_attempts)
            for axis in ('v','h'):
                info=set_bar(axis)
                before=len(app.rows)
                x,y=point(axis,info,2)
                seat.pointer(x,y);seat.mouse(272,True)
                try:
                    seat.pointer(x+54 if axis=='h' else x,y+54 if axis=='v' else y)
                    time.sleep(.15)
                finally:seat.mouse(272,False)
                parts=action_rows(before,axis)
                value=app.state()[axis]['value']
                assert parts and parts[0]==2 and parts[-1]==6 and abs(value-(.25+54/110))<.025,(parts,value)
            record('drag',tag,value=value,actions=parts)
            info=set_bar(enabled=False)
            before=len(app.rows)
            x,y,w,h=seat.rect(win(),info)
            seat.pointer(x+w/2,y+h-7);seat.mouse(272)
            assert not action_rows(before,'v')
            record('disabled_action',tag)
            info=set_bar()
            before=len(app.rows)
            seat.pointer(*point('v',info,2));seat.mouse(273)
            assert not action_rows(before,'v')
            record('context_click',tag)
            def target():
                nodes=list(ax.nodes(app.proc.pid))
                (work/('scroller-accessibility-'+tag+'.json')).write_text(json.dumps(nodes))
                return next(((s,p) for s,p,n,r in nodes if r=='scroll bar' and 'vertical' in n.lower()),None)
            service,path=wait_until(target,8)
            def call(interface,method,signature=None,args=()):
                return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
            props,=call('org.freedesktop.DBus.Properties','GetAll','(s)',('org.a11y.atspi.Value',))
            assert props['MinimumValue']==0 and props['MaximumValue']==1 and abs(props['CurrentValue']-.25)<1e-5,props
            before=len(app.rows)
            call('org.freedesktop.DBus.Properties','Set','(ssv)',('org.a11y.atspi.Value','CurrentValue',ax.GLib.Variant('d',.75)))
            assert abs(app.state()['v']['value']-.75)<1e-5 and action_rows(before,'v')==[6]
            actions,=call('org.a11y.atspi.Action','GetActions')
            assert len(actions)==2,actions
            before=len(app.rows)
            for i in range(2):
                assert call('org.a11y.atspi.Action','DoAction','(i)',(i,))[0]
            assert action_rows(before,'v')==[5,4]
            record('accessibility_value',tag,actions=actions)
            info=set_bar()
            bounds=seat.rect(win(),info)
            seat.pointer(bounds[0]+25,bounds[1])
            before=seat.crop(seat.capture('tiger-'+tag),bounds).tobytes()
            def visual(label,match):
                return (seat.crop(seat.capture(label+'-'+tag),bounds).tobytes()==before)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),10)
            theme('tiger');wait_until(lambda:visual('tiger-return',True),10)
            assert app.state()['v']['identity']==info['identity']
            record('theme_roundtrip',tag)
        for tag,ticks in SCALES:
            seat.scale(ticks)
            seat.keep_visible(win())
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            for case in recipe['cases']:
                name,ref=case['id'],case['reference']
                axis='h' if ref['horizontal'] else 'v'
                activate(ref['active'])
                info=set_bar(axis,ref['length'],ref['value'],ref['proportion'],ref['enabled'])
                geometry(axis,info,ref['length'],ref['value'],ref['proportion'],ref['enabled'])
                window=win()
                part=2 if ref.get('held') else {4:4,1:5}.get(ref.get('arrow_frame'))
                if part:
                    seat.pointer(*point(axis,info,part))
                    normal=None
                    if part in (4,5):
                        time.sleep(.2)
                        bounds=seat.rect(window,info)
                        x,y,w,h=bounds
                        paper=(x+25,y,w,h) if axis=='v' else (x,y+30,w,h)
                        normal=rgb_layer_capture(seat.capture(name+'-'+tag+'-before'),bounds,ticks,paper,window)[0].tobytes()
                    seat.mouse(272,True)
                    try:
                        time.sleep(.25)
                        capture(name+'-'+tag,ticks,axis,info,window,normal)
                    finally:
                        seat.mouse(272,False)
                    app.state()
                else:
                    x,y,w,h=seat.rect(window,info)
                    seat.pointer(x+w+18,y+h+18)
                    time.sleep(.10)
                    capture(name+'-'+tag,ticks,axis,info,window)
            record('part_geometry',tag,allocations=len(recipe['cases']))

        app.close();app=None
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error))
        raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale)
        theme(original['theme'])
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
    if args.command=='compile':compile_probes(args.work,'scroller-native.m')
    else:review(args.session,args.work,args.operation)


if __name__=='__main__':main()
