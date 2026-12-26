"""Installed Cancel qualification from an active, ordinary NEXTSPACE review.

Run inside the existing guest. The host owns the sole preview session and
collects the artifacts. This driver launches one ordinary toolkit at a time.
"""
from pathlib import Path
import argparse
from hashlib import sha256
import json
import math
import os
import re
import select
import shlex
import shutil
import socket
import subprocess
import sys
import time

from PIL import Image, ImageChops
from measurements import backing_measurement, native_device_rect

TOOLKITS=("GNUstep","GTK 2","GTK 3","GTK 4","Qt Widgets")
SCALES=(("100",120),("125",150),("150",180),("175",210),("200",240),("100-return",120))


def compile_probes(work):
    probes=work/"probes"
    results={}
    for toolkit, package in (("GTK 2","gtk+-2.0"),("GTK 3","gtk+-3.0"),("GTK 4","gtk4"),("Qt Widgets","Qt6Widgets")):
        flags=subprocess.run(["pkg-config","--cflags","--libs",package],capture_output=True,text=True)
        if flags.returncode:
            results[toolkit]={"status":"open","reason":f"{package} development files unavailable"}
            continue
        output=work/f"probe-{package}"
        source=probes/("cancel-qt.cpp" if toolkit=="Qt Widgets" else "cancel-gtk.c")
        command=["g++" if toolkit=="Qt Widgets" else "cc",str(source),"-o",str(output),*shlex.split(flags.stdout)]
        result=subprocess.run(command,capture_output=True,text=True)
        (work/f"compile-{package}.log").write_text(result.stdout+result.stderr)
        results[toolkit]={"status":"passed" if result.returncode==0 else "failed","program":output.name,
                          "log":f"compile-{package}.log"}
        if result.returncode==0:
            results[toolkit].update(source_sha256=sha256(source.read_bytes()).hexdigest(),binary_sha256=sha256(output.read_bytes()).hexdigest())
    # The guest also has Debian GNUstep development files. Its compiler
    # configuration uses a different Objective-C ABI from NEXTSPACE's runtime.
    config="/usr/NextSpace/bin/gnustep-config"
    flags=shlex.split(subprocess.check_output([config,"--objc-flags"],text=True))
    gui=shlex.split(subprocess.check_output([config,"--gui-libs"],text=True))
    for name,src in (("theme","theme.m"),("probe-native","cancel-native.m")):
        command=["clang",*flags,str(probes/src),"-o",str(work/name),*gui,"-ldl",
                 "-Wl,-rpath,/usr/NextSpace/lib", "-Wl,-rpath,/Library/Libraries"]
        result=subprocess.run(command,cwd=work,capture_output=True,text=True)
        (work/f"compile-{name}.log").write_text(result.stdout+result.stderr)
        if name=="probe-native":
            results["GNUstep"]={"status":"passed" if result.returncode==0 else "failed",
                                "program":name,"log":f"compile-{name}.log"}
            if result.returncode==0:
                results["GNUstep"].update(source_sha256=sha256((probes/src).read_bytes()).hexdigest(),binary_sha256=sha256((work/name).read_bytes()).hexdigest())
        else:
            results["theme"]={"status":"passed" if result.returncode==0 else "failed","log":f"compile-{name}.log"}
            if result.returncode==0:
                results["theme"].update(source_sha256=sha256((probes/src).read_bytes()).hexdigest(),binary_sha256=sha256((work/name).read_bytes()).hexdigest())
    (work/"compile.json").write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps(results),flush=True)


def wait_until(fn,timeout=5):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=fn()
        if value:
            return value
        time.sleep(.04)
    raise RuntimeError("Timed out waiting for ordinary widget event")


def environment(session,name):
    session_values={}
    for line in (session/"session.stdout").read_text().splitlines():
        if line.startswith(("WAYLAND_DISPLAY=","DBUS_SESSION_BUS_ADDRESS=","NEXTSPACE_SESSION_ID=","NEXTSPACE_NATIVE_UI_SOCKET=")):
            key,value=line.split("=",1);session_values[key]=value
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():continue
        try:
            argv=(p/"cmdline").read_bytes().split(b"\0")
            exe=Path(os.fsdecode(argv[0])).name
            if exe!=name and not os.fsdecode(argv[0]).endswith("/"+name):continue
            try:
                raw=(p/"environ").read_bytes()
            except PermissionError:
                value=subprocess.run(["sudo","-n","cat",str(p/"environ")],capture_output=True)
                if value.returncode:continue
                raw=value.stdout
            env=dict(os.fsdecode(v).split("=",1) for v in raw.split(b"\0") if b"=" in v)
            if not env.get("WAYLAND_DISPLAY") or env.get("WAYLAND_DISPLAY")!=session_values.get("WAYLAND_DISPLAY"):
                continue
            if env.get("DBUS_SESSION_BUS_ADDRESS")!=session_values.get("DBUS_SESSION_BUS_ADDRESS"):
                continue
            return env
        except (OSError,ValueError,IndexError):pass
    return None


class Seat:
    def __init__(self, root, work):
        self.root,self.work=root,work
        self.index=0

    def command(self, text):
        with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as client:
            client.settimeout(5);client.connect(str(self.root/"control.sock"))
            client.send(json.dumps({"command":text}).encode())
            return json.loads(client.recv(1024*1024))

    def yes(self, text):
        reply=self.command(text)
        if not reply.get("ok"):raise RuntimeError(f"Compositor rejected {text}: {reply}")
        return reply

    def window(self,title):
        return next((r for r in self.command("windows") if r.get("title")==title and r.get("visible")),None)

    def menu_surfaces(self, popups, windows):
        visible=[p for p in self.command("popups") if p not in popups]
        if not visible:
            visible=[dict(x=w["x"],y=w["y"],width=w["frame_width"],height=w["frame_height"])
                     for w in self.command("windows") if w.get("visible") and w["id"] not in windows]
        return visible

    def head(self):
        return self.command("outputs")[0]

    def scale(self,ticks):
        h=self.head()
        if h["scale"]!=ticks:
            self.yes(f"test-scale {h['name']} {ticks} 30000")
            self.yes("confirm")
        wait_until(lambda:self.head()["scale"]==ticks)
        time.sleep(.5)

    def wait_native_backing(self,window,ticks,timeout=6):
        def ready():
            measured=backing_measurement(window(),ticks)
            return measured if measured["status"]=="passed" else None
        return wait_until(ready,timeout)

    def native_device_rect(self,rect,ticks,window=None):
        return native_device_rect(rect,ticks,window)

    def keep_visible(self,window):
        head=self.head()
        left,top=head.get("work_x",head["x"]),head.get("work_y",head["y"])
        width,height=head.get("work_width",head["width"]),head.get("work_height",head["height"])
        def fits(w):
            return (left<=w["x"] and top<=w["y"] and
                    w["x"]+w["frame_width"]<=left+width and
                    w["y"]+w["frame_height"]<=top+height)
        if fits(window):return window
        if window["frame_width"]>width or window["frame_height"]>height:
            raise RuntimeError("Stock fixture is larger than the visible work area")
        x=left+(width-window["frame_width"])//2;y=top+(height-window["frame_height"])//2
        self.yes(f"move {window['id']} {x} {y}")
        return wait_until(lambda:next((w for w in self.command("windows") if w["id"]==window["id"] and fits(w)),None))

    def pointer(self,x,y):
        self.yes(f"pointer {int(x)} {int(y)}")

    def mouse(self,code,down=None):
        self.yes(f"button {code}"+("" if down is None else f" {int(down)}"))

    def key(self,key):
        self.yes(f"key {key} 1");self.yes(f"key {key} 0")

    def shortcut(self,modifier,key):
        self.yes(f"key {modifier} 1")
        try:self.key(key)
        finally:self.yes(f"key {modifier} 0")

    def capture(self,label,*,on_frame=None):
        self.index+=1
        raw=self.work/f"capture-{self.index}.raw";png=self.work/f"{label}.png"
        log=self.root/"capture.jsonl"
        before=len(log.read_text().splitlines())
        with (self.root/"capture.fifo").open("w") as fifo:
            fifo.write(f"capture {self.head()['name']} {raw}\n")
        def frame():
            lines=[json.loads(r) for r in log.read_text().splitlines()[before:]]
            frames=[r for r in lines if r.get("event")=="frame"]
            if frames and raw.exists() and raw.stat().st_size==frames[-1]["stride"]*frames[-1]["height"]:
                return frames[-1]
        row=wait_until(frame)
        # Time-sensitive observers belong at framebuffer delivery, before
        # the screenshot encoding cost can advance a pending UI transition.
        if on_frame is not None:on_frame()
        mode="RGBA" if row["format"]==0 else "RGB"
        bits="BGRA" if row["format"]==0 else "BGRX"
        image=Image.frombytes(mode,(row["width"],row["height"]),raw.read_bytes(),"raw",bits,row["stride"],-1 if row["flags"]&1 else 1).convert("RGB")
        image.save(png);raw.unlink()
        return image

    def measure_frame_change(self, event, before, rect, label, timeout=2):
        """Measure guest input to delivery of the first changed compositor frame.

        Request unmodified desktop frames without the cursor. Read just the
        observation rectangle while tracking. Encoding the full PNG, host
        transfer and model queries all happen after the delivery timestamp.
        """
        head=self.head()
        x,y,width,height=rect
        scale=head["scale"]/120
        box=tuple(round(v*scale) for v in (x,y,x+width,y+height))
        left,top,right,bottom=box
        reference=before.crop(box).convert("RGB")
        raw=self.work/(label+".raw")
        log=self.root/"capture.jsonl"
        rows=[]
        with log.open("rb") as frames:
            frames.seek(0,os.SEEK_END)
            start=time.monotonic_ns()
            event()
            sent=time.monotonic_ns()
            deadline=start+int(timeout*1e9)
            while time.monotonic_ns()<deadline:
                with (self.root/"capture.fifo").open("w") as stream:
                    stream.write(f"capture {head['name']} {raw}\n")
                while True:
                    line=frames.readline()
                    if not line:
                        if time.monotonic_ns()>deadline:
                            raise RuntimeError("No compositor frame recorded for "+label)
                        time.sleep(.0005)
                        continue
                    if not line.endswith(b"\n"):
                        frames.seek(-len(line),os.SEEK_CUR)
                        time.sleep(.0005)
                        continue
                    delivered=time.monotonic_ns()
                    row=json.loads(line)
                    if row.get("event")=="frame":
                        break
                    if row.get("event")=="failed":
                        raise RuntimeError("Compositor capture failed for "+label)
                stride=row["stride"]
                if raw.stat().st_size!=stride*row["height"] or before.size!=(row["width"],row["height"]):
                    raise RuntimeError("Output changed during presentation measurement")
                if not (0<=left<right<=row["width"] and 0<=top<bottom<=row["height"]):
                    raise ValueError("Measurement extends beyond the output")
                with raw.open("rb") as data:
                    data.seek(stride*(row["height"]-bottom if row["flags"]&1 else top))
                    region=data.read(stride*(bottom-top))
                sampled=Image.frombytes("RGB",(right-left,bottom-top),region[left*4:],"raw",
                                        "BGRX",stride,-1 if row["flags"]&1 else 1)
                changed=ImageChops.difference(reference,sampled).getbbox()
                rows.append(dict(delivery_ns=delivered,changed_bounds=changed))
                if changed:
                    pixels=raw.read_bytes()
                    frame=Image.frombytes("RGB",before.size,pixels,"raw","BGRX",stride,-1 if row["flags"]&1 else 1)
                    assert sampled.tobytes()==frame.crop(box).tobytes()
                    raw.unlink()
                    return frame,dict(input_ns=start,acknowledged_ns=sent,frames=rows,
                        first_changed_frame_ms=(delivered-start)/1e6,device_rect=box)
                raw.unlink()
        raise RuntimeError("No visible response to "+label)

    def rect(self,window,button):
        # windows reports the outer scene origin and server decoration insets.
        left,top=(window.get("frame_left",0),window.get("frame_top",0)) if window.get("server_decorated") else (0,0)
        x11_scale=window.get("xwayland_scale120",120)/120
        if x11_scale!=1:
            return (window["x"]+left+button["x"]/x11_scale,
                    window["y"]+top+button["y"]/x11_scale,
                    round(button["w"]/x11_scale),round(button["h"]/x11_scale))
        return (window["x"]+left+button["x"],
                window["y"]+top+button["y"],
                button["w"],button["h"])

    def crop(self,image,rect,margin=0):
        x,y,w,h=rect;s=self.head()["scale"]/120
        return image.crop((round((x-margin)*s),round((y-margin)*s),
                           round((x+w+margin)*s),round((y+h+margin)*s)))

    def alert_button_point(self,image,window,index=0):
        # The native Close confirmation has three equally sized buttons in
        # its bottom row: Cancel, Don't Save, Save. Locate the actual faces
        # in the framebuffer, since the modal loop suspends NSConnection.
        x,y,w,h=window["x"],window["y"],window["frame_width"],window["frame_height"]
        scale=self.head()["scale"]/120
        band=self.crop(image,(x+3,y+h-35,w-6,25))
        paper=band.getpixel((2,band.height//2));runs=[];start=None
        for col in range(band.width+1):
            active=col<band.width and sum(max(abs(a-b) for a,b in zip(band.getpixel((col,row)),paper))>16
                        for row in range(band.height))>=max(2,band.height//5)
            if active and start is None:start=col
            if not active and start is not None:
                if runs and start-runs[-1][1]<=3*scale:runs[-1][1]=col
                else:runs.append([start,col])
                start=None
        faces=[(a,b) for a,b in runs if 48*scale<=b-a<=120*scale]
        if len(faces)!=3 or max(b-a for a,b in faces)-min(b-a for a,b in faces)>8*scale:
            raise RuntimeError(f"Could not locate the three rendered Close confirmation buttons: {runs}")
        a,b=faces[index]
        return x+3+(a+b)/(2*scale),y+h-22


class Probe:
    def __init__(self,work,command,env,label):
        self.log=(work/f"{label}-events.jsonl").open("w",buffering=1)
        self.err=(work/f"{label}-stderr.log").open("w")
        self.proc=subprocess.Popen(command,cwd=work,env=env,stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE,stderr=self.err,bufsize=0)
        self.rows=[];self.pending=b""

    def read(self,timeout=.05):
        if b"\n" not in self.pending:
            exit_code=self.proc.poll()
            ready,_,_=select.select([self.proc.stdout],[],[],0 if exit_code is not None else timeout)
            if not ready:
                if exit_code is not None:
                    raise RuntimeError(f"Probe exited with status {exit_code}")
                return None
            chunk=os.read(self.proc.stdout.fileno(),65536)
            if not chunk:raise RuntimeError(f"Probe exit {self.proc.poll()}")
            self.pending+=chunk
        if b"\n" not in self.pending:return None
        line,self.pending=self.pending.split(b"\n",1)
        line=line.decode(errors="replace")+"\n"
        self.log.write(line)
        try:row=json.loads(line)
        except ValueError:return None
        self.rows.append(row)
        return row

    def send(self,line):
        self.proc.stdin.write((line+"\n").encode());self.proc.stdin.flush()

    def state(self,timeout=4):
        return self.query("state","state",timeout)

    def query(self,command,event,timeout=4):
        self.send(command)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            row=self.read(.1)
            if row and row.get("event")==event:return row
        raise RuntimeError(f"Probe did not report {event}")

    def close(self):
        try:
            if self.proc.poll() is None:
                self.send("quit")
                self.proc.wait(timeout=5)
        except (OSError,subprocess.TimeoutExpired):
            self.proc.terminate()
            try:self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
        self.log.close();self.err.close()


def resolve_appkit_modifier(seat,probe,preference_key,default,mask):
    """Measure a modifier at the AppKit event boundary under the active XKB map."""
    mapping={"Alt_L":56,"Alt_R":100,"Super_L":125,"Super_R":126,"Control_L":29,"Control_R":97}
    preference=probe.state().get(preference_key,default)
    candidates=dict.fromkeys((mapping.get(preference,mapping[default]),56,125,100,126,29,97))
    attempts=[]
    for modifier in candidates:
        # A state reply may arrive before the queued Wayland key event.
        # Wait for the actual native F12 event for this physical modifier.
        seat.yes(f"key {modifier} 1")
        try:
            time.sleep(.06);seat.key(88);time.sleep(.06)
        finally:
            seat.yes(f"key {modifier} 0")
        flags=[]
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            row=probe.read(.1)
            if row and row.get("event")=="key" and (row.get("characters")=="" or row.get("code")==96):
                flags.append(row.get("flags",0));break
        attempts.append({"physical_key":modifier,"flags":flags})
        if any(value&mask for value in flags):return modifier,attempts
    raise RuntimeError(f'No physical key produced AppKit modifier {mask}: {attempts}')


def resolve_command_modifier(seat,probe):
    return resolve_appkit_modifier(seat,probe,"command_key","Alt_L",1<<20)


class Accessibility:
    """Real AT-SPI client, on the desktop session's own accessibility bus."""
    def __init__(self,env):
        from gi.repository import Gio,GLib
        self.Gio,self.GLib=Gio,GLib
        address=env["DBUS_SESSION_BUS_ADDRESS"]
        desktop=Gio.DBusConnection.new_for_address_sync(address,Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
        address,=self.call(desktop,"org.a11y.Bus","/org/a11y/bus","org.a11y.Bus","GetAddress")
        self.bus=Gio.DBusConnection.new_for_address_sync(address,Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
        self.desktop=desktop

    def screen_reader_enabled(self,value=None):
        interface="org.a11y.Status"
        properties,=self.call(self.desktop,"org.a11y.Bus","/org/a11y/bus","org.freedesktop.DBus.Properties","GetAll",
                              self.GLib.Variant("(s)",(interface,)))
        names=[name for name in ("IsEnabled","ScreenReaderEnabled") if name in properties]
        if value is not None:
            for name in names:
                desired=value[name] if isinstance(value,dict) else value
                if properties[name]!=desired:
                    self.call(self.desktop,"org.a11y.Bus","/org/a11y/bus","org.freedesktop.DBus.Properties","Set",
                              self.GLib.Variant("(ssv)",(interface,name,self.GLib.Variant("b",desired))))
        return {name:properties[name] for name in names}

    def call(self,bus,service,path,interface,method,args=None):
        return bus.call_sync(service,path,interface,method,args,None,self.Gio.DBusCallFlags.NONE,1500,None).unpack()

    def wait_response(self, operation, predicate, timeout=10):
        """Wait for a real accessibility response after native layout or painting."""
        def ready():
            try:
                result=operation()
            except self.GLib.Error as error:
                if error.matches(self.Gio.io_error_quark(),self.Gio.IOErrorEnum.TIMED_OUT):return None
                raise
            return (result,) if predicate(result) else None
        return wait_until(ready,timeout)[0]

    def children(self,service,path):
        try:
            refs,=self.call(self.bus,service,path,"org.a11y.atspi.Accessible","GetChildren")
            return [(s or service,p) for s,p in refs if p!="/org/a11y/atspi/null"]
        except self.GLib.Error:return []

    def property(self,service,path,prop):
        return self.call(self.bus,service,path,"org.freedesktop.DBus.Properties","Get",self.GLib.Variant("(ss)",("org.a11y.atspi.Accessible",prop)))[0]

    def nodes(self,pid):
        roots=self.children("org.a11y.atspi.Registry","/org/a11y/atspi/accessible/root")
        queue=[];visited=set()
        for s,p in roots:
            try:
                owner,=self.call(self.bus,"org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","GetConnectionUnixProcessID",self.GLib.Variant("(s)",(s,)))
                if owner==pid:queue.append((s,p))
            except self.GLib.Error:pass
        while queue and len(visited)<1200:
            s,p=queue.pop(0)
            if (s,p) in visited:continue
            visited.add((s,p))
            try:
                role,=self.call(self.bus,s,p,"org.a11y.atspi.Accessible","GetRoleName")
                name=self.property(s,p,"Name")
                yield s,p,name,role
            except self.GLib.Error:continue
            queue.extend(self.children(s,p))

    def find(self,pid,name):
        roles=("push button","button","check box","radio button","combo box","slider")
        # AT-SPI supplies a cache snapshot so searching a complete real app
        # does not incur multiple blocking calls for every unrelated node.
        roots=self.children("org.a11y.atspi.Registry","/org/a11y/atspi/accessible/root")
        for service,_ in roots:
            try:
                owner,=self.call(self.bus,"org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","GetConnectionUnixProcessID",self.GLib.Variant("(s)",(service,)))
            except self.GLib.Error:continue
            if owner!=pid:continue
            try:
                items,=self.call(self.bus,service,"/org/a11y/atspi/cache","org.a11y.atspi.Cache","GetItems")
                for item in items:
                    if len(item)!=10 or item[6]!=name:continue
                    s,p=item[0];s=s or service
                    role,=self.call(self.bus,s,p,"org.a11y.atspi.Accessible","GetRoleName")
                    if role in roles:return s,p,role
            except self.GLib.Error:continue
        return next(((s,p,role) for s,p,n,role in self.nodes(pid) if n==name and role in roles),None)

    def button(self,pid,name,press=False):
        s,p,role=wait_until(lambda:self.find(pid,name),4)
        actions,=self.call(self.bus,s,p,"org.a11y.atspi.Action","GetActions")
        interfaces,=self.call(self.bus,s,p,"org.a11y.atspi.Accessible","GetInterfaces")
        states,=self.call(self.bus,s,p,"org.a11y.atspi.Accessible","GetState")
        def state_bit(number):
            return bool(number//32<len(states) and states[number//32]&(1<<(number%32)))
        # AT-SPI state identifiers are stable in the published protocol.
        result={"name":name,"role":role,"actions":actions,"interfaces":interfaces,"state_words":states,
                "enabled":state_bit(8),"focused":state_bit(12),"sensitive":state_bit(24)}
        if press and actions:
            result["accepted"],=self.call(self.bus,s,p,"org.a11y.atspi.Action","DoAction",self.GLib.Variant("(i)",(0,)))
        return result

    def named_action(self,pid,name,action):
        s,p,_=wait_until(lambda:self.find(pid,name),4)
        actions,=self.call(self.bus,s,p,"org.a11y.atspi.Action","GetActions")
        normalize=lambda value:value.lower().replace(" ","").replace("-","")
        index=next((i for i,item in enumerate(actions) if normalize(item[0])==normalize(action)),None)
        if index is None:return {"available":False,"actions":actions}
        accepted,=self.call(self.bus,s,p,"org.a11y.atspi.Action","DoAction",self.GLib.Variant("(i)",(index,)))
        return {"available":True,"accepted":accepted,"actions":actions}


def review(root,work,toolkits=TOOLKITS,selected_operations=None):
    compile_results=json.loads((work/"compile.json").read_text());seat=Seat(root,work)
    native_env=wait_until(lambda:environment(root,"Preferences") or environment(root,"Workspace"),12)
    runtime_receipt=json.loads((root/"runtime-install.json").read_text())
    stage=Path(runtime_receipt["stage"])
    runtime_receipt["tiger_binary_sha256"]=sha256((stage/"native-ui/Tiger.theme/Tiger").read_bytes()).hexdigest()
    sys.path.insert(0,"/workspace/Tests/Lima")
    from preview_toolkit_apps import toolkit_command
    toolkit_env=environment(root,"konsole") or native_env
    gtk_env=environment(root,"mousepad") or toolkit_env
    qt_env=toolkit_env
    # Use the existing toolkit bootstrap for fixtures even on a guest that
    # does not have all optional desktop applications installed.
    envs={"GNUstep":native_env,"GTK 2":gtk_env,"GTK 3":gtk_env,"GTK 4":gtk_env,"Qt Widgets":qt_env}
    titles={"GNUstep":"Cancel Qualification GNUstep","GTK 2":"Cancel Qualification GTK 2",
            "GTK 3":"Cancel Qualification GTK 3","GTK 4":"Cancel Qualification GTK 4","Qt Widgets":"Cancel Qualification Qt"}
    records=[]
    def save():
        (work/"installed.json").write_text(json.dumps({"checks":records,"compile":compile_results,"runtime":runtime_receipt},indent=2)+"\n")
    def record(toolkit,operation,status,scale_case=None,**evidence):
        records.append(dict(toolkit=toolkit,operation=operation,status=status,scale_case=scale_case,**evidence));save()
        print(f"{toolkit}: {operation} {scale_case or ''} {status}",flush=True)
    def measure(toolkit,operation,fn,scale_case=None):
        try:
            result=fn()
            status=result.pop("status","passed")
            record(toolkit,operation,status,scale_case,**result)
        except Exception as exc:
            record(toolkit,operation,"failed",scale_case,error=str(exc))

    def wants(operation):return selected_operations is None or operation in selected_operations

    def theme(value=None):
        command=[str(work/"theme")]+([value] if value else [])
        reply=subprocess.check_output(command,env=native_env,text=True,timeout=15)
        result=json.loads(reply)
        if value and result.get("theme")!=value:raise RuntimeError(f"Theme request failed: {result}")
        return result

    def keyboard_access(value=None):
        command=[str(work/"theme"),"--keyboard-access"]+([str(value)] if value is not None else [])
        return json.loads(subprocess.check_output(command,env=native_env,text=True,timeout=10))

    def real_application():
        # Use an unmodified stock application's own menu and accessibility
        # entry points. The document and process are private to this test.
        from gi.repository import Gio,GLib
        program=Path("/usr/bin/mousepad")
        private=work/"mousepad-root"
        if not program.is_file():program=private/"usr/bin/mousepad"
        if not program.is_file():return {"status":"open","reason":"The preview has no installed or private stock Mousepad package"}
        document=work/"Cancel qualification document.txt"
        document.write_text("One\nTwo\nThree\n")
        command,app_env=toolkit_command(stage,[str(program),"--disable-server",str(document)],dict(gtk_env))
        if program.is_relative_to(private):
            app_env["LD_LIBRARY_PATH"]+=os.pathsep+str(private/"usr/lib/aarch64-linux-gnu")
            app_env["XDG_DATA_DIRS"]=str(private/"usr/share")+os.pathsep+app_env.get("XDG_DATA_DIRS","/usr/local/share:/usr/share")
            app_env["GSETTINGS_SCHEMA_DIR"]=str(private/"usr/share/glib-2.0/schemas")
        with (work/"mousepad.log").open("w") as log:
            proc=subprocess.Popen(command,env=app_env,stdout=log,stderr=log)
            try:
                main=wait_until(lambda:next((r for r in seat.command("windows") if r.get("pid")==proc.pid and r.get("visible") and r.get("appmenu_service")),None),10)
                seat.pointer(main["x"]+main["width"]//2,main["y"]+main["height"]//2);seat.mouse(272)
                bus=Gio.DBusConnection.new_for_address_sync(gtk_env["DBUS_SESSION_BUS_ADDRESS"],Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
                def call(method,args):
                    return bus.call_sync(main["appmenu_service"],main["appmenu_path"],"com.canonical.dbusmenu",method,args,None,Gio.DBusCallFlags.NONE,3000,None).unpack()
                _,menu=call("GetLayout",GLib.Variant("(iias)",(0,-1,["label","enabled","visible"])))
                def walk(node):
                    identity,properties,children=node
                    if properties.get("label","").replace("_","").replace("&","").strip(" .…").casefold()=="go to":yield identity
                    for child in children:yield from walk(child)
                go_to,=list(walk(menu))
                cases=[]
                for scale_case,ticks in SCALES:
                    seat.scale(ticks)
                    window=wait_until(lambda:next((r for r in seat.command("windows") if r.get("id")==main["id"] and r.get("visible")),None))
                    seat.keep_visible(window)
                    call("Event",GLib.Variant("(isvu)",(go_to,"clicked",GLib.Variant("i",0),0)))
                    dialog=wait_until(lambda:next((r for r in seat.command("windows") if r.get("pid")==proc.pid and r["id"]!=main["id"] and r.get("visible")),None),6)
                    seat.keep_visible(dialog);seat.capture(f"mousepad-{scale_case}-dialog")
                    accessible=Accessibility(gtk_env).button(proc.pid,"Cancel",True)
                    wait_until(lambda:not any(r["id"]==dialog["id"] and r.get("visible") for r in seat.command("windows")),5)
                    seat.capture(f"mousepad-{scale_case}-dismissed")
                    if document.read_text()!="One\nTwo\nThree\n":raise AssertionError("Cancel altered the document")
                    cases.append({"scale_case":scale_case,"dialog_dismissed":True,"document_preserved":True,"accessible":accessible})
                return {"cases":cases,"program":str(program),"distribution_package":program.is_relative_to(private)}
            finally:
                proc.terminate()
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()

    def native_application():
        # Exercise TextEdit's real unsaved-document confirmation in the
        # packaged desktop. Deliver its actions through the ordinary seat.
        program=Path("/Applications/TextEdit.app/TextEdit")
        for line in Path(native_env["GNUSTEP_CONFIG_FILE"]).read_text().splitlines():
            if line.startswith("GNUSTEP_LOCAL_APPS="):
                candidate=Path(line.split("=",1)[1])/"TextEdit.app/TextEdit"
                if candidate.is_file():program=candidate
        if not program.is_file():return {"status":"open","reason":"TextEdit is unavailable"}
        def alert_regions(tag,ticks,window,screen,trace):
            density=ticks/120
            rounded=re.findall(r'rounded allocation Save (\d+) (\d+) ([\d.]+) \d+ base ([-\d.]+) ([-\d.]+)',trace)
            cancel=re.findall(r'fitted allocation Cancel (\d+) (\d+) ([\d.]+) (\d+) (\d+) (\d+) base ([-\d.]+) ([-\d.]+)',trace)
            if not rounded or not cancel:raise AssertionError('The real alert did not enter both fitted control paths')
            records={}
            for name,match in (('save',rounded[-1]),('cancel',cancel[-1])):
                width,height=map(int,match[:2])
                if float(match[2])!=density:raise AssertionError('Actual alert backing has not settled')
                x,y=map(float,match[-2:])
                # The AppKit window-base conversion includes the decoration
                # offsets. Project its bottom-left origin into the native
                # decorated frame before applying the compositor viewport.
                bounds=(window['x']+x,window['y']+window['frame_height']-y-height,width,height)
                l,t,pw,ph=seat.native_device_rect((bounds[0]-3,bounds[1]-3,width+6,height+6),ticks,window)
                stem=f'{tag}-alert-{name}';crop=screen.crop((l,t,l+pw,t+ph))
                crop.save(work/(stem+'-crop.png'));(work/(stem+'-crop.rgb')).write_bytes(crop.tobytes())
                state='pulse' if name=='save' else ('held' if match[3]=='1' else
                    'disabled' if match[4]=='1' else 'focused' if match[5]=='1' else 'idle')
                (work/(stem+'-rect.json')).write_text(json.dumps({'rect':bounds,'scale':ticks,
                    'pixel_size':crop.size,'crop_origin':[l,t],'window':window,'state':state})+'\n')
                records[name]=stem
            return records
        def one(ticks,route):
            tag=f"textedit-{round(ticks/120*100)}-{route}"
            document=work/f"{tag}-document.txt"
            original="Original text\n";document.write_text(original)
            def state():
                reply=subprocess.run([str(work/"theme"),"--textedit-state"],env=native_env,
                                     capture_output=True,text=True,timeout=10)
                with (work/f"{tag}-state.jsonl").open("a") as trace:
                    trace.write(json.dumps({"exit":reply.returncode,"stdout":reply.stdout,"stderr":reply.stderr})+"\n")
                if reply.returncode:return None
                return json.loads(reply.stdout)
            seat.scale(120)
            with (work/f"{tag}.log").open("w") as log:
                proc=subprocess.Popen([str(program),"-GSFilePath",str(document),"-NSUseRunningCopy","NO"],
                                      env=dict(native_env,NEXTSPACE_TIGER_CONTROL_TRACE="1"),stdout=log,stderr=log)
                def app_windows():return [w for w in seat.command("windows") if w["pid"]==proc.pid and w["visible"]]
                try:
                    main=wait_until(lambda:next((w for w in app_windows() if document.stem in w["title"]),None),15)
                    seat.capture(tag+"-opened")
                    seat.pointer(main["x"]+main["frame_left"]+150,main["y"]+main["frame_top"]+150);seat.mouse(272)
                    seat.key(45)
                    edited=wait_until(lambda:(s if (s:=state()) and s.get("document",{}).get("edited") else None),12)["document"]
                    if edited["text"]==original:raise AssertionError("TextEdit editing did not reach the document")
                    seat.scale(ticks)
                    # Keep the entire document frame available at 2×.
                    seat.yes(f"resize {main['id']} 480 280");seat.yes(f"move {main['id']} 90 40");time.sleep(.3)
                    current=wait_until(lambda:next((w for w in app_windows() if w["id"]==main["id"]),None))
                    seat.pointer(current["x"]+current["frame_width"]-10,current["y"]+10);seat.mouse(272)
                    dialog=wait_until(lambda:next((w for w in app_windows() if w["id"]!=main["id"] and
                                      w["level"]>=100 and w["accepts_focus"]),None),8)
                    dialog=seat.keep_visible(dialog);seat.wait_native_backing(lambda:next(w for w in app_windows() if w['id']==dialog['id']),ticks)
                    dialog=next(w for w in app_windows() if w['id']==dialog['id']);time.sleep(.15);screen=seat.capture(tag+"-alert")
                    samples=alert_regions(tag,ticks,dialog,screen,(work/f"{tag}.log").read_text(errors="replace")) if selected_operations is not None and wants("default_save_reference") else {}
                    if route in ("pointer","save"):
                        x,y=seat.alert_button_point(screen,dialog,2 if route=="save" else 0)
                        seat.pointer(x,y);seat.mouse(272)
                    else:seat.key(1)
                    wait_until(lambda:not any(w["id"]==dialog["id"] for w in app_windows()),6)
                    seat.capture(tag+"-after")
                    if route=="save":
                        # TextEdit's normal UTF-8 serializer adds a BOM.
                        wait_until(lambda:document.read_text(encoding="utf-8-sig")==edited["text"],6)
                        wait_until(lambda:not any(w["id"]==main["id"] for w in app_windows()),6)
                        trace=(work/f"{tag}.log").read_text(errors="replace")
                        if "NXT_TIGER rounded Save pulse" not in trace:
                            raise AssertionError("The actual TextEdit default button did not enter the fitted runtime")
                        return {"scale":round(ticks/120*100),"route":route,"status":"passed",
                                "document_saved":True,"document_closed":True,"fitted_runtime":True,
                                "capture":tag+"-alert.png","after":tag+"-after.png","native_samples":samples}
                    if not any(w["id"]==main["id"] for w in app_windows()):raise AssertionError("The Cancel route closed the edited document")
                    after=wait_until(lambda:(s.get("document") if (s:=state()) else None),8)
                    if after["text"]!=edited["text"] or not after["edited"] or document.read_text()!=original:
                        raise AssertionError("Cancelling the close alert changed the document or committed it")
                    return {"scale":round(ticks/120*100),"route":route,"status":"passed","document_preserved":True,
                            "original_file_preserved":True,"capture":tag+"-alert.png","after":tag+"-after.png","native_samples":samples}
                except (RuntimeError,AssertionError,ValueError,OSError,subprocess.SubprocessError) as exc:
                    seat.capture(tag+"-failed")
                    return {"scale":round(ticks/120*100),"route":route,"status":"failed","error":str(exc),
                            "original_file_preserved":document.read_text()==original,"capture":tag+"-failed.png"}
                finally:
                    proc.terminate()
                    try:proc.wait(timeout=4)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
        routes=("pointer","save") if selected_operations is not None and wants("default_save_reference") else ("pointer","escape")
        cases=[one(ticks,route) for ticks in (120,150,180,210,240) for route in routes]
        return {"status":"passed" if all(c["status"]=="passed" for c in cases) else "failed",
                "cases":cases,"executable":str(program)}

    initial=theme();original_theme=initial["theme"];original_scale=seat.head()["scale"]
    (work/"initial.json").write_text(json.dumps({"appearance":initial,"scale":original_scale},indent=2))
    try:
        if "tiger" not in initial.get("available",[]):raise RuntimeError("The packaged desktop has no available Tiger theme")
        for toolkit in toolkits:
            label=toolkit.lower().replace(" ","-")
            compiled=compile_results[toolkit]
            if compiled["status"]!="passed":
                record(toolkit,"construction",compiled["status"],reason=compiled.get("reason","Probe compile failed"))
                continue
            app=None
            screen_reader=None;initial_reader=None
            try:
                theme("tiger");seat.scale(120)
                command=[str(work/compiled["program"])]
                process_env=dict(envs[toolkit], NEXTSPACE_TIGER_CONTROL_TRACE="1")
                if toolkit!="GNUstep":command,process_env=toolkit_command(stage,command,dict(process_env))
                if toolkit=="GTK 2" and native_env.get("DISPLAY"):
                    process_env.update(DISPLAY=native_env["DISPLAY"],GDK_BACKEND="x11")
                if toolkit=="Qt Widgets":
                    # Qt starts its AT-SPI bridge when the session advertises
                    # active assistive technology. Exercise that ordinary D-Bus
                    # settings path and restore it when this application exits.
                    screen_reader=Accessibility(process_env)
                    initial_reader=screen_reader.screen_reader_enabled()
                    if not all(initial_reader.values()):screen_reader.screen_reader_enabled(True)
                app=Probe(work,command,process_env,label)
                title=titles[toolkit]
                first=wait_until(lambda:seat.window(title),12)
                # Wait for the ordinary mapped widget's initial layout and
                # native theme activation to settle before measuring it.
                time.sleep(.45)
                state=app.state();identity=state["cancel"]["identity"]
                def win():return wait_until(lambda:seat.window(title))
                def rect(name="cancel",state=None):
                    return seat.rect(win(),(state or app.state())[name])
                def point(name="cancel"):
                    state=app.state();window=win();x,y,w,h=seat.rect(window,state[name])
                    seat.pointer(x+w//2,y+h//2)
                    if toolkit=="GTK 2":
                        sample={"name":name,"target":[int(x+w//2),int(y+h//2)],
                                "allocation":state[name],"window":window,"focus":seat.command("pointer-focus")}
                        with (work/"gtk-2-pointer-routing.jsonl").open("a") as evidence:evidence.write(json.dumps(sample)+"\n")
                def actions():return app.state()["actions"]
                def change(before,count=1):
                    final=actions()
                    if final!=before+count:raise AssertionError(f"Expected {count} callbacks, observed {final-before}")
                    return final
                def click(name="cancel"):
                    point(name);seat.mouse(272);time.sleep(.4)
                def one_pointer(case):
                    before=actions();point();bounds=rect();idle=seat.crop(seat.capture(f"{label}-{case}-idle"),bounds)
                    seat.mouse(272,True)
                    try:
                        time.sleep(.12);held=seat.crop(seat.capture(f"{label}-{case}-held"),bounds)
                    finally:
                        release_us=time.monotonic_ns()//1000
                        seat.mouse(272,False)
                    time.sleep(.35);after=change(before)
                    callback=next(r for r in reversed(app.rows) if r.get("event")=="action" and r.get("actions")==after)
                    if callback["time_us"]<release_us:raise AssertionError("Pointer callback occurred before release")
                    if ImageChops.difference(idle,held).getbbox() is None:raise AssertionError("No held-frame feedback")
                    before=after;point();seat.mouse(272,True)
                    try:
                        # Ordinary drag out of the original hit region.
                        w=win();seat.pointer(w["x"]+w["width"]//2,w["y"]+w["height"]-6);time.sleep(.12)
                    finally:seat.mouse(272,False)
                    time.sleep(.25);change(before,0)
                    click("disabled");change(before,0)
                    click();change(before)
                    return {"accepted_clicks":2,"outside_release":0,"disabled":0,"held_frame":True,
                            "release_us":release_us,"callback_us":callback["time_us"]}
                def construction():
                    s=app.state();b=s["cancel"]
                    if not (s["unsaved_preserved"] and b["enabled"] and not s["disabled"]["enabled"]):
                        raise AssertionError("Stock constructor model differs")
                    return {"status":"passed" if (b["natural_w"],b["natural_h"])==(70,32) else "failed",
                            "expected_natural":[70,32],"observed_natural":[b["natural_w"],b["natural_h"]],
                            "allocated":[b["w"],b["h"]],"identity":identity}
                if wants("construction"):measure(toolkit,"construction",construction)

                visual_cases=SCALES if any(wants(op) for op in ("native_backing","pointer","appearance_roundtrip")) else ()
                for case,ticks in visual_cases:
                    seat.scale(ticks)
                    seat.keep_visible(win())
                    s=app.state()
                    if s["cancel"]["identity"]!=identity:raise AssertionError("Control instance changed on scale transition")
                    if wants("native_backing"):measure(toolkit,"native_backing",lambda:seat.wait_native_backing(win,ticks),case)
                    if wants("pointer"):measure(toolkit,"pointer",lambda c=case:one_pointer(c),case)
                    def switch():
                        def frame(name):
                            screen=seat.capture(name)
                            current=app.state()
                            window=win()
                            if window.get("xwayland_scale120"):
                                b=current["cancel"];density=ticks/120
                                edge=lambda value:math.floor(value*density+.5)
                                left=edge(window["x"]+window.get("frame_left",0))+b["x"]
                                top=edge(window["y"]+window.get("frame_top",0))+b["y"]
                                return screen.crop((left,top,left+b["w"],top+b["h"]))
                            if toolkit!="GTK 3":return seat.crop(screen,rect(state=current))
                            # GTK3's fractional Cairo surface aligns its
                            # client buffer and widget offsets separately.
                            # A theme-triggered window resize can change the
                            # compositor's fractional origin phase.
                            b=current["cancel"];density=ticks/120
                            edge=lambda value:math.floor(value*density+.5)
                            left=edge(window["x"]+window.get("frame_left",0))+edge(b["x"])
                            top=edge(window["y"]+window.get("frame_top",0))+edge(b["y"])
                            return screen.crop((left,top,left+math.ceil(b["w"]*density),
                                                top+math.ceil(b["h"]*density)))
                        app.send("focus-entry");time.sleep(.15)
                        w=win();seat.pointer(w["x"]+w["width"]//2,w["y"]+w["height"]-2)
                        before=app.state();initial_tiger=frame(f"{label}-{case}-tiger-before")
                        theme("nextstep");time.sleep(.4)
                        restored=app.state();nextstep1=frame(f"{label}-{case}-nextstep-before")
                        theme("tiger");time.sleep(.4);after=app.state();tiger2=frame(f"{label}-{case}-tiger-after")
                        theme("nextstep");time.sleep(.4);nextstep2=frame(f"{label}-{case}-nextstep-after")
                        theme("tiger");time.sleep(.2)
                        if before["actions"]!=restored["actions"] or before["actions"]!=after["actions"] or actions()!=before["actions"]:
                            raise AssertionError("Theme change invoked a button action")
                        if after["cancel"]["identity"]!=identity or not after["unsaved_preserved"]:
                            raise AssertionError("Theme change replaced control or lost model")
                        tiger_same=initial_tiger.size==tiger2.size and initial_tiger.tobytes()==tiger2.tobytes()
                        next_same=nextstep1.size==nextstep2.size and nextstep1.tobytes()==nextstep2.tobytes()
                        return {"model_preserved":True,"identity":identity,"nextstep_theme":True,
                                "tiger_theme":True,"tiger_pixels_restored":tiger_same,"nextstep_pixels_restored":next_same,
                                "status":"passed" if tiger_same and next_same else "failed"}
                    if wants("appearance_roundtrip"):measure(toolkit,"appearance_roundtrip",switch,case)
                seat.scale(120)

                def keyboard():
                    if toolkit=="GNUstep":
                        initial=app.state()
                        if not initial.get("keyboard_access_available"):
                            return {"status":"open","reason":"The installed NSApplication has no keyboard-access API"}
                        def focus_entry():
                            x,y,w,h=rect("entry");seat.pointer(x+w/2,y+h/2);seat.mouse(272)
                            wait_until(lambda:app.state()["entry_focused"])
                        def access(value):
                            if app.state()["full_keyboard_access"]!=value:
                                seat.shortcut(29,65) # Control-F7, the ordinary keyboard-access shortcut
                            return wait_until(lambda:(s if (s:=app.state())["full_keyboard_access"]==value else None))
                        try:
                            focus_entry();full=access(True)
                            if not full["cancel"]["key_view"] or not full["save"]["key_view"] or full["disabled"]["key_view"]:
                                raise AssertionError("Full keyboard-access eligibility differs from Tiger")
                            seat.key(15);wait_until(lambda:app.state()["cancel"]["focused"])
                            before=actions();seat.key(57);time.sleep(.4);change(before)
                            seat.shortcut(42,15);wait_until(lambda:app.state()["entry_focused"])
                            restricted=access(False)
                            if any(restricted[name]["key_view"] for name in ("cancel","save","disabled")):
                                raise AssertionError("Restricted keyboard access exposes a push button")
                            for _ in range(3):
                                seat.key(15);s=app.state()
                                if any(s[name]["focused"] for name in ("cancel","save","disabled")):
                                    raise AssertionError("Restricted Tab moved focus to a push button")
                            return {"full_mode_eligible":True,"restricted_mode_skips_buttons":True,
                                    "tab_reached_cancel":True,"reverse_tab_returned_to_entry":True,"space_actions":1}
                        finally:
                            app.send("restore-keyboard")
                            if app.state()["keyboard_ui_mode"]!=initial["keyboard_ui_mode"]:
                                raise AssertionError("Initial keyboard-access preference was not restored")
                    initial=keyboard_access()
                    try:
                        keyboard_access("full")
                        wait_until(lambda:all(app.state()[name]["key_view"] for name in ("cancel","save")),3)
                        app.send("focus-entry");time.sleep(.15)
                        found=False
                        for _ in range(8):
                            seat.key(15);time.sleep(.1)
                            if app.state()["cancel"]["focused"]:
                                found=True;break
                        if not found:raise AssertionError("Ordinary Tab traversal did not reach Cancel")
                        before=actions();seat.key(57);time.sleep(.4);change(before)
                        seat.shortcut(42,15);time.sleep(.12);reverse=app.state()
                        if reverse["cancel"]["focused"]:raise AssertionError("Reverse Tab did not leave Cancel")
                        keyboard_access("restricted")
                        wait_until(lambda:not any(app.state()[name]["key_view"] for name in ("cancel","save")),3)
                        app.send("focus-entry");time.sleep(.1)
                        for _ in range(5):
                            seat.key(15);time.sleep(.08);state=app.state()
                            if any(state[name]["focused"] for name in ("cancel","save","disabled")):
                                raise AssertionError("Restricted Tab exposed a push button")
                        return {"full_mode_eligible":True,"tab_reached_cancel":True,"space_actions":1,
                                "reverse_tab_left_cancel":True,"restricted_mode_skips_buttons":True}
                    finally:
                        restored=keyboard_access(initial["mode"] if initial["mode"] is not None else "unset")
                        if restored!=initial:raise AssertionError("Keyboard access setting not restored")

                def programmatic():
                    before=actions();app.send("activate");time.sleep(.55);change(before)
                    event=next((r for r in reversed(app.rows) if r.get("event")=="action"),{})
                    app.send("activate-disabled");time.sleep(.35);change(before+1,0)
                    return {"actions":1,"disabled_actions":0,"callback_held":event.get("held"),
                            "status":"passed" if event.get("held") else "failed",
                            "reason":"Original programmatic callback runs while held"}

                def accessible_atspi():
                    client=Accessibility(envs[toolkit]);pid=app.proc.pid
                    before=actions();normal=client.button(pid,"Cancel",True);time.sleep(.5);change(before)
                    event=next((r for r in reversed(app.rows) if r.get("event")=="action"),{})
                    off=client.button(pid,"Disabled",True);time.sleep(.35);change(before+1,0)
                    # GTK 4 exposes sensitivity as the AT-SPI availability
                    # state, including on ordinary stock buttons. Require
                    # the actual action acceptance/rejection as well.
                    enabled=normal["sensitive"] if toolkit=="GTK 4" else normal["enabled"]
                    disabled=not off["sensitive"] if toolkit=="GTK 4" else not off["enabled"]
                    # The GTK 3 accessibility bridge can acknowledge queued
                    # D-Bus requests before ATK evaluates them. Verify the
                    # actual stock accessibility API's rejection independently.
                    rejection=(not off.get("accepted"))
                    if toolkit in ("GTK 2","GTK 3"):
                        direct=app.query("ax-disabled-gtk","ax-disabled-gtk");change(before+1,0)
                        rejection=not direct["accepted"]
                        off["native_action_accepted"]=direct["accepted"]
                    advertised=bool(off["actions"])
                    if toolkit=="Qt Widgets":
                        direct=app.query("ax-disabled-qt","ax-disabled-qt");change(before+1,0)
                        advertised=direct.get("advertised") and direct.get("disabled")
                        off["native_action_advertised"]=direct.get("advertised")
                        # QAccessibleActionInterface::doAction returns void.
                        # The Qt bus acknowledgement reports dispatch; actual
                        # disabled rejection is the guarded callback count.
                        rejection=bool(direct.get("disabled"))
                    valid=(bool(normal["actions"]) and not any(x.endswith(".Value") for x in normal["interfaces"])
                           and enabled and disabled and normal.get("accepted") and rejection
                           and advertised and bool(event.get("held")))
                    return {"status":"passed" if valid else "failed","normal":normal,"disabled":off,
                            "actions":1,"disabled_actions":0,"callback_held":event.get("held")}

                def accessible():
                    if toolkit!="GNUstep":return accessible_atspi()
                    before=actions();normal=app.query("ax-cancel","accessibility")
                    if not normal.get("available"):
                        return {"status":"open","reason":"The native AppKit accessibility button API is unavailable"}
                    change(before)
                    event=next((r for r in reversed(app.rows) if r.get("event")=="action"),{})
                    off=app.query("ax-disabled","accessibility");change(before+1,0)
                    valid=(normal["button_role"] and normal["name"]=="Cancel" and normal["enabled"] and
                           normal["press_action"] and normal["accepted"] and not normal["has_value"] and
                           not normal["value_writable"] and off["button_role"] and off["name"]=="Disabled" and
                           not off["enabled"] and off["press_action"] and not off["accepted"] and bool(event.get("held")))
                    return {"status":"passed" if valid else "failed","normal":normal,"disabled":off,
                            "actions":1,"disabled_actions":0,"callback_held":event.get("held")}

                def accessibility_notifications(external=False):
                    if toolkit=="GNUstep" and not external:
                        initial=app.state()
                        try:
                            app.send("focus-entry");time.sleep(.1)
                            if not app.state()["full_keyboard_access"]:
                                seat.shortcut(29,65)
                                wait_until(lambda:app.state()["full_keyboard_access"])
                            app.state();start=len(app.rows)
                            seat.key(15);s=wait_until(lambda:(s if (s:=app.state())["cancel"]["focused"] else None))
                            notifications=[r for r in app.rows[start:] if r.get("event")=="accessibility-focus"]
                            found=any(r.get("name")=="Cancel" for r in notifications)
                            return {"status":"passed" if found else "failed",
                                    "native_notifications":notifications,"focused":s["cancel"]["focused"]}
                        finally:
                            app.send("restore-keyboard");app.send("focus-entry");app.state()
                    from gi.repository import GLib
                    import gi
                    gi.require_version("Atspi","2.0")
                    from gi.repository import Atspi
                    os.environ["DBUS_SESSION_BUS_ADDRESS"]=envs[toolkit]["DBUS_SESSION_BUS_ADDRESS"]
                    Atspi.init()
                    events=[]
                    def on_event(event,*_):
                        try:
                            if event.source.get_process_id()==app.proc.pid:
                                events.append({"type":event.type,"name":event.source.get_name(),"detail":event.detail1})
                        except GLib.Error:pass
                    listener=Atspi.EventListener.new(on_event,None)
                    kind="object:state-changed:focused"
                    if not listener.register(kind):raise RuntimeError("AT-SPI focus event registration failed")
                    context=GLib.MainContext.default()
                    initial_keyboard=app.state() if toolkit=="GNUstep" else None
                    initial_mode=keyboard_access() if toolkit!="GNUstep" else None
                    try:
                        app.send("focus-entry");time.sleep(.1)
                        if toolkit=="GNUstep":
                            if not app.state()["full_keyboard_access"]:
                                seat.shortcut(29,65);wait_until(lambda:app.state()["full_keyboard_access"])
                            seat.key(15);wait_until(lambda:app.state()["cancel"]["focused"])
                        else:
                            keyboard_access("full")
                            wait_until(lambda:app.state()["cancel"]["key_view"],3)
                            for _ in range(8):
                                seat.key(15);time.sleep(.1)
                                if app.state()["cancel"]["focused"]:break
                            else:raise AssertionError("Ordinary Tab did not focus the accessible button")
                        time.sleep(.12)
                        stop=time.monotonic()+1.2
                        while time.monotonic()<stop:
                            while context.pending():context.iteration(False)
                            if any(e["name"]=="Cancel" and e["detail"] for e in events):break
                            time.sleep(.05)
                    finally:
                        listener.deregister(kind)
                        if initial_keyboard is not None:
                            app.send("restore-keyboard");app.send("focus-entry");app.state()
                        if initial_mode is not None:
                            restored=keyboard_access(initial_mode["mode"] if initial_mode["mode"] is not None else "unset")
                            if restored!=initial_mode:raise AssertionError("Keyboard access setting not restored")
                    found=any(e["name"]=="Cancel" and e["detail"] for e in events)
                    return {"events":events,"status":"passed" if found else "open","reason":"Real focus event from the stock accessible"}

                def default_return():
                    app.send("focus-entry");time.sleep(.10)
                    app.send("promote");time.sleep(.15);s=app.state()
                    if not s["cancel"]["default"]:raise AssertionError("Default promotion failed")
                    app.send("focus-entry");time.sleep(.1);before=actions();seat.key(28);time.sleep(.4);change(before)
                    event=next(r for r in reversed(app.rows) if r.get("event")=="action")
                    if event["name"]!="Cancel":raise AssertionError("Return did not invoke promoted Cancel")
                    app.send("demote");time.sleep(.12);s=app.state()
                    if s["cancel"]["default"] or not s["save"]["default"]:raise AssertionError("Default demotion failed")
                    app.send("focus-entry");time.sleep(.08);before=actions();seat.key(28);time.sleep(.4);change(before)
                    event2=next(r for r in reversed(app.rows) if r.get("event")=="action")
                    if event2["name"]!="Save":raise AssertionError("Return did not invoke restored Save")
                    return {"promoted_action":"Cancel","demoted_action":"Save","key_equivalent":s["cancel"].get("key_equivalent")}

                def menu():
                    app.send("menu-off");app.send("focus-entry");time.sleep(.14);point();before=app.state()
                    popups_before=seat.command("popups")
                    seat.mouse(273);time.sleep(.22);default=seat.capture(label+"-"+phase+"-default-menu")
                    default_popups=seat.command("popups")
                    if default_popups!=popups_before:seat.key(1);time.sleep(.1)
                    no_menu=app.state()
                    if no_menu["actions"]!=before["actions"]:raise AssertionError("Default right click invoked a button action")
                    app.send("menu-on");time.sleep(.1);point();time.sleep(.12)
                    windows_before={w["id"] for w in seat.command("windows") if w.get("visible")}
                    hold=toolkit=="GNUstep"
                    if hold:seat.mouse(273,True)
                    else:
                        seat.mouse(273,True);time.sleep(.08);seat.mouse(273,False)
                    try:
                        try:wait_until(lambda:seat.menu_surfaces(popups_before,windows_before),2)
                        except RuntimeError:pass
                        time.sleep(.12)
                        supplied=seat.capture(label+"-"+phase+"-app-menu")
                        supplied_popups=seat.command("popups")
                        if toolkit in ("GNUstep","GTK 4","Qt Widgets"):
                            popups=seat.menu_surfaces(popups_before,windows_before)
                            if popups:
                                p=popups[-1]
                                item_y=p["y"]+(3*p["height"]//4 if toolkit=="GNUstep" else p["height"]//2)
                                seat.pointer(p["x"]+p["width"]//2,item_y);time.sleep(.1)
                                if not hold:seat.mouse(272)
                            else:seat.key(108);seat.key(28)
                        else:seat.key(108);seat.key(28)
                    finally:
                        if hold:seat.mouse(273,False)
                    time.sleep(.35)
                    if seat.command("popups")!=popups_before:seat.key(1);time.sleep(.1)
                    after=app.state()
                    menu_count=after["menu_actions"]-before["menu_actions"]
                    if menu_count!=1 or after["actions"]!=before["actions"]:
                        raise AssertionError(f"Supplied menu selection did not deliver exactly one menu action: {menu_count}")
                    last=next((r for r in reversed(app.rows) if r.get("event")=="menu-action"),{})
                    if toolkit=="GNUstep" and last.get("name")!="Application cell menu":
                        raise AssertionError("AppKit cell menu did not take precedence over the view menu")
                    focus_restored=before["entry_focused"]==after["entry_focused"]
                    client=Accessibility(envs[toolkit]);ax_menu={}
                    try:
                        ax_popups=seat.command("popups")
                        ax_windows={w["id"] for w in seat.command("windows") if w.get("visible")}
                        ax_menu=client.named_action(app.proc.pid,"Cancel","show menu")
                        if ax_menu.get("accepted"):
                            try:wait_until(lambda:menu_surfaces(ax_popups,ax_windows),2)
                            except RuntimeError:pass
                            time.sleep(.12);seat.capture(label+"-"+phase+"-accessibility-menu")
                            popups=menu_surfaces(ax_popups,ax_windows)
                            ax_menu["surfaces"]=popups
                            if toolkit=="Qt Widgets" and popups and popups[-1] in seat.command("popups"):
                                seat.key(108);seat.key(28);time.sleep(.3)
                            elif popups:
                                p=popups[-1]
                                # Native GNUstep menus include a title row.
                                # GTK3/Qt accessibility requests can open the
                                # same shared menu, represented as a window.
                                native_menu=p not in seat.command("popups")
                                item_y=p["y"]+(3*p["height"]//4 if toolkit=="GNUstep" or native_menu else p["height"]//2)
                                seat.pointer(p["x"]+p["width"]//2,item_y)
                                time.sleep(.1)
                                seat.mouse(272);time.sleep(.3)
                            else:seat.key(108);seat.key(28);time.sleep(.3)
                            if seat.command("popups")!=ax_popups:seat.key(1);time.sleep(.1)
                            ax_after=app.state()
                            ax_menu["selected"]=ax_after["menu_actions"]==after["menu_actions"]+1
                            ax_menu["focus_restored"]=after["entry_focused"]==ax_after["entry_focused"]
                            ax_menu["button_actions"]=ax_after["actions"]-after["actions"]
                            ax_menu["closed"]=seat.command("popups")==ax_popups and not any(
                                w.get("visible") and w["id"] not in ax_windows for w in seat.command("windows"))
                    except (RuntimeError,ValueError,AssertionError) as error:ax_menu={"error":str(error)}
                    finally:
                        app.send("menu-off");time.sleep(.1)
                    no_menu=client.button(app.proc.pid,"Cancel") if ax_menu.get("available") else {}
                    absent=not any("show" in a[0].lower() and "menu" in a[0].lower() for a in no_menu.get("actions",[]))
                    qualified=focus_restored and ax_menu.get("selected") and ax_menu.get("focus_restored") and ax_menu.get("button_actions")==0 and ax_menu.get("closed") and absent
                    return {"menu_action":menu_count,"button_actions":0,"default_popups":default_popups,
                            "popups_before":popups_before,"supplied_popups":supplied_popups,
                            "screens_changed":ImageChops.difference(default,supplied).getbbox() is not None,
                            "focus_restored":focus_restored,"accessibility_menu":ax_menu,"default_show_menu_absent":absent,
                            "status":"passed" if qualified else "open","reason":"Context-menu selection, focus restoration and accessible Show Menu"}

                def tooltip():
                    app.send("tooltip-off");app.send("focus-entry");time.sleep(.15)
                    # Deliver a real leave event within the client surface.
                    # Moving over the compositor's outer resize border can
                    # leave the application's last tracking point on Cancel.
                    if toolkit=="GNUstep":
                        ex,ey,ew,eh=rect("entry")
                        outside=(ex+ew//2,ey+eh//2)
                    else:
                        window=win()
                        outside=(window["x"]+window["width"]//2,window["y"]+window["height"]-3)
                    seat.pointer(*outside);time.sleep(.35)
                    x,y,w,h=rect();prefix=label+"-"+phase+"-tooltip"
                    region=(max(0,x-100),y+h-4,w+215,50)
                    before_screen=seat.capture(prefix+"-before");baseline=seat.command("popups")
                    visible_before={w["id"] for w in seat.command("windows") if w.get("visible")}
                    app.send("tooltip-on");time.sleep(.1)
                    if not app.state()["cancel"]["tooltip"]:raise AssertionError("Tooltip setter/getter failed")
                    seat.pointer(x+w//3,y+h//2);time.sleep(.1);point();time.sleep(.85)
                    shown_screen=None;tip=[]
                    for attempt in range(3):
                        tip=[p for p in seat.command("popups") if p not in baseline]
                        if not tip:
                            tip=[dict(x=w["x"],y=w["y"],width=w["frame_width"],height=w["frame_height"])
                                 for w in seat.command("windows") if w.get("visible") and w["id"] not in visible_before]
                        shown_screen=seat.capture(prefix if attempt==0 else f"{prefix}-wait-{attempt}")
                        if tip:break
                        time.sleep(.55)
                    if tip:
                        popup=tip[-1];region=(popup["x"],popup["y"],popup["width"],popup["height"])
                    before=seat.crop(before_screen,region);shown=seat.crop(shown_screen,region)
                    app.send("tooltip-off");time.sleep(.1)
                    if app.state()["cancel"]["tooltip"]:raise AssertionError("Tooltip clear failed")
                    seat.pointer(*outside);time.sleep(.55)
                    cleared=seat.crop(seat.capture(prefix+"-cleared"),region)
                    def changed_pixels(first,second,exclude=None):
                        diff=ImageChops.difference(first,second)
                        if exclude:diff.paste((0,0,0),exclude)
                        return sum(max(p)>18 for p in diff.getdata())
                    # A tooltip can overlap the continuously pulsing default
                    # button. Check restoration of the exposed background;
                    # the independent popup lifecycle check covers its closure.
                    excluded=None
                    save=app.state()["save"]
                    if save["default"] and save["visible"]:
                        sx,sy,sw,sh=rect("save")
                        rx,ry,rw,rh=region;density=ticks/120
                        left=max(0,round(sx*density)-round(rx*density))
                        top=max(0,round(sy*density)-round(ry*density))
                        right=min(before.width,round((sx+sw)*density)-round(rx*density))
                        bottom=min(before.height,round((sy+sh)*density)-round(ry*density))
                        if left<right and top<bottom:excluded=(left,top,right,bottom)
                    visible_pixels=changed_pixels(before,shown);residual=changed_pixels(before,cleared,excluded)
                    changed=visible_pixels>=100
                    # Account for the text insertion caret underneath a
                    # dismissed tooltip. The popup itself must be gone.
                    closed=seat.command("popups")==baseline and not any(w.get("visible") and w["id"] not in visible_before for w in seat.command("windows"))
                    restored=closed and residual<=max(12,visible_pixels//20)
                    return {"set_get_clear":True,"capture":label+"-"+phase+"-tooltip.png","hover_frame_changed":changed,
                            "cleared_frame_restored":restored,"popup":tip,"changed_pixels":visible_pixels,
                            "remaining_pixels":residual,"pulsing_default_exclusion":excluded,
                            "status":"passed" if changed and restored else "open",
                            "reason":"Visible tooltip appearance and dismissal through the ordinary pointer"}

                def lifetime():
                    before=app.state()
                    app.send("hide");time.sleep(.12);hidden=app.state()
                    if hidden["cancel"]["visible"]:raise AssertionError("Button hide failed")
                    app.send("show");time.sleep(.16);shown=app.state()
                    if not shown["cancel"]["visible"] or shown["cancel"]["identity"]!=before["cancel"]["identity"]:raise AssertionError("Button remap replaced the instance")
                    if shown["actions"]!=before["actions"]:raise AssertionError("Remap invoked action")
                    # GTK and Qt can complete a remap through a later
                    # frame callback even after visible becomes true.
                    time.sleep(.25);click();change(before["actions"])
                    return {"hide_show":True,"same_identity":True,"action_after_remap":1}
                operations=(("focus_keyboard",keyboard),("programmatic",programmatic),
                            ("accessibility",accessible),("accessibility_notifications",accessibility_notifications),
                            ("default_return",default_return),("context_menu",menu),
                            ("tooltip",tooltip),("lifetime",lifetime))
                if toolkit=="GNUstep":operations+=( ("external_accessibility",accessible_atspi),
                    ("external_accessibility_notifications",lambda:accessibility_notifications(external=True)) )
                for phase,ticks in SCALES if any(wants(op) for op,_ in operations) else ():
                    seat.scale(ticks)
                    seat.keep_visible(win())
                    for operation,probe in operations:
                        if wants(operation):measure(toolkit,operation,probe,phase)
                    # Close transient menus and restore explicit fixture
                    # overrides before the next density, including failed cases.
                    app.send("menu-off");app.send("tooltip-off");app.send("show");app.send("demote")
                    time.sleep(.1)
                seat.scale(120)
                if wants("appkit_ownership"):
                    mappings=(Path('/proc')/str(app.proc.pid)/"maps").read_text().splitlines()
                    providers=sorted({line.split()[-1] for line in mappings if any(key in line for key in ("libgnustep-gui","Tiger.theme","libnextspace-native-ui","libnextspace-gtk","libnextspace-qt"))})
                    traces=(work/f"{label}-stderr.log").read_text(errors="replace")
                    draws=traces.count("NXT_TIGER button draw NSButton Cancel")
                    dispatches=traces.count("NXT_TIGER button action NSButton Cancel")
                    record(toolkit,"appkit_ownership","passed" if draws and dispatches else "open",
                           mapped_providers=providers,draw_entries=draws,action_dispatches=dispatches,
                           trace=f"{label}-stderr.log")
                if any(wants(op) for op in ("exact_installed_pixels","installed_density_pixels",
                                            "exact_installed_held_pixels","installed_held_density_pixels",
                                            "exact_installed_disabled_pixels","installed_disabled_density_pixels",
                                            "exact_installed_focused_pixels","installed_focused_density_pixels",
                                            "default_save_reference")):
                    if toolkit!="GNUstep":app.send("constrain");time.sleep(.35)
                    reference_label="native" if toolkit=="GNUstep" else label
                    app.send("demote");app.send("focus-entry");time.sleep(.2)
                    capture_save=toolkit=="GNUstep" and selected_operations is not None and wants("default_save_reference")
                    for scale_case,ticks in SCALES:
                        seat.scale(ticks);window=seat.keep_visible(win())
                        if toolkit=="GNUstep":
                            seat.wait_native_backing(win,ticks)
                            window=win()
                        seat.pointer(window["x"]+window["width"]-10,window["y"]+window["height"]-5)
                        time.sleep(.22)
                        s=app.state();window=win();bounds=seat.rect(window,s["cancel"])
                        name=reference_label+"-reference"+("" if scale_case=="100" else "-"+scale_case)
                        screen=seat.capture(name+"-screen")
                        x,y,w,h=bounds;density=ticks/120
                        edge=lambda value:math.floor(value*density+.5)
                        frame_left=window.get("frame_left",0) if window.get("server_decorated") else 0
                        frame_top=window.get("frame_top",0) if window.get("server_decorated") else 0
                        source=window.get("viewport_source",(0,0))
                        if toolkit=="GNUstep" and window.get("server_decorated"):
                            # The native renderer aligns inside its entire
                            # frame backing. The compositor crops off its
                            # decoration before rounding the output origin.
                            left=edge(window["x"]+frame_left)+edge(x-window["x"]-3)-round(source[0])
                            top=edge(window["y"]+frame_top)+edge(y-window["y"]-3)-round(source[1])
                        elif window.get("xwayland_scale120"):
                            # GTK2's native X11 widget offsets are already
                            # physical pixels inside the Xwayland buffer.
                            left=edge(window["x"]+frame_left)+s["cancel"]["x"]+edge(-3)
                            top=edge(window["y"]+frame_top)+s["cancel"]["y"]+edge(-3)
                        elif toolkit in ("GTK 4","Qt Widgets"):
                            # Texture-based adapters align the widget origin
                            # and the offscreen AppKit image's negative margin
                            # independently on the physical raster.
                            left=edge(window["x"]+frame_left)+edge(s["cancel"]["x"])+edge(-3)
                            top=edge(window["y"]+frame_top)+edge(s["cancel"]["y"])+edge(-3)
                        else:
                            left=edge(window["x"]+frame_left)+edge(s["cancel"]["x"]-3)
                            top=edge(window["y"]+frame_top)+edge(s["cancel"]["y"]-3)
                        right=left+math.ceil((w+6)*density);bottom=top+math.ceil((h+6)*density)
                        crop=screen.crop((left,top,right,bottom));crop.save(work/(name+"-crop.png"))
                        (work/(name+"-crop.rgb")).write_bytes(crop.tobytes())
                        (work/(name+"-rect.json")).write_text(json.dumps({"rect":bounds,"scale":ticks,
                            "pixel_size":crop.size,"crop_origin":[left,top],"focused":s["cancel"]["focused"],
                            "default":s["cancel"]["default"],"window":window})+"\n")
                        if capture_save:
                            save_bounds=seat.rect(window,s["save"])
                            sx,sy,sw,sh=save_bounds
                            allocation=(sx-3,sy-3,sw+6,sh+6)
                            sl,st,pw,ph=seat.native_device_rect(allocation,ticks,window)
                            def save_sample(prefix,frame=None,state=None):
                                if frame is None:frame=seat.capture(prefix+"-screen")
                                else:frame.save(work/(prefix+'-screen.png'))
                                region=frame.crop((sl,st,sl+pw,st+ph))
                                region.save(work/(prefix+"-crop.png"))
                                (work/(prefix+"-crop.rgb")).write_bytes(region.tobytes())
                                state=state or s["save"]
                                (work/(prefix+"-rect.json")).write_text(json.dumps({"rect":save_bounds,"scale":ticks,
                                    "pixel_size":region.size,"crop_origin":[sl,st],"focused":state["focused"],
                                    "default":state["default"],"window":window})+"\n")
                            for phase in range(36):
                                save_sample(f"native-save-{scale_case}-{phase:02}")
                                time.sleep(.035)
                            before=actions();point('save');seat.mouse(272,True)
                            try:
                                time.sleep(.45);save_sample('native-save-held-'+scale_case)
                            finally:
                                seat.pointer(window['x']+window['width']-10,window['y']+window['height']-5);seat.mouse(272,False)
                            time.sleep(.25);change(before,0);click('save');change(before)
                            event=next(r for r in reversed(app.rows) if r.get('event')=='action')
                            assert event['name']=='Save' and app.state()['unsaved_preserved']
                            record(toolkit,'save_pointer','passed',scale_case,accepted_clicks=1,outside_release=0)
                            app.send('focus-entry');time.sleep(.15)
                        if wants("exact_installed_held_pixels") or wants("installed_held_density_pixels"):
                            held_name=reference_label+"-held-reference"+("" if scale_case=="100" else "-"+scale_case)
                            before=actions();point();seat.mouse(272,True)
                            try:
                                # Capture the settled frame of a real pointer
                                # hold. The ordinary pointer test separately
                                # checks first-frame feedback and timing.
                                time.sleep(1.25)
                                # AppKit owns a modal mouse-tracking loop until
                                # release. Its ordinary test command cannot
                                # answer during that loop; compare the actual
                                # held framebuffer with the pinned state face.
                                held_state=s["cancel"] if toolkit=="GNUstep" else app.state()["cancel"]
                                held_screen=seat.capture(held_name+"-screen")
                                if capture_save:save_sample('native-save-paused-'+scale_case,held_screen)
                            finally:
                                seat.pointer(window["x"]+window["width"]-12,window["y"]+window["height"]-12)
                                seat.mouse(272,False)
                            time.sleep(.25);change(before,0)
                            held_crop=held_screen.crop((left,top,right,bottom))
                            held_crop.save(work/(held_name+"-crop.png"))
                            (work/(held_name+"-crop.rgb")).write_bytes(held_crop.tobytes())
                            (work/(held_name+"-rect.json")).write_text(json.dumps({"rect":bounds,"scale":ticks,
                                "pixel_size":held_crop.size,"crop_origin":[left,top],"focused":held_state["focused"],
                                "default":held_state["default"],"window":window,"state":"held"})+"\n")
                            app.send("focus-entry");time.sleep(.1)
                        if capture_save:
                            app.send('focus-entry');time.sleep(.12)
                            before=actions();point('save');popups=seat.command('popups');seat.mouse(273);time.sleep(.15)
                            assert seat.command('popups')==popups;change(before,0)
                            record(toolkit,'save_context_menu','passed',scale_case,default_menu=False)
                            app.send('disable-save');wait_until(lambda:not app.state()['save']['enabled'])
                            try:
                                click('save');change(before,0)
                                save_sample('native-save-disabled-'+scale_case,state=app.state()['save'])
                            finally:app.send('enable-save');wait_until(lambda:app.state()['save']['enabled'])
                            record(toolkit,'save_disabled','passed',scale_case,disabled_clicks=0)
                            app.send('focus-entry');time.sleep(.12)
                            try:
                                if not app.state()['full_keyboard_access']:
                                    seat.shortcut(29,65);wait_until(lambda:app.state()['full_keyboard_access'])
                                for _ in range(4):
                                    seat.key(15);time.sleep(.08)
                                    if app.state()['save']['focused']:break
                                else:raise AssertionError('Ordinary Tab did not focus Save')
                                focused_state=app.state()['save']
                                seat.pointer(window['x']+window['width']-10,window['y']+window['height']-5)
                                for index in range(36):
                                    save_sample(f'native-save-focused-pulse-{scale_case}-{index:02}',state=focused_state)
                                    time.sleep(.035)
                                before=actions();point('save');seat.mouse(272,True)
                                try:
                                    time.sleep(.45);save_sample('native-save-focused-held-'+scale_case,state=focused_state)
                                finally:
                                    seat.pointer(window['x']+window['width']-10,window['y']+window['height']-5);seat.mouse(272,False)
                                time.sleep(.2);change(before,0)
                                assert app.state()['save']['focused']
                                trace=work/f'{label}-stderr.log'
                                token='NXT_TIGER rounded Save focused-paused'
                                previous_paints=trace.read_text(errors='replace').count(token)
                                app.send('promote')
                                ordinary=wait_until(lambda:s if not (s:=app.state()['save'])['default'] else None)
                                assert ordinary['focused']
                                try:
                                    wait_until(lambda:trace.read_text(errors='replace').count(token)>previous_paints,5)
                                    # A completed native draw precedes the compositor's next
                                    # presentation. Require a stable physical state after it.
                                    prior=None
                                    for index in range(10):
                                        time.sleep(.08)
                                        frame=seat.capture('native-role-transition')
                                        current=frame.crop((sl,st,sl+pw,st+ph)).tobytes()
                                        if prior==current:
                                            save_sample('native-save-focused-paused-'+scale_case,frame,ordinary)
                                            break
                                        prior=current
                                    else:raise AssertionError('The focused ordinary face did not settle after default-role transfer')
                                finally:app.send('demote');wait_until(lambda:app.state()['save']['default'])
                                before=actions();seat.key(57);time.sleep(.4);change(before)
                                assert next(r for r in reversed(app.rows) if r.get('event')=='action')['name']=='Save'
                                seat.key(15);wait_until(lambda:not app.state()['save']['focused'])
                                unfocused=app.state()['save']
                                for index in range(12):
                                    save_sample(f'native-save-focus-lost-{scale_case}-{index:02}',state=unfocused)
                                    time.sleep(.035)
                                record(toolkit,'save_focus_keyboard','passed',scale_case,tab_focus=True,space_actions=1,ordinary_focus_loss=True)
                            finally:app.send('restore-keyboard');app.send('focus-entry');app.state()
                            client=Accessibility(envs[toolkit]);before=actions();service=client.button(app.proc.pid,'Save',True);time.sleep(.45);change(before)
                            assert service['role'] in ('push button','button') and service['accepted'] and next(r for r in reversed(app.rows) if r.get('event')=='action')['name']=='Save'
                            record(toolkit,'save_accessibility','passed',scale_case,role=service['role'],actions=1)
                            app.send('focus-entry');time.sleep(.12)
                        if wants("exact_installed_disabled_pixels") or wants("installed_disabled_density_pixels"):
                            disabled_name=reference_label+"-disabled-reference"+("" if scale_case=="100" else "-"+scale_case)
                            app.send("disable-cancel")
                            try:
                                disabled_state=wait_until(lambda:(v if not (v:=app.state())["cancel"]["enabled"] else None))
                                time.sleep(.5)
                                disabled_screen=seat.capture(disabled_name+"-screen")
                                disabled_crop=disabled_screen.crop((left,top,right,bottom))
                                disabled_crop.save(work/(disabled_name+"-crop.png"))
                                (work/(disabled_name+"-crop.rgb")).write_bytes(disabled_crop.tobytes())
                                (work/(disabled_name+"-rect.json")).write_text(json.dumps({"rect":bounds,"scale":ticks,
                                    "pixel_size":disabled_crop.size,"crop_origin":[left,top],"focused":disabled_state["cancel"]["focused"],
                                    "default":disabled_state["cancel"]["default"],"window":window,"state":"disabled"})+"\n")
                                before=actions();click();change(before,0)
                            finally:
                                app.send("enable-cancel")
                                wait_until(lambda:app.state()["cancel"]["enabled"])
                                app.send("focus-entry");time.sleep(.1)
                        if wants("exact_installed_focused_pixels") or wants("installed_focused_density_pixels"):
                            focused_name=reference_label+"-focused-reference"+("" if scale_case=="100" else "-"+scale_case)
                            initial_mode=keyboard_access() if toolkit!="GNUstep" else None
                            try:
                                app.send("focus-entry");time.sleep(.12)
                                if toolkit=="GNUstep":
                                    if not app.state()["full_keyboard_access"]:
                                        seat.shortcut(29,65)
                                        wait_until(lambda:app.state()["full_keyboard_access"])
                                else:
                                    keyboard_access("full")
                                    wait_until(lambda:app.state()["cancel"]["key_view"],3)
                                for _ in range(8):
                                    seat.key(15);time.sleep(.1)
                                    if app.state()["cancel"]["focused"]:break
                                else:raise AssertionError("Ordinary Tab did not focus the Cancel button")
                                focused_state=app.state()["cancel"]
                                time.sleep(.4)
                                focused_screen=seat.capture(focused_name+"-screen")
                                focused_crop=focused_screen.crop((left,top,right,bottom))
                                focused_crop.save(work/(focused_name+"-crop.png"))
                                (work/(focused_name+"-crop.rgb")).write_bytes(focused_crop.tobytes())
                                (work/(focused_name+"-rect.json")).write_text(json.dumps({"rect":bounds,"scale":ticks,
                                    "pixel_size":focused_crop.size,"crop_origin":[left,top],"focused":focused_state["focused"],
                                    "default":focused_state["default"],"window":window,"state":"focused"})+"\n")
                            finally:
                                if toolkit=="GNUstep":app.send("restore-keyboard")
                                else:
                                    restored=keyboard_access(initial_mode["mode"] if initial_mode["mode"] is not None else "unset")
                                    if restored!=initial_mode:raise AssertionError("Keyboard access setting not restored")
                                app.send("focus-entry");time.sleep(.1)
                    seat.scale(120)
            except Exception as exc:
                record(toolkit,"installed_fixture","failed",error=str(exc))
            finally:
                if app:app.close()
                if screen_reader is not None and initial_reader is not None:
                    screen_reader.screen_reader_enabled(initial_reader)
        theme("tiger");seat.scale(120)
        if wants("real_application"):
            if "GTK 3" in toolkits:measure("GTK 3","real_application",real_application)
            measure("GNUstep","real_application",native_application)
        save()
    finally:
        try:
            seat.scale(original_scale);theme(original_theme)
            (work/"restored.json").write_text(json.dumps({"appearance":theme(),"scale":seat.head()["scale"]})+"\n")
        except Exception as exc:
            (work/"restore-error.txt").write_text(str(exc))
        save()


def main():
    args=argparse.ArgumentParser();args.add_argument("command",choices=["compile","review"])
    args.add_argument("--work",type=Path,required=True);args.add_argument("--session",type=Path)
    args.add_argument("--toolkit",action="append",choices=TOOLKITS)
    args.add_argument("--native-application-only",action="store_true")
    args.add_argument("--operation",action="append",choices=("construction","native_backing","pointer","appearance_roundtrip",
        "focus_keyboard","programmatic","accessibility","accessibility_notifications","external_accessibility","external_accessibility_notifications","context_menu","tooltip",
        "default_return","lifetime","appkit_ownership","exact_installed_pixels","installed_density_pixels",
        "exact_installed_held_pixels","installed_held_density_pixels",
        "exact_installed_disabled_pixels","installed_disabled_density_pixels",
        "exact_installed_focused_pixels","installed_focused_density_pixels","default_save_reference","real_application"))
    a=args.parse_args();a.work.mkdir(parents=True,exist_ok=True)
    if a.command=="compile":compile_probes(a.work)
    else:review(a.session,a.work,() if a.native_application_only else a.toolkit or TOOLKITS,a.operation)

if __name__=="__main__":main()
