#!/usr/bin/env python3
"""Replay the Intel Tiger checkbox focus transition and check its saved 1× pixels."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import plistlib
import sys

# This module can also be called by the read-only Tiger task gate.
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
DRAW = EVIDENCE / "checkbox-draw-trace"
CAPTURES = EVIDENCE / "checkbox-intel-qa"
sys.path[:0] = [str(DRAW), str(EVIDENCE / "gtk4/pane-allocation/.build/pillow")]

from appkit import Button, HASHES, art, dvd_inputs, floats, switch_cells, word
from focus import Focus, RIP
from PIL import Image
from trace import c_string, parse_image
from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP


CELL = (0., 0., 97., 18.)
ARCHIVED_ORIGIN = (120., 55.)
CONTENT = (0., 0., 525., 152.)
FRAMEBUFFER_CONTENT_TOP_LEFT = (46, 540)
HALO = (163, 616, 187, 640)
CAPTION = (186, 619, 263, 637)
SAMPLES = (
    ("find-idle-off", "find-tab-all-second", "find-focus-off-after-space"),
    ("find-idle-on", "find-focus-on-fresh", "find-focus-on-after-space"),
)
BLOCKED = (
    "libRIP 0x91426548 calls CoreGraphics 0x92ad5d17 _CGColorTransformConvertColorComponents. "
    "The guest window's transform and resolved DisplayRGB profile are missing. "
    "The destination-layer blit at 0x914265c5 also needs the guest backing encoding and dispatcher state. "
    "The RGB comparison uses identity DisplayRGB and a rounded A8 opacity model."
)
CHECK_ERRORS = (AssertionError, LookupError, OSError, RuntimeError, TypeError, UcError, ValueError)


def same(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def digest(data):
    return sha256(data).hexdigest()


def xyxy(rect):
    x, y, w, h = rect
    return x, y, x + w, y + h


def contains(rect, x, y):
    x1, y1, x2, y2 = xyxy(rect)
    return x1 <= x < x2 and y1 <= y < y2


def overlap(first, second):
    a, b, c, d = xyxy(first)
    e, f, g, h = xyxy(second)
    x, y = max(a, e), max(b, f)
    return x, y, max(0, min(c, g) - x), max(0, min(d, h) - y)


def cocoa_to_framebuffer(rect):
    x, y, w, h = rect
    left, top = FRAMEBUFFER_CONTENT_TOP_LEFT
    return tuple(map(int, (left + x, top + CONTENT[3] - y - h, w, h)))


class Activation(Button):
    """Execute click, invalidation and control drawing methods across explicit view services."""

    def __init__(self, inputs, fields, value):
        super().__init__(inputs)
        self.configure(fields, state=value)
        self.content = self.obj("Content")
        self.other = self.obj("OtherResponder")
        self.event = self.obj("NSEvent")
        self.aux = self.reserve()
        self.write(self.view + 0x18, "4f", *CELL)
        self.write(self.view + 0x28, "I", self.content)
        self.write(self.view + 0x30, "I", self.window)
        self.write(self.view + 0x44, "I", self.aux)
        self.write(self.view + 0x54, "I", self.cell)
        self.write(self.window + 0x20, "I", self.other)
        self.write(self.cell + 0x20, "I", self.view)
        self.global_pointer("_NSEventTrackingRunLoopMode", self.reserve())
        self.paused = 0
        self.time = 0.
        self.dirty = []
        self.paints = []
        self.events = []
        self.bind_methods()
        self.bind_services()

    def bind(self, owner, method, symbol=None, sign="-"):
        self.methods[sign, owner, method] = self.app.symbols[symbol or f"{sign}[{owner} {method}]"]

    def bind_methods(self):
        for sel in ("performClick:", "setState:", "_setNeedsStateUpdate:", "_startSound"):
            self.bind("NSButtonCell", sel)
        self.bind("NSCell", "setState:")
        for sel in ("nextState", "setNextState"):
            self.bind("NSCell", sel, f"-[NSCell(NSCellMixedState) {sel}]")
        self.bind("NSButtonCell", "_isAnimatingDefaultCell",
                  "-[NSButtonCell(NSDefaultButtonIndicatorPrivate) _isAnimatingDefaultCell]")
        self.bind("NSButtonCell", "_finishHitTracking:",
                  "+[NSButtonCell(NSDefaultButtonIndicatorPrivate) _finishHitTracking:]", "+")
        self.bind("NSButtonCell", "_canBecomeDefaultButtonCell",
                  "-[NSButtonCell(NSButtonCellPrivate) _canBecomeDefaultButtonCell]")
        for sel in ("performClick:", "selectCell:", "drawCell:", "updateCell:", "_updateCellImage:",
                    "_shouldShowFirstResponderForCell:", "focusRingType"):
            self.bind("NSButton", sel, f"-[NSControl {sel}]")
        for sel in ("display", "displayIfNeeded", "_clipViewAncestor",
                    "setKeyboardFocusRingNeedsDisplayInRect:", "_setKeyboardFocusRingNeedsDisplayInRect:force:"):
            self.bind("NSButton", sel, f"-[NSView {sel}]")
        self.bind("NSButton", "_effectiveFocusRingType", "-[NSView(NSInternal) _effectiveFocusRingType]")
        self.bind("NSButton", "defaultFocusRingType", "+[NSControl defaultFocusRingType]", "+")
        self.bind("Content", "_focusRingVisibleRect", "-[NSView _focusRingVisibleRect]")
        for sel in ("becomeFirstResponder", "resignFirstResponder"):
            self.bind("NSButton", sel)
            self.bind("NSControl", sel)
        self.super_class[self.u32(0xa20a6244)] = "NSControl"
        for sel in ("_processKeyboardUIKey:", "_keyboardUIActionForEvent:", "makeFirstResponder:",
                    "firstResponder"):
            self.bind("NSWindow", sel)

    def tail_method(self, owner, method, callback):
        address = self.reserve()
        self.cpu.hook_add(UC_HOOK_CODE, lambda *_: callback(), begin=address, end=address)
        self.methods["-", owner, method] = address

    def tail(self, address, receiver, selector, *arguments):
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        self.write(sp + 4, f"{2 + len(arguments)}I", receiver, selector, *arguments)
        self.cpu.reg_write(UC_X86_REG_EIP, address)

    def bind_services(self):
        for function in ("__NSAddHandler2", "__NSRemoveHandler2", "__setjmp"):
            self.functions[function] = (1, lambda _: 0)
        self.functions["_sel_registerName"] = (1, self.register_selector)
        self.at("_NSAccessibilityHandleFocusChanged", lambda: self.ret(0))
        self.at("_NSAccessibilityIsAnyNotificationObserved", lambda: self.ret(0))

        for name in ("NSButton", "NSTextView", "NSClipView"):
            self.on(name, "class", 0, lambda obj: obj, "+")
        self.on("NSButton", "class", 0, lambda _: self.classes["NSButton"])
        self.on("NSButton", "cellClass", 0, lambda _: self.classes["NSButtonCell"], "+")
        self.on("NSButton", "isKindOfClass:", 1, lambda *_: 0)
        self.on("Content", "isKindOfClass:", 1, lambda *_: 0)
        self.on("NSButton", "superview", 0, lambda _: self.content)
        self.on("NSWindow", "contentView", 0, lambda _: self.content)
        self.on("NSButton", "currentEditor", 0, lambda _: 0)
        self.on("NSButton", "_findCurrentEditor", 0, lambda _: 0)
        self.on("NSButton", "canDraw", 0, lambda _: 1)
        self.on("NSButton", "opaqueAncestor", 0, lambda _: self.content)
        self.on("NSButton", "visibleRect", 0, lambda _: CELL)
        self.on("Content", "visibleRect", 0, lambda _: CONTENT)
        self.on("Content", "_propagateDirtyRectsToOpaqueAncestors", 0, lambda _: 0)
        self.on("Content", "convertRect:fromView:", 5, self.to_content)
        self.on("NSButton", "convertRect:toView:", 5, self.to_content)
        self.on("Content", "convertRect:toView:", 5, self.content_to_window)
        for name in ("_disablePosting", "_enablePosting", "_lockViewHierarchyForDrawing",
                     "_unlockViewHierarchyForDrawing", "_lockFirstResponder", "_unlockFirstResponder",
                     "_changeAllDrawersFirstResponder"):
            self.on("NSWindow", name, 0, lambda _: 0)
        self.on("NSButton", "setNeedsDisplayInRect:", 4, self.mark_dirty)
        self.on("Content", "setNeedsDisplayInRect:", 4, self.mark_dirty)
        self.tail_method("Content", "_displayRectIgnoringOpacity:isVisibleRect:rectIsVisibleRectForView:",
                         self.display_boundary)
        self.on("NSUIHeartBeat", "isHeartBeatThread", 0, lambda _: 0, "+")
        self.on("OtherResponder", "becomeFirstResponder", 0, lambda _: 1)
        self.on("OtherResponder", "resignFirstResponder", 0, lambda _: 1)

        self.on("NSEvent", "type", 0, lambda _: 10)
        self.on("NSEvent", "charactersIgnoringModifiers", 0, lambda _: self.string(" "))
        self.on("NSEvent", "modifierFlags", 0, lambda _: 0)
        self.on("NSString", "characterAtIndex:", 1, lambda obj, index: ord(self.string_value(obj)[index]))
        self.on("NSButton", "respondsToSelector:", 1, lambda _, sel: int(self.cstring(sel) == "performClick:"))
        self.tail_method("NSButton", "performSelector:withObject:", self.send_perform_selector)
        self.on("NSDate", "timeIntervalSinceReferenceDate", 0, lambda _: self.time, "+")
        self.on("NSDate", "dateWithTimeIntervalSinceNow:", 2, lambda *_: self.obj("NSDate"), "+")
        self.on("NSApplication", "nextEventMatchingMask:untilDate:inMode:dequeue:", 4, self.wait)
        self.on("NSWindow", "_setDefaultButtonPaused:", 1, self.set_paused)
        self.on("NSWindow", "_defaultButtonPaused", 0, lambda _: self.paused)
        self.on("NSWindow", "_blockHeartBeat:", 1, lambda *_: 0)
        self.on("NSWindow", "flushWindow", 0, lambda _: self.events.append("flush"))
        self.on("NSButtonCell", "_sendActionFrom:", 1, lambda *_: self.events.append("action boundary"))

    def to_content(self, receiver, x, y, w, h, other):
        same((receiver, other) in ((self.content, self.view), (self.view, self.content)), True,
             "button/content coordinate conversion")
        x, y, w, h = floats((x, y, w, h))
        return ARCHIVED_ORIGIN[0] + x, ARCHIVED_ORIGIN[1] + CELL[3] - y - h, w, h

    def content_to_window(self, _, x, y, w, h, other):
        same(other, 0, "focus style is converted to window base")
        return floats((x, y, w, h))

    def register_selector(self, pointer):
        name = self.cstring(pointer)
        self.events.append(name)
        return self.selector(name)

    def send_perform_selector(self):
        receiver, _, sel, sender = self.args(4)
        same(self.cstring(sel), "performClick:", "Space selector")
        self.tail(self.methods["-", "NSButton", "performClick:"], receiver, sel, sender)

    def wait(self, _, mask, date, mode, dequeue):
        same((mask, bool(date), dequeue), (0xffffffff, True, 0), "non-dequeuing release delay")
        self.events.append("wait")
        return 0

    def set_paused(self, _, value):
        self.paused = value
        self.events.append(["default paused", value])
        return 0

    def mark_dirty(self, receiver, *rect):
        rect = floats(rect)
        if receiver == self.view:
            rect = self.to_content(self.view, *map(word, rect), self.content)
        same(receiver in (self.view, self.content), True, "invalidation receiver")
        self.dirty.append((self.objects[receiver], rect))

    def display_boundary(self):
        receiver, _, x, y, w, h, visible, view = self.args(8)
        same((receiver, visible, view), (self.content, 0, self.view), "opaque-ancestor paint receiver")
        limit = floats((x, y, w, h))
        damage = [overlap(limit, rect) for _, rect in self.dirty]
        phase = self.read(self.cell + 8, "B")[0] & 3
        self.paints.append({"value": phase & 1, "held": bool(phase & 2),
                            "dirty": self.dirty, "display_limit": limit,
                            "background_damage": [cocoa_to_framebuffer(rect) for rect in damage]})
        same(all(r[2] > 0 and r[3] > 0 for r in damage), True, "fixture dirty rectangles")
        self.dirty = []
        self.tail(self.app.symbols["-[NSControl drawRect:]"], self.view, self.selector("drawRect:"),
                  *map(word, CELL))

    def clear_receipt(self):
        self.events, self.paints, self.ops, self.calls = [], [], [], []

    def respond(self, view):
        same(self.entry("NSWindow", "makeFirstResponder:", view)[0], 1, "responder change")

    def display(self):
        self.call("-[NSView displayIfNeeded]", self.view, self.selector("displayIfNeeded"))

    def space(self):
        same(self.entry("NSWindow", "_processKeyboardUIKey:", self.event)[0], 1, "Space dispatch")


class Ring(Focus):
    """Run Quartz style creation, RIP image/ring dispatch, and the native A8 filter."""

    def __init__(self, inputs):
        super().__init__(inputs)
        self.canvas = self.obj("RIP destination")
        self.clip = self.obj("RIP ordinary clip")
        self.bitmap = self.obj("RIP indicator image")
        self.color = self.obj("CGColor")
        self.zone = self.reserve()
        self.creation_params = self.reserve()
        self.style_class = self.reserve()
        self.draw_bounds = self.reserve()
        self.matrix = self.reserve()
        self.write(self.canvas, "I", self.vtable)
        self.write(self.style_class + 0xc, "I", self.rip.symbols["_rips_f_size"])
        self.write(self.matrix, "6f", 1., 0., 0., -1., 0., CONTENT[3])
        self.write(self.rip.symbols["_sKernelCache.24884"], "i", -1)
        for offset, fn in ((0x28, self.blit_ring), (0x30, self.blit_image),
                           (0x54, self.encoding), (0x14, self.release_layer)):
            service = self.reserve()
            self.write(self.vtable + offset, "I", service)
            self.hook_at(service, fn)
        allocator = self.reserve()
        self.write(self.zone + 8, "I", allocator)
        self.hook_at(allocator, self.style_allocate)
        self.hook_at(self.rip.symbols["_RIPZone"], lambda: self.ret(self.zone))
        self.hook_at(self.cg.symbols["_CGStyleGetTypeID"], lambda: self.ret(1))
        self.hook_at(self.cg.symbols["_page_heap_calloc"], self.calloc)
        self.functions.update({
            "__CFRuntimeCreateInstance": (4, self.cg_allocate),
            "_pthread_mutex_lock": (1, lambda _: 0),
            "_pthread_mutex_unlock": (1, lambda _: 0),
            "_CGColorRetain": (1, lambda color: color),
            "_CGColorGetPattern": (1, lambda _: 0),
            "_CGColorGetColorSpace": (1, lambda _: self.color),
            "_CGColorGetComponents": (1, lambda _: self.color),
            "_CGColorTransformConvertColorComponents": (5, self.display_rgb_identity),
            "__CG_spin_lock_try": (1, lambda _: 1),
            "__CG_spin_unlock": (1, lambda _: 0),
        })

    def hook_at(self, address, callback):
        # Let RIP call CoreGraphics through the real radius cache and blurring code.
        if address != self.rip.symbols["_RIPLayerSymmetricConvolve"]:
            super().hook_at(address, callback)

    def import_hook(self, cpu, pc, size, context):
        name = self.imports.get(pc)
        if name in {"_CGStyleGetData", "_CGStyleGetColor", "_symmetric_convolve",
                    "_symmetric_convolve_cached_radius", "_symmetric_convolve_cache_create"}:
            self.cpu.reg_write(UC_X86_REG_EIP, self.cg.symbols[name])
            return
        return super().import_hook(cpu, pc, size, context)

    def calloc(self):
        count, size = self.args(2)
        self.ret(self.reserve(count * size))

    def cg_allocate(self, allocator, type_id, extra, category):
        same((allocator, type_id, extra, category), (0, 1, 0x38, 0), "Quartz style instance allocation")
        return self.reserve(0x40)

    def style_allocate(self):
        same(self.args(3), (0, 1, 0x64), "RIP focus instance allocation")
        self.cpu.mem_write(self.style, bytes(0x64))
        self.ret(self.style)

    def encoding(self):
        same(self.args(2), (self.canvas, 1), "RIP alpha encoding request")
        self.ret(self.alpha_depth)

    def release_layer(self):
        layer, = self.args(1)
        self.released.append(layer)
        self.ret(0)

    def display_rgb_identity(self, transform, source_space, _intent, color, out):
        same((transform, source_space, color), (self.color, self.color, self.color),
             "RGB conversion boundary")
        self.cpu.mem_write(out, bytes(self.cpu.mem_read(color, 12)))
        return 1

    def create_layer(self):
        _, bounds, options, _, depth = self.args(5)
        same((options, depth), (0, self.alpha_depth), "A8 layer construction")
        rect = self.read(bounds, "4i")
        self.allocated.append(rect)
        layer, pixels = ((self.source, self.buffer) if len(self.allocated) == 1
                         else (self.destination, self.output))
        self.write(layer + 8, "4i", *rect)
        self.write(layer + 0x1c, "I", depth)
        self.write(layer + 0x24, "3I", depth, rect[2], pixels)
        self.cpu.mem_write(pixels, bytes(rect[2] * rect[3]))
        self.ret(layer)

    def get_layer_bytes(self):
        layer, flags, bounds = self.args(3)
        same((layer, flags, self.read(bounds, "4i")), (self.source, 1, self.allocated[0]),
             "threshold sees the alpha capture only")
        self.ret(self.buffer)

    def blit_image(self):
        dst, clip, bounds, image, params = self.args(5)
        same(image, self.bitmap, "indicator image object")
        op = self.read(params, "B")[0]
        opacity = self.read(params + 0x10, "f")[0]
        self.draws.append(("alpha capture" if dst == self.source else "ordinary image",
                           bool(clip), self.read(bounds, "4i"), op, opacity))
        if dst == self.source:
            same((clip, op, opacity), (0, 1, 1.), "image-to-A8 copy")
            x, y, w, h = self.allocated[0]
            ix, iy, iw, ih = self.image_rect
            self.cpu.mem_write(self.buffer, bytes(
                self.alpha[(p_y - iy) * iw + p_x - ix]
                if ix <= p_x < ix + iw and iy <= p_y < iy + ih else 0
                for p_y in range(y, y + h) for p_x in range(x, x + w)
            ))
        else:
            same((dst, clip, op, opacity), (self.canvas, self.clip, 2, 1.), "ordinary paint")
        self.ret(1)

    def blit_ring(self):
        dst, clip, bounds, mask, color, pattern, params = self.args(7)
        same((dst, clip, mask, pattern), (self.canvas, 0, self.destination, 0),
             "final halo ignores the ordinary damage clip")
        op = self.read(params, "B")[0]
        self.opacity = self.read(params + 0x10, "f")[0]
        self.draws.append(("halo", bool(clip), self.read(bounds, "4i"), op, self.opacity))
        same(op, 2, "halo source-over opcode")
        same(self.read(color + 0x10, "3f"), self.read(self.color, "3f"), "converted components")
        self.plane = bytes(self.cpu.mem_read(self.output, self.allocated[1][2] * self.allocated[1][3]))
        self.ret(1)

    def source_ring(self, alpha, image, damage, style, color, *, device_radius=2.):
        self.image_rect, self.alpha = image, alpha
        self.allocated, self.released, self.draws = [], [], []
        self.plane = None
        self.write(self.color, "4f", *color)
        self.write(self.creation_params, "3I7fi", *style)
        style_object = self.call_in(self.cg, "_CGStyleCreateFocusRingWithColor", self.creation_params, self.color)
        self.style_id = self.u32(style_object + 8)
        same(self.call_in(self.rip, "_rips_f_Create", self.style_class, style_object, self.matrix),
             self.style, "RIP focus style constructor")
        same(self.read(self.style + 8, "I")[0], 0x70f, "above mode RIP flags")
        same(self.read(self.style + 0x38, "2d"), (device_radius, .5), "device radius and threshold")
        same(self.read(self.style + 0x5c, "2I"), (0, 0), "fresh capture and no pending draw count")
        self.write(self.draw_bounds, "4i", *image)
        self.write(self.clip + 8, "4i", *damage)
        self.write(self.parameters, "I4xIIf", 2, 0, 0, 1.)
        self.write(self.parameters + 4, "I", self.color)
        hit = self.call_in(self.rip, "_rips_f_BltImage", self.style, self.canvas, self.clip,
                           self.draw_bounds, self.bitmap, self.parameters)
        same(hit, 1, "native RIP image plus halo")
        same([draw[0] for draw in self.draws], ["alpha capture", "ordinary image", "halo"],
             "native RIP blit sequence")
        same(self.read(self.style + 0x60, "I")[0], 0, "capture cleared after this draw")
        same(self.released, [self.destination, self.source], "capture and blur lifetime")
        return self.plane


def checked_archive(data):
    _wrap, (index, frame, fields) = switch_cells(data)
    same((index, frame, fields["NSContents"], fields["NSButtonFlags"], fields["NSButtonFlags2"]),
         (127, "{{120, 55}, {97, 18}}", "Ignore Case", 0x483c51ff, 2), "regular Find checkbox archive")
    same(fields["NSKeyEquivalent"], "", "checkbox key equivalent")
    objects = plistlib.loads(data)["$objects"]
    button = objects[objects[index]["NSControlView"].data]
    content = objects[button["NSSuperview"].data]
    same((objects[content["$class"].data]["$classname"], objects[content["NSFrame"].data]),
         ("NSView", "{{1, 1}, {525, 152}}"), "plain content ancestor")
    outgoing = [objects[obj["$class"].data]["$classname"] for obj in objects
                if isinstance(obj, dict) and obj.get("NSSource") == objects[index]["NSControlView"]]
    same(outgoing, ["NSNibOutletConnector"], "key-view outlet and no target/action from this checkbox")
    return fields


def trace_draws(activation):
    paints = activation.paints
    ops = iter(activation.ops)
    for paint in paints:
        next_op = next(ops)
        if next_op[0] == "save":
            focus = next(ops)
            image = next(ops)
            same(next(ops), ("restore",), "focus state restored before caption")
            same(focus[0], "focus", "focus style operation")
            same(focus[1][2:10], (2, 0.800000011920929, 2., .5, *CONTENT),
                 "focus above, radius, threshold and content clip")
            same(focus[1][10], 0, "single-image focus capture")
            same(tuple(round(c, 2) for c in focus[2]), (.49, .68, .85, 1.), "Aqua focus color")
            paint["style"], paint["color"] = focus[1:]
        else:
            image = next_op
        state = paint["value"] + 3 * paint["held"]
        same(image, ("image", (300, state), 1, (0., 18.), (0., 0., 18., 18.), 2, 1.),
             "DVD indicator, flipped origin and source-over")
        title = next(ops)
        same(title, ("title", "Ignore Case", (20., 0., 75., 17.), 0, "normal archive attributes"),
             "caption dispatch outside the ring graphics state")
        paint["frame"] = state
        paint["caption_rect"] = title[2]
    same(next(ops, None), None, "control drawing consumed")
    return paints


def activation_evidence(inputs, fields):
    full = cocoa_to_framebuffer((117, 52, 103, 24))
    indicator = cocoa_to_framebuffer((117, 52, 24, 24))
    body = cocoa_to_framebuffer((120, 55, 97, 18))
    same(xyxy(indicator), HALO, "archived frame mapped to saved halo crop")
    same(body, (166, 619, 97, 18), "archived frame mapped to saved control bounds")
    runs = {}
    for initial in (0, 1):
        machine = Activation(inputs, fields, initial)
        expect = ([(1, (indicator, body)), (3, (indicator, body)), (4, (indicator,)), (1, (body,))]
                  if initial == 0 else [(4, (body,)), (3, (indicator,)), (0, (body,))])
        machine.respond(machine.view)
        machine.display()
        fresh, = trace_draws(machine)
        same((fresh["frame"], fresh["background_damage"]), (initial, [full]), "fresh focus invalidation")
        machine.clear_receipt()
        machine.space()
        space = trace_draws(machine)
        same([(p["frame"], tuple(p["background_damage"])) for p in space], expect,
             f"Space invalidation and sprite sequence from {initial}")
        events = machine.events
        same(events, ["performClick:", ["default paused", 1], "flush", "action boundary",
                      ["default paused", 0], "wait"], "Space callback order")
        same(machine.u32(machine.window + 0x20), machine.view, "same first responder after Space")
        machine.clear_receipt()
        machine.respond(machine.other)
        machine.display()
        machine.respond(machine.view)
        machine.display()
        away, back = trace_draws(machine)
        same(("style" in away, "style" in back), (False, True), "resign and acquire")
        same([p["background_damage"] for p in (away, back)], [[full], [full]], "Tab away and back damage")
        runs[1 - initial] = {"initial": initial, "fresh": fresh, "space": space, "events": events,
                             "away_and_back": [away, back]}
    return runs


def rip_evidence(inputs, activations):
    ring = Ring(inputs)
    reference = json.loads((DRAW / "receipt.json").read_bytes())["focus"]
    styles = {v: activations[v]["space"][-1] for v in (0, 1)}
    records, masks, sprites = {}, {}, {}
    sites = Counter()
    for symbol in ("_symmetric_convolve_luts", "_symmetric_convolve_cached_radius"):
        ring.hook_at(ring.cg.symbols[symbol], lambda name=symbol: sites.update((name,)))
    for frame in (0, 1, 3, 4):
        v = frame % 3
        w, h, rgba = art(inputs["Extras2.rsrc"], 300, frame)
        same((w, h), (18, 18), "DVD sprite size")
        sprites[frame] = rgba
        alpha = rgba[3::4]
        for damage in ((117, 76, 24, 24), (120, 79, 97, 18)):
            raw = ring.source_ring(alpha, (120, 79, w, h), damage,
                                   styles[v]["style"], styles[v]["color"])
            same(ring.allocated, [(119, 78, 20, 20), (117, 76, 24, 24)], "native capture and blur bounds")
            same(ring.draws[-1][2], (117, 76, 24, 24), "destination halo bounds")
            same(ring.opacity, styles[v]["style"][3], "native opacity argument")
            mask = bytes(round(a * ring.opacity) for a in raw)
            old = next(row for row in reference if row["tint"] == 1 and row["sprite"] == [300, frame])
            same(digest(mask), old["alpha_sha256"], "RIP replay vs previous isolated mask")
            masks[frame] = mask
            records.setdefault(frame, []).append({
                "damage_device_rect": damage, "capture_and_blur": ring.allocated,
                "native_blits": ring.draws, "quartz_style_id": ring.style_id, "source_a8_sha256": digest(alpha),
                "resampled_a8_sha256": digest(raw), "modeled_opacity_a8_sha256": digest(mask),
            })
    same(masks[0], masks[3], "same off halo for held and released artwork")
    same(masks[1], masks[4], "same on halo for held and released artwork")
    same(masks[0] != masks[1], True, "resolved value-specific halo")
    # Change the explicit style rectangle while keeping the ordinary clip wide.
    # RIP keeps the source capture and limits the halo blit to this style rectangle.
    narrow_style = (*styles[1]["style"][:6], 121., 80., 14., 15., 0)
    ring.source_ring(sprites[1][3::4], (120, 79, 18, 18), (117, 76, 24, 24),
                     narrow_style, styles[1]["color"])
    style_clip_probe = ring.draws[-1][2]
    same(style_clip_probe, (121, 80, 14, 15), "separate focus-style clip")
    same([row["quartz_style_id"] for group in records.values() for row in group] + [ring.style_id],
         list(range(1, 10)), "fresh Quartz style identifier each draw")
    same(sites, Counter({"_symmetric_convolve_cached_radius": 9, "_symmetric_convolve_luts": 1}),
         "one cold kernel LUT, eight warm uses")
    return masks, sprites, {"frames": records, "kernel_calls": sites, "style_clip_probe": style_clip_probe}


def framebuffer_frames():
    frames = {}
    for log in sorted((CAPTURES / "events").glob("*.json")):
        for action in json.loads(log.read_bytes())["actions"]:
            if action["action"] == "capture":
                label, = action["args"]
                if label in frames:
                    raise ValueError(f"Duplicate Intel capture label {label}")
                frames[label] = (log.name, action["result"])
    return frames


def keyboard_capture_order():
    log = "repeat-focus-and-restore-keyboard-mode.json"
    path = CAPTURES / "events" / log
    events = json.loads(path.read_bytes())
    same(events["guest"], "gpt-usb-dvd", "native focus capture guest")
    active = [(row["action"], row["args"]) for row in events["actions"] if row["action"] != "pause"]
    same(active[:11], [
        ("key", ["tab"]), ("key", ["tab"]), ("capture", ["find-focus-on-fresh"]),
        ("key", ["spc"]), ("capture", ["find-focus-off-after-space"]),
        ("key", ["spc"]), ("capture", ["find-focus-on-after-space"]),
        ("capture", ["find-focus-on-after-space-late"]), ("key", ["shift", "tab"]), ("key", ["tab"]),
        ("capture", ["find-focus-on-after-retab"]),
    ], "independent QMP Tab, Space off/on and retab order")
    return {"file": log, "actions": active[:11]}


def framebuffer(frame_index, label):
    log, frame = frame_index[label]
    path = CAPTURES / frame["frame"]
    same(digest(path.read_bytes()), frame["png_sha256"], label + " PNG hash from QMP event")
    with Image.open(path) as png:
        same((png.mode, png.size, tuple(frame["size"])), ("RGB", (1024, 768), (1024, 768)),
             label + " framebuffer")
        same(not any(k in png.info for k in ("icc_profile", "srgb", "gamma")), True,
             label + " RGB export carries no guest transfer profile")
        return {"capture": label, "event": log, **frame}, png.copy()


def composite(matte, mask, tint):
    return tuple((b * (255 - mask) + t * mask) // 255 for b, t in zip(matte, tint))


def dvd_backing(matte, pixels):
    backing = []
    for y in range(24):
        for x in range(24):
            base = matte[y]
            if 3 <= x < 21 and 3 <= y < 21:
                i = ((y - 3) * 18 + x - 3) * 4
                r, g, b, a = pixels[i:i + 4]
                base = tuple(min(255, c + old * (255 - a) // 255) for c, old in zip((r, g, b), base))
            backing.append(base)
    return tuple(backing)


def crop(image, bounds=HALO):
    return tuple(image.crop(bounds).getdata())


def rgb_score(actual, predicted):
    bad = [max(abs(a - b) for a, b in zip(now, want)) for now, want in zip(actual, predicted)]
    return {"exact": bad.count(0), "max": max(bad), "sum_pixel_peak": sum(bad)}


def points_diff(actual, baseline):
    return {j: tuple(a - b for a, b in zip(now, previous))
            for j, (now, previous) in enumerate(zip(actual, baseline)) if now != previous}


def screen_point(j):
    return HALO[0] + j % 24, HALO[1] + j // 24


def delta_bounds(points):
    xs, ys = zip(*(screen_point(point) for point in points))
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def compare_saved(masks, sprites, activations):
    frame_index = framebuffer_frames()
    labels = (label for group in (*SAMPLES, ("find-focus-on-after-space-late", "find-focus-on-after-retab"))
              for label in group)
    frames, images = {}, {}
    for label in labels:
        frames[label], images[label] = framebuffer(frame_index, label)
    same(crop(images["find-focus-on-after-space-late"]), crop(images["find-focus-on-after-space"]),
         "stable checked Space capture")
    same(crop(images["find-focus-on-after-retab"]), crop(images["find-focus-on-fresh"]),
         "same 576 pixels after Tab away and back")
    elapsed = (frames["find-focus-on-after-space-late"]["qmp_ns"][0]
               - frames["find-focus-on-after-space"]["qmp_ns"][0]) / 10**9
    same(elapsed >= 1.3, True, "late capture interval")
    matte_box = (151, HALO[1], 162, HALO[3])
    matte_strip = crop(images[SAMPLES[0][0]], matte_box)
    matte = tuple(matte_strip[::11])
    same(matte_strip, tuple(rgb for rgb in matte for _ in range(11)), "blank 11-column Find matte")
    for label, image in images.items():
        same(crop(image, matte_box), matte_strip, label + " uses the same matte")
        same(crop(image, CAPTION), crop(images[SAMPLES[0][0]], CAPTION), label + " caption RGB")

    rows = []
    for value, (idle_label, fresh_label, space_label) in enumerate(SAMPLES):
        idle, fresh, after = (crop(images[label]) for label in (idle_label, fresh_label, space_label))
        slot = activations[value]["space"]
        held, release = slot[-2:]
        used_damage, = release["background_damage"]
        same((held["frame"], release["frame"]), (value + 3, value), "last two activation renders")
        same(contains(held["background_damage"][0], *screen_point(0))
             and contains(held["background_damage"][0], *screen_point(575)), True, "first paint clears 24×24")
        outside = tuple(not contains(used_damage, *screen_point(j)) for j in range(576))
        backed = dvd_backing(matte, sprites[value])
        same(backed, idle, idle_label + " DVD indicator over the independently sampled matte")
        same(dvd_backing(matte, sprites[held["frame"]]) == idle, False, "pressed artwork has a distinct face")
        mask, held_mask = masks[value], masks[value + 3]
        old_mask = masks[1 - value]
        tint = tuple(round(c * 255) for c in release["color"][:3])
        observed_delta = points_diff(after, fresh)
        same(set(observed_delta), {j for j, a in enumerate(mask) if a and outside[j]},
             space_label + " exact extra coverage")
        same(all(all(c <= 0 for c in delta) for delta in observed_delta.values()), True,
             space_label + " RGB direction")

        once = tuple(composite(b, a, tint) for b, a in zip(backed, mask))
        candidates = {
            "one_pass_or_damage_clipped_second_pass": once,
            "uncleared_backing_from_previous_value": tuple(
                composite(composite(b, prev, tint), a, tint) if keep else f
                for keep, b, prev, a, f in zip(outside, backed, old_mask, mask, once)),
            "final_pass_reuses_opposite_mask": tuple(
                composite(composite(b, held_a, tint), prev, tint) if keep else composite(b, prev, tint)
                for keep, b, held_a, prev in zip(outside, backed, held_mask, old_mask)),
            "unrestricted_two_pass": tuple(composite(f, a, tint) for f, a in zip(once, held_mask)),
            "source_ordered_two_pass": tuple(
                composite(composite(b, held_a, tint), a, tint) if keep else f
                for keep, b, held_a, a, f in zip(outside, backed, held_mask, mask, once)),
        }
        fresh_score = rgb_score(fresh, once)
        comparisons = {name: rgb_score(after, pixels) for name, pixels in candidates.items()}
        same(fresh_score["max"], 2, "fresh composite tolerance")
        same(comparisons["source_ordered_two_pass"]["max"], 2, "Space composite tolerance")
        same(all(score["max"] >= 20 for name, score in comparisons.items()
                 if name != "source_ordered_two_pass"), True, "alternative models rejected")
        controlled_second = tuple(composite(f, a, tint) if keep else f for keep, f, a in zip(outside, fresh, mask))
        controlled_score = rgb_score(after, controlled_second)
        same(controlled_score["max"], 1, "second pass on independently observed same-value fresh crop")
        peak_sample = max(observed_delta, key=lambda j: max(map(abs, observed_delta[j])))
        rows.append({
            "value": value, "fresh": fresh_label, "after_space": space_label,
            "exact_changed_pixels": len(observed_delta), "delta_bounds": delta_bounds(observed_delta),
            "max_native_rgb_delta": max(abs(c) for diff in observed_delta.values() for c in diff),
            "changed_rows": Counter(screen_point(j)[1] for j in observed_delta),
            "peak_pixel": {"xy": screen_point(peak_sample), "matte": backed[peak_sample],
                           "fresh": fresh[peak_sample], "space": after[peak_sample],
                           "effective_a8": mask[peak_sample]},
            "fresh_one_pass_score": fresh_score, "space_scores": comparisons,
            "second_pass_on_measured_fresh_score": controlled_score,
            "xy_and_delta_rgb": [(*screen_point(j), *delta) for j, delta in observed_delta.items()],
        })
    return {"frames": frames, "key_and_capture_order": keyboard_capture_order(),
            "later_sample_interval_seconds": elapsed, "caption_box_xyxy": CAPTION,
            "caption_pixels_equal": len(crop(images[SAMPLES[0][0]], CAPTION)),
            "matte_box_xyxy": matte_box, "matte_rows": matte, "pairs": rows}


def source_evidence(inputs):
    images = {name: parse_image(inputs[name]) for name in ("AppKit", "CoreGraphics", "HIToolbox", RIP)}
    hashes = {name: digest(image.data) for name, image in images.items()}
    same(hashes, {
        "AppKit": HASHES["AppKit"],
        "CoreGraphics": "f14e33d928b84a55306a9e03cce644905bf5043e897d24da0ac89ebdd6039bc9",
        "HIToolbox": HASHES["HIToolbox"],
        RIP: "b5b8a0ed288b8c3bab7659b1a07bbaf51ea37567ef048995f2f4e89560fd2186",
    }, "8H1619 i386 image hashes")
    app = images["AppKit"]
    keys = app.symbols["_KeyboardUIActions"]
    selectors = {}
    for j in (0, 1, 9):
        action = int.from_bytes(app.bytes_at(keys + j * 8, 4), "little")
        string = int.from_bytes(app.bytes_at(keys + j * 8 + 4, 4), "little")
        selectors[action] = c_string(app, string)
    same(selectors, {9: "selectNextKeyView:", 25: "selectPreviousKeyView:", 32: "performClick:"},
         "original key bindings")
    entries = {
        "AppKit": (
            "-[NSWindow _keyboardUIActionForEvent:]", "-[NSWindow _processKeyboardUIKey:]",
            "-[NSWindow makeFirstResponder:]", "-[NSControl performClick:]", "-[NSButtonCell performClick:]",
            "-[NSButtonCell setState:]", "-[NSButtonCell _setNeedsStateUpdate:]", "-[NSControl _updateCellImage:]",
            "-[NSControl drawCell:]", "-[NSView display]", "-[NSView displayIfNeeded]",
            "-[NSView _setKeyboardFocusRingNeedsDisplayInRect:force:]", "-[NSView _clipViewAncestor]",
            "-[NSView _propagateDirtyRectsToOpaqueAncestors]", "-[NSView _drawRect:clip:]",
            "-[NSControl drawRect:]", "-[NSButtonCell drawInteriorWithFrame:inView:]",
            "__NSSetFocusRingStyleClip", "_CompositeButtonImage", "_GetThemeImage", "__NSReadThemeImageFromRsrc",
        ),
        RIP: ("_ripc_GetRenderingState", "_ripc_RenderImage", "_rips_f_Create", "_rips_f_Growth",
              "_rips_f_BltImage", "_rips_f_DrawRing", "_rips_f_release", "_RIPLayerSymmetricConvolve",
              "_RIPLayerResample", "_sKernelCache.24884"),
        "CoreGraphics": ("_CGStyleCreateFocusRingWithColor", "_CGContextSetStyle",
                         "_CGWindowContextCreate", "_CGColorSpaceCreateDisplayRGB",
                         "_CGWindowColorTransformCreate", "_CGColorTransformConvertColorComponents",
                         "_symmetric_convolve", "_symmetric_convolve_cached_radius"),
    }
    return {
        "i386_sha256": hashes, "extras2_sha256": digest(inputs["Extras2.rsrc"]),
        "find_archive_sha256": digest(inputs["find"]), "keyboard_ui_actions": selectors,
        "symbols": {lib: {name: f"{images[lib].symbols[name]:#010x}" for name in names}
                    for lib, names in entries.items()},
    }


def check():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled for the imported DVD and RIP checks")
    inputs = dvd_inputs()
    source = source_evidence(inputs)
    activation = activation_evidence(inputs, checked_archive(inputs["find"]))
    masks, sprites, rip = rip_evidence(inputs, activation)
    return {"build": "Intel Tiger 10.4.5 8H1619", "full_acceptance": False, "open_entry": BLOCKED,
            "source": source, "appkit": activation, "rip": rip,
            "saved_frames": compare_saved(masks, sprites, activation)}


def verify() -> bool:
    """Return whether the source-path and delimited framebuffer checks pass."""
    try:
        check()
    except CHECK_ERRORS as error:
        print(f"FAIL checkbox focus transition: {error}", file=sys.stderr)
        return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the complete receipt to stdout")
    parser.add_argument("--require-exact", action="store_true", help="require original RGB output at the blit boundary")
    options = parser.parse_args()
    try:
        report = check()
    except CHECK_ERRORS as error:
        print(f"FAIL checkbox focus transition: {error}", file=sys.stderr)
        return 1
    if options.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["saved_frames"]["pairs"]:
            name = ("off", "on")[row["value"]]
            count = row["exact_changed_pixels"]
            peak = row["max_native_rgb_delta"]
            print(f"PASS Space {name}: {count} changed pixels outside the cell, max native delta {peak}")
        print("PASS native invalidation, RIP mask and clip dispatch, retab and caption comparison")
        print(f"OPEN exact RGB. {report['open_entry']}")
    return 2 if options.require_exact and not report["full_acceptance"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
