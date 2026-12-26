"""Run the regular TextEdit close-sheet caller and the stock alert layout."""

from math import floor
from plistlib import loads
from re import findall

from original import alert_cells, archives, textedit_inputs
from push_replay import PushButton, floats, word
from inputs import Lucida
from machine import Machine
from trace import annotated
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_ESP


def font_metrics(size, text):
    font = Lucida(size)
    return font.text_advance(text), float(floor(font.ascent + .5) + floor(-font.descent + .5))


class TextEdit(Machine):
    def __init__(self, inputs):
        binary, self.local, _common = textedit_inputs()
        super().__init__({"AppKit": inputs["AppKit"], "TextEdit": binary})
        self.app = self.images["TextEdit"]
        starts = {"windowShouldClose:": 0xdd8d, "canCloseDocument": 0xd9b9, "askToSave:": 0xb6e4,
                  "didEndCloseSheet:returnCode:contextInfo:": 0xb99f}
        for selector, address in starts.items():
            self.app.symbols[f"-[Document {selector}]"] = address
        self.register(*(f"-[Document {name}]" for name in starts))
        self.document, self.window = self.obj("Document"), self.obj("NSWindow")
        self.bundle = self.obj("NSBundle")
        self.handlers.update({
            ("-", "Document", "window"): (0, lambda _: self.window),
            ("-", "NSWindow", "makeKeyAndOrderFront:"): (1, lambda *_: 0),
            ("+", "NSBundle", "mainBundle"): (0, lambda _: self.bundle),
            ("-", "NSBundle", "localizedStringForKey:value:table:"): (3, self.localized),
        })
        assert (self.app.labels[0x1e13f], self.app.labels[0x1e11c]) == ("_objc_msgSend", "_NSBeginAlertSheet")
        self.functions["_NSBeginAlertSheet"] = (10, self.record_sheet)

    def localized(self, _, key, fallback, table):
        assert not table and not self.string_value(fallback)
        value = self.string_value(key)
        return self.string(self.local.get(value, value))

    def record_sheet(self, title, first, second, third, parent, delegate, will_end, did_end, context, body):
        assert parent == self.window and delegate == self.document and not context
        self.sheet = {"strings": [self.string_value(v) for v in (title, first, second, third, body)],
                      "callbacks": [self.cstring(s) for s in (will_end, did_end)]}

    def open_confirmation(self):
        self.write(self.document + 0x18, "B", 0)
        assert self.call("-[Document windowShouldClose:]", self.document, 0, self.window)[0] == 1
        self.write(self.document + 0x18, "B", 1)
        assert self.call("-[Document windowShouldClose:]", self.document, 0, self.window)[0] == 0
        assert self.sheet["callbacks"] == ["willEndCloseSheet:returnCode:contextInfo:",
                                           "didEndCloseSheet:returnCode:contextInfo:"]
        return self.sheet


class Alert(PushButton):
    """The original AppKit routines see the archived frames and host view services."""

    def __init__(self, inputs):
        super().__init__(inputs)
        self.alert, self.content = self.obj("NSAlert"), self.obj("NSView")
        self.btns = [self.obj("NSButton") for _ in range(3)]
        self.btn_cells = [self.obj("AlertCell") for _ in self.btns]
        self.collection = self.obj("NSArray")
        self.draft_widths = {}
        self.frames = {}
        self.titles, self.equivalents, self.modifiers, self.tags, self.tints = {}, {}, {}, {}, {}
        self.events = []
        self.sheet_returns = []
        self.write(self.alert + 8, "5I", *self.btns, self.collection, self.window)
        self.write(self.alert + 0x6c, "B", 1)  # init sets the legacy layout mode.
        _binary, _local, common = textedit_inputs()
        self.at("__NXKitString", lambda: self.ret(self.string(common.get(
            self.string_value(self.args(2)[1]), self.string_value(self.args(2)[1])))))
        self.on("NSWindow", "contentView", 0, lambda _: self.content)
        self.on("NSView", "frame", 0, lambda _: self.content_frame)
        self.on("NSView", "addSubview:", 1, lambda _, view: self.events.append(("added", self.btns.index(view))))
        self.on("NSButton", "setTitle:", 1, lambda view, title: self.titles.update({view: self.string_value(title)}))
        self.on("NSButton", "setTag:", 1, lambda view, tag: self.tags.update({view: tag if tag < 2**31 else tag - 2**32}))
        self.on("NSButton", "tag", 0, lambda view: self.tags[view] & 0xffffffff)
        self.on("NSApplication", "endSheet:returnCode:", 2, self.end_sheet)
        self.on("NSButton", "setKeyEquivalent:", 1,
                lambda view, key: self.equivalents.update({view: self.string_value(key)}))
        self.on("NSButton", "setKeyEquivalentModifierMask:", 1,
                lambda view, mask: self.modifiers.update({view: mask}))
        self.on("NSButton", "cell", 0, lambda view: self.btn_cells[self.btns.index(view)])
        self.on("AlertCell", "setControlTint:", 1, lambda cell, tint: self.tints.update({cell: tint}))
        self.on("NSArray", "count", 0, lambda _: 0)
        self.on("NSAlert", "showsHelp", 0, lambda _: 0)
        self.on("NSAlert", "_showsDontWarnAgain", 0, lambda _: 0)
        self.on("NSButton", "sizeToFit", 0, lambda view: self.frames.update({
            view: (*self.frames[view][:2], *self.draft_widths[view])}))
        self.on("NSButton", "frame", 0, lambda view: self.frames[view])
        self.on("NSButton", "setFrame:", 4, lambda view, *r: self.frames.update({view: floats(r)}))
        self.on("NSButton", "setNextKeyView:", 1, lambda *_: 0)
        self.on("NSWindow", "setInitialFirstResponder:", 1, lambda *_: 0)
        self.cpu.hook_add(UC_HOOK_CODE, self.measurement_boundary, begin=0x9216c789, end=0x9216c789)
        self.cpu.hook_add(UC_HOOK_CODE, self.width_boundary, begin=0x9216c851, end=0x9216c851)

    def end_sheet(self, app, sheet, code):
        assert (app, sheet) == (self.application, self.window)
        self.sheet_returns.append(code if code < 2**31 else code - 2**32)

    def measurement_boundary(self, *_):
        assert [self.titles[b] for b in self.btns] == ["Save", "Don’t Save", "Cancel"]
        assert [self.tags[b] for b in self.btns] == [1, 0, -1]
        assert [self.equivalents[b] for b in self.btns] == ["\r", "d", "\x1b"]
        assert [self.modifiers[b] for b in self.btns] == [0, 1 << 20, 0]
        assert [self.tints.get(c, 0) for c in self.btn_cells] == [0, 7, 7]

    def width_boundary(self, *_):
        ebp = self.cpu.reg_read(UC_X86_REG_EBP)
        self.theme_widths = [self.read(ebp + addr, "f")[0] for addr in (-0x12c, -0x128, -0x124)]
        self.cpu.reg_write(UC_X86_REG_ESP, self.stack)
        self.ret()

    def run_alert(self, sheet, content_size):
        title, first, second, third, body = sheet["strings"]
        assert (first, second, third) == ("Save", "Don’t Save", "Cancel")

        cells = alert_cells()
        # Init derives these fields from the archive's first, second and third views.
        rows = [cells[label] for label in ("Yes", "No", "Cancel")]
        with_content = alert_content_width()
        (x, y, w, h), (left_x, *_), (cx, _, cw, _) = [row["frame"] for row in rows]
        self.write(self.alert + 0x28, "6f", h, x - cx - cw, left_x, 0., with_content - x - w, y)
        self.content_frame = (0., 0., *map(float, content_size))
        for view, row, visible in zip(self.btns, rows, (first, second, third)):
            # Run the actual NSButtonCell measure routine with the original
            # Lucida advance supplied at the text service.
            metrics = font_metrics(13, visible)
            self.prepare(row, title=visible, title_metrics=metrics)
            self.draft_widths[view] = floats(self.entry("NSButtonCell", "cellSizeForBounds:",
                                                       0., 0., 10000., 10000.))
            self.frames[view] = row["frame"]
            self.equivalents[view] = row["fields"]["NSKeyEquivalent"]
            self.modifiers[view] = 0
        self.call("-[NSAlert buildAlertStyle:title:formattedMsg:first:second:third:oldStyle:]",
                  self.alert, 0, 0, self.string(title), self.string(body),
                  self.string(first), self.string(second), self.string(third), 1)
        self.call("-[NSAlert placeButtons:firstWidth:secondWidth:thirdWidth:]",
                  self.alert, 0, 3, *map(word, self.theme_widths))
        # The native legacy entry stores the modal delegate at this offset.
        self.write(self.alert + 0x40, "I", self.obj("Document"))
        for sender in self.btns:
            self.call("-[NSAlert buttonPressed:]", self.alert, 0, sender)
        assert self.sheet_returns == [1, 0, -1]
        return {"sheet": sheet, "sizes_to_fit": list(self.draft_widths.values()),
                "frames": [{"title": self.titles[view], "frame": self.frames[view],
                            "equivalent": self.equivalents[view], "modifiers": self.modifiers[view],
                            "tag": self.tags[view], "control_tint": self.tints.get(cell, 0)}
                           for view, cell in zip(self.btns, self.btn_cells)],
                "theme_widths": self.theme_widths, "content_size": self.content_frame[2:],
                "return_codes": self.sheet_returns.copy()}

    def lists_actions(self, rows):
        self.sheet_returns.clear()
        owner = self.obj("NSTextRulerOptions")
        for row in rows.values():
            self.call(f"-[NSTextRulerOptions {row['action']}]", owner, 0, self.view)
        assert self.sheet_returns == [0, 1]
        return dict(zip(rows, self.sheet_returns))

    def caller_links(self):
        entry = self.app.symbols["_NSBeginAlertSheet"]
        target = self.app.symbols["__NXDoLocalRunAlertSheet"]
        assert any(self.app.direct_target(ins) == target for ins, _ in annotated(self.app, entry))
        assert self.app.bytes_at(0x9216a6d0, 8) == b"\xc7\x44\x24\x20\x01\x00\x00\x00"
        assert self.string_value(0xa207ae48) == "NSTextRulerOptions"
        links = {"_NSBeginAlertSheet": {"address": hex(entry), "legacy_sheet": hex(target)}}
        for method, selectors in (
            ("__NXDoLocalRunAlertSheet", ("buildAlertStyle:title:message:first:second:third:oldStyle:args:",)),
            ("-[NSAlert buildAlertStyle:title:message:first:second:third:oldStyle:args:]",
             ("buildAlertStyle:title:formattedMsg:first:second:third:oldStyle:",)),
            ("-[NSTextView orderFrontListPanel:]", ("sharedTextRulerOptions",
                                                  "setMarkerFormatInWindow:textList:delegate:")),
            ("-[NSTextRulerOptions loadUI]", ("loadNibNamed:owner:",)),
            ("-[NSTextRulerOptions setMarkerFormatInWindow:textList:delegate:]",
             ("loadUI", "beginSheet:modalForWindow:modalDelegate:didEndSelector:contextInfo:")),
            ("-[NSWindow _cancelKey:]", ("performKeyEquivalent:", "complete:", "cancel:")),
            ("-[NSView _setKeyboardFocusRingNeedsDisplayInRect:force:]", ("_clipViewAncestor", "setNeedsDisplayInRect:")),
        ):
            start = self.app.symbols[method]
            seen = [(ins.address, note.split(" sel ", 1)[1]) for ins, notes in annotated(self.app, start)
                    for note in notes if " sel " in note]
            for selector in selectors:
                assert any(name == selector for _, name in seen), (method, selector, seen)
            links[method] = {"address": hex(start),
                             "calls": [(hex(addr), name) for addr, name in seen if name in selectors]}
        return links


def alert_content_width():
    data = loads(archives()["alert"])["$objects"]
    content_frame = data[data[12]["NSFrame"].data]
    return float(findall(r"[-\d.]+", content_frame)[2])
