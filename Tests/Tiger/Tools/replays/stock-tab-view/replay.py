#!/usr/bin/env python3
"""Exercise original Intel NSTabView geometry, materials and services.

The original code and private resources are only loaded in the reference
workspace. The result records placements and semantic observations.
"""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
sys.path[:0] = [str(EVIDENCE / name) for name in (
    "stock-pane-tabs", "shared-general-caption", "pane-caption-proof")]
from original import CAPTIONS, Destination, OriginalPane, ORIENTATIONS, SIZES, V, I
from pane_orientations import artwork_resources, layout_inputs, hit
from machine import f32, word
from pane_keyboard import KeyboardPane, KeyEventPane

SIZE_NAMES = ("regular", "small", "mini")
TITLES = ("Keyboard", "Mouse", "Keyboard Shortcuts")
STATES = ("active", "inactive", "held", "focused", "disabled")
POINTS = (13, 11, 9)


@lru_cache(maxsize=1)
def inputs():
    fixture = layout_inputs()
    return fixture, *artwork_resources(fixture[0])


class StockPane(OriginalPane):
    def __init__(self, size, titles, global_tint=1):
        self.global_tint=global_tint
        self.case = None
        self.across = 92
        fixture, table, extras = inputs()
        CAPTIONS["en"] = tuple(titles)
        super().__init__(fixture, table, extras, "en", size, "top")
        self.case = None
        self.register(*(V.format(selector) for selector in (
            "controlTint", "setControlTint:", "minimumSize", "isOpaque",
            "acceptsFirstResponder", "_totalMinimumTabsLengthWithOverlap:",
            "setDrawsBackground:", "drawsBackground")))
        self.method("NSMutableArray", "makeObjectsPerformSelector:", 1, lambda *_: None)
        self.method("NSTabView", "setNeedsDisplay:", 1, lambda *_: None)
        self.paper_ops = []
        self.ink = None
        for name in ("controlColor", "controlBackgroundColor", "windowBackgroundColor",
                     "controlDarkShadowColor", "controlShadowColor", "blackColor"):
            color = self.obj("NSColor")
            self.colors[color] = name
            self.fixed("NSColor", name, color)
        self.functions["_CGContextGetCompositeOperation"] = (1, lambda _: 2)
        self.functions["_CGContextSetCompositeOperation"] = (2, lambda *_: None)
        self.hook("_NSRectFill", lambda *_: (self.paper_ops.append(
            ("fill", tuple(map(f32, self.args(4))), self.ink)), self.ret()))
        self.hook("_NSFrameRect", lambda *_: (self.paper_ops.append(
            ("frame", tuple(map(f32, self.args(4))), self.ink)), self.ret()))

    def hook(self,name,callback):
        if name=="__NSDefaultControlTint":
            callback=lambda *_:self.ret(self.global_tint)
        return super().hook(name,callback)

    def call(self, name, *args):
        if self.case is not None and name == V.format("_layoutTabs") and self.across != 92:
            # The original replays use 92 points across the tab rail. Keep
            # the native layout calls and substitute the actual application
            # height before they read the view bounds.
            x,y,w,_=self.bounds
            self.bounds=(x,y,w,float(self.across))
        if self.case is not None and name == I.format("_setTabState:"):
            selected, pressed, disabled, focused = self.case
            item = args[0]
            index = self.items.index(item)
            flags = self.read(item + 0x24, "B")[0]
            self.write(item + 0x24, "B", (flags | 8) if index == disabled else (flags & ~8))
            args = (*args[:2], 0 if index == selected else 2 if index == pressed else 1)
        result = super().call(name, *args)
        if self.case is not None and name == V.format("becomeFirstResponder"):
            focused = self.case[3]
            if focused is not None:
                # Original responder state uses item identity. The retained
                # keyboard replay independently verifies how arrows reach it.
                self.write(self.view + 0x8c, "I", self.items[focused])
        return result

    def capture_case(self, span, edge, tint, selected=0, pressed=None,
                     disabled=None, focused=None, active=True, truncated=True, across=92):
        self.fixed("NSWindow", "firstResponder", 0, "-")
        self.call(V.format("setTabViewType:"), self.view, 0, ORIENTATIONS[edge])
        self.call(V.format("setControlTint:"), self.view, 0, tint)
        assert self.call(V.format("controlTint"), self.view, 0)[0] == tint
        self.case = selected, pressed, disabled, focused
        self.across = across
        self.write(self.view + 0x54, "I", self.items[selected])
        state = "focused" if focused is not None else "inactive" if not active else "active"
        try:
            frame = self.capture(float(span), edge, state, truncated)
            minimum = tuple(map(f32, self.call(V.format("minimumSize"), self.view, 0)))
        finally:
            self.case = None
            self.across = 92
        if focused is not None:
            styled = [i for i,tab in enumerate(frame["tabs"])
                      if any(op[0]=="style" for op in tab["cap_and_fill"])]
            assert styled == [focused]
            frame["focus"] = [(focused,None)]
        return dict(frame, minimum=minimum)

    def tabless(self, style, background):
        self.bounds = (0., 0., 160., 92.)
        self.fixed("NSWindow", "firstResponder", 0, "-")
        # The stock item constructor installs controlColor; pane border
        # requests preserve the application's selected-page color.
        color = next(c for c,name in self.colors.items() if name=="controlColor")
        self.fixed("NSTabViewItem", "color", color, "-")
        self.call(V.format("setTabViewType:"), self.view, 0, style)
        self.call(V.format("setDrawsBackground:"), self.view, 0, background)
        self.fixed("NSWindow", "_hasActiveControls", 1, "-")
        self.boxes.clear()
        self.ordered.clear()
        self.draws.clear()
        self.paper_ops.clear()
        self.layout_only = True
        try:
            self.call(V.format("drawRect:"), self.view, 0, *map(word, self.bounds))
        finally:
            self.layout_only = False
        assert not self.ordered
        assert hit(self, 40., 20.) is None
        return {"bounds": self.bounds, "content": self.rect(V.format("contentRect"), self.view),
                "minimum": tuple(map(f32, self.call(V.format("minimumSize"), self.view, 0))),
                "opaque": self.call(V.format("isOpaque"), self.view, 0)[0],
                "box": self.boxes[:], "paper": self.paper_ops[:],
                "tabs": [], "order": [], "focus": []}


def case_specifications():
    for size in SIZE_NAMES:
        for edge in ORIENTATIONS:
            # The retained reference has every orientation with fitted and
            # constrained labels. Add selected and pressed states for Graphite,
            # a different selected index, a visible disabled tab, and focus.
            yield f"{size}-{edge}-graphite", size, TITLES, edge, 340, 6, 1, 2, None, None, True, True
            yield f"{size}-{edge}-inactive", size, TITLES, edge, 340, 1, 2, None, 1, None, False, True
            yield f"{size}-{edge}-focus", size, TITLES, edge, 340, 1, 0, None, None, 1, True, True
    for size in SIZE_NAMES:
        yield f"{size}-single", size, TITLES[:1], "top", 160, 1, 0, None, None, None, True, True
        yield f"{size}-active-disabled", size, TITLES, "top", 340, 1, 0, None, 1, None, True, True
        yield f"{size}-active-held", size, TITLES, "top", 340, 1, 0, 1, None, None, True, True
    for size in SIZE_NAMES:
        yield f"{size}-clear", size, TITLES, "top", 340, 7, 0, None, None, None, True, True
        for edge in ("left","bottom","right"):
            yield f"{size}-{edge}-clear", size, TITLES, edge, 340, 7, 1, None, None, None, True, True
    for selected in (0,1):
        yield f"regular-preferences-two-{selected}", "regular", (TITLES[0],TITLES[2]), "top", 642, 1, selected, None, None, None, True, False
    yield "regular-four-fitted", "regular", (*TITLES,"Sound"), "top", 440, 1, 3, None, None, None, True, True
    yield "regular-four-narrow", "regular", (*TITLES,"Sound"), "top", 242, 1, 0, 2, None, None, True, True
    yield "regular-graphite-focus", "regular", TITLES, "top", 340, 6, 0, None, None, 1, True, True
    yield "regular-two", "regular", ("Sound", "Connection"), "top", 200, 1, 1, None, None, None, True, True
    yield "mini-minimum-label", "mini", ("Keyb...",), "top", 120, 1, 0, None, None, None, True, True
    yield "regular-connection-prefix", "regular", ("Conn...",), "top", 140, 1, 0, None, None, None, True, True
    yield "regular-clipped", "regular", TITLES, "top", 90, 1, 0, None, None, None, True, False


def focus_case_specifications():
    for size in SIZE_NAMES:
        for edge in ORIENTATIONS:
            yield f"{size}-{edge}-selected-focus", size, edge, 0, 0, None, 1, 1
            yield f"{size}-{edge}-selected-disabled", size, edge, 0, None, 0, 1, 1
    yield "regular-top-selected-focus-middle", "regular", "top", 1, 1, None, 1, 1
    yield "regular-top-selected-focus-last", "regular", "top", 2, 2, None, 1, 1
    yield "regular-top-focus-last", "regular", "top", 0, 2, None, 1, 1
    yield "small-left-focus-first", "small", "left", 2, 0, None, 1, 1
    yield "mini-right-selected-focus-last", "mini", "right", 2, 2, None, 1, 1
    yield "regular-top-graphite-selected-focus", "regular", "top", 0, 0, None, 6, 1
    yield "regular-top-clear-selected-focus", "regular", "top", 0, 0, None, 7, 1
    yield "regular-top-graphite-appearance-selected-focus", "regular", "top", 0, 0, None, 0, 6
    yield "mini-left-clear-selected-focus", "mini", "left", 1, 1, None, 7, 1


def replay(only=None):
    panes = {}
    result = {}
    for name, size, titles, edge, span, tint, selected, pressed, disabled, focused, active, truncated in case_specifications():
        if only and name != only:
            continue
        key = size, titles
        if key not in panes:
            panes[key] = StockPane(size, titles)
        frame = panes[key].capture_case(span, edge, tint, selected, pressed, disabled, focused, active, truncated)
        result[name] = dict(frame, size=SIZE_NAMES.index(size), type=ORIENTATIONS[edge],
                            tint=tint, selected=selected, pressed=pressed, disabled=disabled,
                            focused=focused, active=active, truncated=truncated, titles=titles)
    for size in SIZE_NAMES:
        for edge in ORIENTATIONS:
            name=f"{size}-{edge}-graphite-appearance-focus"
            if only and only!=name:continue
            key=(size,TITLES,6)
            if key not in panes:panes[key]=StockPane(size,TITLES,global_tint=6)
            frame=panes[key].capture_case(340,edge,0,selected=0,focused=1)
            result[name]=dict(frame,size=SIZE_NAMES.index(size),type=ORIENTATIONS[edge],tint=0,
                focus_tint=6,selected=0,pressed=None,disabled=None,focused=1,active=True,truncated=True,titles=TITLES)
    for name,global_tint,tint in (("regular-default-blue-focus",1,0),("regular-blue-in-graphite-focus",6,1)):
        if only and only!=name:continue
        pane=StockPane("regular",TITLES,global_tint=global_tint)
        frame=pane.capture_case(340,"top",tint,selected=0,focused=1)
        result[name]=dict(frame,size=0,type=0,tint=tint,focus_tint=global_tint,selected=0,pressed=None,
            disabled=None,focused=1,active=True,truncated=True,titles=TITLES)
    if only is None or only.startswith("regular-preferences-large"):
        titles=(TITLES[0],TITLES[2]);pane=StockPane("regular",titles)
        for selected in (0,1):
            name=f"regular-preferences-large-{selected}"
            if only and only!=name:continue
            frame=pane.capture_case(642,"top",1,selected,active=True,truncated=False,across=479)
            assert frame['bounds']==(0.,0.,642.,479.)
            result[name]=dict(frame,size=0,type=0,tint=1,selected=selected,pressed=None,disabled=None,
                focused=None,active=True,truncated=False,titles=titles)
    if only is None or only.startswith("tabless"):
        pane = StockPane("regular", TITLES[:1])
        for mode in ("explicit", "default", "default-flat"):
            for style in (4, 5, 6):
                for background in (False, True):
                    if mode=="default-flat" and (style==4 or not background):continue
                    name = f"tabless-{style}-{int(background)}" if mode=="explicit" else f"tabless-{mode}-{style}-{int(background)}"
                    if only and only != name:continue
                    frame = pane.tabless(style, background)
                    result[name] = dict(frame, size=0, type=style, tint=1, selected=0, pressed=None,
                                        disabled=None, focused=None, active=True, truncated=False,
                                        titles=TITLES[:1], draws_background=background)
                    if mode!="explicit":result[name]["default_color"]=True
                    if mode=="default-flat":result[name]["flat_backing"]=True
    focus_panes={}
    for name,size,edge,selected,focused,disabled,tint,global_tint in focus_case_specifications():
        if only and only!=name:continue
        key=(size,global_tint)
        if key not in focus_panes:focus_panes[key]=StockPane(size,TITLES,global_tint)
        frame=focus_panes[key].capture_case(340,edge,tint,selected=selected,focused=focused,disabled=disabled)
        result[name]=dict(frame,size=SIZE_NAMES.index(size),type=ORIENTATIONS[edge],tint=tint,
            focus_tint=global_tint,selected=selected,pressed=None,disabled=disabled,
            focused=focused,active=True,truncated=True,titles=TITLES)
    return result


def verify_services():
    fixture, _, _ = inputs()
    app = fixture[0]["AppKit"]
    from trace import parse_image
    assert sha256(parse_image(app).data).hexdigest() == "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8"
    # Stock original keyboard and pointer services, including actual
    # Foundation delayed perform and rechecking shouldSelect.
    from pane_keyboard import (check_arrow_commands, check_disabled_and_accessible_panes,
        check_pointer_during_keyboard_delay, check_pending_switch_lifetime, check_selection_during_delay,
        check_responder_keys)
    from inputs import keyboard_pane
    _, nib = keyboard_pane()
    for check in (check_arrow_commands, check_disabled_and_accessible_panes, check_pointer_during_keyboard_delay,
                  check_pending_switch_lifetime, check_selection_during_delay, check_responder_keys):
        check(fixture[0], nib["NSFont"])
    return True


def check_empty_geometry():
    # Bounds 160×92, with the original collection genuinely empty.
    rails=((33,32,31,31),(25,26,25,25),(19,19,19,19))
    minimums=((20,36),(18,32),(16,27))
    for size,name in enumerate(SIZE_NAMES):
        pane=StockPane(name,TITLES[:1]);pane.lists[pane.u32(pane.view+0x50)].clear()
        pane.write(pane.view+0x54,"I",0);pane.bounds=(0.,0.,160.,92.)
        for style in range(7):
            pane.call(V.format("setTabViewType:"),pane.view,0,style)
            top,left,bottom,right=rails[size]
            content=((10,top,140,79-top),(left,7,150-left,72),
                (10,7,140,85-bottom),(10,7,150-right,72),
                (10,7,140,72),(1,1,158,90),(0,0,160,92))[style]
            along,across=minimums[size]
            minimum=((along,across),(across,along),(along,across),(across,along),(12,12),(2,2),(0,0))[style]
            assert pane.rect(V.format("contentRect"),pane.view)==content
            assert tuple(map(f32,pane.call(V.format("minimumSize"),pane.view,0)))==minimum


def verify():
    expected = json.loads((HERE/"cases.json").read_text())
    actual = json.loads(json.dumps(replay(), ensure_ascii=False))
    if actual != expected:
        raise RuntimeError("Original pane geometry or drawing changed")
    # Intel AppKit _controlColor requests the same role 24 pattern as the
    # stock window. The gradient color delegates to the normal window fill.
    fixture,table,extras=inputs()
    from trace import parse_image
    app=parse_image(fixture[0]["AppKit"])
    assert app.bytes_at(0x92084599,7)==bytes.fromhex("c7042418000000")
    assert table[24<<19]==(1,65534)
    assert Destination(table,extras).window[0][0]==240
    check_empty_geometry()
    assert verify_services()
    print(f"Verified {len(actual)} extended original stock pane cases, 21 empty-pane allocations, and native responder services.")
    return True


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--one")
    args=parser.parse_args()
    if args.record or args.one:
        print(json.dumps(replay(args.one), ensure_ascii=False, indent=2))
    else:
        verify()
