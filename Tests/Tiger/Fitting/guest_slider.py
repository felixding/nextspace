"""Exercise an ordinary stock NSSlider through the existing preview seat."""
import argparse
from hashlib import sha256
import json
import shlex
import subprocess
import time
from pathlib import Path

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from measurements import rgb_layer_capture


def compile_probes(work,probe_source="slider-native.m"):
    config='/usr/NextSpace/bin/gnustep-config'
    flags=shlex.split(subprocess.check_output([config,'--objc-flags'],text=True))
    libs=shlex.split(subprocess.check_output([config,'--gui-libs'],text=True))
    records={}
    for name,source in (('theme','theme.m'),('probe-native',probe_source)):
        path=work/'probes'/source
        result=subprocess.run(['clang',*flags,str(path),'-o',str(work/name),*libs,
            '-Wl,-rpath,/usr/NextSpace/lib','-Wl,-rpath,/Library/Libraries'],cwd=work,capture_output=True,text=True)
        (work/f'compile-{name}.log').write_text(result.stdout+result.stderr)
        records[name]={'status':'passed' if result.returncode==0 else 'failed','source_sha256':sha256(path.read_bytes()).hexdigest()}
        if result.returncode:raise RuntimeError(f'Compile failed: {name}')
    (work/'compile.json').write_text(json.dumps(records)+'\n')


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
        app=Probe(work,[str(work/'probe-native')],env,'slider');title='Slider Qualification GNUstep'
        window=wait_until(lambda:seat.window(title),10);seat.keep_visible(window);app.send('full-keyboard')
        def win():return wait_until(lambda:seat.window(title))
        def state(value=None,actions=None):
            def matches():
                r=app.state()
                return r if (value is None or abs(r['value']-value)<1e-5) and (actions is None or r['actions']==actions) else None
            return wait_until(matches)
        def setup(value):
            app.send('focus-entry');app.send('released');app.send('value-'+str(value));state(value);time.sleep(.12)
        def focus():
            app.send('focus-entry');time.sleep(.08)
            for _ in range(4):
                seat.key(15);time.sleep(.08)
                if app.state()['slider']['focused']:return
            raise RuntimeError('Tab did not focus real slider')
        def capture(label,ticks,observed=None):
            r=observed or state();x,y,w,h=seat.rect(win(),r['slider']);y+=(h-21)/2
            image=seat.capture(label+'-screen');bounds=(x-3,y-3,w+6,27)
            crop,meta=rgb_layer_capture(image,bounds,ticks,(bounds[0]+176,bounds[1],bounds[2],bounds[3]),win())
            crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            info=r['slider'];meta.update(position=round(info['knob_x']),active=r['active'],enabled=info['enabled'],
                held=info['held'],focused=info['focused'],window=win())
            (work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
        def pointer(relative_x,relative_y=10):
            x,y,_,_=seat.rect(win(),state()['slider']);seat.pointer(x+relative_x,y+relative_y)
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());density=seat.wait_native_backing(win,ticks);record('native_backing',tag,**density)
            app.send('enabled');app.send('active');app.send('stripes')
            setup(64);r=state(64);assert r['slider']['knob_width']==21 and r['slider']['knob_x']==44,r
            record('natural_geometry',tag,**r['slider']);capture('key-unfocused-64-'+tag,ticks)
            setup(32);capture('min-released-'+tag,ticks);app.send('held');state();time.sleep(.12);capture('min-held-'+tag,ticks)
            app.send('value-128');state(128);time.sleep(.12);capture('max-held-'+tag,ticks)
            setup(80);capture('isolated-track-settled-'+tag,ticks)
            app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.12);capture('midpoint-inactive-'+tag,ticks)
            app.send('active');wait_until(lambda:state()['active']);setup(32);app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.12);capture('inactive-min-'+tag,ticks)
            app.send('active');wait_until(lambda:state()['active']);setup(32);focus();capture('focused-min-'+tag,ticks)
            seat.key(106);state(36.8);capture('focused-right-'+tag,ticks)
            setup(80);focus();capture('midpoint-fka-tab-'+tag,ticks)
            setup(64);app.send('disabled');state();time.sleep(.12);capture('disabled-replay-'+tag,ticks)
            before=state()['actions'];pointer(100);seat.mouse(272);time.sleep(.15);state(64,before);record('disabled_action',tag);app.send('enabled')
            setup(64);before=state()['actions'];pointer(77);seat.mouse(272);r=state(80,before+2);record('track_click',tag,value=r['value'])
            setup(64);before=state()['actions'];x,y,_,_=seat.rect(win(),state()['slider'])
            seat.pointer(x+51,y+10);seat.mouse(272,True);time.sleep(.15);seat.capture('pointer-held-'+tag)
            seat.pointer(x+98,y+48);time.sleep(.12);seat.pointer(x+101,y+10);time.sleep(.12);seat.mouse(272,False)
            r=state();assert r['actions']>=before+4 and 98<r['value']<101,r;record('drag_cancel_reentry',tag,value=r['value'],actions=r['actions']-before)
            setup(64);focus();before=state()['actions'];seat.key(106);state(68.8,before+1);seat.key(104);state(128,before+2);seat.key(109);state(32,before+3);record('keyboard_range',tag)
            setup(64);before=state()['actions'];pointer(77);seat.mouse(273);time.sleep(.12);state(64,before);record('context_click',tag)
            focus();native=app.query('ax','ax');assert native['value']==64 and native['min']==32 and native['max']==128 and native['settable'],native
            found=wait_until(lambda:next(((s,p,n) for s,p,n,role in ax.nodes(app.proc.pid) if role=='slider'),None),6)
            service,path,name=found
            props,=ax.call(ax.bus,service,path,'org.freedesktop.DBus.Properties','GetAll',ax.GLib.Variant('(s)',('org.a11y.atspi.Value',)))
            assert props['CurrentValue']==64 and props['MinimumValue']==32 and props['MaximumValue']==128,props
            before=state()['actions']
            ax.call(ax.bus,service,path,'org.freedesktop.DBus.Properties','Set',ax.GLib.Variant('(ssv)',('org.a11y.atspi.Value','CurrentValue',ax.GLib.Variant('d',96.0))))
            state(96,before+1);record('accessibility_range',tag,name=name,api=native,properties=props)
            setup(64);identity=state()['slider']['identity'];rect=seat.rect(win(),state()['slider']);old=seat.capture('tiger-'+tag)
            theme('nextstep');time.sleep(.4);new=seat.capture('nextstep-'+tag);theme('tiger');time.sleep(.45);again=seat.capture('tiger-return-'+tag)
            assert seat.crop(old,rect).tobytes()!=seat.crop(new,rect).tobytes() and seat.crop(old,rect).tobytes()==seat.crop(again,rect).tobytes()
            assert identity==state()['slider']['identity'];record('theme_roundtrip',tag)
        app.send('restore-keyboard');state();app.close();app=None
        from guest_real_application import review_preferences_slider
        review_preferences_slider(seat,ax,work,SCALES,record,env)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work)
    else:review(args.session,args.work)
if __name__=='__main__':main()
