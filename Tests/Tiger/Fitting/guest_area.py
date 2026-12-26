"""Qualify a real AppKit scroll-backed NSTextView through ordinary input."""
import argparse,json,subprocess,time,math
from hashlib import sha256
from pathlib import Path
from guest_cancel import Accessibility,Probe,Seat,SCALES,environment,wait_until,resolve_command_modifier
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
    def record(operation,tag,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence));save()
        print(f'{tag} {operation}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale'];(work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'areas');title='Text Area Qualification GNUstep'
        def win():return wait_until(lambda:seat.window(title),10)
        seat.keep_visible(win())
        def state(value=None,selection=None,focused=None):
            def match():
                result=app.state();area=result['area']
                return result if ((value is None or area['value']==value) and (focused is None or bool(area['focused'])==focused) and (selection is None or area['selection']==selection)) else None
            return wait_until(match,6)
        def reset(command='reset'):
            app.send(command);return state({'reset':'','short':'alpha beta\ngamma delta'}.get(command),focused=False)
        def rect():return seat.rect(win(),state()['area'])
        def click(offset_x=12,offset_y=8):
            x,y,w,h=rect();seat.pointer(x+offset_x,y+offset_y);seat.mouse(272)
        def capture(label,ticks,caret=None):
            result=state();bounds=seat.rect(win(),result['area'])
            def shot():
                image=seat.capture(label+'-screen');crop,meta=rgb_layer_capture(image,bounds,ticks,(bounds[0]+240,bounds[1],bounds[2],bounds[3]),win())
                if caret is not None:
                    scale=ticks/120;interior=crop.crop((math.ceil(2*scale),math.ceil(2*scale),math.floor(25*scale),math.floor(22*scale)))
                    if (interior.getextrema()[0][0]<120)!=caret:return None
                return crop,meta
            crop,meta=wait_until(shot,8);crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(active=bool(result['active']),focused=bool(result['area']['focused']),window=win());(work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
        command_modifier,modifier_attempts=resolve_command_modifier(seat,app)
        def shortcut(code):
            seat.yes(f'key {command_modifier} 1');time.sleep(.04)
            try:seat.key(code);time.sleep(.04)
            finally:seat.yes(f'key {command_modifier} 0')
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            app.send('active');wait_until(lambda:state()['active']);reset()
            area=wait_until(lambda:state()['area'] if not state()['area']['scroll_enabled'] else None,6)
            capture('idle-'+tag,ticks);assert area['clip']==[1,1,203,148] and area['scroller']==[204,1,15,148],area
            record('editor_geometry',tag,clip=area['clip'],scroller=area['scroller'])
            click();state('',focused=True);capture('focused-'+tag,ticks,False);capture('caret-on-'+tag,ticks,True);record('caret_phases',tag)
            app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.2);capture('inactive-'+tag,ticks)
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());app.send('active');wait_until(lambda:state()['active']);reset();click();state('',focused=True)
            seat.key(30);seat.key(28);seat.key(48);state('a\nb',[3,0]);seat.key(105);seat.key(45);state('a\nxb',[3,0]);record('keyboard_editing',tag)
            shortcut(30);state('a\nxb',[0,4]);shortcut(46);shortcut(106);shortcut(47);state('a\nxba\nxb');shortcut(44);state('a\nxb');record('clipboard_undo',tag,command_key=command_modifier,modifier_events=modifier_attempts)
            reset('short');click(7,7);state('alpha beta\ngamma delta',focused=True);x,y,w,h=rect();seat.pointer(x+6,y+8);seat.mouse(272,True);seat.pointer(x+52,y+8);time.sleep(.15);seat.mouse(272,False)
            selected=wait_until(lambda:state()['area']['selection'] if state()['area']['selection'][1]>0 else None,5);seat.capture('selection-'+tag);record('pointer_selection',tag,selection=selected)
            before_popups=seat.command('popups');before_windows={w['id'] for w in seat.command('windows') if w.get('visible')};seat.pointer(x+13,y+8)
            def surfaces():return seat.menu_surfaces(before_popups,before_windows)
            seat.mouse(273,True)
            try:
                try:pop=wait_until(surfaces,8)
                finally:seat.capture('context-'+tag)
                seat.pointer(x+w-20,y+h/2);seat.key(1)
            finally:seat.mouse(273,False)
            if surfaces():seat.key(1)
            wait_until(lambda:not surfaces());state('alpha beta\ngamma delta');record('context_menu',tag,popups=pop)
            def text_target():
                nodes=list(ax.nodes(app.proc.pid));(work/('area-accessibility-'+tag+'.json')).write_text(json.dumps(nodes))
                choices=[(s,p,n) for s,p,n,r in nodes if r=='text']
                return choices[0] if len(choices)==1 else None
            service,path,accessible_name=wait_until(text_target,8)
            def call(interface,method,signature=None,values=()):return ax.call(ax.bus,service,path,'org.a11y.atspi.'+interface,method,ax.GLib.Variant(signature,values) if signature else None)
            assert call('Text','GetText','(ii)',(0,-1))[0]=='alpha beta\ngamma delta'
            assert call('Text','SetSelection','(iii)',(0,0,5))[0];state(selection=[0,5]);assert call('Text','GetSelection','(i)',(0,))==(0,5)
            assert call('EditableText','DeleteText','(ii)',(0,5))[0];state(' beta\ngamma delta')
            assert call('EditableText','InsertText','(isi)',(0,'猫',1))[0];state('猫 beta\ngamma delta',[1,0])
            char_rect=call('Text','GetCharacterExtents','(iu)',(0,0));assert char_rect[2]>0 and char_rect[3]>0,char_rect
            record('accessibility_text',tag,character_extent=char_rect,accessible_name=accessible_name)
            reset('long');long=wait_until(lambda:state() if state()['area']['scroll_enabled'] else None,6);start=long['area']['scroll_y'];x,y,w,h=rect();seat.pointer(x+90,y+80)
            seat.yes('scroll 7');scroll=wait_until(lambda:state()['area']['scroll_y'] if state()['area']['scroll_y']>start else None,6);seat.capture('scrolled-'+tag)
            seat.yes('scroll -7');wait_until(lambda:state()['area']['scroll_y']<scroll,6);record('scrolling',tag,initial=start,scrolled=scroll)
            reset();r=state();identity=r['area']['identity'];bounds=rect();old=seat.crop(seat.capture('tiger-'+tag),bounds).tobytes()
            def visual(label,match):return (seat.crop(seat.capture(label+'-'+tag),bounds).tobytes()==old)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),10);theme('tiger');wait_until(lambda:visual('tiger-return',True),10)
            assert state()['area']['identity']==identity;record('theme_roundtrip',tag)
        app.close();app=None
        from guest_real_application import review_textedit_areas
        review_textedit_areas(seat,ax,work,SCALES,record,env,stage,command_modifier)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme']);(work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'area-native.m')
    else:review(args.session,args.work)
if __name__=='__main__':main()
