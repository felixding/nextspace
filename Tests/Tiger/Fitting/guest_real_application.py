"""Shared exploratory AppKit pop-up routes in the installed Preferences dialog."""
import time
from guest_cancel import wait_until


def review_preferences_popups(seat,ax,work,scales,record):
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def locate(pid,name):return wait_until(lambda:ax.find(pid,name),10)
    def bounds(service,path):
        rect,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,w,h=rect
        return x,seat.head()['height']-bottom-h,w,h
    def click_label(title,name):
        service,path,_=locate(window(title)['pid'],name)
        x,y,w,h=bounds(service,path);click(x+w/2,y+h/2)
    def capture(label,title,menu=None):
        w=seat.keep_visible(window(title));image=seat.capture(label)
        seat.crop(image,(w['x'],w['y'],w['frame_width'],w['frame_height'])).save(work/(label+'-window.png'))
        if menu:seat.crop(image,(menu['x'],menu['y'],menu['width'],menu['height'])).save(work/(label+'-popup.png'))
    def popups():return seat.command('popups')
    def open_menu(rect,hold=False):
        x,y,w,h=rect;before=popups();seat.pointer(x+w-12,y+h/2)
        seat.mouse(272,True) if hold else seat.mouse(272)
        menu=wait_until(lambda:next((p for p in popups() if p not in before),None),12)
        time.sleep(1.8 if seat.head()['scale']==210 else .6)
        return menu
    def row(menu,index):return menu['x']+menu['width']/2,menu['y']+12+(index+.5)*19
    def closed():wait_until(lambda:not popups(),10)

    seat.scale(120)
    prefs=seat.keep_visible(window('System Preferences'))
    capture('real-overview-before','System Preferences')
    # The modal fixture can leave a terminal above the overview's titlebar.
    # Use the visible empty lower-right portion of the actual overview.
    click(prefs['x']+prefs['frame_width']*.75,prefs['y']+prefs['frame_height']-58)
    wait_until(lambda:window('System Preferences').get('focused'),10)
    capture('real-overview-focused','System Preferences')
    # The overview's Keyboard icon is a custom AppKit view. Use its actual
    # visible location, then discover the ordinary labelled controls via AX.
    click(prefs['x']+208,prefs['y']+208)
    window('Keyboard');click_label('Keyboard','Modifier Keys…')
    title='Modifier Keys';pid=window(title)['pid'];labels=('Alt','Control','Cmd / Win / Super')
    def target():
        for label in labels:
            hit=ax.find(pid,label)
            if hit and hit[2]=='combo box':return hit[:2],labels.index(label)
    (service,path),initial=wait_until(target,12)
    def selected():
        def read():
            try:
                name=ax.property(service,path,'Name')
                return (labels.index(name),) if name in labels else None
            except ax.GLib.Error:return None
        return wait_until(read,15)[0]
    def rect():return bounds(service,path)
    try:
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window(title));seat.wait_native_backing(lambda:window(title),ticks,timeout=15);time.sleep(1.2)
            assert selected()==initial
            capture('real-initial-'+tag,title)
            next_index=(initial+1)%len(labels);menu=open_menu(rect());capture('real-open-'+tag,title,menu)
            click(*row(menu,next_index));closed();assert selected()==next_index;capture('real-selected-'+tag,title)
            menu=open_menu(rect(),True);seat.pointer(*row(menu,initial));time.sleep(1.8 if ticks==210 else .45);seat.mouse(272,False)
            closed();assert selected()==initial;capture('real-drag-restored-'+tag,title)
            b=rect();menu=open_menu(b);click(b[0]+b[2]+60,b[1]+b[3]+50);closed();assert selected()==initial
            capture('real-outside-'+tag,title)
            menu=open_menu(b);click(b[0]+b[2]-12,b[1]+b[3]/2);closed();assert selected()==initial
            capture('real-same-control-'+tag,title)
            record('real_application',tag,selection=labels[next_index],restored=labels[initial],pointer=True,drag=True,outside=True,same_control=True)
    finally:
        if seat.window(title):
            if popups():seat.key(1);closed()
            click_label(title,'Cancel');window('Keyboard');capture('real-modal-cancelled','Keyboard')
    # Show All uses the Preferences custom-drawn NSButtonCell. Its AX route
    # must remain ordinary native button behavior even though it is not fitted.
    service=ax.button(window('Keyboard')['pid'],'Show All',True)
    assert service['role']=='push button' and service['accepted'] and service['enabled'],service
    window('System Preferences');capture('real-show-all','System Preferences')
    record('custom_button_accessibility',None,service=service)


def review_preferences_slider(seat,ax,work,scales,record,env):
    """Exercise stock output-volume NSSlider and restore the actual receiver."""
    import json
    import subprocess
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def pulse(*args):
        return subprocess.check_output(['pactl',*args],env=env,text=True)
    sink=pulse('get-default-sink').strip()
    def volume():
        entries=json.loads(pulse('--format=json','list','sinks'))
        item=next(row for row in entries if row['name']==sink)
        return [row['value'] for row in item['volume'].values()]
    initial=volume()
    def restore():
        for _ in range(5):
            pulse('set-sink-volume',sink,*[str(v) for v in initial])
            time.sleep(.45)
            if volume()==initial:
                time.sleep(.45)
                if volume()==initial:return
        raise RuntimeError('Output volume did not settle at the original receiver value')
    def value(service,path):
        return ax.call(ax.bus,service,path,'org.freedesktop.DBus.Properties','Get',
                       ax.GLib.Variant('(ss)',('org.a11y.atspi.Value','CurrentValue')))[0]
    def bounds(service,path):
        rect,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,w,h=rect
        return x,seat.head()['height']-bottom-h,w,h
    def target():
        pid=window('Sound')['pid'];sliders=[]
        for service,path,name,role in ax.nodes(pid):
            if role!='slider':continue
            try:
                box=bounds(service,path)
                if box[2]>=100 and box[3]>=21:sliders.append((box[1],service,path))
            except ax.GLib.Error:continue
        return max(sliders)[1:] if sliders else None
    def capture(name):
        w=seat.keep_visible(window('Sound'));image=seat.capture(name)
        seat.crop(image,(w['x'],w['y'],w['frame_width'],w['frame_height'])).save(work/(name+'-window.png'))
    seat.scale(120);overview=seat.keep_visible(window('System Preferences'))
    click(overview['x']+overview['frame_width']*.75,overview['y']+overview['frame_height']-58)
    time.sleep(.3)
    click(overview['x']+532,overview['y']+208)
    window('Sound');time.sleep(.6)
    try:
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window('Sound'));seat.wait_native_backing(lambda:window('Sound'),ticks,timeout=15)
            service,path=wait_until(target,10)
            x,y,w,h=bounds(service,path);first=volume()
            capture('real-slider-before-'+tag)
            fraction=.45 if max(first)>32768 else .65
            click(x+w*fraction,y+h/2);changed=wait_until(lambda:(v if (v:=volume())!=first else None),8)
            capture('real-slider-click-'+tag)
            seat.pointer(x+w*fraction,y+h/2);seat.mouse(272,True)
            seat.pointer(x+w*.35,y+h/2);time.sleep(.25);seat.mouse(272,False)
            dragged=wait_until(lambda:(v if (v:=volume())!=changed else None),8)
            capture('real-slider-drag-'+tag)
            restore();capture('real-slider-restored-'+tag)
            restored=volume()
            assert restored==initial,(restored,initial)
            record('real_application',tag,initial=first,clicked=changed,dragged=dragged,restored=restored,accessible_value=value(service,path))
    finally:
        restore()
        if seat.window('Sound'):
            w=window('Sound');hit=ax.find(w['pid'],'Show All')
            if hit:
                x,y,width,height=bounds(*hit[:2]);click(x+width/2,y+height/2)
                window('System Preferences')


def review_preferences_segments(seat,ax,work,scales,record):
    """Switch real Accounts pages via the stock segmented control."""
    def window(title):return wait_until(lambda:seat.window(title),12)
    def click(x,y):seat.pointer(x,y);seat.mouse(272)
    def bounds(service,path):
        rect,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,w,h=rect
        return x,seat.head()['height']-bottom-h,w,h
    def select(name):
        hit=wait_until(lambda:ax.find(window('Accounts')['pid'],name),10)
        x,y,w,h=bounds(*hit[:2]);click(x+w/2,y+h/2)
        time.sleep(.25)
    def selected(name):
        def check():
            service=ax.button(window('Accounts')['pid'],name)
            return bool(service['state_words'][0]&(1<<4))
        return wait_until(check,10)
    def capture(label):
        w=seat.keep_visible(window('Accounts'));image=seat.capture(label)
        seat.crop(image,(w['x'],w['y'],w['frame_width'],w['frame_height'])).save(work/(label+'-window.png'))
    seat.scale(120);overview=seat.keep_visible(window('System Preferences'))
    click(overview['x']+overview['frame_width']*.75,overview['y']+overview['frame_height']-58);time.sleep(.25)
    click(overview['x']+48,overview['y']+410);window('Accounts');time.sleep(.5)
    for tag,ticks in scales:
        seat.scale(ticks);seat.keep_visible(window('Accounts'));seat.wait_native_backing(lambda:window('Accounts'),ticks,timeout=15)
        select('Password');selected('Password');capture('real-segments-password-'+tag)
        select('Login Items');selected('Login Items');capture('real-segments-login-items-'+tag)
        select('Login Items');selected('Login Items')
        select('Password');selected('Password');capture('real-segments-restored-'+tag)
        record('real_application',tag,selected='Login Items',restored='Password',repeated=True)
    w=window('Accounts');hit=ax.find(w['pid'],'Show All')
    if hit:
        x,y,width,height=bounds(*hit[:2]);click(x+width/2,y+height/2);window('System Preferences')


def review_textedit_fields(seat,ax,work,scales,record,env,stage,command_modifier):
    """Use the real native TextEdit Find panel on a disposable document."""
    import subprocess
    document=work/'field-qualification.txt';document.write_text('alpha beta alpha\n')
    executable=stage/'Applications/TextEdit.app/TextEdit'
    log=(work/'real-textedit.log').open('wb');process=subprocess.Popen([str(executable),str(document)],env=env,stdout=log,stderr=log)
    def windows():return [w for w in seat.command('windows') if w['pid']==process.pid and w.get('visible')]
    def find_window():return next((w for w in windows() if 'find' in w['title'].lower()),None)
    def text(service,path):return ax.call(ax.bus,service,path,'org.a11y.atspi.Text','GetText',ax.GLib.Variant('(ii)',(0,-1)))[0]
    def wait_text(service,path,expected):
        started=time.monotonic()
        def matches():
            try:return text(service,path)==expected
            except ax.GLib.Error as error:
                if error.matches(ax.Gio.io_error_quark(),ax.Gio.IOErrorEnum.TIMED_OUT):return False
                raise
        wait_until(matches,6)
        return time.monotonic()-started
    def rect(service,path):
        box,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
        x,bottom,w,h=box;return x,seat.head()['height']-bottom-h,w,h
    def target():
        panel=find_window()
        if not panel:return None
        fields=[];diagnostics=[]
        for s,p,name,role in ax.nodes(process.pid):
            if role!='entry':continue
            try:
                parent_service,parent_path=ax.property(s,p,'Parent')
                parent_name=ax.property(parent_service or s,parent_path,'Name')
                box=rect(s,p);x,y,w,h=box
                diagnostics.append(dict(name=name,role=role,parent=parent_name,rect=box))
                if 'find' in parent_name.lower() and w>80:fields.append((y,s,p))
            except ax.GLib.Error as error:diagnostics.append(dict(name=name,error=str(error)))
        (work/'real-field-locations.json').write_text(__import__('json').dumps(dict(panel=panel,fields=diagnostics)))
        return min(fields)[1:] if fields else None
    initial=None;service=path=None
    try:
        main=wait_until(lambda:next((w for w in windows() if 'field-qualification' in w['title']),None),12)
        seat.scale(120);seat.keep_visible(main);seat.pointer(main['x']+80,main['y']+80);seat.mouse(272);seat.shortcut(command_modifier,33)
        wait_until(find_window,12);seat.capture('real-field-find-panel');service,path=wait_until(target,12);initial=text(service,path)
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(find_window());seat.wait_native_backing(find_window,ticks,timeout=15)
            service,path=wait_until(target,10);x,y,w,h=rect(service,path);seat.pointer(x+w/2,y+h/2);seat.mouse(272)
            seat.shortcut(command_modifier,30);seat.key(30);seat.key(48);typing=wait_text(service,path,'ab')
            seat.key(105);seat.key(45);insertion=wait_text(service,path,'axb')
            image=seat.capture('real-field-'+tag);panel=find_window();seat.crop(image,(panel['x'],panel['y'],panel['frame_width'],panel['frame_height'])).save(work/('real-field-'+tag+'-window.png'))
            restored,=ax.call(ax.bus,service,path,'org.a11y.atspi.EditableText','SetTextContents',ax.GLib.Variant('(s)',(initial,)))
            assert restored;restore=wait_text(service,path,initial);record('real_application',tag,edited='axb',restored=initial,typing_seconds=typing,insertion_seconds=insertion,restore_seconds=restore)
    finally:
        if process.poll() is None:
            if service and path and initial is not None:
                try:ax.call(ax.bus,service,path,'org.a11y.atspi.EditableText','SetTextContents',ax.GLib.Variant('(s)',(initial,)))
                except ax.GLib.Error:pass
            panel=find_window()
            if panel:seat.pointer(panel['x']+panel['frame_width']-12,panel['y']+11);seat.mouse(272)
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()


def review_textedit_areas(seat,ax,work,scales,record,env,stage,command_modifier):
    """Edit and restore the real TextEdit document through its NSTextView."""
    import subprocess
    document=work/'area-qualification.txt';original='alpha beta\ngamma delta\n';document.write_text(original)
    executable=stage/'Applications/TextEdit.app/TextEdit';log=(work/'real-textedit-area.log').open('wb')
    process=subprocess.Popen([str(executable),str(document)],env=env,stdout=log,stderr=log)
    def window():return next((w for w in seat.command('windows') if w['pid']==process.pid and w.get('visible') and 'area-qualification' in w['title']),None)
    def target():return next(((s,p) for s,p,n,r in ax.nodes(process.pid) if r=='text'),None)
    def text(s,p):return ax.call(ax.bus,s,p,'org.a11y.atspi.Text','GetText',ax.GLib.Variant('(ii)',(0,-1)))[0]
    def wait_text(s,p,expected):
        def match():
            try:return text(s,p)==expected
            except ax.GLib.Error as error:
                if error.matches(ax.Gio.io_error_quark(),ax.Gio.IOErrorEnum.TIMED_OUT):return False
                raise
        wait_until(match,6)
    try:
        wait_until(window,12);service,path=wait_until(target,12);wait_text(service,path,original)
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window());seat.wait_native_backing(window,ticks,timeout=15)
            service,path=wait_until(target,10);box,=ax.call(ax.bus,service,path,'org.a11y.atspi.Component','GetExtents',ax.GLib.Variant('(u)',(0,)))
            x,bottom,w,h=box;y=seat.head()['height']-bottom-h;seat.pointer(x+min(40,w/2),y+min(25,h/2));seat.mouse(272)
            seat.shortcut(command_modifier,30);seat.key(30);seat.key(28);seat.key(48);wait_text(service,path,'a\nb')
            seat.key(105);seat.key(45);wait_text(service,path,'a\nxb')
            shot=seat.capture('real-area-'+tag);view=window();seat.crop(shot,(view['x'],view['y'],view['frame_width'],view['frame_height'])).save(work/('real-area-'+tag+'-window.png'))
            restored,=ax.call(ax.bus,service,path,'org.a11y.atspi.EditableText','SetTextContents',ax.GLib.Variant('(s)',(original,)))
            assert restored;wait_text(service,path,original);record('real_application',tag,edited='a\nxb',restored=original)
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()


def review_textedit_scrollers(seat,ax,work,scales,record,env,stage):
    """Scroll a real long TextEdit document with the native vertical scroller."""
    import subprocess,time
    document=work/'scroller-qualification.txt'
    document.write_text(''.join(f'Line {i:03d} of the scrolling qualification.\n' for i in range(1,150)))
    executable=stage/'Applications/TextEdit.app/TextEdit'
    log=(work/'real-textedit-scroller.log').open('wb')
    process=subprocess.Popen([str(executable),str(document)],env=env,stdout=log,stderr=log)
    def window():
        return next((w for w in seat.command('windows') if w['pid']==process.pid and w.get('visible')
                     and 'scroller-qualification' in w['title']),None)
    def target():
        return next(((s,p) for s,p,n,r in ax.nodes(process.pid) if r=='scroll bar'),None)
    try:
        wait_until(window,12)
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window());seat.wait_native_backing(window,ticks,timeout=15)
            service,path=wait_until(target,12)
            def call(interface,method,signature=None,args=()):
                return ax.call(ax.bus,service,path,interface,method,ax.GLib.Variant(signature,args) if signature else None)
            def value():
                return call('org.freedesktop.DBus.Properties','Get','(ss)',('org.a11y.atspi.Value','CurrentValue'))[0]
            def set_value(v):
                call('org.freedesktop.DBus.Properties','Set','(ssv)',('org.a11y.atspi.Value','CurrentValue',ax.GLib.Variant('d',v)))
            set_value(0);ax.wait_response(value,lambda current:abs(current)<.001,12)
            box,=call('org.a11y.atspi.Component','GetExtents','(u)',(0,))
            x,bottom,w,h=box;y=seat.head()['height']-bottom-h
            assert h>w and w==15,box
            seat.pointer(x+w/2,y+h-7);started=time.monotonic();seat.mouse(272)
            first=ax.wait_response(value,lambda current:current>0,12)
            first_latency=time.monotonic()-started
            bar_rect=(x,y,w,h)
            def thumb_top(frame):
                bar=seat.crop(frame,bar_rect)
                for row in range(bar.height):
                    if sum(blue-red>40 for red,green,blue in (bar.getpixel((col,row)) for col in range(bar.width)))>=max(1,bar.width//4):
                        return row
                return None
            def presented_first():
                frame=seat.capture('real-scroller-first-'+tag)
                top=thumb_top(frame)
                return (frame,top) if top is not None and top<h*ticks/120*.08 else None
            first_frame,first_top=wait_until(presented_first,12)
            seat.pointer(x+w/2,y+h-40);started=time.monotonic();seat.mouse(272)
            second=ax.wait_response(value,lambda current:current>first,12)
            page_latency=time.monotonic()-started
            view=window()
            document_rect=(view['x']+8,view['y']+view.get('frame_top',23)+6,min(250,view['frame_width']-30),min(160,view['frame_height']-40))
            first_document=seat.crop(first_frame,document_rect).tobytes()
            def presented_page():
                frame=seat.capture('real-scroller-'+tag)
                top=thumb_top(frame)
                if top is None or top-first_top<h*ticks/120*.1:return None
                if seat.crop(frame,document_rect).tobytes()==first_document:return None
                return frame,top
            shot,paged_top=wait_until(presented_page,12)
            presented_latency=time.monotonic()-started
            seat.crop(shot,(view['x'],view['y'],view['frame_width'],view['frame_height'])).save(work/('real-scroller-'+tag+'-window.png'))
            set_value(0);ax.wait_response(value,lambda current:abs(current)<.001,12)
            record('real_application',tag,first=first,paged=second,extent=list(box),first_latency=first_latency,page_latency=page_latency,presented_latency=presented_latency,thumb_positions=[first_top,paged_top])
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()
