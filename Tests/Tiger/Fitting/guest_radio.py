"""Stock AppKit radio routes using the shared installed preview seat."""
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
    for name,source in (('theme','theme.m'),('probe-native','radio-native.m')):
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
        app=Probe(work,[str(work/'probe-native')],env,'radio')
        title='Radio Qualification GNUstep';window=wait_until(lambda:seat.window(title),10)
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
        def snapshot(label,ticks,name='check',known=None,caption=True):
            r=rect(name) if known is None else known
            x,y,_,height=r;y+=(height-18)/2
            image=seat.capture(label+'-screen')
            def layer(stem,bounds):
                window=win();crop,meta=neutral_layer_capture(image,bounds,ticks,x-5,window)
                crop.save(work/(stem+'-crop.png'))
                (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes());meta['window']=window
                (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            layer(label,(x,y,18,18))
            if caption and name=='check':layer('caption-'+label,(x+20,y,58,18))
            if label.startswith(('off-','on-','focused-','focus-cleared-')):
                layer('exterior-'+label,(x-3,y-3,24,24))
        def group_point(row):
            x,y,w,h=seat.rect(win(),app.state()['group']);return x+40,y+(row+.5)*h/2
        def group_state(row,actions):
            result=wait_until(lambda: (r if (r:=app.state())['group_row']==row and r['actions']==actions else None))
            assert result['group_states']==([1,0] if row==0 else [0,1]),result
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());wait_until(lambda:app.state()['scale']==ticks/120,6)
            density=seat.wait_native_backing(win,ticks);record('native_backing',tag,**density)
            natural=control();record('natural_geometry',tag,size=[natural['natural_w'],natural['natural_h']])
            for value,label in ((0,'off'),(1,'on')):
                app.send(label);wait_until(lambda:control()['value']==value);time.sleep(.15)
                snapshot(label+'-'+tag,ticks)
                r=rect();move();seat.mouse(272,True);time.sleep(.30);snapshot('held-'+label+'-'+tag,ticks,known=r)
                outside(r);seat.mouse(272,False);time.sleep(.1)
                app.send(label);app.send('inactive');wait_until(lambda:not app.state()['active']);time.sleep(.22)
                snapshot('inactive-'+label+'-'+tag,ticks,caption=False)
                app.send('active');wait_until(lambda:app.state()['active']);app.send('focus-entry');time.sleep(.10)
                for _ in range(4):
                    seat.key(15);time.sleep(.12)
                    if control()['focused']:break
                assert control()['focused'];snapshot('focused-'+label+'-'+tag,ticks)
                app.send('focus-entry');time.sleep(.12)
            snapshot('focus-cleared-'+tag,ticks)
            for value,label in ((0,'off'),(1,'on')):
                app.send(label);app.send('pattern-'+label);time.sleep(.16)
                snapshot('screen-'+label+'-'+tag,ticks)
            app.send('pattern-neutral');time.sleep(.12)
            for value,label in ((0,'off'),(1,'on')):
                app.send('disabled-'+label);wait_until(lambda:control('disabled')['value']==value);time.sleep(.08)
                snapshot('disabled-'+label+'-'+tag,ticks,'disabled',caption=False)
                before=app.state()['actions'];click('disabled');time.sleep(.1)
                assert app.state()['actions']==before and control('disabled')['value']==value
            record('disabled_action',tag)
            app.send('group-first');base=app.state()['actions'];first,second=group_point(0),group_point(1)
            gx,gy,gw,gh=seat.rect(win(),app.state()['group']);time.sleep(.12)
            label='matrix-caption-top-'+tag;image=seat.capture(label+'-screen')
            matrix_rest=seat.crop(image,(gx,gy,gw,gh))
            window=win();crop,meta=neutral_layer_capture(image,(gx+20,gy+(gh/2-18)/2,117,18),ticks,gx-5,window)
            crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            meta['window']=window;(work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
            seat.pointer(*second);seat.mouse(272,True)
            time.sleep(.18);seat.capture('matrix-held-'+tag);seat.pointer(*first);seat.mouse(272,False);group_state(0,base);record('cross_row_cancel',tag)
            seat.pointer(*second);seat.mouse(272,True);seat.pointer(*first);time.sleep(.08);seat.pointer(*second);seat.mouse(272,False);group_state(1,base+1);record('reentry_selection',tag)
            mouse_callback=next(r for r in reversed(app.rows) if r.get('event')=='action')
            assert mouse_callback['group_states']==[1,1],mouse_callback
            record('mouse_callback_order',tag,states=mouse_callback['group_states'])
            seat.pointer(*second);seat.mouse(272);group_state(1,base+2);record('repeat_selection',tag)
            seat.pointer(*first);seat.mouse(272);group_state(0,base+3);record('pointer_selection',tag)
            app.send('focus-entry');time.sleep(.12)
            for _ in range(5):
                seat.key(15);time.sleep(.1)
                if app.state()['group_focused']:break
            assert app.state()['group_focused']
            focused_matrix=seat.capture('matrix-focused-'+tag)
            matrix_focused=seat.crop(focused_matrix,(gx,gy,gw,gh))
            # The native key halo belongs to the indicator. The caption and
            # the remaining cell allocation must retain their unfocused pixels.
            exterior=math.ceil(24*ticks/120)
            rest=matrix_rest.crop((exterior,0,matrix_rest.width,matrix_rest.height))
            focused_rest=matrix_focused.crop((exterior,0,matrix_focused.width,matrix_focused.height))
            assert rest.tobytes()==focused_rest.tobytes(),'An extra focus frame appeared outside the radio indicator'
            record('matrix_focus_frame',tag)
            seat.key(108);group_state(1,base+4)
            keyboard_callback=next(r for r in reversed(app.rows) if r.get('event')=='action')
            assert keyboard_callback['group_states']==[0,1],keyboard_callback
            record('keyboard_callback_order',tag,states=keyboard_callback['group_states'])
            seat.key(103);group_state(0,base+5);record('focus_keyboard',tag)
            modifier={"Alt_L":56,"Alt_R":100,"Super_L":125,"Super_R":126,"Control_L":29,"Control_R":97}[app.state()["command_key"]]
            seat.shortcut(modifier,108)
            item=wait_until(lambda:(r if (r:=app.state())['group_key']==1 else None))
            assert item['group_states']==[1,0] and item['actions']==base+5,item
            seat.key(57);group_state(1,base+6);record('key_only_selection',tag)
            service=ax.button(app.proc.pid,'At top and bottom',True)
            assert service['role']=='radio button' and service['accepted'],service
            group_state(0,base+7);record('matrix_accessibility',tag,bus=service)
            app.send('focus-entry');app.send('off');time.sleep(.1)
            native=app.query('ax','ax');assert native['radio_role'] and native['press_action'] and not native['value_settable'],native
            before=app.state()['actions'];service=ax.button(app.proc.pid,'Together',True)
            assert service['role']=='radio button' and service['accepted'],service;state(1,before+1);record('accessibility',tag,api=native,bus=service)
            app.send('menu-off');move();before=app.state();popups=seat.command('popups');windows={w['id'] for w in seat.command('windows') if w.get('visible')}
            seat.mouse(273);time.sleep(.12);assert app.state()['actions']==before['actions'] and seat.command('popups')==popups
            app.send('menu-on');move();seat.mouse(273,True)
            try:
                def surfaces():
                    return [p for p in seat.command('popups') if p not in popups] or [dict(x=w['x'],y=w['y'],width=w['frame_width'],height=w['frame_height']) for w in seat.command('windows') if w.get('visible') and w['id'] not in windows]
                opened=wait_until(surfaces,3);seat.capture('context-menu-'+tag);menu=opened[-1]
                seat.pointer(menu['x']+menu['width']//2,menu['y']+menu['height']*3//4);time.sleep(.1)
            finally:seat.mouse(273,False)
            wait_until(lambda:app.state()['menu_actions']==before['menu_actions']+1);app.send('menu-off');record('context_menu',tag)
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
