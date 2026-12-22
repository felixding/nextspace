"""Ordinary stock AppKit pop-up menu qualification on the existing preview seat."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from guest_popup import compile_probes
from measurements import native_device_rect
from guest_real_application import review_preferences_popups

ROWS=('None','5','10','15','20','30','50')
LEFT=16
TOP=8
BOTTOM=24
INSET=4
ROW=19


def review(root,work,scales=SCALES):
    seat=Seat(root,work)
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    env=dict(env,NXT_OPEN_MENU_FIXTURE='1')
    runtime=json.loads((root/'runtime-install.json').read_text())
    runtime['tiger_binary_sha256']=sha256((Path(runtime['stage'])/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    runtime['compositor_binary_sha256']=sha256((Path(runtime['stage'])/'nextspace-compositor').read_bytes()).hexdigest()
    checks=[];app=None;reader=None
    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return reply
    def save():
        (work/'installed.json').write_text(json.dumps({'checks':checks,'runtime':runtime,'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')
    def record(operation,tag,status='passed',**evidence):
        checks.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save();print(f'{tag} {operation}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120)
        ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'menu');title='Popup Qualification GNUstep'
        def win():return wait_until(lambda:seat.window(title),8)
        seat.keep_visible(win());app.send('full-keyboard')
        def state(index=None,actions=None):
            def matches():
                v=app.state()
                return v if (index is None or v['index']==index) and (actions is None or v['actions']==actions) and not v['menu_visible'] else None
            return wait_until(matches,8)
        def rect():return seat.rect(win(),app.state()['popup'])
        def setup(index):
            app.send('select-'+str(index));app.send('released');app.send('focus-entry');state(index);time.sleep(.15)
        def menu_after(previous):
            return wait_until(lambda:next((p for p in seat.command('popups') if p not in previous),None),8)
        def opened():
            return bool(seat.command('popups'))
        def open_pointer(bounds,hold=False):
            x,y,w,h=bounds;before=seat.command('popups');seat.pointer(x+w-12,y+h/2)
            seat.mouse(272,True) if hold else seat.mouse(272)
            return menu_after(before)
        def row(menu,i):return menu['x']+LEFT+(menu['width']-2*LEFT)/2,menu['y']+TOP+INSET+(i+.5)*ROW
        def click_row(menu,i):
            seat.pointer(*row(menu,i));time.sleep(.3);seat.mouse(272)
        def closed():
            wait_until(lambda:not opened(),8)
        def capture(menu,label,ticks,backdrop,selected,highlighted):
            x,y,w,h=native_device_rect((menu['x'],menu['y'],126,173),ticks)
            scale=ticks/120
            sample=(x+round((menu['width']-LEFT-6)*scale),y+round((TOP+INSET+(highlighted+.5)*ROW)*scale))
            def settled():
                image=seat.capture(label+'-screen')
                red,_,blue=image.getpixel(sample)
                return image if blue-red>60 else None
            image=wait_until(settled,10)
            actual=image.crop((x,y,x+w,y+h));paper=backdrop.crop((x,y,x+w,y+h))
            actual.save(work/(label+'-crop.png'));paper.save(work/(label+'-backdrop.png'))
            (work/(label+'-crop.rgb')).write_bytes(actual.tobytes())
            (work/(label+'-backdrop.rgb')).write_bytes(paper.tobytes())
            (work/(label+'-rect.json')).write_text(json.dumps({'scale':ticks,'pixel_size':[w,h],'panel_width':94,
                'selected':selected,'highlighted':highlighted,'menu':menu,'crop_origin':[x,y]})+'\n')
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(win());wait_until(lambda:app.state()['scale']==ticks/120,8)
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            app.send('stripes');setup(2);bounds=rect();before=state()['actions']
            # Capture the existing, pressed control and its background before
            # mapping the translucent menu. This is the actual device backing.
            app.send('held');wait_until(lambda:app.state()['popup']['held'],8);time.sleep(.3);paper=seat.capture('paper-'+tag)
            menu=open_pointer(bounds);time.sleep(.35)
            record('popup_open',tag,menu=menu)
            assert menu['width']==128 and menu['height']==176,menu
            assert abs(menu['x']-(bounds[0]-26))<=1 and abs(menu['y']-(bounds[1]+3-4-2*19-8))<=1,(menu,bounds)
            record('popup_geometry',tag,menu=menu,control=bounds)
            capture(menu,'selected-'+tag,ticks,paper,2,2)
            seat.pointer(*row(menu,3));time.sleep(.5)
            capture(menu,'hover-'+tag,ticks,paper,2,3)
            click_row(menu,3);closed();state(3,before+1);record('pointer_selection',tag)
            setup(2);bounds=rect();before=state()['actions'];menu=open_pointer(bounds,True);time.sleep(.4)
            seat.pointer(*row(menu,4));time.sleep(.35);seat.mouse(272,False);closed();state(4,before+1);record('drag_selection',tag)
            setup(2);bounds=rect();before=state()['actions'];menu=open_pointer(bounds)
            seat.pointer(bounds[0]+bounds[2]+100,bounds[1]+100);seat.mouse(272);closed();state(2,before);record('outside_cancel',tag)
            menu=open_pointer(bounds);head=seat.head();seat.pointer(head['x']+head['width']-100,head['y']+head['height']-100)
            seat.mouse(272);closed();state(2,before);record('desktop_cancel',tag)
            menu=open_pointer(bounds);seat.key(1);closed();state(2,before);record('escape_cancel',tag)
            app.send('focus-entry')
            for _ in range(4):
                seat.key(15);time.sleep(.1)
                if app.state()['popup']['focused']:break
            assert app.state()['popup']['focused']
            previous=seat.command('popups');seat.key(57);menu=menu_after(previous)
            seat.key(108);seat.key(28);closed();state(3,before+1);record('keyboard_selection',tag)
            setup(2);before=state()['actions'];previous=seat.command('popups')
            service=ax.button(app.proc.pid,'10',True);assert service['role']=='combo box' and service['accepted'],service
            menu_after(previous);seat.key(1);closed();state(2,before);record('accessibility',tag,service=service)
            setup(2);bounds=rect();before=state()['actions'];menu=open_pointer(bounds)
            seat.pointer(menu['x']+2,menu['y']+menu['height']/2);seat.mouse(272);closed();state(2,before);record('shadow_cancel',tag)
            setup(2);bounds=rect();before=state()['actions'];theme('nextstep');time.sleep(.4)
            stock=open_pointer(bounds,True);seat.capture('nextstep-open-'+tag)
            seat.pointer(bounds[0]+bounds[2]+100,bounds[1]+100);seat.mouse(272,False);closed();state(2,before)
            theme('tiger');time.sleep(.45);again=open_pointer(bounds);assert again['width']==128 and again['height']==176
            seat.key(1);closed();state(2,before);record('theme_roundtrip',tag,stock=stock,tiger=again)
        app.send('restore-keyboard');app.state();app.close();app=None
        review_preferences_popups(seat,ax,work,scales,record)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review'])
    parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path)
    parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work)
    else:review(args.session,args.work,SCALES[:1] if 'pilot' in (args.operation or []) else SCALES)
if __name__=='__main__':main()
