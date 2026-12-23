"""Native AppKit field qualification through the same installed seat and AX bus."""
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
    def record(operation,scale,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=scale,status=status,**evidence));save()
        print(f'{scale} {operation}: {status}',flush=True)
    original=theme();original_scale=seat.head()['scale'];(work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        theme('tiger');seat.scale(120);ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'fields');title='Field Qualification GNUstep'
        def win():return wait_until(lambda:seat.window(title),10)
        seat.keep_visible(win())
        def state(text=None,selection=None,focused=None):
            def matches():
                r=app.state();f=r['field'];return r if (text is None or f['value']==text) and (selection is None or f['selection']==selection) and (focused is None or bool(f['focused'])==focused) else None
            return wait_until(matches,6)
        def setup(value='',mode='normal'):
            app.send('focus-sink');app.send('normal');app.send('value-'+value);app.send(mode);return state(value,focused=False)
        def click_field(offset=20):
            x,y,w,h=seat.rect(win(),state()['field']);seat.pointer(x+offset,y+h/2);seat.mouse(272)
        def capture(label,ticks,caret=None):
            r=state();x,y,w,h=seat.rect(win(),r['field']);bounds=(x-3,y-3,w+6,28)
            def shot():
                image=seat.capture(label+'-screen');crop,meta=rgb_layer_capture(image,bounds,ticks,(bounds[0]+220,bounds[1],bounds[2],bounds[3]),win())
                if caret is not None:
                    scale=ticks/120;inner=crop.crop((math.ceil(6*scale),math.ceil(6*scale),math.floor((w)*scale),math.floor(23*scale)))
                    dark=inner.getextrema()[0][0]<120
                    if dark!=caret:return None
                return crop,meta
            crop,meta=wait_until(shot,8);crop.save(work/(label+'-crop.png'));(work/(label+'-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(enabled=bool(r['field']['enabled']),editable=bool(r['field']['editable']),active=bool(r['active']),focused=bool(r['field']['focused']),window=win())
            (work/(label+'-rect.json')).write_text(json.dumps(meta)+'\n')
        command_modifier,modifier_attempts=resolve_command_modifier(seat,app)
        def shortcut(code):
            seat.yes(f'key {command_modifier} 1');time.sleep(.08)
            try:seat.key(code);time.sleep(.08)
            finally:seat.yes(f'key {command_modifier} 0')
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            app.send('active');wait_until(lambda:state()['active']);setup();capture('idle-'+tag,ticks)
            setup(mode='disabled');capture('disabled-'+tag,ticks);click_field();seat.key(30);state('',focused=False);record('disabled_action',tag)
            setup(mode='readonly');capture('readonly-'+tag,ticks);click_field();seat.key(30);state('');record('readonly_action',tag)
            setup();click_field();r=state('',focused=True);assert r['field']['clip']==[2,3,156,17],r['field'];record('editor_geometry',tag,clip=r['field']['clip'])
            capture('focused-'+tag,ticks,False);capture('caret-on-'+tag,ticks,True);record('caret_phases',tag)
            app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.2);capture('inactive-'+tag,ticks)
        for tag,ticks in SCALES:
            seat.scale(ticks);seat.keep_visible(win());app.send('active');wait_until(lambda:state()['active']);setup();click_field();state('',focused=True)
            seat.key(30);seat.key(48);state('ab');seat.key(105);seat.key(45);state('axb',[2,0])
            seat.shortcut(42,105);state('axb',[1,1]);seat.key(21);state('ayb',[2,0]);record('keyboard_editing',tag)
            shortcut(30);state('ayb',[0,3]);shortcut(46);shortcut(106);shortcut(47);state('aybayb');record('clipboard',tag,command_key=command_modifier,modifier_events=modifier_attempts)
            shortcut(44);state('ayb');record('undo',tag)
            seat.key(15);wait_until(lambda:state()['sink']['focused']);seat.shortcut(42,15);state(focused=True);record('tab_traversal',tag)
            context_evidence={}
            for text_value in ('','ayb'):
                setup(text_value);click_field();state(text_value,focused=True)
                x,y,w,h=seat.rect(win(),state()['field']);seat.pointer(x+12,y+h/2)
                before_popups=seat.command('popups');before_windows={w['id'] for w in seat.command('windows') if w.get('visible')}
                def surfaces():return seat.menu_surfaces(before_popups,before_windows)
                seat.mouse(273,True)
                try:
                    try:pop=wait_until(surfaces,8)
                    finally:seat.capture('context-'+('word-' if text_value else '')+tag)
                    seat.pointer(x+w-4,y+h/2);seat.key(1)
                finally:seat.mouse(273,False)
                if surfaces():seat.key(1)
                wait_until(lambda:not surfaces());state(text_value);context_evidence['word' if text_value else 'empty']=pop
            record('context_menu',tag,**context_evidence)
            setup('ayb');click_field();state('ayb',focused=True)
            target=wait_until(lambda:next(((s,p) for s,p,n,role in ax.nodes(app.proc.pid) if n=='Qualification field' and role=='entry'),None),8)
            service,path=target
            def call(interface,method,signature=None,values=()):return ax.call(ax.bus,service,path,'org.a11y.atspi.'+interface,method,ax.GLib.Variant(signature,values) if signature else None)
            assert call('Text','GetText','(ii)',(0,-1))[0]=='ayb'
            assert call('Text','SetSelection','(iii)',(0,0,2))[0];state('ayb',[0,2])
            assert call('Text','GetSelection','(i)',(0,))==(0,2)
            assert call('EditableText','DeleteText','(ii)',(0,2))[0];state('b')
            assert call('EditableText','InsertText','(isi)',(0,'猫',1))[0];state('猫b',[1,0])
            char_rect=call('Text','GetCharacterExtents','(iu)',(0,0));assert char_rect[2]>0 and char_rect[3]>0,char_rect
            record('accessibility_text',tag,character_extent=char_rect)
            setup();r=state();ident=r['field']['identity'];rect=seat.rect(win(),r['field']);old=seat.crop(seat.capture('tiger-'+tag),rect).tobytes()
            def visual(label,match):return (seat.crop(seat.capture(label+'-'+tag),rect).tobytes()==old)==match
            theme('nextstep');wait_until(lambda:visual('nextstep',False),10);theme('tiger');wait_until(lambda:visual('tiger-return',True),10)
            assert state()['field']['identity']==ident;record('theme_roundtrip',tag)
        app.close();app=None
        from guest_real_application import review_textedit_fields
        review_textedit_fields(seat,ax,work,SCALES,record,env,stage,command_modifier)
    except Exception as error:
        record('installed_fixture',None,'failed',error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme']);(work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'field-native.m')
    else:review(args.session,args.work)
if __name__=='__main__':main()
