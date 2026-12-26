"""Stock NSSecureTextField capture, editing and privacy on the installed seat."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_command_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture


def fingerprint(value):
    result = 2166136261
    codepoints = value.encode('utf-16-le')
    for i in range(0, len(codepoints), 2):
        result = ((result ^ int.from_bytes(codepoints[i:i + 2], 'little')) * 16777619) & 0xffffffff
    return result


def press_key(seat, code):
    # Deliver a real key-down and key-up with ordinary typing cadence. This
    # lets the compositor dispatch both phases before another key arrives.
    seat.yes(f'key {code} 1')
    try:
        time.sleep(.035)
    finally:
        seat.yes(f'key {code} 0')
    time.sleep(.025)


def key_chord(seat, modifier, code):
    seat.yes(f'key {modifier} 1')
    time.sleep(.035)
    try:
        press_key(seat, code)
    finally:
        seat.yes(f'key {modifier} 0')


def review(root, work):
    seat = Seat(root, work)
    env = wait_until(lambda: environment(root, 'Preferences') or environment(root, 'Workspace'), 12)
    runtime = json.loads((root / 'runtime-install.json').read_text())
    stage = Path(runtime['stage'])
    runtime['tiger_binary_sha256'] = sha256((stage / 'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    recipe = json.loads((work / 'recipe.json').read_text())
    cases = {case['id']: case['reference'] for case in recipe['cases']}
    scales = [(tag, ticks) for tag, ticks in SCALES if tag in recipe['qualification']['scale_cases']]
    checks = []
    app = reader = None
    original_caps = None
    clipboard_restored = caps_restored = False

    def theme(value=None):
        result = json.loads(subprocess.check_output([str(work / 'theme')] + ([value] if value else []),
                                                   env=env, text=True, timeout=15))
        if value and result.get('theme') != value:
            raise RuntimeError(f'Cannot select theme {value}')
        return result

    def save():
        (work / 'installed.json').write_text(json.dumps(dict(checks=checks, runtime=runtime,
                   compile=json.loads((work / 'compile.json').read_text())), indent=2) + '\n')

    def record(operation, tag, status='passed', **evidence):
        checks.append(dict(toolkit='GNUstep', operation=operation, scale_case=tag,
                           status=status, **evidence))
        save()
        print(f'{tag} {operation}: {status}', flush=True)

    def restore_clipboard():
        nonlocal clipboard_restored
        title = 'Secure Field Qualification GNUstep'
        if not seat.window(title):
            app.query('show-fixture', 'fixture-visible')
        window = seat.keep_visible(wait_until(lambda: seat.window(title), 8))
        # A real pointer event gives the Wayland bridge a current selection
        # serial before restoring the original clipboard and primary choice.
        seat.pointer(window['x'] + window['frame_width'] - 24, window['y'] + 60)
        seat.mouse(272)
        wait_until(lambda: app.state()['active'], 8)
        reply = app.query('clipboard-restore', 'clipboard-restored')
        assert reply['restored'], reply
        clipboard_restored = True
        time.sleep(.3)

    original, original_scale = theme(), seat.head()['scale']
    (work / 'initial.json').write_text(json.dumps(dict(appearance=original, scale=original_scale)) + '\n')
    try:
        theme('tiger')
        seat.scale(120)
        ax = Accessibility(env)
        reader = ax.screen_reader_enabled()
        ax.screen_reader_enabled(True)
        app = Probe(work, [str(work / 'probe-native')], env, 'secure-field')

        def win():
            return wait_until(lambda: seat.window('Secure Field Qualification GNUstep'), 10)

        seat.keep_visible(win())

        def state(value=None, focused=None, selection=None, active=None):
            def ready():
                row = app.state()
                control = row['field']
                if value is not None and control['fingerprint'] != fingerprint(value):
                    return None
                if focused is not None and bool(control['focused']) != focused:
                    return None
                if selection is not None and control['selection'] != selection:
                    return None
                if active is not None and bool(row['active']) != active:
                    return None
                return row
            return wait_until(ready, 8)

        def direct_info():
            info=app.query('host-info','host-info')['host']
            assert info['private_ax'] and info['plain'], info
            if info['focused']:
                assert info['secure'] and info['delegate'] and info['cell_focus'],info
            return dict(info, caps_x=-1,editorClass=info['class'])

        def configure(name='empty', **overrides):
            ref = dict(cases[name], **overrides)
            flags = (ref['width'], ref['height'], ref['count'], ref['echo'], ref['graphite'],
                     ref['enabled'], ref['editable'], *ref['background'], ref.get('default_font', False))
            app.send('config ' + ' '.join(str(int(v)) for v in flags))
            row = state('q' * ref['count'], focused=False, active=True)
            if ref.get('presentation'):
                assert row['field']['edge']==ref['edge'],row['field']
            
            info = row['field']
            assert [info['w'], info['h']] == [ref['width'], ref['height']], info
            assert info['cellClass'] == 'NSSecureTextFieldCell' and info['nativeAX'], info
            assert bool(info['enabled']) == ref['enabled'] and bool(info['editable']) == ref['editable'], info
            assert abs(info['fontSize'] - (row['system_font_size'] if ref.get('default_font') else ref['points'])) < .01, info
            return info

        def click_field(offset=12):
            x, y, _, h = seat.rect(win(), state()['field'])
            seat.pointer(x + offset, y + h / 2)
            seat.mouse(272)

        def observe(stem):
            time.sleep(.18)
            return seat.capture(stem)

        def capture(name, tag, ticks, ref):
            if ref.get('host')=='control':
                info = direct_info()
                row = dict(active=app.state()['active'])
            else:
                row = state('q' * ref['count'])
                info = row['field']
            assert info['caps_x']==ref.get('caps_x',-1), info
            window = seat.keep_visible(win())
            x, y, w, h = seat.rect(window, info)
            bounds = (x - 3, y - 3, w + 6, h + 6)
            seat.pointer(x + w + 8, y + h + 9)
            stem = name + '-' + tag
            phase = ref['focused'] and not ref['selected'] and ref['active']
            density = ticks / 120
            # Sample the actual framebuffer column at the native caret position.
            # The sample excludes the bezel and sits above the bullet glyphs.
            logical_x = 7 + (ref['count'] * (3731 / 512) if ref['echo'] else 0) - ref['scroll']
            caret_x = math.floor(logical_x + .5)
            def shot():
                current = state()['field'] if phase else info
                image = seat.capture(stem + '-screen')
                crop, meta = rgb_layer_capture(image, bounds, ticks,
                                (bounds[0] + bounds[2] + 8, bounds[1], 12, bounds[3]), window)
                if phase:
                    x0 = math.floor(caret_x * density)
                    x1 = min(crop.width, math.ceil((caret_x + 1) * density))
                    y0 = math.ceil(8 * density)
                    y1 = math.floor(11 * density)
                    if x1 <= x0 or y1 <= y0:
                        raise RuntimeError('Caret sample lies outside the native field')
                    dark = crop.crop((x0, y0, x1, y1)).getextrema()[0][0] < 128
                    if dark != ref['caret']:
                        return None
                    meta['caret_observed'] = dark
                    meta['editor_caret_x'] = current['caret']
                # Examine the unobstructed paper immediately outside the
                # registered allocation so a larger native focus glow cannot
                # be silently clipped from the comparison.
                left, top = meta['crop_origin']
                right, bottom = left + crop.width, top + crop.height
                guard = math.ceil(2 * density)
                assert min(left, top) >= guard and right + guard <= image.width and bottom + guard <= image.height
                strips = ((left-guard, top-guard, right+guard, top),
                          (left-guard, bottom, right+guard, bottom+guard),
                          (left-guard, top, left, bottom), (right, top, right+guard, bottom))
                paper = tuple(meta['backing_rgb'][0][0])
                outside = sum(pixel != paper for box in strips for pixel in image.crop(box).getdata())
                if outside:
                    raise RuntimeError(f'{name} has {outside} differing device pixels outside its registered allocation')
                meta['exterior_differing_pixels'] = outside
                return crop, meta
            time.sleep(.18)
            crop, meta = wait_until(shot, 8)
            crop.save(work / (stem + '-crop.png'))
            (work / (stem + '-crop.rgb')).write_bytes(crop.tobytes())
            meta.update(window=window, capture=stem + '-screen', native_editor=info['editorClass'],
                        selected=info['selection'], active=row['active'])
            (work / (stem + '-rect.json')).write_text(json.dumps(meta) + '\n')

        def accessible():
            return wait_until(lambda: next(((service, path) for service, path, name, role in ax.nodes(app.proc.pid)
                       if name == 'Qualification password field' and role == 'password text'), None), 10)

        def call(target, interface, method, signature=None, values=()):
            return ax.call(ax.bus, *target, 'org.a11y.atspi.' + interface, method,
                           ax.GLib.Variant(signature, values) if signature else None)

        def ensure_caps(value):
            if bool(state()['caps_key'])!=value:
                press_key(seat, 58)
                wait_until(lambda: bool(state()['caps_key'])==value, 8)
            return state()['caps_key']

        def restore_caps():
            nonlocal caps_restored
            caps_restored = bool(ensure_caps(original_caps)) == original_caps
            assert caps_restored

        configure()
        click_field()
        original_caps=bool(state('',focused=True)['caps_key'])
        (work / 'initial.json').write_text(json.dumps(dict(appearance=original, scale=original_scale,
                   screen_reader=reader, caps_lock=original_caps)) + '\n')
        ensure_caps(False)
        modifier = None
        modifier_attempts = []

        def shortcut(code):
            seat.yes(f'key {modifier} 1')
            time.sleep(.05)
            try:
                press_key(seat, code)
                time.sleep(.05)
            finally:
                seat.yes(f'key {modifier} 0')

        def clipboard():
            evidence = app.query('clipboard-check', 'clipboard')
            assert evidence['sentinel'] and evidence['primary'], evidence
            return evidence

        def exercise_hosts(tag, ticks):
            def open_cell(style, count=5, height=22):
                app.send(f'host {style} {height} {count}')
                return wait_until(lambda: direct_info() if direct_info()['length'] == count else None, 8)

            def editing(length, selection=None):
                def ready():
                    info = direct_info()
                    if info['focused'] and info['length'] == length:
                        if selection is None or info['selection'] == selection:
                            return info
                return wait_until(ready, 8)

            def services():
                props = app.query('host-services', 'host-services')
                assert all(props[k] for k in ('blocked', 'private', 'masked', 'overrides')), props
                clipboard()
                return props

            def end(route):
                proof = app.query('host-done-' + route, 'host-ended')
                assert proof['cleared'], proof
                assert bool(proof['transferred']) == bool(proof['reused']) == (route == 'reuse'), proof
                assert proof['detached'] and not proof['responder'], proof
                app.send('host-hide')
                return proof

            info = open_cell(18, 0)
            x, y, w, h = seat.rect(win(), info)
            seat.pointer(x + 16, y + h / 2)
            seat.mouse(272)
            seat.pointer(x + w + 10, y + h + 7)
            editing(0)
            press_key(seat, 30)
            first = editing(1, [1, 0])
            press_key(seat, 48)
            assert editing(2, [2, 0])['changes'] > first['changes']
            observe('direct-cell-typing-' + tag)
            app.send('clipboard-seed')
            clipboard()
            key_chord(seat, 42, 105)
            editing(2, [0, 2])
            observe('direct-cell-selection-' + tag)
            for key in (46, 45):
                shortcut(key)
                editing(2, [0, 2])
                clipboard()
            shortcut(47)
            pasted = editing(12, [12, 0])
            assert pasted['fingerprint'] == fingerprint('public paste')
            services()
            target = wait_until(lambda: next(((service, path) for service, path, name, role in ax.nodes(app.proc.pid)
                       if name == 'Disposable secure cell' and role == 'password text'), None), 8)
            interfaces, = call(target, 'Accessible', 'GetInterfaces')
            assert 'org.a11y.atspi.Component' in interfaces, interfaces
            assert not set(interfaces).intersection({'org.a11y.atspi.Text', 'org.a11y.atspi.EditableText',
                                                   'org.a11y.atspi.Value'}), interfaces
            words, = call(target, 'Accessible', 'GetState')
            assert words[0] & (1 << 12), words
            record('host_privacy', tag, native_ax=True, interfaces=interfaces, cut_blocked=True,
                   copy_blocked=True, paste_accepted=True, marked_text_blocked=True)
            proofs = [end('focus')]
            for style, height, command, route in (
                    (18, 22, 'host-nil', 'cell'), (1, 19, 'host-event', 'window'),
                    (2, 16, 'host-select', 'abort'), (6, 22, 'host-select', 'remove'),
                    (14, 22, 'host-select', 'replace'), (15, 22, 'host-select', 'reuse'),
                    (19, 22, 'host-select', 'focus'), (22, 22, 'host-select', 'window')):
                open_cell(style, 5, height)
                app.send(command)
                active = editing(5)
                if command != 'host-event':
                    assert active['selection'] == [0, 5], active
                services()
                press_key(seat, 46)
                entered = editing(1, [1, 0])
                assert entered['fingerprint'] == fingerprint('c'), entered
                observe(f'direct-cell-{style}-{route}-{tag}')
                proofs.append(end(route))
            for style in (20, 21):
                info = open_cell(style)
                x, y, w, h = seat.rect(win(), info)
                seat.pointer(x + 12, y + h / 2)
                seat.mouse(272)
                if style == 20:
                    assert not direct_info()['focused'] and not info['enabled'], info
                else:
                    assert not direct_info()['editable']
                    if direct_info()['focused']:
                        press_key(seat, 30)
                info = direct_info()
                assert info['length'] == 5 and info['fingerprint'] == fingerprint('q' * 5), info
                observe(f'direct-cell-locked-{style}-{tag}')
                app.send('host-hide')
            record('host_editing', tag, offset_frame=True, selection_replacement=True,
                   nil_proposal=True, ordinary_proposal=True, selector_overrides=True, disabled=True,
                   read_only=True, no_echo=True, native_edit=True)
            record('host_cleanup', tag, transitions=proofs)
            configure()


        for tag, ticks in scales:
            seat.scale(ticks)
            seat.keep_visible(win())
            record('native_backing', tag, **seat.wait_native_backing(win, ticks, timeout=12))
            for entry in recipe['installed_layer']['states']:
                name = entry['case']
                ref = cases[name]
                if not ref.get('presentation'):
                    app.send('stock-reset')
                if ref.get('host') == 'control':
                    app.send(f'host 18 {ref["height"]} {ref["count"]}')
                    wait_until(lambda: direct_info()['length']==ref['count'],8)
                    if ref['selected']:app.send('host-select')
                    view=wait_until(lambda: direct_info() if direct_info()['focused']==ref['selected'] else None,8)
                    assert view['selection']==[0,ref['count'] if ref['selected'] else 0], view
                    capture(entry['id'],tag,ticks,ref)
                    app.send('host-hide')
                    continue
                if ref.get('presentation'):
                    grade=ref['control_size']
                    app.send('stock-style '+' '.join(map(str,(ref['points'],grade,ref['edge'],ref['align'],ref['ink'],ref['fill']))))
                configure(name)
                if ref['focused'] or ref['selected']:
                    command = 'focus-select' if ref['selected'] else 'focus-end'
                    app.send(command)
                    expected = [0, ref['count']] if ref['selected'] else [ref['count'], 0]
                    state('q' * ref['count'], focused=True, selection=expected)
                ensure_caps(ref.get('caps_key',False))
                if not ref['active']:
                    app.send('inactive')
                    state(active=False)
                wait_until(lambda: state()['field']['caps_x']==ref.get('caps_x',-1), 8)
                capture(entry['id'], tag, ticks, ref)
            ensure_caps(False)
            app.send('stock-reset')
            configure()
            archive = app.query('archives', 'archives', timeout=20)
            assert archive['constructor'] and archive['roundtrip'] and archive['ordinary'] and archive['pdf'] and archive['afp_count'] == 4, archive
            app.send('show-archive')
            decoded=wait_until(lambda: (r if (r:=app.state())['archive'] else None),8)
            field=decoded['archive'];assert field['cellClass']=='NSSecureTextFieldCell' and field['nativeAX'],field
            assert [field['w'],field['h']]==[155,22],field
            before=decoded['archive_actions']
            x,y,w,h=seat.rect(win(),field);seat.pointer(x+12,y+h/2);seat.mouse(272)
            def archived_value(value, focused=None):
                def ready():
                    row=app.state();archive=row['archive']
                    if archive and archive['fingerprint']==fingerprint(value) and (focused is None or bool(archive['focused'])==focused):
                        return row
                return wait_until(ready,8)
            entered=archived_value('',focused=True)
            observe('archive-pdf-first-click-'+tag)
            press_key(seat, 30);archived_value('a',focused=True)
            press_key(seat, 48);masked=archived_value('ab',focused=True)
            assert masked['archive']['editorClass']=='NSSecureTextView'
            observe('archive-pdf-masked-input-'+tag)
            press_key(seat, 28)
            wait_until(lambda: archived_value('ab')['archive_actions']==before+1,8)
            observe('archive-pdf-return-action-'+tag)
            app.send('hide-archive');wait_until(lambda:not app.state()['archive'],8)
            record('archived_construction', tag, **{key: value for key, value in archive.items() if key != 'event'},
                   native_decoded_editor=True, actual_archived_action=True, decoded_font=field['font'])

            geometry = {}
            for name in ('empty', 'preferences_empty', 'preferences_wide_empty', 'afp_size', 'narrow_echo'):
                info = configure(name, count=0)
                click_field()
                native = state('', focused=True)['field']
                assert native['editorClass'] == 'NSSecureTextView', native
                expected = [2, 3, info['w'] - 4, info['h'] - 5]
                assert native['clip'] == expected, native
                press_key(seat, 30)
                native = state('a', focused=True)['field']
                assert abs(native['advance'] - 3731 / 512) < .001, native
                geometry[name] = dict(clip=native['clip'], advance=native['advance'])
                observe('native-geometry-' + name + '-' + tag)
            record('natural_geometry', tag, geometry=geometry)

            configure()
            click_field()
            first = state('', focused=True)['field']
            observe('ordinary-first-click-' + tag)
            press_key(seat, 30);state('a',focused=True,selection=[1,0])
            press_key(seat, 48)
            active = state('ab', focused=True, selection=[2, 0])['field']
            assert active['editor'] == first['editor'] and active['identity'] == first['identity'], active
            click_field(8)
            state('ab', focused=True, selection=[2, 0])
            observe('repeated-click-' + tag)
            if modifier is None:
                modifier, modifier_attempts = resolve_command_modifier(seat, app)
            press_key(seat, 105)
            state('ab', selection=[2, 0])
            key_chord(seat, 42, 105)
            state('ab', selection=[0, 2])
            observe('ordinary-keyboard-selection-' + tag)
            press_key(seat, 21)
            state('y', selection=[1, 0])
            press_key(seat, 14)
            state('', selection=[0, 0])
            press_key(seat, 30);state('a',selection=[1,0])
            press_key(seat, 48);state('ab',selection=[2,0])
            press_key(seat, 46);state('abc',selection=[3,0])
            record('keyboard_editing', tag, left_end=True, shift_select_all=True, replacement=True, deletion=True)
            app.send('select-part')
            state('abc', selection=[0, 3])
            app.send('caret-middle')
            state('abc', selection=[3, 0])
            record('mask_selection', tag, native_ranges=True, repeated_click=True)

            before = state()['field']
            app.send('resize')
            resized = wait_until(lambda: (f if (f := state('abc', focused=True)['field'])['w'] == 225 else None), 8)
            assert resized['editor'] == before['editor'] and resized['clip'] == [2, 3, 221, 19], resized
            app.send('echo-off')
            concealed = wait_until(lambda: (f if abs((f := state('abc', focused=True)['field'])['advance']) < .001 else None), 8)
            observe('native-echo-hidden-' + tag)
            app.send('echo-on')
            wait_until(lambda: abs(state('abc', focused=True)['field']['advance'] - 3731 / 512) < .001, 8)
            app.send('set-synthetic')
            changed = state('synthetic', focused=True)['field']
            assert changed['editor'] == concealed['editor'], changed
            configure('narrow_echo', count=0)
            click_field()
            state('', focused=True)
            for count in range(1, 25):
                press_key(seat, 30)
                state('a'*count, focused=True, selection=[count,0])
            overflow = state('a'*24, focused=True, selection=[24,0])['field']
            assert overflow['scroll']>0, overflow
            observe('ordinary-long-echo-' + tag)
            key_chord(seat, 42,105)
            state('a'*24, selection=[0,24])
            observe('ordinary-long-selection-' + tag)
            press_key(seat, 48)
            short = state('b', selection=[1,0])['field']
            assert abs(short['scroll'])<.01, short
            observe('ordinary-long-replacement-' + tag)
            configure()
            click_field()
            app.send('set-synthetic')
            state('synthetic', focused=True)
            record('secure_editor', tag, resized_clip=resized['clip'], live_setter=True, live_echo=True,
                   first_click=True, overflow_scroll=overflow['scroll'], scrolling_restored=short['scroll']==0)

            # Clipboard values are public fixture sentinels. No selected password
            # characters are queried or included in the test transcript.
            app.send('clipboard-seed')
            app.send('focus-select')
            state('synthetic', selection=[0, 9])
            clipboard()
            shortcut(46)
            state('synthetic', selection=[0, 9])
            clipboard()
            shortcut(45)
            state('synthetic', selection=[0, 9])
            clipboard()
            shortcut(47)
            state('public paste', selection=[12, 0])
            clipboard()
            record('clipboard_restrictions', tag, physical_command_key=modifier,
                   modifier_events=modifier_attempts, copy_blocked=True, cut_blocked=True, paste_accepted=True)
            app.send('focus-select')
            state('public paste', selection=[0, 12])
            services = app.query('services', 'services')
            assert services['marked'] and services['direct_cut_blocked'] and services['pasteboard'] and services['writable'] == 0 and services['requestor'] and not services['spell'] and not services['smart_editing'], services
            assert services['menu'] == ['Cut', 'Copy', 'Paste', 'Delete', 'Select All'] and services['validation'][:2] == [False, False], services
            clipboard()
            x, y, w, h = seat.rect(win(), state()['field'])
            seat.pointer(x + 12, y + h / 2)
            popups = seat.command('popups')
            windows = {window['id'] for window in seat.command('windows') if window.get('visible')}
            def menu():
                return seat.menu_surfaces(popups, windows)
            seat.mouse(273, True)
            try:
                popup = wait_until(menu, 8)
                observe('native-context-menu-' + tag)
                seat.pointer(x + w - 4, y + h / 2)
                press_key(seat, 1)
            finally:
                seat.mouse(273, False)
                if menu():
                    press_key(seat, 1)
            wait_until(lambda: not menu(), 8)
            state('public paste')
            clipboard()
            record('context_menu', tag, items=services['menu'], validation=services['validation'], surfaces=popup)
            history = app.query('kill-ring', 'kill-ring')
            assert history['ordinary_erased'] and history['secure_erased'] and history['ordinary_public_preserved'], history
            clipboard()
            # The old ordinary square field still owns its separate editor,
            # normal partial selection and native outbound text services.
            sink=state()['sink'];sx,sy,sw,sh=seat.rect(win(),sink)
            seat.pointer(sx+12,sy+sh/2);seat.mouse(272)
            def ordinary(value,selection=None):
                return wait_until(lambda: (f if (f:=app.state()['sink'])['fingerprint']==fingerprint(value) and f['focused'] and (selection is None or f['selection']==selection) else None),8)
            ordinary('');press_key(seat, 30);ordinary('a',[1,0])
            press_key(seat, 48);ordinary('ab',[2,0]);press_key(seat, 105);ordinary('ab',[1,0])
            press_key(seat, 45);plain=ordinary('axb',[2,0]);assert plain['editorClass']!='NSSecureTextView',plain
            key_chord(seat, 42,105);ordinary('axb',[1,1]);shortcut(46)
            assert app.query('ordinary-clipboard-check','ordinary-clipboard')['copied']
            ordinary_target=wait_until(lambda:next(((service,path) for service,path,name,role in ax.nodes(app.proc.pid) if name=='Other field' and role=='entry'),None),8)
            assert call(ordinary_target,'Text','GetText','(ii)',(0,-1))==('axb',)
            observe('ordinary-field-regression-'+tag)
            app.send('clipboard-seed');clipboard()
            record('input_services', tag, marked_input_blocked=True, direct_cut_blocked=True, outbound_types=0,
                   pasteboard=False, spell_check=False, smart_editing=False, kill_ring_isolated=True,
                   ordinary_field_partial_selection_and_copy=True, ordinary_accessible_text=True)

            target = accessible()
            assert services['native_ax'], services
            interfaces, = call(target, 'Accessible', 'GetInterfaces')
            assert 'org.a11y.atspi.Component' in interfaces, interfaces
            assert not any(i in interfaces for i in ('org.a11y.atspi.Text', 'org.a11y.atspi.EditableText', 'org.a11y.atspi.Value')), interfaces
            try:
                call(target, 'Text', 'GetText', '(ii)', (0, -1))
            except ax.GLib.Error:
                pass
            else:
                raise RuntimeError('Secure accessible object responded to the plaintext Text interface')
            app.send('focus-sink')
            state(focused=False)
            assert call(target, 'Component', 'GrabFocus')[0]
            state(focused=True)
            words, = call(target, 'Accessible', 'GetState')
            assert words[0] & (1 << 12), words
            configure('disabled_echo')
            target = accessible()
            words, = call(target, 'Accessible', 'GetState')
            assert not words[0] & (1 << 8), words
            assert not call(target, 'Component', 'GrabFocus')[0]
            record('accessibility_privacy', tag, role='password text', interfaces=interfaces,
                   focused_state=True, disabled_focus_rejected=True, native_subrole=True)

            configure('disabled_echo')
            before = state()['actions']
            click_field()
            press_key(seat, 30)
            press_key(seat, 28)
            row = state('q' * 8, focused=False)
            assert row['actions'] == before, row
            configure('readonly_echo')
            click_field()
            press_key(seat, 30)
            assert state('q'*8)['actions'] == before
            configure()
            click_field()
            state('', focused=True)
            press_key(seat, 30)
            before = state('a')['actions']
            press_key(seat, 28)
            wait_until(lambda: state('a')['actions'] == before + 1, 8)
            observe('ordinary-return-action-' + tag)
            configure()
            click_field()
            state('', focused=True)
            press_key(seat, 15)
            wait_until(lambda: state()['sink']['focused'], 8)
            key_chord(seat, 42, 15)
            state(focused=True)
            record('focus_and_action', tag, return_once=True, disabled=True, readonly=True, backtab=True)

            configure('idle_echo')
            click_field()
            app.send('focus-select')
            before = state('q'*8, focused=True, selection=[0, 8])['field']
            app.send('inactive')
            state('q'*8, active=False)
            observe('ordinary-window-inactive-' + tag)
            app.send('active')
            changed = state('q'*8, active=True, focused=True)['field']
            assert changed['editor'] == before['editor'], changed
            observe('ordinary-window-reactivated-' + tag)
            teardown = []
            for route in ('end', 'abort', 'disable', 'remap', 'focus-loss'):
                configure()
                click_field();state('',focused=True)
                press_key(seat, 30)
                state('a', focused=True)
                row = app.query('finish-' + route, 'teardown')
                assert row['cleaned'], row
                teardown.append(row)
            # The native secure editor belongs to its AppKit thread, and must
            # be cleared before a second control can receive it.
            configure()
            click_field();state('',focused=True)
            press_key(seat, 30);state('a',focused=True,selection=[1,0])
            press_key(seat, 48)
            first=state('ab',focused=True)['field']
            x,y,w,h=seat.rect(win(),state()['second'])
            seat.pointer(x+12,y+h/2);seat.mouse(272)
            def second_edit(expected,focused=True):
                return wait_until(lambda: (r if (r:=app.state())['second']['fingerprint']==fingerprint(expected) and bool(r['second']['focused'])==focused else None),8)
            row=second_edit('')
            assert row['second']['editor']==first['editor'] and not row['second']['can_undo'] and not row['field']['focused'],row
            assert row['field']['fingerprint']==fingerprint('ab'),row
            observe('shared-editor-second-field-'+tag)
            press_key(seat, 46);second_edit('c')
            click_field()
            row=state('ab',focused=True)
            assert row['field']['editor']==first['editor'] and row['second']['fingerprint']==fingerprint('c') and not row['field']['can_undo'],row
            observe('shared-editor-return-'+tag)
            before=row['actions']
            app.send('reenter-end')
            action=second_edit('other')
            assert action['actions']==before+1 and action['second']['editor']==first['editor'] and action['field']['fingerprint']==fingerprint('ab'),action
            observe('shared-editor-reentrant-action-'+tag)
            record('window_and_teardown', tag, inactive_reactivated=True, routes=teardown,
                   secure_editor_reused=True, cleared_between_fields=True, reentrant_action=True)

            configure('selected_echo')
            app.send('focus-select')
            before = state('q'*8, focused=True, selection=[0, 8])['field']
            rect = seat.rect(win(), before)
            image = seat.crop(observe('theme-tiger-' + tag), rect, 3).tobytes()
            def theme_frame(label, match):
                new = seat.crop(seat.capture(label + '-' + tag), rect, 3).tobytes()
                return (new == image) == match
            theme('nextstep')
            wait_until(lambda: theme_frame('theme-nextstep', False), 10)
            state('q'*8, focused=True, selection=[0, 8])
            theme('tiger')
            wait_until(lambda: theme_frame('theme-tiger-return', True), 10)
            after = state('q'*8, focused=True, selection=[0, 8])['field']
            assert before['editor'] == after['editor'] and before['identity'] == after['identity'], after
            record('theme_roundtrip', tag, retained_edit=True, exact_return=True)
            exercise_hosts(tag, ticks)

        restore_caps()
        # The fixture leaves the screen before real Preferences interaction.
        # Its clipboard owner stays alive to restore both saved boards even
        # if the actual application copy command were to fail the test.
        app.query('hide-fixture', 'fixture-hidden')
        wait_until(lambda: not seat.window('Secure Field Qualification GNUstep'), 8)
        clipboard()
        review_preferences(seat, ax, work, scales, record, modifier, clipboard)
        restore_clipboard()
        app.close()
        exit_code=app.proc.returncode
        app=None
        if exit_code!=0:
            raise RuntimeError(f'Native secure fixture exited with status {exit_code}')
    except Exception as error:
        record('installed_fixture', None, 'failed', error=str(error))
        raise
    finally:
        errors=[]
        def cleanup(label,action):
            try:action()
            except Exception as error:errors.append(dict(operation=label,error=str(error)))
        if app:
            if original_caps is not None:
                cleanup('caps-lock',restore_caps)
            cleanup('clipboard',restore_clipboard)
            cleanup('fixture',app.close)
        if reader is not None:
            cleanup('accessibility',lambda:ax.screen_reader_enabled(reader))
        cleanup('display-scale',lambda:seat.scale(original_scale))
        cleanup('theme',lambda:theme(original['theme']))
        restored_reader=None
        if reader is not None:
            try:restored_reader=ax.screen_reader_enabled()
            except Exception as error:errors.append(dict(operation='accessibility',error=str(error)))
            if restored_reader!=reader:errors.append(dict(operation='accessibility',error='Reader settings differ from the original'))
        restored=dict(scale=seat.head()['scale'],appearance=theme(),screen_reader=restored_reader,
                      caps_restored=caps_restored,clipboard_restored=clipboard_restored,errors=errors)
        (work / 'restored.json').write_text(json.dumps(restored) + '\n')
        save()
        if errors:raise RuntimeError(f'Secure-field fixture cleanup failed: {errors}')


def review_preferences(seat, ax, work, scales, record, modifier, clipboard):
    """Enter synthetic text in the real password dialog, then cancel it."""
    def window(title):
        return wait_until(lambda: seat.window(title), 12)

    def bounds(target):
        rect, = ax.call(ax.bus, *target, 'org.a11y.atspi.Component', 'GetExtents', ax.GLib.Variant('(u)', (0,)))
        x, bottom, w, h = rect
        return x, seat.head()['height'] - bottom - h, w, h

    def click(rect):
        x, y, w, h = rect
        seat.pointer(x + w/2, y + h/2)
        seat.mouse(272)

    def button(title, label):
        return wait_until(lambda: ax.find(window(title)['pid'], label), 10)[:2]

    def capture(label, title):
        w = seat.keep_visible(window(title))
        image = seat.capture(label)
        seat.crop(image, (w['x'], w['y'], w['frame_width'], w['frame_height'])).save(work / (label + '-window.png'))
        return image

    seat.scale(120)
    # Use the live icon's bounds once the overview has taken focus.
    # Scaling and appearance changes can relayout the overview under it.
    overview = seat.keep_visible(window('System Preferences'))
    if not overview.get('focused'):
        click((overview['x'] + overview['frame_width'] * .75,
               overview['y'] + overview['frame_height'] - 17, 1, 1))
    wait_until(lambda: (seat.window('System Preferences') or {}).get('focused'), 10)
    capture('accounts-overview', 'System Preferences')
    click(bounds(button('System Preferences', 'Accounts')))
    window('Accounts')
    title = 'Change Password'
    try:
        for tag, ticks in scales:
            seat.scale(ticks)
            seat.keep_visible(window('Accounts'))
            click(bounds(button('Accounts', 'Change Password…')))
            native = seat.keep_visible(window(title))
            seat.wait_native_backing(lambda: window(title), ticks, timeout=15)
            def password_fields():
                fields = []
                for service, path, _, role in ax.nodes(native['pid']):
                    if role != 'password text':
                        continue
                    try:
                        x,y,w,h = bounds((service,path))
                    except ax.GLib.Error:
                        continue
                    if native['x'] <= x and x+w <= native['x']+native['frame_width'] and native['y'] <= y and y+h <= native['y']+native['frame_height']:
                        fields.append((y, (service,path), (x,y,w,h)))
                return sorted(fields) if len(fields) >= 3 else None
            fields = wait_until(password_fields, 12)
            assert (len(fields)==3 and [round(field[2][2]) for field in fields]==[255,225,255] and
                    all(round(field[2][3])==24 for field in fields)), fields
            capture('accounts-password-empty-' + tag, title)
            def focus_password(index):
                _, target, rect=fields[index]
                click(rect)
                def focused():
                    state,=ax.call(ax.bus,*target,'org.a11y.atspi.Accessible','GetState')
                    return bool(state[0]&(1<<12))
                wait_until(focused,8)
            focus_password(0);press_key(seat, 30);press_key(seat, 48);press_key(seat, 46)
            image = capture('accounts-password-first-edit-' + tag, title)
            # Inspect actual masked content without ever asking AX for the text.
            x,y,w,h = fields[0][2]
            inset = seat.crop(image, (x+6,y+6,min(w-12,35),h-12))
            assert inset.getextrema()[0][0] < 100, 'No visible masked echo in Accounts'
            focus_password(1);press_key(seat, 45);press_key(seat, 21)
            key_chord(seat, 42,105)
            capture('accounts-password-selected-' + tag, title)
            clipboard()
            key_chord(seat, modifier,46)
            clipboard()
            capture('accounts-password-copy-restricted-' + tag, title)
            click(fields[1][2]);capture('accounts-password-repeated-click-' + tag, title)
            focus_password(2);press_key(seat, 45);press_key(seat, 21)
            capture('accounts-password-verification-' + tag, title)
            click(bounds(button(title, 'Cancel')))
            wait_until(lambda: not seat.window(title), 10)
            capture('accounts-password-cancelled-' + tag, 'Accounts')
            record('real_application', tag, application='System Preferences / Accounts',
                   routes=['old password','new password','verification'],
                   secure_fields=len(fields), ordinary_pointer=True, synthetic_only=True,
                   clipboard_unchanged=True, cancelled=True)
    finally:
        if seat.window(title):
            click(bounds(button(title, 'Cancel')))
            wait_until(lambda: not seat.window(title), 10)
        if seat.window('Accounts'):
            click(bounds(button('Accounts', 'Show All')))
            window('System Preferences')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['compile', 'review'])
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--session', type=Path)
    parser.add_argument('--toolkit', action='append')
    parser.add_argument('--operation', action='append')
    args = parser.parse_args()
    if args.command == 'compile':
        compile_probes(args.work, 'secure-field-native.m')
    else:
        review(args.session, args.work)


if __name__ == '__main__':
    main()
