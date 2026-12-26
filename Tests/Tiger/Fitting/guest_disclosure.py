"""Qualify the installed native disclosure button and outline view routes."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import time
import traceback

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until, resolve_appkit_modifier
from guest_slider import compile_probes
from measurements import rgb_layer_capture

COLLAPSED, ENABLED, EXPANDABLE, EXPANDED, FOCUSED, SELECTED = 5, 8, 9, 10, 12, 23


def state_bit(words, bit):
    return bool(bit//32<len(words) and words[bit//32] & (1 << (bit%32)))


def review(root, work, operations=None):
    seat=Seat(root,work)
    recipe=json.loads((work/'recipe.json').read_text())
    cases={case['id']:case['reference'] for case in recipe['cases']}
    states=recipe['installed_layer']['states']
    scales=[(tag,ticks) for tag,ticks in SCALES if tag in recipe['qualification']['scale_cases']]
    env=wait_until(lambda:environment(root,'Preferences') or environment(root,'Workspace'),12)
    runtime=json.loads((root/'runtime-install.json').read_text())
    stage=Path(runtime['stage'])
    runtime['tiger_binary_sha256']=sha256((stage/'native-ui/Tiger.theme/Tiger').read_bytes()).hexdigest()
    records=[];app=None;ax=None;reader=None;errors=[]

    def pause_check():
        if Path('/workspace/.build/tiger-graphical-review-paused.txt').exists():
            raise RuntimeError('User paused graphical review')

    def theme(value=None):
        result=json.loads(subprocess.check_output([str(work/'theme')]+([value] if value else []),env=env,text=True,timeout=15))
        if value and result.get('theme')!=value:raise RuntimeError(f'Cannot select theme {value}')
        return result

    def save():
        (work/'installed.json').write_text(json.dumps({'checks':records,'runtime':runtime,
            'compile':json.loads((work/'compile.json').read_text())},indent=2)+'\n')

    def record(operation,tag,status='passed',**evidence):
        records.append(dict(toolkit='GNUstep',operation=operation,scale_case=tag,status=status,**evidence))
        save();print(f'{tag} {operation}: {status}',flush=True)

    def requested(name):
        return operations is None or name in operations

    def run(name,tag,fn):
        if not requested(name):return
        pause_check()
        try:record(name,tag,**(fn() or {}))
        except Exception as error:
            errors.append((tag,name,repr(error)))
            record(name,tag,'failed',error=repr(error),traceback=traceback.format_exc())

    original=theme();original_scale=seat.head()['scale']
    (work/'initial.json').write_text(json.dumps({'appearance':original,'scale':original_scale})+'\n')
    try:
        pause_check();theme('tiger');seat.scale(120)
        ax=Accessibility(env);reader=ax.screen_reader_enabled();ax.screen_reader_enabled(True)
        app=Probe(work,[str(work/'probe-native')],env,'disclosure')
        title='Disclosure Qualification GNUstep'
        def win():return wait_until(lambda:seat.window(title),10)
        seat.keep_visible(win());app.send('full-keyboard')

        def state(predicate=lambda _:True,timeout=6):
            last=None
            def ready():
                nonlocal last
                last=app.state()
                return last if predicate(last) else None
            try:return wait_until(ready,timeout)
            except RuntimeError as error:raise RuntimeError(f'Disclosure native state did not match: {last}') from error

        def configure(settings,**changes):
            ref=dict(settings,**changes)
            app.send('configure '+json.dumps(ref,separators=(',',':')))
            def matching(s):
                if bool(s['active'])!=ref['active'] or s['globalTint']!=ref['tint']:return False
                if ref['style']:
                    b=s['button']
                    return (b['themed'] and b['style']==ref['style'] and b['size']==ref['size'] and
                        b['tint']==ref['cell_tint'] and b['w']==ref['width'] and b['h']==ref['height'] and
                        b['enabled']==ref['enabled'] and b['expanded']==ref['expanded'] and
                        b['held']==ref['held'] and b['focused']==(ref['focused'] and ref['active']))
                t=s['tree'];row=t['rows'][0]
                return (t['themed'] and t['rowHeight']==ref['height'] and t['enabled']==ref['enabled'] and
                        row['expanded']==ref['expanded'] and bool(t['selected'])==bool(ref.get('selected',False)) and
                        (not ref.get('selected') or not ref['active'] or t['focus']))
            if not ref['active']:
                wait_until(lambda:win()['focused'] and app.state()['active'],8)
                app.send('inactive')
                wait_until(lambda:not win()['focused'] and (seat.window('Inactive disclosure target') or {}).get('focused'),8)
            else:wait_until(lambda:win()['focused'],8)
            return state(matching),ref

        def button_ref(style,**changes):
            name='triangle_closed' if style==5 else 'rounded_blue_closed_idle'
            return configure(cases[name],**changes)[0]

        def outline_ref(**changes):
            return configure(cases['outline_closed_idle_white'],**changes)[0]

        def row(item='Root',s=None):
            return next(r for r in (s or state())['tree']['rows'] if r['item']==item)

        def marker(item='Root',s=None):
            return seat.rect(win(),row(item,s)['paperMarker'])

        def button_rect(s=None):
            return seat.rect(win(),(s or state())['button'])

        def point(rect,offset=None):
            x,y,w,h=rect
            return x+(w/2 if offset is None else offset[0]), y+(h/2 if offset is None else offset[1])

        def click(rect,offset=None,code=272):
            seat.pointer(*point(rect,offset));seat.mouse(code)

        def away():
            w=win();seat.pointer(w['x']+410,w['y']+55)

        def snapshot():
            return seat.command('popups'),{w['id'] for w in seat.command('windows') if w.get('visible')}

        def menu_surfaces(before):
            return [menu for menu in seat.menu_surfaces(*before) if menu['height']>=24]

        def context_menu(rect,stem,activate=False):
            away();time.sleep(.15);before=snapshot()
            seat.pointer(*point(rect));seat.mouse(273,True)
            try:
                surface=wait_until(lambda:menu_surfaces(before),8)
                if activate:
                    # One selectable item. The popup surface includes the
                    # lower drop shadow in its compositor allocation.
                    menu=surface[-1]
                    seat.pointer(menu['x']+menu['width']/2,menu['y']+menu['height']/2)
                    seat.capture(stem)
                else:
                    seat.capture(stem)
                    away()
                time.sleep(.15)
            finally:seat.mouse(273,False)
            if menu_surfaces(before):seat.key(1)
            wait_until(lambda:not menu_surfaces(before),8)
            return surface

        def ax_node(name,role,pid=None):
            return wait_until(lambda:next(((s,p) for s,p,n,r in ax.nodes(pid or app.proc.pid)
                                           if n==name and r==role),None),8)

        def call(node,interface,method,signature=None,args=()):
            return ax.call(ax.bus,*node,'org.a11y.atspi.'+interface,method,
                           ax.GLib.Variant(signature,args) if signature else None)

        def ax_state(node):
            return call(node,'Accessible','GetState')[0]

        def wait_bit(node,bit,value=True):
            return ax.wait_response(lambda:ax_state(node),lambda bits:state_bit(bits,bit)==value,8)

        def action(node,name):
            actions=call(node,'Action','GetActions')[0]
            index=next(i for i,value in enumerate(actions) if value[0]==name)
            return call(node,'Action','DoAction','(i)',(index,))[0]

        def capture_layer(state_reg,tag,ticks):
            ref=dict(cases[state_reg['case']],**state_reg.get('arguments',{}))
            s,ref=configure(ref)
            stem=state_reg['id']+'-'+tag
            held=ref['style']==0 and ref['held']
            away()
            time.sleep(.07)
            if held:
                rect=marker(s=s)
                dx,dy,pw,ph=seat.native_device_rect(rect,ticks,win())
                bounds=(dx,dy,dx+pw,dy+ph)
                idle=seat.capture(stem+'-before-down').crop(bounds).tobytes()
                seat.pointer(*point(rect));seat.mouse(272,True)
            try:
                if held:
                    def started():
                        event=app.read(.1)
                        return event and event.get('event')=='marker-highlighted' and event.get('item')=='Root'

                    # Display the first new native frame after AppKit has begun
                    # ordinary mouse tracking. No fitted image is consulted.
                    def presented():
                        frame=seat.capture(stem+'-screen')
                        return frame if frame.crop(bounds).tobytes()!=idle else None
                    wait_until(started,6)
                    image=wait_until(presented,6)
                else:image=seat.capture(stem+'-screen')
                window=win()
                if ref['style']:
                    x,y,w,h=button_rect(s);rect=(x-3,y-3,w+6,h+6)
                else:rect=marker(s=s)
                # A real blank region on the same painted row supplies the
                # actual substrate independently from the marker's crop.
                backing=(rect[0]+210,rect[1],rect[2],rect[3])
                crop,meta=rgb_layer_capture(image,rect,ticks,backing,window)
                assert tuple(rect[2:])==(ref['width']+(6 if ref['style'] else 0),ref['height']+(6 if ref['style'] else 0)),(stem,rect,ref)
                expected=ref.get('background_rows') or [ref['background']]*int(rect[3])
                assert all(all(tuple(pixel)==tuple(color) for pixel in samples) for samples,color in zip(meta['backing_rgb'],expected)),(stem,meta['backing_rgb'],expected)
                if not ref['style']:
                    # All 36 Tiger outline allocations put two blank points
                    # between the marker frame and the first stock title ink.
                    x,y=meta['crop_origin'];w,h=meta['pixel_size'];clear=tuple(expected[0])
                    adjacent=image.crop((x+w,y,x+w+2,y+h))
                    assert adjacent.tobytes()==bytes(clear)*2*h,(stem,'Row title encroaches on the marker')
                    if ticks==120:
                        assert any(image.getpixel((x+w+2,py))[:3]!=clear for py in range(y,y+h)),(
                            stem,'First stock title stroke misses the original optical start')
                if not ref['style'] and ref.get('selected'):
                    # Check the last device row too. Logical samples can miss
                    # a one-pixel step beside the marker at fractional scale.
                    color=tuple(expected[0]);assert all(tuple(row)==color for row in expected),stem
                    x,y,w,h=seat.native_device_rect(backing,ticks,window)
                    assert image.crop((x,y,x+w,y+h)).tobytes()==bytes(color)*(w*h),(
                        stem,'Selection band does not cover the complete marker backing')
                crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                meta.update(window=window,active=s['active'],control_size=ref['size'],tint=ref['tint'],
                    enabled=ref['enabled'],expanded=ref['expanded'],held=ref['held'],focused=ref['focused'])
                if held:meta['native_highlight_seen']=True
                (work/(stem+'-rect.json')).write_text(json.dumps(meta,separators=(',',':'))+'\n')
            finally:
                if held:
                    away();seat.mouse(272,False)
                    state(lambda a:a['tree']['rows'][0]['expanded']==ref['expanded'])

        def natural_geometry():
            checked=[]
            for style,expected in ((5,[13,13]),(14,[29,26])):
                for size in (0,1,2):
                    b=button_ref(style,size=size)['button'];assert b['natural']==expected,(b,expected)
                    checked.append(dict(style=style,size=size,natural=b['natural']))
            defaults=state()['stockDefaults']
            assert defaults=={'rowHeight':16,'spacing':[3,2],'indent':16,'follows':True},defaults
            return {'allocations':checked,'stock_outline_defaults':defaults}

        def pointer_actions(tag):
            for style in (5,14):
                s=button_ref(style);b=s['actions'];rect=button_rect(s)
                click(rect);after=state(lambda a:a['actions']==b+1 and a['button']['expanded'])
                assert not after['button']['held']
                seat.capture(f'button-{style}-opened-{tag}')
                click(rect);state(lambda a:a['actions']==b+2 and not a['button']['expanded'])
                seat.capture(f'button-{style}-repeated-{tag}')
                click(rect,(1,1));state(lambda a:a['actions']==b+3 and a['button']['expanded'])
                click(rect,(-2,rect[3]/2));time.sleep(.12)
                assert state()['actions']==b+3, 'Exterior focus damage must not activate the button'
                s=button_ref(style);b=s['actions'];app.send('programmatic')
                state(lambda a:a['actions']==b+1 and a['button']['expanded'] and not a['button']['held'])
                trace=[a for a in app.rows if a.get('event')=='action'][-1:]
                assert trace and trace[0]['sender'] and trace[0]['held'],trace
            return {'styles':[5,14],'ordinary_repeat':True,'hit_extent':True,'target_action':True}

        def button_drag(tag):
            for style in (5,14):
                s=button_ref(style);count=s['actions'];rect=button_rect(s)
                seat.pointer(*point(rect));seat.mouse(272,True)
                try:
                    state(lambda a:a['button']['held']);seat.capture(f'button-{style}-pointer-held-{tag}')
                    away();state(lambda a:not a['button']['held']);seat.capture(f'button-{style}-drag-out-{tag}')
                finally:seat.mouse(272,False)
                s=state(lambda a:not a['button']['held']);assert s['actions']==count and not s['button']['expanded'],s
                seat.pointer(*point(rect));seat.mouse(272,True)
                try:
                    state(lambda a:a['button']['held']);away();state(lambda a:not a['button']['held'])
                    seat.pointer(*point(rect));state(lambda a:a['button']['held']);seat.capture(f'button-{style}-reentry-{tag}')
                finally:seat.mouse(272,False)
                state(lambda a:a['actions']==count+1 and a['button']['expanded'] and not a['button']['held'])
            return {'canceled':True,'reentry':True,'ordinary_hold':True}

        def button_disabled():
            for style in (5,14):
                s=button_ref(style,enabled=False);count=s['actions']
                click(button_rect(s));app.send('programmatic');time.sleep(.12)
                after=state();assert after['actions']==count and not after['button']['expanded'],after
                node=ax_node('Qualification disclosure','push button');wait_bit(node,ENABLED,False)
                assert not action(node,'press'),node
            return {'disabled_mouse':True,'disabled_native':True,'disabled_accessibility':True}

        def focused_frame_changes(style,tag,s):
            base=s['button'];identity=base['identity'];old_rect=button_rect(s)
            stem=f'button-{style}-focus-geometry-{tag}'
            initial=seat.capture(stem+'-initial')

            def layer(image,rect):
                x,y,w,h=rect
                left,top,width,height=seat.native_device_rect((x-3,y-3,w+6,h+6),seat.head()['scale'],win())
                return image.crop((left,top,left+width,top+height)).tobytes()

            def change(operation,expected):
                app.send('button-geometry '+operation)
                result=state(lambda a:(a['button']['x'],a['button']['y'],a['button']['w'],a['button']['h'])==expected)
                assert result['first']=='button' and result['button']['identity']==identity
                return button_rect(result),seat.capture(stem+'-'+operation)

            w,h=base['w'],base['h']
            moved,moved_image=change('move',(112,88,w,h))
            assert layer(moved_image,old_rect)==layer(initial,moved),'The previous focus area did not clear'
            assert layer(moved_image,moved)==layer(initial,old_rect),'The translated focus layer differs'
            grown,_=change('grow',(112,88,w+12,h+8))
            _,shrunk=change('shrink',(112,88,w,h))
            assert layer(shrunk,grown)==layer(moved_image,grown),'The larger focus area did not clear'
            _,returned=change('return',(base['x'],base['y'],w,h))
            assert layer(returned,moved)==layer(initial,moved),'The moved focus area did not clear after returning'
            assert layer(returned,old_rect)==layer(initial,old_rect),'The returned focus layer differs'

        def keyboard(tag):
            try:
                for style in (5,14):
                    app.send('keyboard-off');s=button_ref(style);click(seat.rect(win(),s['sink']))
                    seat.key(15);time.sleep(.13);assert state()['first']=='sink'
                    app.send('full-keyboard');state(lambda a:a['keyboard'])
                    seat.key(15);s=state(lambda a:a['first']=='button')
                    away();seat.capture(f'button-{style}-keyboard-focus-{tag}')
                    focused_frame_changes(style,tag,s)
                    count=s['actions'];seat.key(57);state(lambda a:a['actions']==count+1 and a['button']['expanded'])
                    seat.key(28);seat.key(1);time.sleep(.13)
                    assert state()['actions']==count+1
                    seat.key(15);state(lambda a:a['first']=='sink')
            finally:app.send('full-keyboard')
            return {'styles':[5,14],'ordinary_tab':True,'space':True,'return_and_escape':True,'focus_frame_damage':True}

        def button_context(tag):
            s=button_ref(5);app.send('button-menu');s=state();counts=(s['menuActions'],s['viewMenuActions'],s['actions'])
            context_menu(button_rect(s),'button-context-dismiss-'+tag)
            after=state();assert (after['menuActions'],after['viewMenuActions'],after['actions'])==counts
            context_menu(button_rect(),'button-context-action-'+tag,True)
            after=state(lambda a:a['menuActions']==counts[0]+1)
            assert after['viewMenuActions']==counts[1] and after['actions']==counts[2]
            return {'cell_menu_precedence':True,'cancel':True,'target_action':True}

        def button_ax(tag):
            for style in (5,14):
                s=button_ref(style);app.send('button-menu');s=state();b=s['button']
                attributes=['Role','RoleDescription','Help','Enabled','Focused','Parent','Window',
                            'TopLevelUIElement','Position','Size','Title']
                assert b['cellRole']=='NSAccessibilityButtonRole',b
                assert b['cellAttributes']==[f'NSAccessibility{name}Attribute' for name in attributes],b
                assert b['cellActions']==['NSAccessibilityShowMenuAction','NSAccessibilityPressAction'],b
                assert not b['cellValueSettable'],b
                node=ax_node('Qualification disclosure','push button')
                wait_bit(node,EXPANDABLE);wait_bit(node,COLLAPSED)
                assert [a[0] for a in call(node,'Action','GetActions')[0]]==['show menu','press']
                assert call(node,'Component','GrabFocus')[0];state(lambda a:a['first']=='button')
                count=s['actions'];app.send('cell-press')
                state(lambda a:a['actions']==count+1 and a['button']['expanded'])
                wait_bit(node,EXPANDED)
                assert action(node,'press');state(lambda a:a['actions']==count+2 and not a['button']['expanded'])
                wait_bit(node,COLLAPSED)
                before=snapshot();assert action(node,'show menu')
                wait_until(lambda:menu_surfaces(before),8);seat.capture(f'button-{style}-ax-menu-{tag}')
                seat.key(1);wait_until(lambda:not menu_surfaces(before),8)
            return {'native_role':'AXButton','native_press':True,'AT_SPI_expanded_collapsed':True,'show_menu':True}

        def outline_expand(tag):
            s=outline_ref();base=s['expansions'];selection=s['tree']['selected'];rect=marker(s=s)
            click(rect);s=state(lambda a:a['expansions']==base+1 and row(s=a)['expanded'])
            assert [a['item'] for a in s['tree']['rows']]==['Root','Branch','First child','Other','Leaf']
            assert s['tree']['selected']==selection
            seat.capture('outline-expanded-'+tag)
            count=s['collapses'];click(marker())
            s=state(lambda a:a['collapses']==count+1 and not row(s=a)['expanded'])
            assert [a['item'] for a in s['tree']['rows']]==['Root','Other','Leaf']
            seat.capture('outline-collapsed-'+tag)
            return {'real_rows':True,'repeated_click':True,'selection_preserved':True}

        def outline_drag(tag):
            s=outline_ref();count=s['expansions'];rect=marker(s=s)
            seat.pointer(*point(rect));seat.mouse(272,True)
            try:
                seat.capture('outline-pointer-held-'+tag)
                away();seat.capture('outline-pointer-exit-'+tag)
            finally:seat.mouse(272,False)
            after=state();assert after['expansions']==count and not row(s=after)['expanded']
            seat.pointer(*point(rect));seat.mouse(272,True)
            try:away();seat.pointer(*point(rect));seat.capture('outline-pointer-reentry-'+tag)
            finally:seat.mouse(272,False)
            state(lambda a:a['expansions']==count+1 and row(s=a)['expanded'])
            return {'cancel':True,'reentry':True,'native_tracking':True}

        def hit_geometry():
            checked=[]
            for indent,follows,height,spacing,width in ((16,1,17,2,130),(26,1,22,0,130),
                    (12,0,17,3,130),(16,1,10,1,19),(16,0,17,3,10),(16.9,1,17,2,130)):
                outline_ref();app.send(f'geometry {indent} {follows} {height} {spacing} {width}')
                s=state(lambda a:len(a['tree']['rows'])>=6);t=s['tree'];cx,_,cw,_=t['column']
                assert t['rowHeight']==height and t['indent']==int(indent)
                for r in t['rows']:
                    _,ry,_,extent=r['row'];advance=(r['level']+1)*int(indent);mw=min(cw,12)
                    top=ry+int(spacing/2);remaining=cw-advance
                    content=[cx+advance+(1 if remaining>0 else 0),top if remaining>0 else ry,remaining,height if remaining>0 else extent]
                    assert r['content']==content,(r,content,t)
                    if r['expandable']:
                        expected=[cx+2+(advance-mw if follows else 0),top,mw,height]
                        if follows and advance>cw:expected=[0,0,0,0]
                        assert r['marker']==expected,(r,expected,t)
                checked.append(dict(indent=indent,follows=bool(follows),height=height,spacing=spacing,width=cw))
            s=outline_ref();count=s['expansions'];rect=marker(s=s)
            click(rect,(rect[2]+1,rect[3]/2));time.sleep(.12);assert state()['expansions']==count
            return {'geometry':checked,'outside_hit_ignored':True}

        def outline_keyboard(tag,option):
            s=outline_ref();x,y,w,h=marker(s=s)
            click((x+w+30,y,10,h))
            state(lambda a:a['first']=='outline' and a['tree']['selected']==['Root'])
            seat.key(106);state(lambda a:row(s=a)['expanded']);seat.capture('outline-key-open-'+tag)
            seat.key(105);state(lambda a:not row(s=a)['expanded']);seat.key(105)
            assert state()['tree']['selected']==['Root']
            seat.shortcut(option,106);state(lambda a:row(s=a)['expanded'] and row('Branch',a)['expanded'])
            seat.capture('outline-key-recursive-'+tag)
            seat.shortcut(option,105);state(lambda a:not row(s=a)['expanded'])
            seat.shortcut(option,106);state(lambda a:row('Branch',a)['expanded'])
            app.send('viewport-small');s=state(lambda a:a['tree']['scroll'])
            start=s['tree']['visible'][1];rect=marker(s=s);seat.pointer(*point(rect));seat.yes('scroll 6')
            state(lambda a:a['tree']['visible'][1]>start);seat.capture('outline-scrolled-'+tag)
            seat.yes('scroll -6');app.send('viewport-reset');state(lambda a:a['tree']['visible'][1]==0)
            return {'left_right':True,'option_recursive':True,'scroll_restored':True}

        def outline_delegate():
            s=outline_ref();veto=s['vetoes'];count=s['expansions'];click(marker('Other',s))
            s=state(lambda a:a['vetoes']>veto)
            assert s['expansions']==count and not row('Other',s)['expanded']
            s=outline_ref(enabled=False);count=s['expansions'];click(marker(s=s));time.sleep(.13)
            assert state()['expansions']==count
            s=outline_ref(selected=True);selection=s['tree']['selected'];click(marker(s=s))
            s=state(lambda a:row(s=a)['expanded']);assert s['tree']['selected']==selection==['Root']
            return {'delegate_veto':True,'disabled':True,'selected_row':True}

        def outline_context(tag):
            s=outline_ref(selected=True);app.send('outline-menu')
            count=s['menuActions'];context_menu(marker(),'outline-context-dismiss-'+tag)
            assert state()['menuActions']==count and not row()['expanded']
            context_menu(marker(),'outline-context-action-'+tag,True)
            s=state(lambda a:a['menuActions']==count+1)
            assert s['tree']['selected']==['Root'] and not row(s=s)['expanded']
            return {'menu':True,'target_action':True,'collapse_state_preserved':True}

        def outline_ax():
            s=outline_ref();native=s['tree']['nativeAX'][0]
            assert native['role']=='NSAccessibilityRowRole' and native['subrole']=='NSAccessibilityOutlineRowSubrole',native
            assert native['settable'] and native['level']==0 and not native['expanded'],native
            group=ax_node('Qualification outline','tree table');root_node=ax_node('Root','tree item')
            wait_bit(root_node,EXPANDABLE);wait_bit(root_node,COLLAPSED)
            assert root_node in ax.children(*group)
            app.send('ax-expand');s=state(lambda a:row(s=a)['expanded'])
            assert s['tree']['nativeAX'][0]['children']==['Branch','First child']
            assert s['tree']['nativeAX'][1]['parent']=='Root' and s['tree']['nativeAX'][1]['level']==1
            wait_bit(root_node,EXPANDED)
            branch_node=ax_node('Branch','tree item')
            relations=call(root_node,'Accessible','GetRelationSet')[0]
            assert any(relation==8 and branch_node in targets for relation,targets in relations),relations
            relations=call(branch_node,'Accessible','GetRelationSet')[0]
            assert any(relation==7 and root_node in targets for relation,targets in relations),relations
            assert call(root_node,'Component','GrabFocus')[0];state(lambda a:a['first']=='outline' and a['tree']['selected']==['Root'])
            wait_bit(root_node,SELECTED);wait_bit(root_node,FOCUSED)
            assert action(root_node,'collapse');state(lambda a:not row(s=a)['expanded']);wait_bit(root_node,COLLAPSED)
            assert action(root_node,'expand');state(lambda a:row(s=a)['expanded']);wait_bit(root_node,EXPANDED)
            app.send('ax-collapse');state(lambda a:not row(s=a)['expanded'])
            s=outline_ref(enabled=False);root_node=ax_node('Root','tree item');wait_bit(root_node,ENABLED,False)
            assert not action(root_node,'expand')
            return {'native_disclosing':True,'native_levels':True,'relations':True,'AT_SPI_state_action':True}

        def theme_roundtrip(tag):
            s=button_ref(14,focused=True);rect=button_rect(s);identity=s['button']['identity']
            away();before=seat.crop(seat.capture('disclosure-theme-tiger-'+tag),rect,3).tobytes()
            theme('nextstep');state(lambda a:not a['button']['themed'])
            old=seat.crop(seat.capture('disclosure-theme-nextstep-'+tag),rect,3).tobytes()
            assert old!=before
            theme('tiger');s=state(lambda a:a['button']['themed'] and a['first']=='button')
            assert s['button']['identity']==identity
            after=seat.crop(seat.capture('disclosure-theme-restored-'+tag),rect,3).tobytes();assert after==before
            s=outline_ref(expanded=True,selected=True);app.send('geometry 26 1 17 2 340')
            s=state(lambda a:row('Branch',a)['expanded']);identity=s['tree']['identity']
            rows=[a['item'] for a in s['tree']['rows']];selection=s['tree']['selected'];field=s['sinkValue']
            geometry=[(r['marker'],r['content']) for r in s['tree']['rows']]
            theme('nextstep');state(lambda a:not a['tree']['themed'])
            seat.capture('outline-theme-nextstep-'+tag)
            theme('tiger');after=state(lambda a:a['tree']['themed'] and a['first']=='outline')
            assert after['tree']['identity']==identity and after['tree']['selected']==selection and after['sinkValue']==field
            assert [a['item'] for a in after['tree']['rows']]==rows
            assert [(r['marker'],r['content']) for r in after['tree']['rows']]==geometry
            seat.capture('outline-theme-restored-'+tag)
            return {'button_identity':True,'outline_identity':True,'rows':rows,'selected':selection,'focus_and_field':True}

        def application_drawing(tag,ticks):
            """Use normal NSButton, NSButtonCell and outline delegate entry points."""
            client=recipe['caller_animation']
            registry={o['id']:o for o in client['observations']}

            def present(name):
                # A native observation during ordinary tracking may contain
                # several exposure events. Only an isolated paint pass has a
                # well-defined callback count.
                snap=app.query('client-paint','state')
                props=snap['client']
                if name.startswith('tree'):
                    rect=marker(s=snap);bounds=row(s=snap)['marker']
                    assert props['delegate']==1,(name,props)
                else:
                    record=props['customFrame'] if props['mode']=='interior' else snap['button']
                    rect=seat.rect(win(),record);bounds=[0,0,rect[2],rect[3]]
                return snap,props,rect,bounds

            def observe(name):
                item=registry[name];stem=name+'-'+tag
                s,c,rect,bounds=present(name)
                callback=[c[k] for k in ('primary','alternate','interior','bezel')]
                assert callback==item['calls'],(name,c,item['calls'])
                if sum(callback):
                    frame=c['frame'];x,y,w,h=bounds
                    # NSButtonCell uses centerScanRect: to place a client
                    # NSImage on the physical grid. Validate its native size
                    # and both center coordinates before the exact crop.
                    assert frame[2:]==[12,12] and all(abs(v-t)*ticks/120<=.50001 for v,t in
                            zip(frame[:2],(x+(w-12)/2,y+(h-12)/2))),(name,frame,bounds)
                assert list(rect[2:])==item['logical_size'],(name,rect,item)
                time.sleep(.09)
                image=seat.capture(stem+'-screen');window=win()
                cx,cy,w,h=rect
                crop,meta=rgb_layer_capture(image,rect,ticks,(cx+210,cy,w,h),window)
                crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                # native_layer_record appends the device capture suffix.
                meta.update(window=window,capture=stem,client=c,client_frame=bounds,
                            provenance='Independent project-owned client painting')
                (work/(stem+'-rect.json')).write_text(json.dumps(meta,separators=(',',':'))+'\n')
                return s,rect,crop

            def button_client(style,mode):
                button_ref(style);app.send('client '+mode)
                return state(lambda s:s['client']['mode']==mode)
            def outline_client(mode,**config):
                outline_ref(**config);app.send('client '+mode)
                return state(lambda s:s['client']['mode']==mode and s['tree']['rowHeight']==20)
            def committed(rect,name):
                # Inspect the ordinary invalidation before the isolated
                # paint pass can hide a stale image.
                x,y,w,h=seat.native_device_rect(rect,ticks,win())
                # Keep transient help and the pointer outside this frame
                # even when a density change moved the clipping viewport.
                away()
                time.sleep(.18)
                frame=seat.capture(name+'-'+tag)
                return frame.crop((x,y,x+w,y+h)).convert('RGB').tobytes()

            away()
            for style in (5,14):
                role='triangle' if style==5 else 'rounded'
                s=button_client(style,'none')
                fallback=committed(button_rect(s),role+'-fallback-start')
                s=button_client(style,'pair');count=s['actions']
                s,rect,_=observe(role+'-client-main')
                assert s['button']['role']=='NSAccessibilityButtonRole' and s['button']['enabled']
                click(rect);state(lambda a:a['actions']==count+1 and a['button']['expanded'])
                s,_,_=observe(role+'-client-alternate')
                click(rect);state(lambda a:a['actions']==count+2 and not a['button']['expanded'])
                click(seat.rect(win(),s['sink']));seat.key(15)
                state(lambda a:a['first']=='button')
                seat.key(57);s=state(lambda a:a['actions']==count+3 and a['button']['expanded'] and not a['button']['held'])
                assert s['first']=='button'
                app.send('focus-sink');state(lambda a:a['first']=='sink')
                away();observe(role+'-client-keyboard')
                click(rect);state(lambda a:a['actions']==count+4 and not a['button']['expanded'])
                away();app.send('client-replace')
                replacement=committed(rect,role+'-replacement')
                _,_,painted=observe(role+'-client-replaced')
                assert replacement==painted.tobytes(),'Stale button artwork after replacement'
                app.send('client-omit')
                assert committed(rect,role+'-fallback')==fallback,'Stock fallback did not clear button artwork'
                app.send('client-disable');state(lambda a:not a['button']['enabled'])
                click(rect);time.sleep(.12)
                assert state()['actions']==count+4
                app.send('client-enable');state(lambda a:a['button']['enabled'])
                s=button_client(style,'interior')
                s,rect,_=observe(role+'-client-interior')
                count=s['actions'];click(rect)
                state(lambda a:a['actions']==count+1 and a['client']['customState'])
                observe(role+'-client-interior-open')
                click(seat.rect(win(),s['sink']));seat.key(15)
                state(lambda a:a['client']['customFocused'])
                seat.key(57);state(lambda a:a['actions']==count+2 and not a['client']['customState'])
                assert state()['client']['customFocused']

            for mode in ('none','hide'):
                s=outline_client(mode);count=s['expansions']
                observe('tree-client-'+mode)
                click(marker());time.sleep(.12)
                assert state()['expansions']==count,(mode,'hidden marker triggered an expansion')
            s=outline_client('primary');count=s['expansions']
            s,rect,_=observe('tree-client-primary')
            seat.pointer(*point(rect));seat.mouse(272,True)
            try:
                state(lambda a:a['client']['held'])
                seat.capture('client-tree-down-'+tag)
                away();state(lambda a:not a['client']['held'])
            finally:seat.mouse(272,False)
            assert state()['expansions']==count
            click(rect);s=state(lambda a:a['expansions']==count+1 and row(s=a)['expanded'])
            away();observe('tree-client-open')
            click(marker());state(lambda a:not row(s=a)['expanded'])
            away();app.send('client-replace')
            state(lambda a:a['client']['mode']=='replacement')
            replacement=committed(rect,'tree-replacement')
            _,_,painted=observe('tree-client-replaced')
            assert replacement==painted.tobytes(),'Stale delegate artwork after replacement'
            app.send('client-omit')
            assert committed(rect,'tree-fallback')==b'\xff'*len(replacement),'Removed marker left stale pixels'
            s=outline_client('pair')
            x,y,w,h=marker(s=s);click((x+w+30,y,10,h))
            s=state(lambda a:a['first']=='outline' and a['tree']['selected']==['Root'])
            seat.key(106);state(lambda a:row(s=a)['expanded'])
            assert state()['tree']['selected']==['Root']
            away();s,c,rect,bounds=present('tree')
            assert c['alternate']==1 and c['primary']==0 and c['delegate']==1,c
            seat.capture('client-tree-selected-'+tag)
            item=ax_node('Root','tree item')
            wait_bit(item,EXPANDED);seat.key(105)
            state(lambda a:not row(s=a)['expanded']);wait_bit(item,COLLAPSED)
            assert state()['first']=='outline'
            click(marker());wait_bit(item,EXPANDED)
            assert state()['tree']['selected']==['Root']
            assert action(item,'collapse')
            state(lambda a:not row(s=a)['expanded']);wait_bit(item,COLLAPSED)
            s=outline_client('pair',expanded=True)
            observe('tree-client-alternate')
            s=outline_client('disabled')
            s,c,rect,bounds=present('tree')
            count=s['expansions'];click(rect);time.sleep(.12)
            assert state()['expansions']==count and c['primary']==1 and c['fraction']==.5,c
            seat.capture('client-tree-disabled-'+tag)
            s=outline_client('clipped')
            s,rect,_=observe('tree-client-clipped')
            frame=seat.capture('client-tree-clip-guard-'+tag)
            x,y,w,h=seat.native_device_rect(rect,ticks,win())
            for side in (frame.crop((x-4,y,x,y+h)),frame.crop((x+w,y,x+w+2,y+h))):
                assert (255,0,0) not in side.getdata(),'Client bleed escaped the marker'
            field=s['sinkValue'];identity=s['tree']['identity']
            theme('nextstep');state(lambda a:not a['tree']['themed'])
            seat.capture('client-own-legacy-'+tag)
            theme('tiger');after=state(lambda a:a['tree']['themed'] and a['client']['mode']=='clipped')
            assert after['sinkValue']==field and after['tree']['identity']==identity
            observe('tree-client-restored')
            return {'delegate_replace':True,'once_per_paint':True,'image_ownership':True,
                    'inactive_tracking':True,'nil_and_no_image':True,'keyboard_and_selection':True,
                    'native_drag_canceled':True,'clip_checked':True,'field_and_identity':True,
                    'replacement_redrawn':True,'stock_returned':True,'accessible_collapse':True,
                    'observations':len(registry)}

        option,modifier_evidence=resolve_appkit_modifier(seat,app,'alternate_key','Super_L',1<<19)
        for tag,ticks in scales:
            pause_check();seat.scale(ticks);seat.keep_visible(win())
            run('native_backing',tag,lambda:seat.wait_native_backing(win,ticks,timeout=12))
            run('natural_geometry',tag,natural_geometry)
            run('button_pointer_actions',tag,lambda:pointer_actions(tag))
            run('button_drag_cancel_reentry',tag,lambda:button_drag(tag))
            run('button_disabled_action',tag,button_disabled)
            run('button_keyboard_focus',tag,lambda:keyboard(tag))
            run('button_context_menu',tag,lambda:button_context(tag))
            run('button_accessibility',tag,lambda:button_ax(tag))
            run('outline_expansion',tag,lambda:outline_expand(tag))
            run('outline_pointer_cancel_reentry',tag,lambda:outline_drag(tag))
            run('outline_hit_geometry',tag,hit_geometry)
            run('outline_keyboard',tag,lambda:dict(outline_keyboard(tag,option),modifier=modifier_evidence))
            run('outline_delegate_and_selection',tag,outline_delegate)
            run('outline_context_menu',tag,lambda:outline_context(tag))
            run('outline_accessibility',tag,outline_ax)
            run('theme_roundtrip',tag,lambda:theme_roundtrip(tag))
            run('caller_drawing',tag,lambda:application_drawing(tag,ticks))
            for registration in states:
                pause_check()
                if not requested(registration['operation']):continue
                try:capture_layer(registration,tag,ticks)
                except Exception as error:
                    errors.append((tag,registration['id'],repr(error)))
                    record(registration['operation'],tag,'failed',error=repr(error))
        restoration=app.query('restore','restored')
        assert restoration['keyboardRestored'] and restoration['argumentsRestored'],restoration
        app.close();app=None
        if requested('real_desktop_outline'):
            review_desktop(seat,ax,work,scales,record,pause_check)
        if errors:raise RuntimeError(f'{len(errors)} disclosure routes failed; see installed receipt')
    except Exception as error:
        record('installed_disclosure',None,'failed',error=repr(error));raise
    finally:
        if app:
            try:app.query('restore','restored')
            finally:app.close()
        if reader is not None:ax.screen_reader_enabled(reader)
        if not Path('/workspace/.build/tiger-graphical-review-paused.txt').exists():
            seat.scale(original_scale);theme(original['theme'])
            (work/'restored.json').write_text(json.dumps({'appearance':theme(),'scale':seat.head()['scale']})+'\n')
        save()


def review_desktop(seat,ax,work,scales,record,pause_check):
    """Use the real Desktop Preferences source outline and ordinary pointer input."""
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def node(title,name,role=None):
        w=window(title)
        return wait_until(lambda:next(((s,p) for s,p,n,r in ax.nodes(w['pid']) if n==name and (role is None or role==r)),None),8)
    def bounds(target):
        x,bottom,w,h=ax.call(ax.bus,*target,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))[0]
        return x,seat.head()['height']-bottom-h,w,h
    def states(target):
        return ax.call(ax.bus,*target,'org.a11y.atspi.Accessible','GetState')[0]
    def choose(title,name):
        x,y,w,h=bounds(node(title,name));click(x+w/2,y+h/2)
    def check_source_title(image,ticks):
        # This source list positions the marker and draws its own titles.
        # A second reserve for the marker would clip the longest child.
        rect=bounds(node('Desktop','Desktop Pictures','tree item'))
        title=seat.crop(image,rect)
        background=title.getpixel((title.width//6,title.height//2))
        ink=[x for x in range(title.width//5,title.width) if any(
            max(abs(a-b) for a,b in zip(title.getpixel((x,y)),background))>75
            for y in range(title.height//4,title.height*3//4))]
        assert ink and min(ink)<round(52*ticks/120) and max(ink)<title.width-round(3*ticks/120),(
            'Source list child is clipped or over-indented',rect,ink[:1],ink[-1:])
        return [min(ink),max(ink),title.width]
    had_desktop=bool(seat.window('Desktop'))
    if not had_desktop:
        overview=seat.keep_visible(window('System Preferences'))
        if not overview['focused']:
            # The terminal can overlap the title after a density change.
            # Activate the overview on the exposed bottom margin.
            click(overview['x']+overview['frame_width']-22,overview['y']+overview['frame_height']-22)
            wait_until(lambda:window('System Preferences')['focused'],8)
        choose('System Preferences','Desktop');window('Desktop')
    try:
        for tag,ticks in scales:
            pause_check();seat.scale(ticks);seat.keep_visible(window('Desktop'))
            seat.wait_native_backing(lambda:window('Desktop'),ticks,timeout=12)
            target=node('Desktop','Folders','tree item');initial=state_bit(states(target),EXPANDED)
            selected=[n for s,p,n,r in ax.nodes(window('Desktop')['pid']) if r=='tree item' and state_bit(states((s,p)),SELECTED)]
            def toggle():
                x,y,w,h=bounds(target);click(x+10,y+h/2)
            try:
                toggle();ax.wait_response(lambda:states(target),lambda bits:state_bit(bits,EXPANDED)!=initial,8)
                seat.capture('desktop-outline-toggled-'+tag)
                toggle();ax.wait_response(lambda:states(target),lambda bits:state_bit(bits,EXPANDED)==initial,8)
            finally:
                if not Path('/workspace/.build/tiger-graphical-review-paused.txt').exists() and state_bit(states(target),EXPANDED)!=initial:
                    toggle();ax.wait_response(lambda:states(target),lambda bits:state_bit(bits,EXPANDED)==initial,8)
            after=[n for s,p,n,r in ax.nodes(window('Desktop')['pid']) if r=='tree item' and state_bit(states((s,p)),SELECTED)]
            assert after==selected,(selected,after)
            title=check_source_title(seat.capture('desktop-outline-restored-'+tag),ticks)
            record('real_desktop_outline',tag,application='System Preferences / Desktop',root='Folders',
                   expanded_restored=initial,selection=selected,ordinary_repeat=True,title_ink=title)
    finally:
        if not had_desktop and seat.window('Desktop') and not Path('/workspace/.build/tiger-graphical-review-paused.txt').exists():
            choose('Desktop','Show All')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=('compile','review'));parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--session',type=Path);parser.add_argument('--toolkit',action='append')
    parser.add_argument('--operation',action='append');args=parser.parse_args()
    if args.command=='compile':compile_probes(args.work,'disclosure-native.m')
    else:review(args.session,args.work,args.operation)


if __name__=='__main__':main()
