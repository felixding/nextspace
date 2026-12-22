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
