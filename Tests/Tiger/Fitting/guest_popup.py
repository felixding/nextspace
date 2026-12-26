"""Ordinary NSPopUpButton routes using the existing installed preview seat."""
import argparse
from hashlib import sha256
import json
import shlex
import subprocess
import time
from pathlib import Path

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from measurements import neutral_layer_capture


def compile_probes(work):
    config='/usr/NextSpace/bin/gnustep-config'
    flags=shlex.split(subprocess.check_output([config,'--objc-flags'],text=True))
    libs=shlex.split(subprocess.check_output([config,'--gui-libs'],text=True))
    records={}
    for name,source in (('theme','theme.m'),('probe-native','popup-native.m')):
        path=work/'probes'/source
        result=subprocess.run(['clang',*flags,str(path),'-o',str(work/name),*libs,'-Wl,-rpath,/usr/NextSpace/lib','-Wl,-rpath,/Library/Libraries'],cwd=work,capture_output=True,text=True)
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
    original=theme();original_scale=seat.head()['scale'];(work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'popup');title='Popup Qualification GNUstep'
        window=wait_until(lambda:seat.window(title),10);seat.keep_visible(window);app.send('full-keyboard')
        def win():return wait_until(lambda:seat.window(title))
        def state(index=None,actions=None):
            def matches():
                r=app.state();return r if (index is None or r['index']==index) and (actions is None or r['actions']==actions) else None
            return wait_until(matches)
        def rect():return seat.rect(win(),app.state()['popup'])
        def pointer(bounds,near_arrow=False):
            x,y,w,h=bounds;seat.pointer(x+w-(12 if near_arrow else w/2),y+h/2)
        def setup(index=0):
            app.send('select-'+str(index));app.send('focus-entry');app.send('released');state(index);time.sleep(.12)
        def focus():
            app.send('focus-entry');time.sleep(.08)
            for _ in range(4):
                seat.key(15);time.sleep(.08)
                if app.state()['popup']['focused']:return
            raise RuntimeError('Tab did not focus the real pop-up')
        def shot(label,ticks,selected=None,opposite=False):
            x,y,w,h=rect();y+=(h-26)/2
            capture=seat.capture(label+'-screen');bounds=(x-3,y-3,w+6,32)
            crop,meta=neutral_layer_capture(capture,bounds,ticks,x+w+5 if opposite else x-5,win())
            crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            meta['window']=win();meta['title']=app.state()['title'] if selected is None else selected
            (work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
        def surfaces():
            return {w['id']:w for w in seat.command('windows') if w.get('visible')}
        def menu_after(before,popups):
            def find():
                new=[w for key,w in surfaces().items() if key not in before]
                if new:
                    w=new[-1];return {'x':w['x'],'y':w['y'],'width':w['frame_width'],'height':w['frame_height'],'id':w['id']}
                p=[p for p in seat.command('popups') if p not in popups]
                return p[-1] if p else None
            try:return wait_until(find,4)
            except RuntimeError:
                seat.capture('menu-open-failure-'+tag)
                raise RuntimeError(f'Pop-up did not remain open: windows={list(surfaces().values())}, popups={seat.command("popups")}')
        def row(menu,index):return menu['x']+menu['width']/2,menu['y']+(index+.5)*menu['height']/3
        def click_row(menu,index):seat.pointer(*row(menu,index));seat.mouse(272)
        def open_pointer(bounds,hold=False):
            before=surfaces();popups=seat.command('popups');pointer(bounds,True)
            seat.mouse(272,True) if hold else seat.mouse(272)
            return menu_after(before,popups)
        def open_key(key):
            before=surfaces();popups=seat.command('popups');seat.key(key);return menu_after(before,popups)
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());wait_until(lambda:app.state()['scale']==ticks/120,6)
            density=seat.wait_native_backing(win,ticks);record('native_backing',tag,**density)
            app.send('neutral');app.send('enabled');app.send('active');setup(0)
            assert app.state()['popup']['natural_h']==26,app.state();record('natural_geometry',tag,**app.state()['popup'])
            shot('idle-'+tag,ticks)
            app.send('adjacent');time.sleep(.15);shot('adjacent-'+tag,ticks,opposite=True);app.send('clear-adjacent');time.sleep(.12)
            app.send('held');time.sleep(.18);shot('held-'+tag,ticks);app.send('released')
            setup(2);app.send('inactive');wait_until(lambda:not app.state()['active']);time.sleep(.18);shot('inactive-'+tag,ticks)
            app.send('held');time.sleep(.18);shot('held-inactive-'+tag,ticks);app.send('released');app.send('active');wait_until(lambda:app.state()['active'])
            app.send('disabled');time.sleep(.18);shot('disabled-'+tag,ticks);before=state()['actions'];pointer(rect());seat.mouse(272);time.sleep(.15);state(2,before);record('disabled_action',tag);app.send('enabled')
            setup(2);focus();shot('focused-'+tag,ticks);app.send('held');time.sleep(.15);shot('focus-held-'+tag,ticks);app.send('released');app.send('focus-entry');time.sleep(.12);shot('focus-cleared-'+tag,ticks)
            app.send('stripes');setup(0);shot('screen-idle-'+tag,ticks)
            for index,value in enumerate(('10','15','20')):
                setup(index);shot('caption-'+value+'-'+tag,ticks)
            app.send('inactive');wait_until(lambda:not app.state()['active']);time.sleep(.15);shot('screen-inactive-'+tag,ticks);app.send('active');wait_until(lambda:app.state()['active']);focus();shot('screen-focused-'+tag,ticks);app.send('held');time.sleep(.15);shot('screen-focus-held-'+tag,ticks);app.send('released');app.send('neutral')
            setup(0);bounds=rect();before=state()['actions'];menu=open_pointer(bounds);seat.capture('menu-open-'+tag);record('pointer_open',tag,menu=menu)
            click_row(menu,1);state(1,before+1);record('pointer_selection',tag,index=1)
            setup(0);bounds=rect();before=state()['actions'];menu=open_pointer(bounds,True);time.sleep(.38);seat.pointer(*row(menu,1));time.sleep(.12);seat.mouse(272,False);state(1,before+1);record('drag_selection',tag,index=1)
            setup(1);bounds=rect();before=state()['actions'];menu=open_pointer(bounds);seat.capture('menu-repeated-'+tag);seat.pointer(bounds[0]+bounds[2]+100,bounds[1]+80);seat.mouse(272);state(1,before);record('outside_cancel',tag)
            setup(0);bounds=rect();before=state()['actions'];open_pointer(bounds);head=seat.head();seat.pointer(head['x']+head['width']-100,head['y']+head['height']-100);seat.mouse(272);state(0,before);assert not state()['menu_visible'];record('desktop_cancel',tag)
            setup(0);before=state()['actions'];pointer(rect());seat.mouse(273);time.sleep(.12);assert not state(0,before)['menu_visible'];record('context_click',tag)
            setup(0);focus();before=state()['actions'];menu=open_key(57);seat.capture('keyboard-open-'+tag);seat.key(1);state(0,before);record('escape_cancel',tag)
            focus();menu=open_key(108);seat.capture('down-open-'+tag);seat.key(108);seat.key(28);state(1,before+1);record('keyboard_selection',tag,index=1)
            setup(0);focus();native=app.query('ax','ax');assert native['popup_role'] and native['press_action'] and native['value']=='10',native
            before=state()['actions'];visible=surfaces();popups=seat.command('popups');service=ax.button(app.proc.pid,'10',True);assert service['role']=='combo box' and service['accepted'],service
            menu_after(visible,popups);seat.key(1);state(0,before);record('accessibility',tag,api=native,bus=service)
            app.send('focus-entry');time.sleep(.12);r=rect();identity=app.state()['popup']['identity'];old=seat.capture('tiger-'+tag)
            theme('nextstep');time.sleep(.4);new=seat.capture('nextstep-'+tag);theme('tiger');time.sleep(.45);again=seat.capture('tiger-return-'+tag)
            assert seat.crop(old,r).tobytes()!=seat.crop(new,r).tobytes() and seat.crop(old,r).tobytes()==seat.crop(again,r).tobytes();assert identity==app.state()['popup']['identity'];record('theme_roundtrip',tag)
        app.send('restore-keyboard');app.state()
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
