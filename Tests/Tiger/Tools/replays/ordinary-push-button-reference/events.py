"""Replay native hit tracking and key dispatch with stock button records."""

from collections import deque
import struct

from push_replay import PushButton, floats
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP


class Events(PushButton):
    def __init__(self, inputs):
        super().__init__(inputs)
        self.event, self.owner = self.obj("NSEvent"), self.obj("ActionOwner")
        self.moves = deque()
        self.transfer = []
        self.hit_rects = []
        self.key = ""
        self.held_wait = None
        self.kind, self.point, self.modifier = 0, (0., 0.), 0
        self.enable("NSButtonCell", "performClick:", "_shouldSetHighlightToFlag:", "highlight:withFrame:inView:",
                    "trackMouse:inRect:ofView:untilMouseUp:", "nextState", "+_finishHitTracking:",
                    "setState:", "_setNeedsStateUpdate:", "_startSound", "acceptsFirstResponder",
                    "keyEquivalentModifierMask")
        self.enable("NSCell", "trackMouse:inRect:ofView:untilMouseUp:", "_sendActionFrom:",
                    "setNextState", "nextState", "startTrackingAt:inView:", "continueTracking:at:inView:",
                    "stopTracking:at:inView:mouseIsUp:", "_setMouseDownFlags:", "+prefersTrackingUntilMouseUp",
                    "setState:", "_shouldSetHighlightToFlag:")
        for name in ("setState:", "nextState", "_shouldSetHighlightToFlag:", "trackMouse:inRect:ofView:untilMouseUp:"):
            self.methods["-", "NSActionCell", name] = self.methods["-", "NSCell", name]
        self.enable("NSButton", "performKeyEquivalent:")
        self.enable("NSWindow", "_keyboardUIActionForEvent:", "_processKeyboardUIKey:")
        self.register("-[NSEvent _matchesKeyEquivalent:modifierMask:]")
        self.methods["-", "NSButton", "performClick:"] = self.app.symbols["-[NSControl performClick:]"]
        self.functions["_sel_registerName"] = (1, lambda ptr: self.selector(self.cstring(ptr)))
        for name in ("__NSAddHandler2", "__NSRemoveHandler2", "__setjmp"):
            self.functions[name] = (1, lambda _: 0)
        self.on("NSEvent", "type", 0, lambda _: self.kind)
        self.on("NSEvent", "modifierFlags", 0, lambda _: self.modifier)
        self.on("NSEvent", "clickCount", 0, lambda _: 1)
        self.on("NSEvent", "eventNumber", 0, lambda _: 1)
        self.on("NSEvent", "locationInWindow", 0, lambda _: self.point)
        self.on("NSEvent", "_eventRelativeToWindow:", 1, lambda sender, _: sender)
        self.on("NSEvent", "characters", 0, lambda _: self.string(self.key))
        self.on("NSEvent", "charactersIgnoringModifiers", 0, lambda _: self.string(self.key))
        self.on("NSString", "characterAtIndex:", 1, lambda obj, idx: ord(self.string_value(obj)[idx]))
        self.on("NSWindow", "nextEventMatchingMask:", 1, self.next_pointer_event)
        self.on("NSApplication", "currentEvent", 0, lambda _: self.event)
        self.on("NSDate", "timeIntervalSinceReferenceDate", 0, lambda _: 0., "+")
        self.on("NSDate", "dateWithTimeIntervalSinceNow:", 2, self.date, "+")
        self.on("NSApplication", "nextEventMatchingMask:untilDate:inMode:dequeue:", 4, self.wait)
        self.on("NSButton", "convertPoint:fromView:", 3, lambda _, x, y, _view: floats((x, y)))
        self.on("NSButton", "bounds", 0, lambda _: self.bounds)
        self.on("NSButton", "class", 0, lambda _: self.classes["NSButton"])
        self.on("NSButton", "cellClass", 0, lambda _: self.classes["NSButtonCell"], "+")
        self.on("NSButtonCell", "prefersTrackingUntilMouseUp", 0, lambda _: 0, "+")
        self.on("NSButton", "isEnabled", 0, lambda _: not self.read(self.cell + 8, "B")[0] & 4)
        self.on("NSButton", "selectedCell", 0, lambda _: self.cell)
        self.on("NSButton", "nextResponder", 0, lambda _: 0)
        self.on("NSButton", "respondsToSelector:", 1,
                lambda _, sel: self.cstring(sel) in ("performClick:", "sendAction:to:"))
        self.on("NSButton", "sendAction:to:", 2, self.action)
        self.on("NSButtonCell", "action", 0, lambda _: self.selector(self.callback))
        self.on("NSButtonCell", "target", 0, lambda _: self.owner)
        self.on("NSWindow", "flushWindow", 0, lambda _: self.transfer.append(("flush",)))
        self.on("NSWindow", "_setDefaultButtonPaused:", 1, lambda _, value: setattr(self, "paused", bool(value)))
        self.on("NSButton", "drawCell:", 1, lambda _, cell: self.draw_observation(cell))
        self.on("NSButton", "setNeedsDisplayInRect:", 4, lambda _, *r: self.draw_observation(self.cell, floats(r)))
        self.on("NSButton", "setKeyboardFocusRingNeedsDisplayInRect:", 4,
                lambda _, *r: self.transfer.append(("focus-damage", self.held(), floats(r))))
        no_result = {
            "NSButton": ("displayIfNeeded", "lockFocus", "unlockFocus", "selectCell:", "isHiddenOrHasHiddenAncestor",
                         "mouseDown:", "isKindOfClass:", "_shouldPostEventNotifications"),
            "NSWindow": ("setViewsNeedDisplay:", "setViewsNeedsDisplay:", "_blockHeartBeat:",
                         "_displaySomeWindowsIfNeeded:"),
            "NSApplication": ("_displaySomeWindowsIfNeeded:",),
            "NSView": ("mouseDown:",),
            "NSButtonCell": ("_bindingAdaptor", "_shouldPostEventNotifications", "accessibilityPostNotification:",
                             "_startSound", "_setNeedsStateUpdate:"),
        }
        for owner, selectors in no_result.items():
            for selector in selectors:
                self.on(owner, selector, 0, lambda _: 0)
        dispatch = self.reserve()
        self.cpu.hook_add(UC_HOOK_CODE, self.perform_selector, begin=dispatch, end=dispatch)
        self.methods["-", "NSButton", "performSelector:withObject:"] = dispatch
        support = self.app.symbols["-[NSCell trackMouse:inRect:ofView:untilMouseUp:]"]
        self.cpu.hook_add(UC_HOOK_CODE, self.track_rect, begin=support, end=support)
        self.at("_NSAccessibilityIsAnyNotificationObserved", lambda: self.ret(0))

    def held(self):
        return bool(self.read(self.cell + 8, "B")[0] & 2)

    def import_hook(self, cpu, pc, size, context):
        name = self.imports[pc]
        if name == "_NSMouseInRect" and self.u32(cpu.reg_read(UC_X86_REG_ESP)) == 0x921994b0:
            _x, _y, *rect, flipped = self.args(7)
            self.initial_hit_rect = (floats(rect), flipped)
        if name in ("_NSMouseInRect", "_NSPointInRect", "_NSEqualPoints", "_NSDivideRect", "_NSContainsRect"):
            cpu.reg_write(UC_X86_REG_EIP, self.images["Foundation"].symbols[name])
            return
        super().import_hook(cpu, pc, size, context)

    def draw_observation(self, cell, rect=None):
        assert cell == self.cell
        self.transfer.append(("draw", self.held(), rect))

    def action(self, view, action, target):
        assert (view, target, self.cstring(action)) == (self.view, self.owner, self.callback)
        self.transfer.append(("action", self.callback, self.held()))
        return 1

    def track_rect(self, *_):
        _, _, _, x, y, w, h, view, until_up = self.args(9)
        assert view == self.view
        self.hit_rects.append((floats((x, y, w, h)), until_up))

    def next_pointer_event(self, _, _mask):
        assert self.moves, "AppKit requested a pointer event past mouse-up"
        self.kind, point = self.moves.popleft()
        self.point = tuple(map(float, point))
        return self.event

    def date(self, _, lo, hi):
        self.held_wait = struct.unpack("<d", struct.pack("<II", lo, hi))[0]
        return self.obj("NSDate")

    def wait(self, _, mask, date, _mode, dequeue):
        assert (mask, bool(date), dequeue) == (0xffffffff, True, 0)
        self.transfer.append(("wait", self.held_wait))
        return 0

    def perform_selector(self, *_):
        view, _, sel, sender = self.args(4)
        assert self.cstring(sel) == "performClick:"
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        self.write(sp + 4, "3I", view, sel, sender)
        self.cpu.reg_write(UC_X86_REG_EIP, self.methods["-", "NSButton", "performClick:"])

    def event_setup(self, callback):
        self.callback = callback
        self.transfer, self.hit_rects = [], []
        self.held_wait = None
        self.initial_hit_rect = None
        self.write(self.window + 0x20, "I", self.view if self.focus else 0)

    def pointer(self, point, moves):
        self.kind, self.point = 1, tuple(map(float, point))
        self.moves = deque(moves)
        self.call("-[NSControl mouseDown:]", self.view, 0, self.event)
        return {"track_rects": self.hit_rects, "delivery": self.transfer, "unconsumed_events": len(self.moves)}

    def press(self, key, *, modifier=0, equivalent=False):
        self.kind, self.key, self.modifier = 10, key, modifier
        self.write(self.event + 0x10, "I", modifier)
        symbol = "-[NSButton performKeyEquivalent:]" if equivalent else "-[NSWindow _processKeyboardUIKey:]"
        receiver = self.view if equivalent else self.window
        handled = self.call(symbol, receiver, 0, self.event)[0] & 0xff
        return {"handled": bool(handled), "delivery": self.transfer}
