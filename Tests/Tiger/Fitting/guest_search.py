"""Qualify ordinary NSSearchField controls using the installed desktop seat."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_command_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def review(root, work):
    seat = Seat(root, work)
    env = wait_until(lambda: environment(root, 'Preferences') or environment(root, 'Workspace'), 12)
    runtime = json.loads((root / 'runtime-install.json').read_text())
    runtime['tiger_binary_sha256'] = sha256((Path(runtime['stage']) / 'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe = json.loads((work / 'recipe.json').read_text())
    cases = {case['id']: case for case in recipe['cases']}
    rows = []
    app = reader = None

    def theme(value=None):
        reply = json.loads(subprocess.check_output([str(work / 'theme')] + ([value] if value else []), env=env, text=True, timeout=15))
        if value and reply.get('theme') != value:
            raise RuntimeError(f'Cannot select theme {value}')
        return reply

    def save():
        (work / 'installed.json').write_text(json.dumps({'checks': rows, 'runtime': runtime,
            'compile': json.loads((work / 'compile.json').read_text())}, indent=2) + '\n')

    def record(operation, tag, status='passed', **evidence):
        rows.append(dict(toolkit='GNUstep', operation=operation, scale_case=tag, status=status, **evidence))
        save()
        print(f'{tag} {operation}: {status}', flush=True)

    original = theme()
    original_scale = seat.head()['scale']
    (work / 'initial.json').write_text(json.dumps({'appearance': original, 'scale': original_scale}) + '\n')
    try:
        theme('tiger')
        seat.scale(120)
        ax = Accessibility(env)
        reader = ax.screen_reader_enabled()
        ax.screen_reader_enabled(True)
        app = Probe(work, [str(work / 'probe-native')], env, 'search')

        def win():
            return wait_until(lambda: seat.window('Search Qualification GNUstep'), 8)

        seat.keep_visible(win())

        def state(value=None, focused=None, selection=None):
            def matches():
                r = app.state(); f = r['field']
                return r if (value is None or f['value'] == value) and (focused is None or bool(f['focused']) == focused) and (selection is None or f['selection'] == selection) else None
            return wait_until(matches, 6)

        def fields(ref):
            return tuple(int(ref[k]) for k in ('width', 'height', 'size', 'enabled', 'editable', 'menu', 'find', 'clear', 'nonempty', 'graphite')) + tuple(ref['background']) + (ref.get('font_size',(13,11,9)[ref['size']]), int('background_rows' in ref))

        def configure(name='regular_empty', **overrides):
            ref = dict(cases[name]['reference'], **overrides)
            app.send('configure ' + ' '.join(map(str, fields(ref))))
            r = state(' ' if ref['nonempty'] else '', focused=False)
            info = r['field']
            assert [info['w'], info['h']] == [ref['width'], ref['height']] and info['enabled'] == ref['enabled'], info
            assert info['menu'] == ref['menu'] and info['hasFind'] == ref['find'] and info['hasClear'] == ref['clear'], info
            return info

        def point(info, part='text'):
            x, y, _, _ = seat.rect(win(), info)
            a, b, w, h = info[part]
            return x + a + min(w / 2, 8) if part == 'text' else x + a + w / 2, y + b + h / 2

        def click(info, part='text'):
            seat.pointer(*point(info, part));seat.mouse(272)

        def trace(before, event='action'):
            app.state()
            return [r for r in app.rows[before:] if r.get('event') == event]

        def values(before):
            return [r['value'] for r in trace(before)]

        def observe(label, tag):
            time.sleep(.12);seat.capture(label+'-'+tag)

        def prepare_interaction(text='', menu=False):
            info = configure(menu=menu)
            if text:
                app.send('value-' + text);info = state(text, focused=False)['field']
            return info

        def capture(stem, ticks, info, focused=False, held=False, idle=None):
            window = win(); x, y, w, h = seat.rect(window, info)
            bounds = (x - 4, y - 4, w + 8, h + 8)
            if not held:
                seat.pointer(x + w + 10, y + h + 10)
                # The probe has flushed its new buffer, and the compositor
                # presents it on the following output frame.
                if not focused:time.sleep(.16)
            def shot():
                frame = seat.capture(stem + '-screen')
                # Use an exposed backing row rather than requiring room for two wide fields.
                crop, meta = rgb_layer_capture(frame, bounds, ticks, (bounds[0], bounds[1] + 60, bounds[2], bounds[3]), window)
                if idle is not None:
                    same=crop.tobytes()==idle
                    if (held and same) or (not held and not same):return None
                if focused:
                    # The original retained focused capture has no visible insertion point.
                    tx, ty, tw, th = info['text'];scale = ticks / 120
                    edit = crop.crop((int((tx+4)*scale),int((ty+5)*scale),int((tx+4+tw)*scale),int((ty+3+th)*scale)))
                    if edit.size[0] and edit.getextrema()[0][0] < 120:
                        return None
                return crop, meta
            crop, meta = wait_until(shot, 6) if focused or idle is not None else shot()
            crop.save(work / (stem + '-crop.png'))
            (work / (stem + '-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=window, capture=stem + '-screen')
            (work / (stem + '-rect.json')).write_text(json.dumps(meta) + '\n')
            return crop.tobytes()

        def surfaces():
            return {w['id'] for w in seat.command('windows') if w.get('visible')}, seat.command('popups')

        def menu_after(before):
            return seat.menu_surfaces(before[1], before[0])

        def open_menu(info):
            before = surfaces();click(info, 'find')
            visible = wait_until(lambda: menu_after(before), 5)
            return before, visible[0]

        def dismiss(before):
            seat.key(1);wait_until(lambda:not menu_after(before), 5)

        def point_at_menu_item(menu, index, *, separators=0):
            # Count actions and separators separately. The shared Aqua popup
            # has an 8-point shadow, 4-point inset, 19-point items and 12-point
            # dividers. The editor popup has no title bar.
            offset = 8 + 4 + (index + .5) * 19 + separators * 12
            seat.pointer(menu['x'] + min(40, menu['width']/2), menu['y'] + offset)

        def choose_menu(menu, index):
            point_at_menu_item(menu, index)
            seat.mouse(272)

        def accessible_target():
            return wait_until(lambda: next(((s,p) for s,p,n,role in ax.nodes(app.proc.pid)
                if n == 'Qualification search field' and role == 'entry'), None), 8)

        command_modifier=None
        modifier_attempts=[]

        def editor_command_modifier():
            candidate, attempts=resolve_command_modifier(seat,app)
            for modifier in dict.fromkeys((candidate,125,56,100,126,29,97)):
                before=len(app.rows);seat.yes(f'key {modifier} 1');time.sleep(.06)
                try:seat.key(88);time.sleep(.06)
                finally:seat.yes(f'key {modifier} 0')
                time.sleep(.06);app.state()
                flags=[r['flags'] for r in app.rows[before:] if r.get('event')=='key' and r.get('characters')=='\uf70f']
                attempts.append({'physical_key':modifier,'flags':flags,'editor':True})
                if flags and all(flag&(1<<20) for flag in flags):return modifier,attempts
            raise RuntimeError(f'No stable Command modifier in the focused editor: {attempts}')

        def shortcut(code):
            seat.yes(f'key {command_modifier} 1');time.sleep(.05)
            try:seat.key(code);time.sleep(.05)
            finally:seat.yes(f'key {command_modifier} 0')

        for tag, ticks in SCALES:
            if tag not in recipe['qualification']['scale_cases']:
                continue
            seat.scale(ticks);seat.keep_visible(win())
            record('native_backing', tag, **seat.wait_native_backing(win, ticks))
            held_timings={}
            for entry in recipe['installed_layer']['states']:
                name=entry['case'];ref=cases[name]['reference'];info=configure(name)
                stem=entry['id'] + '-' + tag
                if name.endswith('_inactive'):
                    app.send('inactive');wait_until(lambda:not state()['active']);time.sleep(.12)
                if ref['focused']:
                    click(info);info=state('',focused=True)['field'];time.sleep(.12)
                if ref['pressed']:
                    app.send('no-ring');info=state(' ')['field']
                    idle=(work/(stem.replace('cancel_pressed','blank_cancel')+'-crop.rgb')).read_bytes()
                    capture(stem+'-before-press',ticks,info,idle=idle)
                    seat.pointer(*point(info,'clear'));started=time.monotonic();seat.mouse(272,True)
                    try:
                        capture(stem,ticks,info,held=True,idle=idle)
                        held_timings[name]=time.monotonic()-started
                    finally:seat.mouse(272,False)
                    state('',focused=False)
                else:
                    capture(stem,ticks,info,focused=ref['focused'])
            # Each ordinary stock field's original size, both hit rectangles,
            # and editor geometry are measured before any text is typed.
            geometry={}
            for prefix,h,fw,cw,tx,ty,th in (('regular',22,25,22,18,2,17),('small',19,24,19,18,3,14),('mini',15,21,15,15,2,12)):
                info=configure(prefix+'_empty')
                assert info['find']==[0,0,fw,h] and info['clear']==[120-cw,0,cw,h],info
                expected=[tx,ty,120-tx-cw+3,th]
                assert info['text']==expected and info['natural']==info['preferred'],info
                app.send('size-to-fit');natural=state()['field'];assert [natural['w'],natural['h']]==info['natural'],natural
                info=configure(prefix+'_empty');click(info);active=state('',focused=True)['field']
                assert active['clip']==expected and active['padding']==2,active
                geometry[prefix]={'natural':info['natural'],'button':info['find'],'cancel':info['clear'],'editor':active['clip']}
            record('natural_geometry',tag,geometry=geometry)

            info=prepare_interaction('Alpha');before=len(app.rows);click(info,'find');state('Alpha',focused=False);assert values(before)==['Alpha']
            observe('pointer-search',tag)
            click(state()['field'],'clear');state('',focused=False);assert values(before)==['Alpha',''];observe('pointer-clear',tag)
            before=len(app.rows);click(state()['field'],'clear');state('');assert not values(before)
            record('pointer_actions',tag,held_presentation_seconds=held_timings)

            info=prepare_interaction('Alpha');before=len(app.rows)
            x,y=point(info,'clear');seat.pointer(x,y);seat.mouse(272,True)
            try:seat.pointer(x+60,y+25);time.sleep(.15)
            finally:seat.mouse(272,False)
            state('Alpha');assert not values(before);observe('cancel-drag-outside',tag)
            seat.pointer(x,y);seat.mouse(272,True)
            try:seat.pointer(x+60,y+25);time.sleep(.12);seat.pointer(x,y);time.sleep(.12)
            finally:seat.mouse(272,False)
            state('');assert values(before)==[''];observe('cancel-drag-reentry',tag);record('drag_cancel_reentry',tag)

            info=configure('regular_disabled');before=len(app.rows);click(info,'find');click(info,'clear');seat.key(30)
            state(' ',focused=False);assert not values(before);record('disabled_action',tag)
            info=configure('regular_readonly');before=len(app.rows);click(info);seat.key(30);state(' ');assert not values(before);record('readonly_action',tag)

            info=prepare_interaction();click(info);state('',focused=True);observe('first-click-editing',tag);before=len(app.rows)
            seat.key(30);seat.key(48);state('ab');assert not values(before)
            seat.key(28);assert wait_until(lambda:values(before)==['ab'],6)
            assert state()['field']['recents'][0]=='ab';observe('whole-search-return',tag);record('whole_search_return',tag)
            info=prepare_interaction();app.send('partial');click(info);state('',focused=True);before=len(app.rows)
            seat.key(30);state('a');wait_until(lambda:len(trace(before))>=1,6)
            a=trace(before)[0];change=trace(before,'change')[0];assert a['value']=='a' and .45<=a['time']-change['time']<=1.0,(a,change)
            before=len(app.rows);seat.key(48);seat.key(46);state('abc')
            wait_until(lambda:bool(trace(before)),6);events=trace(before);assert [e['value'] for e in events]==['abc'],events
            changes=trace(before,'change');assert .25<=events[0]['time']-changes[-1]['time']<=.85,(events,changes)
            record('partial_search_timer',tag,first_delay=a['time']-change['time'],rearmed_delay=events[0]['time']-changes[-1]['time'])
            app.send('immediate');before=len(app.rows);seat.key(45);state('abcx');wait_until(lambda:values(before)==['abcx'],6)
            changes=trace(before,'change');sent=trace(before)[0];assert 0<=sent['time']-changes[-1]['time']<.25,(sent,changes)
            command_modifier,modifier_attempts=editor_command_modifier();state('abcx',focused=True)
            before=len(app.rows);shortcut(30);seat.key(14);state('');assert values(before)==[''];record('immediate_empty',tag)

            info=prepare_interaction('alpha');click(info);state('alpha',focused=True);before=len(app.rows);seat.key(1);state('');assert values(before)==[''];record('escape_cancel',tag)
            info=prepare_interaction('program');before=len(app.rows);app.send('program-submit');assert values(before)==['program'];app.send('program-clear');state('');assert values(before)==['program',''];record('programmatic_actions',tag)

            info=prepare_interaction();click(info);state('',focused=True)
            seat.key(30);seat.key(48);state('ab');seat.key(105);seat.key(45);state('axb',selection=[2,0])
            seat.shortcut(42,105);state('axb',selection=[1,1]);observe('keyboard-selection',tag);seat.key(21);state('ayb',selection=[2,0]);record('keyboard_editing',tag)
            shortcut(30);state('ayb',selection=[0,3]);shortcut(46);seat.key(106);shortcut(47);state('aybayb');shortcut(44);state('ayb')
            observe('clipboard-undo',tag)
            record('clipboard_undo',tag,command_key=command_modifier,modifier_events=modifier_attempts)
            seat.key(15);wait_until(lambda:state()['sink']['focused']);seat.shortcut(42,15);state(focused=True);record('tab_traversal',tag)
            app.send('wide');wide=state('ayb',focused=True)['field'];assert wide['clip'][2]>100,wide;observe('live-editor-wide',tag)
            app.send('narrow');narrow=state('ayb',focused=True)['field'];assert narrow['clip'][2]==64-37,narrow;observe('live-editor-narrow',tag)
            record('live_editor_resize',tag,wide=wide['clip'],narrow=narrow['clip'])

            info=prepare_interaction('context');click(info);state('context',focused=True);shortcut(30);state('context',selection=[0,7]);before=surfaces()
            x,y=point(info);seat.pointer(x,y);seat.mouse(273,True)
            try:
                pop=wait_until(lambda:menu_after(before),5);seat.capture('context-menu-'+tag)
                seat.pointer(x+180,y-24);time.sleep(.12)
            finally:seat.mouse(273,False)
            # Release outside the contextual menu before sending another event.
            # On an interface that keeps the menu open after release, use the
            # ordinary outside click, without sending Escape to the text field.
            time.sleep(.2)
            if menu_after(before):seat.mouse(272)
            wait_until(lambda:not menu_after(before),5);state('context');observe('context-menu-dismissed',tag)
            shortcut(30);state('context',selection=[0,7]);before=surfaces()
            seat.pointer(x,y);seat.mouse(273,True)
            try:
                copy_menu=wait_until(lambda:menu_after(before),5)[0]
                # The native context popup has no title row. Copy follows
                # Undo, Redo, the separator and Cut. Keep the secondary
                # button held until the pointer reaches Copy.
                point_at_menu_item(copy_menu, 3, separators=1)
                time.sleep(.2);observe('context-menu-copy',tag)
            finally:seat.mouse(273,False)
            time.sleep(.2)
            if menu_after(before):seat.mouse(272)
            wait_until(lambda:not menu_after(before),5);state('context')
            seat.key(106);shortcut(47);state('contextcontext');shortcut(44);state('context')
            record('context_menu',tag,popup=pop,copy_popup=copy_menu,copy=True,outside_dismissal=True)

            info=prepare_interaction(menu=True);app.send('recents');state();before=len(app.rows)
            prior,popup=open_menu(info);seat.capture('recent-menu-'+tag)
            choose_menu(popup,2);wait_until(lambda:not menu_after(prior),5)
            state('Beta');assert values(before)==['Beta'] and state()['field']['recents']==['Beta','Alpha'];observe('recent-menu-selected',tag);record('recent_menu_selection',tag,popup=popup)
            info=state()['field'];before=len(app.rows);prior,popup=open_menu(info);dismiss(prior);state('Beta');assert not values(before)
            prior,popup=open_menu(info);click(info,'find');wait_until(lambda:not menu_after(prior),5)
            state('Beta');assert not values(before);observe('recent-menu-same-control',tag)
            prior,popup=open_menu(info);x,y=point(info,'find');seat.pointer(x+180,y-24);seat.mouse(272)
            wait_until(lambda:not menu_after(prior),5);state('Beta');assert not values(before);observe('recent-menu-outside',tag)
            prior,popup=open_menu(info);choose_menu(popup,3);wait_until(lambda:not menu_after(prior),5)
            assert state('Beta')['field']['recents']==[] and not values(before);record('recent_menu_clear_dismiss',tag)
            autosave=app.query('autosave-test','autosave');assert autosave['shared'] and autosave['cleared'],autosave;record('recent_autosave',tag)

            info=prepare_interaction('ax');click(info);state('ax',focused=True)
            service,path=accessible_target()
            def call(interface,method,signature=None,args=(),child=None):
                return ax.call(ax.bus,service,child or path,'org.a11y.atspi.'+interface,method,ax.GLib.Variant(signature,args) if signature else None)
            assert call('Text','GetText','(ii)',(0,-1))==('ax',)
            assert call('Text','SetSelection','(iii)',(0,0,2))[0];state('ax',selection=[0,2])
            assert call('EditableText','DeleteText','(ii)',(0,2))[0];state('')
            assert call('EditableText','InsertText','(isi)',(0,'猫b',2))[0];state('猫b')
            native=state()['field'];assert native['axRole'] and native['axSearch'] and native['axChildren']==2,native
            children=wait_until(lambda:ax.children(service,path) if len(ax.children(service,path))==2 else None,5)
            assert [ax.property(service,p,'Name') for _,p in children]==['Search','Clear'],children
            for _,child in children:
                assert call('Accessible','GetRoleName',child=child)==('push button',) and not call('Component','GrabFocus',child=child)[0]
            before=len(app.rows);assert call('Action','DoAction','(i)',(0,),child=children[1][1])[0];state('');assert values(before)==['']
            wait_until(lambda:len(ax.children(service,path))==1,5)
            attributes=call('Accessible','GetAttributes');assert attributes[0].get('xml-roles')=='searchbox',attributes
            record('accessibility_text_children',tag,children=children,attributes=attributes)

            info=prepare_interaction(menu=True);app.send('recents');state()
            service,path=accessible_target();children=wait_until(lambda:ax.children(service,path),5)
            assert len(children)==1 and ax.property(service,children[0][1],'Name')=='Search',children
            def open_accessible_menu():
                prior=surfaces();assert call('Action','DoAction','(i)',(0,),child=children[0][1])[0]
                return prior,wait_until(lambda:menu_after(prior),5)
            prior,popup=open_accessible_menu();observe('accessible-recent-menu',tag)
            dismiss(prior);state('')
            prior,visible=open_accessible_menu();before=len(app.rows);seat.key(108)
            menu=visible[0]
            def keyboard_highlight():
                frame=seat.capture('accessible-menu-keyboard-'+tag)
                row=seat.crop(frame,(menu['x']+menu['width']-28,menu['y']+32,12,16))
                return any(red<120 and blue-red>40 for red,green,blue in row.getdata())
            wait_until(keyboard_highlight,6);seat.key(28)
            wait_until(lambda:not menu_after(prior),5);state('Alpha');assert values(before)==['Alpha'];observe('accessible-menu-selected',tag)
            record('accessibility_search_menu',tag,popup=popup,keyboard_selection='Alpha',escape=True)

            info=prepare_interaction('restore');identity=info['identity'];rect=seat.rect(win(),info)
            old=seat.crop(seat.capture('tiger-'+tag),rect).tobytes()
            def visual(label,match):return (seat.crop(seat.capture(label+'-'+tag),rect).tobytes()==old)==match
            theme('nextstep');wait_until(lambda:visual('nextstep-'+tag,False),10)
            theme('tiger');wait_until(lambda:visual('tiger-return-'+tag,True),10)
            assert state('restore')['field']['identity']==identity;record('theme_roundtrip',tag)
    except Exception as error:
        record('installed_fixture', None, 'failed', error=str(error));raise
    finally:
        if app:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        seat.scale(original_scale);theme(original['theme'])
        (work / 'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n');save()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['compile','review']);parser.add_argument('--work',type=Path,required=True);parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append');parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'search-native.m')
    else:review(args.session,args.work)

if __name__=='__main__':main()
