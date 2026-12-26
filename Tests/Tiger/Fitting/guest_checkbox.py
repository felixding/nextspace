"""Stock AppKit checkbox routes using the shared installed preview seat."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import shlex
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from measurements import neutral_layer_capture


def compile_probes(work):
    config='/usr/NextSpace/bin/gnustep-config'
    flags=shlex.split(subprocess.check_output([config,'--objc-flags'],text=True))
    libs=shlex.split(subprocess.check_output([config,'--gui-libs'],text=True))
    results={}
    for name,source in (('theme','theme.m'),('probe-native','checkbox-native.m')):
        path=work/'probes'/source
        command=['clang',*flags,str(path),'-o',str(work/name),*libs,'-ldl',
                 '-Wl,-rpath,/usr/NextSpace/lib','-Wl,-rpath,/Library/Libraries']
        result=subprocess.run(command,cwd=work,capture_output=True,text=True)
        (work/f'compile-{name}.log').write_text(result.stdout+result.stderr)
        results[name]={'status':'passed' if result.returncode==0 else 'failed','source_sha256':sha256(path.read_bytes()).hexdigest()}
        if result.returncode:raise RuntimeError(f'Compile failed: {name}')
    (work/'compile.json').write_text(json.dumps(results)+'\n')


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
    original=theme();original_scale=seat.head()['scale'];(work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120)
        # The ordinary session's accessibility bus and dynamic libraries are inherited.
        ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'checkbox')
        title='Checkbox Qualification GNUstep';window=wait_until(lambda:seat.window(title),10)
        seat.keep_visible(window);app.send('full-keyboard');wait_until(lambda:app.state()['keyboard'])
        def win():return wait_until(lambda:seat.window(title))
        def control(name='check'):return app.state()[name]
        def rect(name='check'):return seat.rect(win(),control(name))
        def point(name='check',caption=False):
            x,y,w,h=rect(name);return x+(40 if caption else 8),y+h/2
        def move(name='check',caption=False):seat.pointer(*point(name,caption))
        def click(name='check',caption=False):move(name,caption);seat.mouse(272)
        def outside(bounds):
            x,y,w,h=bounds;seat.pointer(x+w+20,y+30)
        def inside(bounds):
            x,y,w,h=bounds;seat.pointer(x+8,y+h/2)
        def state(value=None,actions=None):
            def matches():
                row=app.state()
                return row if (value is None or row['check']['value']==value) and (actions is None or row['actions']==actions) else None
            return wait_until(matches)
        def shared_cells(image,ticks,tag):
            # Each switch is painted by the same data cell. The separator is
            # black, but the three clear corners must show the actual row.
            view=win()
            samples=[]
            for row in app.state()['row_indicators']:
                x,y,w,h=seat.native_device_rect(seat.rect(view,row),ticks,view)
                face=image.crop((x,y,x+w,y+h))
                paper=image.getpixel((x+w,y+h//2))
                assert len(set(paper))>1 and image.getpixel((x-round(ticks/24),y+h//2))==(0,0,0)
                for corner in ((0,0),(0,h-1),(w-1,h-1)):
                    assert face.getpixel(corner)==paper,(tag,corner,face.getpixel(corner),paper)
                assert face.getpixel((w//2,h//2))!=paper
                samples.append(dict(origin=[x,y],size=[w,h],row=paper))
            assert len(samples)==3 and samples[0]['row']!=samples[1]['row']
            record('shared_cell_transparency',tag,indicators=samples)
        def snapshot(label,ticks,name='check',known=None):
            r=rect(name) if known is None else known
            x,y,_,height=r;y+=(height-18)/2
            image=seat.capture(label+'-screen')
            if label.startswith('off-'):
                shared_cells(image,ticks,label[4:])
            def layer(stem,bounds):
                window=win()
                crop,meta=neutral_layer_capture(image,bounds,ticks,x-5,window)
                crop.save(work/(stem+'-crop.png'))
                (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                meta['window']=window
                (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            layer(label,(x,y,18,18))
            if name=='check':
                layer('caption-'+label,(x+21,y,76,18))
                if label.startswith(('off-','on-','focused-','focus-cleared-')):
                    layer('exterior-'+label,(x-3,y-3,24,24))
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win())
            wait_until(lambda:app.state()['scale']==ticks/120,6)
            density=seat.wait_native_backing(win,ticks);record("native_backing",tag,**density)
            natural=control();assert (natural['natural_w'],natural['natural_h'])==(97,18),natural
            record('natural_geometry',tag,size=[natural['natural_w'],natural['natural_h']])
            app.send('off');wait_until(lambda:app.state()['check']['value']==0);time.sleep(.22)
            # Re-enter from a normal text field so captures do not accidentally include focus.
            snapshot('off-'+tag,ticks);base=app.state()['actions'];r=rect();move()
            seat.mouse(272,True);time.sleep(.50);snapshot('held-off-'+tag,ticks,known=r)
            outside(r);time.sleep(.15);seat.capture('drag-out-'+tag);seat.mouse(272,False)
            assert state(0,base)['actions']==base;record('outside_cancel',tag)
            move();seat.mouse(272,True);outside(r);time.sleep(.08);inside(r);time.sleep(.12);seat.capture('reenter-'+tag);seat.mouse(272,False)
            state(1,base+1);record('reentry_toggle',tag)
            app.send('focus-entry');time.sleep(.18);snapshot('on-'+tag,ticks)
            r=rect();move();seat.mouse(272,True);time.sleep(.50);snapshot('held-on-'+tag,ticks,known=r);seat.mouse(272,False)
            state(0,base+2)
            click(caption=True);state(1,base+3);click();state(0,base+4);record('pointer_toggle',tag,actions=4)
            snapshot('disabled-on-'+tag,ticks,'disabled')
            before=app.state()['actions'];click('disabled');time.sleep(.1);now=app.state();assert now['actions']==before and now['disabled']['value']==1;record('disabled_action',tag)
            app.send('disabled-mixed');wait_until(lambda:control('disabled')['value']==-1);snapshot('disabled-mixed-'+tag,ticks,'disabled');app.send('disabled-on')
            app.send('mixed-reset');app.send('focus-entry');wait_until(lambda:control('mixed')['value']==-1);snapshot('mixed-'+tag,ticks,'mixed')
            r=rect('mixed');move('mixed');seat.mouse(272,True);time.sleep(.50);snapshot('held-mixed-'+tag,ticks,'mixed',known=r);outside(r);seat.mouse(272,False)
            before=app.state()['actions'];values=[]
            for i in range(3):
                previous=control('mixed')['value'];click('mixed');item=wait_until(lambda:(row if (row:=app.state())['actions']==before+i+1 else None));values.append(item['mixed']['value'])
            assert len(set(values))==3,values;record('mixed_cycle',tag,values=values)
            app.send('focus-entry');time.sleep(.1)
            for _ in range(4):
                seat.key(15);time.sleep(.08)
                if control()['focused']:break
            assert control()['focused'];snapshot('focused-off-'+tag,ticks)
            before=app.state()['actions'];value=control()['value'];seat.key(57);state(1-value,before+1);snapshot('focused-on-'+tag,ticks);record('focus_keyboard',tag)
            seat.key(57);state(value,before+2);snapshot('focused-off-repeat-'+tag,ticks)
            seat.key(57);state(1-value,before+3);snapshot('focused-on-repeat-'+tag,ticks)
            app.send('focus-entry');time.sleep(.18);snapshot('focus-cleared-'+tag,ticks)
            native=app.query('ax','ax');assert native['checkbox_role'] and native['press_action'] and not native['value_settable'] and isinstance(native['value'],int),native
            before=app.state()['actions'];value=control()['value'];service=ax.button(app.proc.pid,'Ignore Case',True)
            assert service['role']=='check box' and service['accepted'],service;state(1-value,before+1);record('accessibility',tag,api=native,bus=service)
            # A plain switch has no menu until the application supplies one.
            app.send('menu-off');time.sleep(.1);move();before=app.state();popups=seat.command('popups');windows={w['id'] for w in seat.command('windows') if w.get('visible')}
            seat.mouse(273);time.sleep(.1);assert app.state()['actions']==before['actions'] and seat.command('popups')==popups
            app.send('menu-on');time.sleep(.1);move();seat.mouse(273,True)
            try:
                def surfaces():
                    return [p for p in seat.command('popups') if p not in popups] or [dict(x=w['x'],y=w['y'],width=w['frame_width'],height=w['frame_height']) for w in seat.command('windows') if w.get('visible') and w['id'] not in windows]
                opened=wait_until(surfaces,3);seat.capture('context-menu-'+tag);menu=opened[-1]
                # This popup has one item. Its shadow is part of the surface.
                seat.pointer(menu['x']+menu['width']//2,menu['y']+menu['height']//2);time.sleep(.1)
            finally:seat.mouse(273,False)
            after=wait_until(lambda:(r if (r:=app.state())['menu_actions']==before['menu_actions']+1 else None))
            assert after['actions']==before['actions'];app.send('menu-off');record('context_menu',tag,menu_actions=1)
            app.send('focus-entry');time.sleep(.12);identity=control()['identity'];old=seat.capture('tiger-'+tag)
            theme('nextstep');time.sleep(.45);new=seat.capture('nextstep-'+tag);theme('tiger');time.sleep(.45);again=seat.capture('tiger-return-'+tag)
            r=rect();assert seat.crop(old,r).tobytes()!=seat.crop(new,r).tobytes() and seat.crop(old,r).tobytes()==seat.crop(again,r).tobytes();assert control()['identity']==identity;record('theme_roundtrip',tag)
        app.send('restore-keyboard');app.state()
    except Exception as exc:
        record('installed_fixture',None,'failed',error=str(exc));raise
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
