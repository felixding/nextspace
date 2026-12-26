"""Check the real Wayland combo list and stock compact NSScroller at native density."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from guest_combo import review_date_combo
from guest_slider import compile_probes
from measurements import native_device_rect, rgb_layer_capture


def review(root, work):
    seat = Seat(root, work)
    recipe = json.loads((work/'recipe.json').read_text())
    settings = recipe['installed_open_list']
    cases = {c['id']: c['reference'] for c in recipe['cases']}
    env = wait_until(lambda: environment(root, 'Preferences') or environment(root, 'Workspace'), 12)
    runtime = json.loads((root/'runtime-install.json').read_text())
    stage = Path(runtime['stage'])
    runtime['tiger_binary_sha256'] = sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    runtime['compositor_binary_sha256'] = sha256((stage/'nextspace-compositor').read_bytes()).hexdigest()
    checks = []
    app = None
    reader = None

    def theme(value=None):
        result = json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),
                                                   env=env, text=True, timeout=15))
        if value and result.get('theme') != value:
            raise RuntimeError(f'Cannot select theme {value}')
        return result

    def save():
        (work/'installed.json').write_text(json.dumps(dict(checks=checks, runtime=runtime,
            compile=json.loads((work/'compile.json').read_text())), indent=2)+'\n')

    def record(operation, tag, status='passed', **evidence):
        checks.append(dict(toolkit='GNUstep', operation=operation, scale_case=tag, status=status, **evidence))
        save()
        print(f'{tag} {operation}: {status}', flush=True)

    def layer(stem, crop, meta):
        crop.save(work/(stem+'-crop.png'))
        (work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
        (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')

    def align(value, ticks):
        return math.floor(value*ticks/120+.5)

    original, original_scale = theme(), seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original, 'scale':original_scale})+'\n')
    scales = [(tag,ticks) for tag,ticks in SCALES if tag in recipe['qualification']['scale_cases']]
    try:
        theme('tiger')
        seat.scale(120)
        ax = Accessibility(env)
        reader = ax.screen_reader_enabled()
        ax.screen_reader_enabled(True)
        app = Probe(work, [str(work/'probe-native')], env, 'combo-open-list')

        def win():
            return wait_until(lambda: seat.window('Combo Qualification GNUstep'), 10)

        def wait_state(predicate, timeout=8):
            last = None
            def ready():
                nonlocal last
                last = app.state()
                return last if predicate(last) else None
            try:
                return wait_until(ready, timeout)
            except RuntimeError as error:
                raise RuntimeError(f'Native state did not settle: {last}') from error

        def configure_compact(ref):
            app.send('compact '+json.dumps(ref))
            row = wait_state(lambda row: row['active'] == ref['active'] and
                             row['globalTint'] == ref['tint'] and row['compact']['h'] == ref['length'] and
                             row['compact']['enabled'] == ref['enabled'] and
                             abs(row['compact']['value']-ref['value']) < 1e-5 and
                             abs(row['compact']['proportion']-ref['proportion']) < 1e-5)
            info = row['compact']
            assert info['size'] == 1 and info['widthAPI'] == 11 and info['themed'] and info['w'] == 11, info
            assert info['parts'] == ref['parts'], (ref, info)
            usable = 0 if not ref['enabled'] or ref['length'] < 44 else 1 if ref['length'] < 47 else 2
            assert info['usable'] == usable, info
            wait_until(lambda: bool(win()['focused']) == ref['active'], 8)
            wait_state(lambda state: state['active'] == ref['active'])
            return info

        def capture_compact(stem, ref, info, ticks):
            window = win()
            x,y,w,h = seat.rect(window, info)
            def shot():
                image = seat.capture(stem+'-screen')
                crop, meta = rgb_layer_capture(image, (x,y,w,h), ticks, (x+25,y,w,h), window)
                assert all(pixel == [255,255,255] or pixel == (255,255,255)
                           for row in meta['backing_rgb'] for pixel in row), (stem,meta)
                return image,crop,meta
            part = ref['pressed']
            if part:
                px,py,pw,ph = info['parts'][part-1]
                seat.pointer(x+px+pw/2, y+py+ph/2)
                normal = shot()[1].tobytes()
                before = len(app.rows)
                seat.mouse(272, True)
                try:
                    time.sleep(.18)
                    def changed():
                        current = shot()
                        return current if current[1].tobytes() != normal else None
                    image,crop,meta = wait_until(changed, 7)
                finally:
                    seat.mouse(272, False)
                app.state()
                actions = [row['part'] for row in app.rows[before:] if row.get('event') == 'compact-action']
                assert actions and all(action == part for action in actions), (stem,actions)
                meta['actual_actions'] = actions
            else:
                seat.pointer(x+45,y)
                time.sleep(.09)
                image,crop,meta = shot()
            meta['window'] = window
            meta['geometry'] = info
            layer(stem,crop,meta)

        def point_button(row):
            x,y,w,h = seat.rect(win(), row['combo'])
            bx,by,bw,bh = row['combo']['button']
            return x+bx+bw/2, y+by+bh/2

        def location_settled(row):
            head = seat.head()
            sx,sy,sw,sh = row['combo']['screen']
            expected = seat.rect(win(),row['combo'])
            native = (sx,head['y']+head['height']-sy-sh,sw,sh)
            return all(abs(a-b)<=1 for a,b in zip(expected,native))

        def configure_popup(size, width, above, tint, ticks):
            head = seat.head()
            window = win()
            x = head['work_x'] + max(12, (head['work_width'] - window['frame_width'])//2)
            y = head['work_y'] + (head['work_height'] - window['frame_height'] if above else 12)
            seat.yes(f"move {window['id']} {x} {y}")
            wait_until(lambda: win()['x']==x and win()['y']==y, 8)
            wait_state(location_settled)
            seat.wait_native_backing(win, ticks)
            row_height = 26 if size == 0 else 22
            ref = dict(size=size, width=width, height=row_height, focus_tint=tint, tint=tint,
                       enabled=True, editable=False, bordered=True, active=True, held=False,
                       background=[73,103,147], value='')
            app.send('configure '+json.dumps(ref))
            app.send('position-bottom' if above else 'position-top')
            row = wait_state(lambda r: not r['combo']['expanded'] and r['combo']['size'] == size and
                              r['combo']['w'] == width and r['combo']['y'] == (255 if above else 50) and
                              r['globalTint'] == tint and r['active'] and location_settled(r))
            time.sleep(.3)
            return row

        def open_popup(row, above):
            old = seat.command('popups')
            start = time.monotonic()
            seat.pointer(*point_button(row))
            seat.mouse(272)
            expanded = wait_state(lambda s: s['combo']['expanded'] and s['popup'].get('scroller'))
            popup = wait_until(lambda: next((p for p in seat.command('popups') if p not in old),None), 8)
            assert expanded['popup']['above'] == above, (expanded,popup,above)
            assert expanded['willOpen'] == row['willOpen']+1, (expanded,row)
            return expanded, popup, (time.monotonic()-start)*1000

        def popup_geometry(expanded,popup,ticks):
            px,py,pw,ph = expanded['popup']['surface']
            x,y,w,h = expanded['list']
            body = [round(x-px),round(py+ph-y-h),round(w),round(h)]
            assert body[:2] == [12,12], (expanded,popup,body)
            assert (pw,ph) == (popup['width'],popup['height']), (expanded,popup)
            dw,dh = popup['buffer_width'],popup['buffer_height']
            assert [dw,dh] == [align(pw,ticks),align(ph,ticks)], popup
            left,top = align(popup['x'],ticks),align(popup['y'],ticks)
            bx,by,bw,bh = body
            body_device = [align(bx,ticks),align(by,ticks),align(bx+bw,ticks),align(by+bh,ticks)]
            return dict(scale=ticks, pixel_size=[dw,dh], crop_origin=[left,top], popup=popup,
                        body=body, body_device=body_device, above=expanded['popup']['above'])

        def popup_layer(stem, image, meta):
            left,top = meta['crop_origin']
            width,height = meta['pixel_size']
            return image.crop((left,top,left+width,top+height))

        def capture_list_scroller(stem, expanded, popup, ticks, image, tint):
            info = expanded['popup']['scroller']
            assert info['size'] == 1 and info['widthAPI'] == 11 and info['w'] == 11 and info['themed'], info
            sx,sy,sw,sh = info['screen']
            px,py,pw,ph = expanded['popup']['surface']
            local_x,local_y = sx-px,py+ph-sy-sh
            width,height = math.ceil(sw*ticks/120),math.ceil(sh*ticks/120)
            left = align(popup['x'],ticks)+align(local_x+sw,ticks)-width
            top = align(popup['y'],ticks)+align(local_y,ticks)
            crop = image.crop((left,top,left+width,top+height))
            meta = dict(rect=[local_x,local_y,sw,sh], scale=ticks, pixel_size=[width,height],
                        crop_origin=[left,top], geometry=info, tint=tint,
                        backing_rgb=[[[255,255,255] for _ in range(int(sw))] for _ in range(int(sh))])
            layer(stem,crop,meta)
            return meta

        def arrow_point(expanded,popup,part):
            bar = expanded['popup']['scroller']
            sx,sy,sw,sh = bar['screen']
            px,py,pw,ph = expanded['popup']['surface']
            bx,by,bw,bh = bar['parts'][part-1]
            return popup['x']+sx-px+bx+bw/2, popup['y']+py+ph-sy-sh+by+bh/2

        def run_popup(name, size, width, above, tint, tag, ticks, scroller_case=None,
                      line_middle_case=None, scroll=False):
            row = configure_popup(size,width,above,tint,ticks)
            # Use the same held native field on both sides of the compositor comparison.
            app.send('held')
            row = wait_state(lambda s: s['combo']['held'])
            time.sleep(.15)
            paper = seat.capture(name+'-'+tag+'-paper-before')
            expanded,popup,latency = open_popup(row,above)
            stem = name+'-'+tag
            meta = popup_geometry(expanded,popup,ticks)
            x,y = meta['crop_origin']
            left,top,right,bottom = meta['body_device']
            sample = (x+right-align(20,ticks),y+top+align(3,ticks))
            def presented():
                state = app.state()
                if not state['combo']['expanded'] or state['willOpen'] != row['willOpen']+1:
                    raise RuntimeError(f'First pointer opening did not remain visible: {state}')
                frame = seat.capture(stem+'-screen')
                return frame if frame.getpixel(sample) == (255,255,255) else None
            image = wait_until(presented,8)
            actual = popup_layer(stem,image,meta)
            layer(stem,actual,meta)
            if scroller_case:
                # The standalone original samples and the scroller inside the
                # native combo are qualified against the same optical renderer.
                capture_list_scroller(scroller_case+'-'+tag,expanded,popup,ticks,image,tint)
            if line_middle_case:
                seat.pointer(*arrow_point(expanded,popup,5))
                seat.mouse(272)
                middle = wait_state(lambda s: s['combo']['expanded'] and
                                    abs(s['popup']['scroller']['value']-.5)<1e-5)
                assert [row[3] for row in middle['rows']] == [0,16,16,16,16,16,0],middle
                time.sleep(.2)
                line_screen = seat.capture(line_middle_case+'-'+tag+'-screen')
                capture_list_scroller(line_middle_case+'-'+tag,middle,popup,ticks,line_screen,tint)
                seat.pointer(*arrow_point(middle,popup,4))
                seat.mouse(272)
                returned = wait_state(lambda s: s['combo']['expanded'] and
                                      s['popup']['scroller']['value']==0)
                assert [row[3] for row in returned['rows']] == [16,16,16,16,16,0,0],returned
                record('compact_line_'+name,tag,increment=middle['popup']['scroller'],
                       decrement=returned['popup']['scroller'],row_height=16)
            if scroll:
                body_x,body_y,body_w,body_h = meta['body']
                seat.pointer(popup['x']+body_x+body_w/2,popup['y']+body_y+body_h/2)
                seat.yes('scroll 7')
                scrolled = wait_state(lambda s: s['combo']['expanded'] and s['popup']['scroller']['value'] > .8)
                assert scrolled['rows'][6][3] > 0, scrolled
                time.sleep(.2)
                screen = seat.capture('combo-scrolled-'+tag+'-screen')
                capture_list_scroller('combo-scrolled-'+tag,scrolled,popup,ticks,screen,tint)
                record('compact_list_scroll',tag,top=expanded['popup']['scroller'],bottom=scrolled['popup']['scroller'])
            # A second ordinary click on the arrow dismisses the list.
            meta['focus_when_open'] = expanded['combo']['focused']
            seat.pointer(*point_button(row))
            seat.mouse(272)
            dismissed = wait_state(lambda s: not s['combo']['expanded'])
            wait_until(lambda: not seat.command('popups'), 8)
            assert dismissed['actions'] == row['actions'] and dismissed['willClose'] == row['willClose']+1, dismissed
            assert dismissed['willOpen'] == row['willOpen']+1, dismissed
            meta['focus_after_close'] = dismissed['combo']['focused']
            assert meta['focus_when_open'] == meta['focus_after_close'], meta
            # Both the original pre-open and the post-dismiss paper are
            # retained. Reapply the same native highlighted state after dismissal.
            app.send('held')
            wait_state(lambda s: s['combo']['held'])
            time.sleep(.15)
            after = seat.capture(stem+'-paper-after')
            for suffix,frame in (('backdrop-before',paper),('backdrop',after)):
                background = popup_layer(stem,frame,meta)
                background.save(work/(stem+'-'+suffix+'.png'))
                (work/(stem+'-'+suffix+'.rgb')).write_bytes(background.tobytes())
            (work/(stem+'-rect.json')).write_text(json.dumps(meta)+'\n')
            app.send('released')
            record('popup_'+name,tag,menu=meta,latency_milliseconds=latency,repeated_click_dismissed=True)

        seat.keep_visible(win())
        for tag,ticks in scales:
            seat.scale(ticks)
            seat.keep_visible(win())
            record('native_backing',tag,**seat.wait_native_backing(win,ticks))
            for name in settings['standalone']:
                ref = cases[name]
                info = configure_compact(ref)
                capture_compact(name+'-'+tag,ref,info,ticks)
            record('compact_geometry',tag,cases=len(settings['standalone']))
            configure_compact(cases['blue-phase-00'])
            timing = app.query('compact-timing','compact-timing')['milliseconds']
            record('compact_timing',tag,median_milliseconds=median(timing),samples=timing)
            for entry in settings['popups']:
                run_popup(tag=tag,ticks=ticks,**entry)
        app.close()
        app = None
        if 'real_application' in [row['name'] for row in recipe['qualification']['operations']]:
            review_date_combo(seat,ax,work,scales,record)
    except Exception as error:
        try:
            seat.capture('failure-desktop')
        except Exception:
            pass
        record('installed_fixture',None,'failed',error=repr(error))
        raise
    finally:
        if app:
            app.close()
        if reader is not None:
            ax.screen_reader_enabled(reader)
        seat.scale(original_scale)
        theme(original['theme'])
        (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n')
        save()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['compile','review'])
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--session', type=Path)
    parser.add_argument('--toolkit', action='append')
    parser.add_argument('--operation', action='append')
    args = parser.parse_args()
    if args.command == 'compile':
        compile_probes(args.work,'combo-native.m')
    else:
        review(args.session,args.work)


if __name__ == '__main__':
    main()
