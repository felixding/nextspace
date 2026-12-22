"""Installed, real AppKit segmented control qualification through the shared seat."""
import argparse
import json
import subprocess
import time
from hashlib import sha256
from pathlib import Path

from guest_cancel import Accessibility,Probe,Seat,SCALES,environment,wait_until
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root,work):
    seat=Seat(root,work);env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text());stage=Path(runtime['stage'])
    runtime['tiger_binary_sha256']=sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    records=[];app=None;reader=None
    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return reply
    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')
    def record(operation,scale,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=scale,status=status,**evidence));save()
        print(f'{scale} {operation}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'segments');title='Segment Qualification GNUstep'
        seat.keep_visible(wait_until(lambda:seat.window(title),10));app.send('full-keyboard')
        def win():return wait_until(lambda:seat.window(title))
        def state(selected=None,actions=None):
            def matches():
                r=app.state()
                return r if (selected is None or r['selected']==selected) and (actions is None or r['actions']==actions) else None
            return wait_until(matches)
        def setup(selected=-1,captioned=False):
            app.send('enabled');app.send('focus-entry');app.send('captions' if captioned else 'blank');app.send('select-'+str(selected))
            return state(selected)
        def focus():
            app.send('focus-entry');time.sleep(.08)
            for _ in range(4):
                seat.key(15);time.sleep(.08)
                if state()['segment']['focused']:return
            raise RuntimeError('Tab did not focus native segments')
        def position(index,observed=None):
            r=observed or state();x,y,w,h=seat.rect(win(),r['segment'])
            widths=r['segment']['widths']
            return x+sum(widths[:index])+widths[index]/2,y+h/2
        def capture(label,ticks,observed=None,held=-1):
            r=observed or state();x,y,w,h=seat.rect(win(),r['segment']);y+=(h-24)/2
            image=seat.capture(label+'-screen');bounds=(x-3,y-3,w+6,30)
            crop,meta=rgb_layer_capture(image,bounds,ticks,(bounds[0]+220,bounds[1],bounds[2],bounds[3]),win())
            crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            info=r['segment'];meta.update(widths=info['widths'],active=r['active'],enabled=info['enabled'],
                selected=info['states'],held=held,focused=info['key'] if info['focused'] else -1,
                captions=['One','Two','Three'] if r['captioned'] else [],window=win())
            (work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
        def hold(label,selected,index,ticks):
            r=setup(selected);seat.pointer(*position(index,r));seat.mouse(272,True);time.sleep(.3 if ticks%120==0 else 2.5 if ticks==210 else 1.)
            capture(label,ticks,r,index)
            x,y,w,h=seat.rect(win(),r['segment']);seat.pointer(x+w+15,y+h+20);time.sleep(.1);seat.mouse(272,False)
            state(selected,r['actions'])
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());density=seat.wait_native_backing(win,ticks);record('native_backing',tag,**density)
            app.send('active');wait_until(lambda:state()['active']);r=setup()
            assert r['segment']['widths']==[68,65,67] and r['segment']['w']==200 and r['segment']['h']==24,r
            record('natural_geometry',tag,**r['segment'])
            capture('idle-'+tag,ticks)
            for i,side in enumerate(('left','middle','right')):
                setup(i);capture('selected-'+side+'-'+tag,ticks)
            for i,side in enumerate(('left','middle','right')):
                setup(i);app.send('disabled');state();time.sleep(.1);capture(('disabled' if i==1 else 'disabled-'+side)+'-'+tag,ticks)
                before=state()['actions'];seat.pointer(*position((i+1)%3));seat.mouse(272);state(i,before)
            record('disabled_action',tag)
            for selected,index,label in [(-1,0,'held-left'),(-1,1,'held-middle'),(-1,2,'held-right'),
                    (0,0,'selected-held-left'),(1,1,'selected-held-middle'),(2,2,'selected-held-right'),
                    (0,1,'selected-left-held-middle'),(1,0,'selected-middle-held-left')]:
                hold(label+'-'+tag,selected,index,ticks)
            record('drag_cancel',tag)
            for i,side in [(-1,'idle'),(0,'left'),(1,'middle'),(2,'right')]:
                app.send('active');wait_until(lambda:state()['active']);setup(i)
                app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.12);capture('inactive-'+side+'-'+tag,ticks)
            app.send('active');wait_until(lambda:state()['active']);setup(-1);focus()
            # A previous keyboard traversal may leave the key segment elsewhere.
            seat.key(105);seat.key(105)
            capture('focus-first-'+tag,ticks);seat.key(106);capture('focus-middle-'+tag,ticks);seat.key(106);capture('focus-last-'+tag,ticks)
            before=state(-1)['actions'];seat.key(57);state(2,before+1);record('keyboard_selection',tag)
            setup(1,True);capture('captioned-'+tag,ticks)
            before=state()['actions'];seat.pointer(*position(0));seat.mouse(272);state(0,before+1)
            seat.pointer(*position(2));seat.mouse(272);state(2,before+2);record('pointer_selection',tag)
            setup(-1,True);app.send('momentary');before=state()['actions'];seat.pointer(*position(1));seat.mouse(272);state(-1,before+1)
            app.send('tracking-one');record('momentary_action',tag)
            setup(1,True);before=state()['actions'];seat.pointer(*position(0));seat.mouse(273);state(1,before);record('context_click',tag)
            native=app.query('ax','ax');assert native['value']==1,native
            service=ax.button(app.proc.pid,'Three',True);assert service['role']=='radio button' and service['accepted'],service
            state(2,before+1);record('accessibility',tag,api=native,bus=service)
            setup(0,True);r=state();identity=r['segment']['identity'];rect=seat.rect(win(),r['segment'])
            old=seat.capture('tiger-'+tag);original_pixels=seat.crop(old,rect).tobytes()
            def appearance_capture(label,match):
                image=seat.capture(label+'-'+tag)
                return image if (seat.crop(image,rect).tobytes()==original_pixels)==match else None
            theme('nextstep');wait_until(lambda:appearance_capture('nextstep',False),10)
            theme('tiger');wait_until(lambda:appearance_capture('tiger-return',True),10)
            assert identity==state()['segment']['identity'];record('theme_roundtrip',tag)
        app.send('restore-keyboard');state();app.close();app=None
        from guest_real_application import review_preferences_segments
        review_preferences_segments(seat,ax,work,SCALES,record)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'segment-native.m')
    else:review(args.session,args.work)
if __name__=='__main__':main()
