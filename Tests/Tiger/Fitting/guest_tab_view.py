"""Operate real stock NSTabView controls in the ordinary packaged desktop."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from guest_cancel import Accessibility, Probe, Seat, SCALES, environment, wait_until
from guest_slider import compile_probes
from measurements import backing_measurement, neutral_layer_capture

ACCESSIBLE="org.a11y.atspi.Accessible"
ACTION="org.a11y.atspi.Action"
SELECTION="org.a11y.atspi.Selection"
COMPONENT="org.a11y.atspi.Component"

def row_states(ax, service, path):
    words,=ax.call(ax.bus,service,path,ACCESSIBLE,"GetState")
    return {name:bool(words[bit//32]&(1<<(bit%32))) for name,bit in
            (("enabled",8),("focused",12),("selected",23),("showing",25))}

def accessible_center(seat,ax,node):
    rect,=ax.call(ax.bus,*node,COMPONENT,"GetExtents",ax.GLib.Variant("(u)",(0,)))
    x,bottom,w,h=rect
    return x+w/2,seat.head()["height"]-bottom-h/2

def preferences_overview(seat,ax,env):
    overview=seat.window("System Preferences")
    if overview:return seat.keep_visible(overview)
    current=next((window for window in seat.command("windows") if window.get("visible") and
                  window.get("app_id")=="org.nextspace.Preferences" and window.get("frame_width",0)>200),None)
    if current:
        current=seat.keep_visible(current)
        # The scale transition replaces the accessible page tree.
        # Use the ordinary toolbar location even while its names repopulate.
        seat.pointer(current["x"]+114,current["y"]+41);seat.mouse(272)
    else:
        subprocess.Popen(['/Applications/Preferences.app/Preferences'],env=env)
    return seat.keep_visible(wait_until(lambda:seat.window("System Preferences"),60))

def nodes_for(ax,pid,role):
    return {name:(service,path) for service,path,name,actual in ax.nodes(pid) if role==actual}

def mapped_runtime(pid):
    mappings=Path(f"/proc/{int(pid)}/maps")
    try:
        rows=mappings.read_text().splitlines()
    except PermissionError:
        # Preferences belongs to the session. Only the probe is our child.
        rows=subprocess.check_output(["sudo","-n","cat",str(mappings)],text=True,timeout=4).splitlines()
    paths=sorted({row.split()[-1] for row in rows
                  if "libgnustep-gui.so" in row or "Tiger.theme/Tiger" in row})
    assert any("libgnustep-gui.so" in path for path in paths)
    assert any("Tiger.theme/Tiger" in path for path in paths)
    return {path:sha256(Path(path).read_bytes()).hexdigest() for path in paths}


def tab_center(seat,window,info,index):
    x,y,w,h=info["items"][index]["rect"]
    left,top=max(0,x),max(0,y)
    right,bottom=min(info["w"],x+w),min(info["h"],y+h)
    if left>=right or top>=bottom:return None
    px,py,_,_=seat.rect(window,info)
    return px+(left+right)/2,py+(top+bottom)/2

def review(session,work):
    seat=Seat(session,work)
    env=wait_until(lambda:environment(session,"Preferences") or environment(session,"Workspace"),12)
    runtime=json.loads((session/"runtime-install.json").read_text())
    runtime["tiger_binary_sha256"]=sha256((Path(runtime["stage"])/"native-ui/Tiger.theme/Tiger").read_bytes()).hexdigest()
    recipe=json.loads((work/"recipe.json").read_text())
    cases={case["id"]:case for case in recipe["cases"]}
    scales=tuple((tag,ticks) for tag,ticks in SCALES if tag in recipe["qualification"]["scale_cases"])
    records=[];app=None;reader=None;ax=None;prior_keyboard=restored_keyboard=None

    def theme(value=None):
        reply=json.loads(subprocess.check_output([str(work/"theme")]+([value] if value else []),env=env,text=True,timeout=15))
        if value and reply.get("theme")!=value:raise RuntimeError("Cannot switch appearance")
        return reply
    def record(operation,tag,status="passed",**evidence):
        records.append(dict(toolkit="GNUstep",operation=operation,scale_case=tag,status=status,**evidence))
        (work/"installed.json").write_text(json.dumps({"checks":records,"runtime":runtime,
            "compile":json.loads((work/"compile.json").read_text())},indent=2)+"\n")
        print(tag,operation,status,flush=True)
    def enhanced(enabled):
        prior=ax.screen_reader_enabled()
        ax.screen_reader_enabled({key:enabled if key=="ScreenReaderEnabled" else True for key in prior})
        time.sleep(.18)
    def click(point,button=272):
        assert point is not None
        seat.pointer(*point);time.sleep(.035);seat.mouse(button);time.sleep(.07)
    def window(title="Pane Tabs Qualification GNUstep"):
        return wait_until(lambda:seat.window(title),12)
    def expose_inactive_pane(info):
        # The compositor can clamp the key window over the inactive tabs
        # when density changes. Keep it key, over the probe's blank rail.
        pane=window()
        target=window("Inactive pane target")
        left=pane["x"]+pane["frame_width"]-target["frame_width"]-16
        top=pane["y"]+pane["frame_height"]-target["frame_height"]-16
        seat.yes(f"move {target['id']} {left} {top}")
        def exposed():
            current=seat.window("Inactive pane target")
            if not current or not current["focused"] or window()["focused"]:return False
            x,_,width,_=seat.rect(window(),info)
            return current["x"]==left and current["y"]==top and left>x+width+3
        wait_until(exposed,6)
    def state():
        return app.state(timeout=32)
    def configure(settings,pages=False):
        spec=dict(settings,pages=pages)
        if "history" in spec:
            spec.update(selected=spec["history"]["initial"],focused=0)
        elif "committed_from" in spec:
            raise ValueError("Activation comparison requires a physical input history")
        app.send("configure "+json.dumps(spec,separators=(",",":")))
        def configured():
            r=state();pane=r["pane"]
            return r if (pane["selected"]==spec["selected"] and r["active"]==spec["active"] and
                         [item["title"] for item in pane["items"]]==spec["titles"] and
                         [pane["w"],pane["h"]]==[spec["width"],spec["height"]] and pane["focus_tint"]==spec["focus_tint"] and
                         pane["tint"]==spec["tint"]) else None
        return wait_until(configured,8)
    def focus():
        app.send("focus-entry")
        assert state()["first"]=="entry"
        seat.key(15)
        return wait_until(lambda:(r if (r:=state())["first"]=="pane" else None),5)
    def select(index):
        click(tab_center(seat,window(),state()["pane"],index))
        return wait_until(lambda:(r if (r:=state())["pane"]["selected"]==index else None),5)
    def capture(stem,ticks,info,on_frame=None):
        win=window()
        assert backing_measurement(win,ticks)["status"]=="passed",(stem,win,ticks)
        x,y,w,h=seat.rect(win,info);pad=3
        rect=(x-pad,y-pad,w+2*pad,h+2*pad)
        frame=seat.capture(stem+"-screen",on_frame=on_frame)
        backing_x=x-14
        crop,metadata=neutral_layer_capture(frame,rect,ticks,backing_x,win)
        crop.save(work/(stem+"-crop.png"));(work/(stem+"-crop.rgb")).write_bytes(crop.tobytes())
        metadata.update(window=win)
        (work/(stem+"-rect.json")).write_text(json.dumps(metadata)+"\n")
    def expected_geometry(info,ref):
        geo=ref["geometry"]
        assert info["content"]==geo["content"],(info,geo)
        if "minimum" in geo:assert info["minimum"]==geo["minimum"],(info,geo)
        if "hits" in geo:assert [item["rect"] for item in info["items"]]==geo["hits"],(info,geo)
        if "opaque" in ref:assert info["opaque"]==ref["opaque"],(info,ref)
        assert [info["w"],info["h"]]==[ref["width"],ref["height"]] and info["themed"],info
    def selected_event_kinds(row):
        return [event["kind"] for event in row["events"] if event["kind"]!="count"]

    initial=theme();initial_scale=seat.head()["scale"]
    (work/"initial.json").write_text(json.dumps({"appearance":initial,"scale":initial_scale})+"\n")
    try:
        theme("tiger");seat.scale(120)
        ax=Accessibility(env);reader=ax.screen_reader_enabled();enhanced(True)
        app=Probe(work,[str(work/"probe-native")],env,"pane-tabs")
        seat.keep_visible(window())
        prior_keyboard=state()["keyboard_mode"]
        runtime["pane_probe_mappings"]=mapped_runtime(app.proc.pid)
        app.send("full-keyboard");assert state()["full_keyboard"]
        (work/"initial.json").write_text(json.dumps({"appearance":initial,"scale":initial_scale,
            "accessibility":reader,"keyboard_mode":prior_keyboard})+"\n")
        identity=state()["pane"]["identity"]
        behavioral=cases["regular-top-fitted"]["reference"]

        def visual_case(case,tag,ticks):
            ref=case["reference"];info=configure(ref)["pane"]
            # Changing NSWindow texture creates a new surface. Its provisional
            # integer buffer does not describe the requested device backing.
            seat.wait_native_backing(window,ticks,timeout=15)
            assert info["identity"]==identity
            expected_geometry(info,ref)
            assert info["textured"]==ref.get("textured",False)
            if not ref["active"]:expose_inactive_pane(info)
            if "history" in ref:
                path=ref["history"]
                initial=focus()["pane"]
                assert initial["focus_index"]==initial["selected"]==path["initial"]
                for stroke in path["sequence"]:
                    if isinstance(stroke,int):
                        key_time=time.monotonic()
                        seat.key(stroke)
                    else:
                        info=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==stroke["selected"] else None),6)["pane"]
                info=wait_until(lambda:(r if (r:=state()["pane"])["focus_index"]==ref["focused"] and
                    r["focused"] and r["selected"]==ref["selected"] else None),6)
            elif ref["focused"]>=0:
                current=focus()["pane"]["focus_index"]
                direction=108 if ref["type"] in (1,3) else 106
                for _ in range((ref["focused"]-current)%ref["count"]):seat.key(direction)
                info=wait_until(lambda:(r if (r:=state()["pane"])["focus_index"]==ref["focused"] and
                    r["focused"] and r["selected"]==ref["selected"] else None),5)
            stem=case["id"]+"-"+tag
            pressed=ref["pressed"]
            point=tab_center(seat,window(),info,pressed) if pressed>=0 else None
            if point:
                seat.pointer(*point);time.sleep(.04);seat.mouse(272,True)
                try:
                    # A synchronous state query blocks in mouse tracking.
                    # Wait for the held item's actual native flush instead.
                    def submitted():
                        event=app.read(.1)
                        return (event and event.get("event")=="pressed-frame" and
                                event.get("item")==info["items"][pressed]["identifier"])
                    wait_until(submitted,12)
                    time.sleep(.14);capture(stem,ticks,info)
                finally:
                    x,y,w,h=seat.rect(window(),info)
                    seat.pointer(x+w/2,y+h/2);seat.mouse(272,False)
                assert state()["pane"]["selected"]==ref["selected"]
            else:
                win=window()
                seat.pointer(win["x"]+win["frame_width"]-10,win["y"]+8);time.sleep(.05)
                if "history" in ref:
                    target=ref["history"]["observed_seconds"]
                    # Compare the same physical event sequence at the
                    # original exposure. Never move the 500 ms timer.
                    if target is not None:
                        remainder=key_time+target-time.monotonic()
                        if remainder>0:time.sleep(remainder)
                    exposure=time.monotonic()-key_time
                    def observe_commit():
                        presented=time.monotonic()-key_time
                        current=state()["pane"]
                        observed.update(frame_seconds=presented,selected=current["selected"],
                                        focused=current["focus_index"])
                    observed=dict(original=target,elapsed=exposure,sequence=path["sequence"])
                    capture(stem,ticks,info,on_frame=observe_commit)
                    (work/(stem+"-input.json")).write_text(json.dumps(observed)+"\n")
                    assert (observed["selected"],observed["focused"])==(ref["selected"],ref["focused"]),observed
                else:
                    capture(stem,ticks,info)

        def empty_geometry():
            rails=((33,32,31,31),(25,26,25,25),(19,19,19,19))
            minimums=((20,36),(18,32),(16,27))
            for size,(top,left,bottom,right) in enumerate(rails):
                along,across=minimums[size]
                for style in range(7):
                    spec=dict(behavioral,width=160,height=92,type=style,size=size,selected=-1,
                              count=0,titles=[],tabs=[],focused=-1)
                    info=configure(spec)["pane"]
                    content=((10,top,140,79-top),(left,7,150-left,72),
                        (10,7,140,85-bottom),(10,7,150-right,72),
                        (10,7,140,72),(1,1,158,90),(0,0,160,92))[style]
                    minimum=((along,across),(across,along),(along,across),(across,along),(12,12),(2,2),(0,0))[style]
                    assert not info["items"] and info["selected"]==-1
                    assert info["content"]==list(content) and info["minimum"]==list(minimum),(info,style,size)

        def pointer_behavior(tag):
            info=configure(behavioral,True)["pane"];ids=[i["identity"] for i in info["items"]]
            row=select(1)
            assert selected_event_kinds(row)==["should","will","did"],row
            assert [event["selected"] for event in row["events"]]==[0,0,1],row
            before=list(row["events"])
            click(tab_center(seat,window(),row["pane"],1));assert state()["events"]==before
            record("pointer_selection",tag,first_click=True,same_tab_no_duplicate_action=True,events=before)
            row=state();info=row["pane"];p=tab_center(seat,window(),info,2)
            x,y,w,h=seat.rect(window(),info);outside=(x+w/2,y+h/2)
            seat.pointer(*p);seat.mouse(272,True)
            try:seat.pointer(*outside);time.sleep(.08);seat.capture("cancel-held-"+tag)
            finally:seat.mouse(272,False)
            assert state()["pane"]["selected"]==1 and state()["events"]==before
            seat.pointer(*p);seat.mouse(272,True)
            try:
                seat.pointer(*outside);time.sleep(.06);seat.pointer(*tab_center(seat,window(),info,0));time.sleep(.1)
                seat.capture("reentered-held-"+tag)
            finally:seat.mouse(272,False)
            row=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==0 else None),5)
            assert [i["identity"] for i in row["pane"]["items"]]==ids
            assert selected_event_kinds(row)==["should","will","did"]*2,row
            record("drag_cancel",tag,outside_preserved=True,another_tab_selected_once=True)
            app.send("disable 2");row=state();before=list(row["events"])
            click(tab_center(seat,window(),row["pane"],2));row=state()
            assert row["pane"]["selected"]==0 and row["events"]==before,row
            configure(behavioral,True);app.send("disable 0");advanced=state()
            assert advanced["pane"]["selected"]==1 and selected_event_kinds(advanced)==["should","will","did"],advanced
            configure(behavioral,True);app.send("disable 1");app.send("disable 0")
            assert state()["pane"]["selected"]==2
            configure(behavioral,True);select(2);app.send("disable 2")
            assert state()["pane"]["selected"]==2
            configure(behavioral,True);app.send("veto 1");app.send("disable 2");app.send("disable 0")
            blocked=state()
            assert blocked["pane"]["selected"]==0 and selected_event_kinds(blocked)==["should"],blocked
            record("disabled_pointer",tag,selection_preserved=True,delegate_not_called=True,
                   disabling_selected_advances=True,skips_disabled=True,no_wrap=True,veto_preserves_page=True)

        def drag_over_tabs(tag):
            row=configure(behavioral,True);info=row["pane"];source=row["drag_source"];start=len(app.rows)
            x,y,w,h=seat.rect(window(),dict(zip(("x","y","w","h"),source)))
            seat.pointer(x+w/2,y+h/2);seat.mouse(272,True)
            try:
                seat.pointer(x+w/2-10,y+h/2);time.sleep(.1)
                seat.pointer(*tab_center(seat,window(),info,2));time.sleep(.25)
                seat.capture("drag-over-third-tab-"+tag)
                seat.pointer(*tab_center(seat,window(),info,1));time.sleep(.25)
                seat.capture("drag-over-second-tab-"+tag)
            finally:seat.mouse(272,False)
            row=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),5)
            changes=[event["selected"] for event in row["events"] if event["kind"]=="did"]
            assert changes==[2,1],row
            ending=[event for event in app.rows[start:] if event.get("event")=="drag-ended"]
            assert ending and ending[-1]["operation"]==0,ending
            record("drag_hover_selection",tag,selected_pages=changes,drop_rejected=True)

        def keyboard_behavior(tag):
            enhanced(False);configure(behavioral,True);focus()
            seat.key(15)
            assert wait_until(lambda:(r if (r:=state())["first"]=="page" else None),5)
            seat.shortcut(42,15)
            assert wait_until(lambda:(r if (r:=state())["first"]=="pane" else None),5)
            seat.shortcut(42,15)
            assert wait_until(lambda:(r if (r:=state())["first"]=="entry" else None),5)
            app.send("restricted-keyboard");app.send("focus-entry");assert not state()["full_keyboard"]
            seat.key(15);assert wait_until(lambda:(r if (r:=state())["first"]=="page" else None),4)
            app.send("full-keyboard");state()
            record("key_view_traversal",tag,tab=True,shift_tab=True,text_only_skips_tabs=True)
            focus();app.send("reset-events");state()
            start=time.monotonic();seat.key(106)
            first=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==1 else None),3)
            assert first["pane"]["selected"]==0,first
            settled=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),3)
            delay=settled["events"]
            assert selected_event_kinds(settled)==["should","should","will","did"],delay
            # Read the delegate callbacks on their own monotonic clock.
            # A synchronous state query also waits for the compositor.
            elapsed=delay[1]["time"]-delay[0]["time"]
            assert .43<=elapsed<1.5,(elapsed,delay)
            record("keyboard_delay",tag,elapsed_ms=round(elapsed*1000,1),wall_ms=round((time.monotonic()-start)*1000,1),
                   callbacks=delay,first=first["pane"],settled=settled["pane"])
            app.send("reset-events");state();start=time.monotonic();seat.key(106);seat.key(57)
            row=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==2 else None),3)
            activation_seconds=time.monotonic()-start
            assert selected_event_kinds(row)==["should","should","will","did"],row
            assert row["events"][-1]["space"],(activation_seconds,row["events"])
            previous=list(row["events"]);time.sleep(.6);assert state()["events"]==previous
            record("keyboard_activation",tag,space=True,no_late_duplicate=True,
                   callbacks=previous,elapsed_ms=round(activation_seconds*1000,1))
            orientations=[]
            for edge,orthogonal,forward,backward in (("left",106,108,103),("bottom",108,106,105),("right",106,108,103)):
                ref=cases["regular-"+edge+"-fitted"]["reference"]
                configure(ref,True);focus();seat.key(orthogonal)
                row=state();assert row["pane"]["selected"]==row["pane"]["focus_index"]==0,row
                # Send the reversal as a burst. Waiting for a synchronous
                # page snapshot between keys can itself exceed the timer.
                app.send("reset-events");state()
                seat.key(forward);time.sleep(.08);seat.key(backward)
                row=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==0 and len(r["events"])>=2 else None),5)
                assert [(event["kind"],event["item"]) for event in row["events"]]==[("should","1"),("should","0")],row["events"]
                assert row["pane"]["selected"]==0,row
                time.sleep(.58);assert state()["pane"]["selected"]==0
                orientations.append(edge)
            record("orientation_keyboard",tag,edges=orientations,orthogonal_ignored=True,rapid_reversal=True)
            configure(behavioral,True);focus();seat.key(106)
            row=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==1 else None),3)
            assert row["pane"]["selected"]==0,row
            point=tab_center(seat,window(),row["pane"],2);x,y,w,h=seat.rect(window(),row["pane"])
            seat.pointer(*point);seat.mouse(272,True)
            try:
                time.sleep(.55);seat.capture("delay-held-pointer-"+tag)
                seat.pointer(x+w/2,y+h/2)
            finally:seat.mouse(272,False)
            row=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),3)
            assert selected_event_kinds(row)==["should","should","will","did"],row
            configure(behavioral,True);focus();seat.key(106)
            pending=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==1 else None),3)
            assert pending["pane"]["selected"]==0,pending
            # Use the same ordinary makeKeyAndOrderFront: transition as the
            # inactive optical fixture. Assert both sides of the focus change.
            app.send("inactive")
            wait_until(lambda:(seat.window("Inactive pane target") or {}).get("focused") and
                       not window()["focused"],8)
            row=wait_until(lambda:(r if not (r:=state())["active"] else None),5)
            assert wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),3)
            seat.capture("delay-inactive-"+tag)
            record("keyboard_delay_lifetime",tag,tracking_defers=True,inactive_selection=True)
            enhanced(True)

        def veto_and_identity(tag):
            configure(behavioral,True);app.send("veto 1");state()
            click(tab_center(seat,window(),state()["pane"],1))
            row=state();assert row["pane"]["selected"]==0 and selected_event_kinds(row)==["should"],row
            app.send("veto none");app.send("reset-events");state()
            enhanced(False);focus();seat.key(106)
            pending=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==1 else None),3)
            assert pending["pane"]["selected"]==0,pending
            app.send("veto 1");time.sleep(.65)
            assert state()["pane"]["selected"]==0
            record("delegate_veto",tag,mouse=True,delayed_recheck=True)
            app.send("veto none");app.send("reset-events");focus();seat.key(106)
            app.send("remove 1");time.sleep(.65)
            row=state();assert row["pane"]["selected"]==0 and row["pane"]["focus_index"]==0 and len(row["pane"]["items"])==2,row
            app.send("insert 1");inserted=state()
            assert len([e for e in inserted["events"] if e["kind"]=="count"])==2,inserted
            prior_target=inserted["pane"]["items"][2]["identity"]
            focus();seat.key(106);seat.key(106)
            row=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==2 else None),5)
            assert row["pane"]["selected"]==0 and row["pane"]["items"][2]["identity"]==prior_target,row
            target=row["pane"]["items"][2]["identity"]
            app.send("remove 1");settled=wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),3)
            assert settled["pane"]["items"][1]["identity"]==target
            assert len([e for e in settled["events"] if e["kind"]=="count"])==3,settled
            enhanced(True)
            row=configure(behavioral,True);previous=row["pane"]["items"][0]["identity"]
            select(1);app.send("reset-events");state();app.send("remove 1")
            removed=state();assert removed["pane"]["selected"]==0 and removed["pane"]["items"][0]["identity"]==previous
            observed=[(e["kind"],e["selected"],e["count"]) for e in removed["events"]]
            assert observed==[("should",1,3),("will",1,3),("did",0,3),("count",0,2)],observed
            row=configure(behavioral,True);previous=row["pane"]["items"][0]["identity"]
            select(1);app.send("veto 0");app.send("remove 1")
            cleared=state();assert cleared["pane"]["selected"]==-1 and not any(i["attached"] for i in cleared["pane"]["items"])
            app.send("veto none");app.send("insert 1")
            added=state();assert added["pane"]["selected"]==0 and added["pane"]["items"][0]["identity"]==previous
            record("tab_identity",tag,removed_target_cancelled=True,surviving_target_by_identity=True,
                   number_change_notifications=3,removed_selected_previous=True,callback_order=observed,
                   vetoed_replacement_cleared=True,first_item_selected_after_insertion=True)

        def page_behavior(tag):
            initial_pane=configure(behavioral,True)["pane"]
            app.send("focus-entry");focus();seat.key(15)
            assert state()["first"]=="page"
            seat.key(45);seat.key(44)
            page_zero=initial_pane["items"][0]["view_identity"]
            select(1);row=select(0)
            assert row["pane"]["items"][0]["view_identity"]==page_zero,row
            value=row["pane"]["items"][0]["value"]
            assert value and value!="Page 0",row
            app.send("resize 300 110")
            resized=state()
            assert resized["pane"]["items"][0]["view_identity"]==page_zero and resized["pane"]["items"][0]["value"]==value
            assert resized["pane"]["items"][0]["view"]==resized["pane"]["content"],resized
            image=seat.capture("page-resized-"+tag)
            # The old face and its three-point halo must yield their whole
            # allocation when shrinking, including the former right cap.
            # Sample the same backing rows outside both old and new extents.
            x,y,w,h=seat.rect(window(),initial_pane)
            right=resized["pane"]["w"]+4
            strip_width=w-resized["pane"]["w"]
            vacated=seat.crop(image,(x+right,y-4,strip_width,h+8))
            clean=seat.crop(image,(x+400,y-4,strip_width,h+8))
            assert vacated.size==clean.size and vacated.tobytes()==clean.tobytes(),(tag,x,y,w,h)
            record("page_preservation",tag,edited_value=value,identity=page_zero,resized_frame=resized["pane"]["content"])

        def context_and_accessibility(tag):
            configure(behavioral,True)
            info=state()["pane"];point=tab_center(seat,window(),info,1)
            previous=seat.command("popups");windows={w["id"] for w in seat.command("windows") if w.get("visible")}
            click(point,273);assert not seat.menu_surfaces(previous,windows)
            app.send("custom-menu");state()
            # NSMenu tracks the secondary button through release. Inspect
            # the held menu before cancelling or dragging onto its action.
            for perform in (False,True):
                seat.pointer(*point);seat.mouse(273,True)
                try:
                    visible=wait_until(lambda:seat.menu_surfaces(previous,windows),8)
                    if perform:
                        menu=visible[0]
                        # This menu has one row with a client-side shadow on both edges.
                        seat.pointer(menu["x"]+menu["width"]/2,menu["y"]+menu["height"]/2)
                        seat.capture("context-action-"+tag)
                    else:
                        seat.capture("context-menu-"+tag)
                        seat.key(1)
                finally:seat.mouse(273,False)
                wait_until(lambda:not seat.menu_surfaces(previous,windows),8)
                if not perform:assert state()["menuActions"]==0
            wait_until(lambda:(r if (r:=state())["menuActions"]==1 else None),5)
            assert state()["pane"]["selected"]==0
            record("context_menu",tag,stock_empty=True,custom_menu=True,escape=True,ordinary_action=True)
            nodes=wait_until(lambda:(n if len(n:=nodes_for(ax,app.proc.pid,"page tab"))==3 else None),8)
            group=wait_until(lambda:nodes_for(ax,app.proc.pid,"page tab list").get("Tabs"),8)
            service,path=nodes["Keyboard"]
            assert row_states(ax,service,path)["selected"],nodes
            def ax_call(node,interface,method,sig=None,values=()):
                return ax.call(ax.bus,*node,interface,method,ax.GLib.Variant(sig,values) if sig else None)
            assert ax_call(group,SELECTION,"IsChildSelected","(i)",(0,))==(True,)
            enhanced(True)
            events=[];context=ax.GLib.MainContext.default()
            def note(_connection,_sender,path,_interface,member,parameters,_user=None):
                if path==group[1] or path in {node[1] for node in nodes.values()}:
                    values=parameters.unpack();events.append((path,member,values[0],values[1]))
            listener=ax.bus.signal_subscribe(group[0],"org.a11y.atspi.Event.Object",None,None,None,
                                            ax.Gio.DBusSignalFlags.NONE,note,None)
            def observe(path,member,detail=None,value=None):
                while context.pending():context.iteration(False)
                return any(e[0]==path and e[1]==member and (detail is None or e[2]==detail) and
                           (value is None or e[3]==value) for e in events)
            native_start=len(app.rows)
            try:
                assert ax_call(nodes["Mouse"],COMPONENT,"GrabFocus")== (True,)
                focused=wait_until(lambda:(r if (r:=state())["pane"]["focus_index"]==1 else None),5)
                assert focused["pane"]["selected"]==0 and focused["pane"]["items"][1]["ax_focus"]
                assert not focused["ax_group_focused"] and focused["ax_group_focus_index"]==1
                assert focused["pane"]["items"][1]["ax_focus_settable"]
                assert wait_until(lambda:row_states(ax,*nodes["Mouse"])["focused"],4)
                assert wait_until(lambda:observe(nodes["Mouse"][1],"StateChanged","focused",1),5)
                assert ax_call(nodes["Mouse"],ACTION,"DoAction","(i)",(0,))==(True,)
                assert state()["pane"]["selected"]==1
                assert wait_until(lambda:observe(group[1],"SelectionChanged"),5)
                assert wait_until(lambda:observe(nodes["Mouse"][1],"StateChanged","selected",1),5)
                native=[r for r in app.rows[native_start:] if r.get("event")=="native-accessibility"]
                assert any(r.get("item")=="Mouse" and r.get("name")=="NSAccessibilityFocusedUIElementChangedNotification" for r in native),native
                assert any(r.get("selected")==1 and r.get("name")=="NSAccessibilityValueChangedNotification" for r in native),native
                app.send("disable 2");state()
                assert ax_call(nodes["Keyboard Shortcuts"],COMPONENT,"GrabFocus")== (True,)
                disabled=state();assert disabled["pane"]["selected"]==1 and disabled["ax_group_focus_index"]==2
                assert disabled["pane"]["items"][2]["ax_focus"] and disabled["pane"]["items"][2]["ax_focus_settable"]
                assert ax_call(nodes["Keyboard Shortcuts"],ACTION,"DoAction","(i)",(0,))==(False,)
                assert row_states(ax,*nodes["Keyboard Shortcuts"])["enabled"]
                assert ax_call(group,SELECTION,"SelectChild","(i)",(0,))==(True,)
                enhanced(False);app.send("veto 1");state()
                assert ax_call(nodes["Mouse"],COMPONENT,"GrabFocus")== (True,)
                pending=state();assert pending["pane"]["selected"]==0 and pending["ax_group_focus_index"]==1
                time.sleep(.65);assert state()["pane"]["selected"]==0
                app.send("veto none");state();started=time.monotonic()
                assert ax_call(nodes["Mouse"],COMPONENT,"GrabFocus")== (True,)
                pending=state();assert pending["pane"]["selected"]==0 and pending["ax_group_focus_index"]==1
                wait_until(lambda:state()["pane"]["selected"]==1,3);ax_delay=time.monotonic()-started
                assert .45<=ax_delay<=1.6,ax_delay
                enhanced(True)
                assert ax_call(group,SELECTION,"SelectChild","(i)",(0,))==(True,)
                final=state();assert final["pane"]["selected"]==0
            finally:ax.bus.signal_unsubscribe(listener)
            record("accessibility",tag,group_role=final["ax_role"],child_role=final["pane"]["items"][0]["ax_role"],
                selected=True,focused=True,group_focus=False,press=True,selection_interface=True,
                disabled_focus=True,disabled_press_guarded=True,delayed_focus_seconds=ax_delay,delayed_veto=True,
                native_notifications=native,atspi_notifications=events)

        def truncated_tooltip(tag):
            ref=cases["regular-top-narrow"]["reference"]
            info=configure(ref)["pane"]
            x,y,w,h=seat.rect(window(),info);outside=(x-10,y+h/2)
            seat.pointer(*outside);time.sleep(.35)
            baseline=seat.command("popups");windows={r["id"] for r in seat.command("windows") if r.get("visible")}
            tx,ty,tw,th=ref["geometry"]["labels"][0]
            seat.pointer(x+tx+tw/2,y+ty+th/2);time.sleep(.85)
            tip=wait_until(lambda:seat.menu_surfaces(baseline,windows),5)
            seat.capture("truncated-tooltip-"+tag)
            seat.pointer(*outside);wait_until(lambda:not seat.menu_surfaces(baseline,windows),5)
            seat.capture("truncated-tooltip-dismissed-"+tag)
            info=configure(behavioral)["pane"];x,y,_,h=seat.rect(window(),info)
            tx,ty,tw,th=behavioral["geometry"]["labels"][0]
            seat.pointer(x-10,y+h/2);time.sleep(.2);seat.pointer(x+tx+tw/2,y+ty+th/2);time.sleep(.9)
            assert not seat.menu_surfaces(baseline,windows)
            record("truncated_tooltips",tag,full_title=True,popup=tip,dismissed=True,fitted_title_has_no_tooltip=True)

        def theme_roundtrip(tag):
            configure(behavioral,True)
            row=select(1);pane_identity=row["pane"]["identity"];item_id=row["pane"]["items"][1]["identity"]
            assert row["pane"]["items"][1]["control_color"]
            seat.capture("theme-tiger-"+tag)
            theme("nextstep")
            legacy=wait_until(lambda:(r if not (r:=state())["pane"]["themed"] else None),8)
            assert legacy["pane"]["identity"]==pane_identity and legacy["pane"]["selected"]==1
            assert legacy["pane"]["items"][1]["window_color"]
            seat.capture("theme-nextstep-"+tag)
            legacy=state();click(tab_center(seat,window(),legacy["pane"],0))
            assert wait_until(lambda:(r if (r:=state())["pane"]["selected"]==0 else None),5)
            legacy=state();click(tab_center(seat,window(),legacy["pane"],1))
            assert wait_until(lambda:(r if (r:=state())["pane"]["selected"]==1 else None),5)
            theme("tiger")
            restored=wait_until(lambda:(r if (r:=state())["pane"]["themed"] else None),8)
            assert restored["pane"]["identity"]==pane_identity and restored["pane"]["items"][1]["identity"]==item_id
            assert restored["pane"]["content"]==row["pane"]["content"] and restored["pane"]["selected"]==1
            assert restored["pane"]["items"][1]["control_color"]
            seat.capture("theme-tiger-restored-"+tag)
            record("theme_roundtrip",tag,identity=pane_identity,selected_item=item_id,content_restored=True,default_page_color_restored=True)

        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window())
            record("native_backing",tag,**seat.wait_native_backing(window,ticks,timeout=15))
            # Enhanced accessibility intentionally disables AppKit's
            # delayed activation. Replay ordinary keyboard history with the
            # same observer mode as the reference, then restore AX services.
            enhanced(False)
            for case in cases.values():visual_case(case,tag,ticks)
            enhanced(True)
            empty_geometry()
            record("natural_geometry",tag,cases=len(cases),empty_allocations=21,pane_identity=identity)
            pointer_behavior(tag);drag_over_tabs(tag);keyboard_behavior(tag);veto_and_identity(tag);page_behavior(tag)
            context_and_accessibility(tag);truncated_tooltip(tag);theme_roundtrip(tag)
        # One fixture has finished, so continue through the actual Preferences app.
        app.send("restore-keyboard");restored_keyboard=state()["keyboard_mode"]
        assert restored_keyboard==prior_keyboard
        app.close();app=None
        real_preferences(seat,ax,work,record,scales,env)
    finally:
        if app:
            try:
                app.send("restore-keyboard");restored_keyboard=state()["keyboard_mode"]
            except (OSError,RuntimeError):pass
            app.close()
        if reader is not None and ax:ax.screen_reader_enabled(reader)
        theme(initial["theme"]);seat.scale(initial_scale)
        restored_reader=ax.screen_reader_enabled() if ax else None
        (work/"restored.json").write_text(json.dumps({"appearance":theme(),"scale":seat.head()["scale"],
            "accessibility":restored_reader,"keyboard_mode":restored_keyboard})+"\n")
        assert restored_reader==reader and restored_keyboard==prior_keyboard

def real_preferences(seat,ax,work,record,scales,env):
    def window(title):return wait_until(lambda:seat.window(title),12)
    def point(node):return accessible_center(seat,ax,node)
    def click(point):
        seat.pointer(*point);seat.mouse(272);time.sleep(.12)
    seat.scale(120)
    prefs=preferences_overview(seat,ax,env)
    # After the density round trip a terminal can cover the overview
    # icons. Click the exposed end of the empty bottom margin first.
    click((prefs["x"]+prefs["frame_width"]-22,prefs["y"]+prefs["frame_height"]-22))
    prefs=wait_until(lambda:(r if (r:=seat.window("System Preferences")) and r["focused"] else None),12)
    seat.capture("real-overview-before")
    keyboard=ax.find(prefs["pid"],"Keyboard")
    click(point(keyboard[:2]) if keyboard else (prefs["x"]+208,prefs["y"]+208))
    pane=window("Keyboard")
    try:
        for tag,ticks in scales:
            seat.scale(ticks);seat.keep_visible(window("Keyboard"));seat.wait_native_backing(lambda:window("Keyboard"),ticks,timeout=15)
            pid=window("Keyboard")["pid"]
            def visible_tabs(expected=None):
                try:
                    nodes=nodes_for(ax,pid,"page tab")
                    titles=("Keyboard","Keyboard Shortcuts")
                    if not all(name in nodes for name in titles):return None
                    selected=[name for name in titles if row_states(ax,*nodes[name])["selected"]]
                    if len(selected)==1 and (expected is None or expected==selected[0]):
                        return nodes,selected[0]
                except ax.GLib.Error:
                    # Selecting the shortcuts page replaces the AT-SPI subtree.
                    return None
            tabs,selected=wait_until(visible_tabs,45)
            other="Keyboard Shortcuts" if selected=="Keyboard" else "Keyboard"
            seat.capture("real-initial-"+tag)
            for name,step in ((other,"selected"),(other,"same-tab"),(selected,"restored")):
                click(point(tabs[name]))
                tabs,_=wait_until(lambda:visible_tabs(name),60)
                seat.capture("real-"+step+"-"+tag)
            record("real_application",tag,application="System Preferences — Keyboard",selected=other,restored=selected,
                   runtime=mapped_runtime(pid))
    finally:
        if seat.window("Keyboard"):preferences_overview(seat,ax,env)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("command",choices=("compile","review"))
    parser.add_argument("--work",type=Path,required=True);parser.add_argument("--session",type=Path)
    parser.add_argument("--toolkit",action="append");parser.add_argument("--operation",action="append")
    args=parser.parse_args()
    if args.command=="compile":compile_probes(args.work,"tab-view-native.m")
    else:review(args.session,args.work)

if __name__=="__main__":main()
