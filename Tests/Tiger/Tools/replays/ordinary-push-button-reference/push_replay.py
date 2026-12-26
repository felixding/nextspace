"""Replay the DVD's i386 NSButton drawing and decoding instructions."""

from original import alert_cells, lists_cells, dvd_inputs
from appkit import Button, floats, f32, word
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDX


class PushButton(Button):
    def __init__(self, inputs):
        super().__init__(inputs)
        # The Mach-O super record holds the class at which dispatch starts.
        self.super_class = self.class_names
        self.enable("NSButtonCell", "_isAnimatingDefaultCell", "_wantsHeartBeat", "_hasDefaultButtonIndicator",
                    "mouseEntered:", "mouseExited:", "setKeyEquivalentFont:")
        self.enable("NSCell", "isHighlighted", "isBordered", "setEnabled:", "alignment", "isScrollable",
                    "_contents", "_setContents:", "setTitle:", "title", "lineBreakMode", "_lineBreakMode")
        self.methods["-", "NSActionCell", "setFont:"] = self.methods["-", "NSCell", "setFont:"]
        self.enable("NSButtonCell", "_fillBackground:withAlternateColor:")
        self.enable("NSWindow", "defaultButtonCell", "_verifyDefaultButtonCell:")
        self.enable("NSButton", "isFlipped")
        for selector in ("drawRect:", "_shouldShowFirstResponderForCell:"):
            self.methods["-", "NSButton", selector] = self.app.symbols[f"-[NSControl {selector}]"]
        self.write(self.view + 0x30, "I", self.window)
        self.write(self.view + 0x54, "I", self.cell)
        self.other_cell = self.obj("NSButtonCell")
        self.patterns = {}
        self.pattern_space = self.string("NSPatternColorSpace")
        pointer = self.reserve(4)
        self.write(pointer, "I", self.pattern_space)
        self.global_pointer("_NSPatternColorSpace", pointer)
        self.functions["_NSCreateMapTable"] = (0, self.create_map)
        self.functions["_objc_assign_strongCast"] = (2, self.assign_global)
        self.functions["_NSSelectorFromString"] = (1, lambda value: self.selector(self.string_value(value)) if value else 0)
        self.on("NSColor", "colorWithPatternImage:", 1, self.pattern, "+")
        self.on("NSColor", "patternImage", 0, lambda pattern: self.patterns[pattern])
        self.on("NSColor", "colorSpaceName", 0, lambda _: self.pattern_space)
        self.on("*", "class", 0, lambda obj: obj, "+")
        self.on("NSGraphicsContext", "currentContextDrawingToScreen", 0, lambda _: 1, "+")
        for name in ("controlColor", "whiteColor"):
            color = self.obj(name)
            self.on("NSColor", name, 0, lambda _, value=color: value, "+")
            self.on(name, "set", 0, lambda obj: self.ops.append(("set-color", self.objects[obj])))
        self.on("*", "isKindOfClass:", 1, lambda obj, cls: self.objects.get(obj) == self.class_names.get(cls))
        self.on("NSButton", "currentEditor", 0, lambda _: 0)
        self.on("NSButton", "_findCurrentEditor", 0, lambda _: 0)
        self.on("NSButton", "updateCellInside:", 1, lambda *_: self.ops.append(("invalidate-interior",)))
        self.on("NSWindow", "firstResponder", 0, lambda _: self.view if self.focus else 0)
        self.on("NSWindow", "isMainWindow", 0, lambda _: int(self.main))
        self.on("NSWindow", "_defaultButtonPaused", 0, lambda _: int(self.paused))
        self.on("NSUIHeartBeat", "isHeartBeatThread", 0, lambda _: 0, "+")
        self.on("NSButtonCell", "_shouldAnimate", 0, lambda _: 1)
        self.on("NSButtonCell", "setKeyEquivalentFont:", 1, lambda *_: 0)
        self.on("NSKeyedUnarchiver", "allowsKeyedCoding", 0, lambda _: self.versions is None)
        self.on("NSKeyedUnarchiver", "versionForClassName:", 1,
                lambda _, name: self.versions[self.string_value(name)])
        self.on("NSKeyedUnarchiver", "decodeValuesOfObjCTypes:", 1, self.decode_types)
        self.on("NSKeyedUnarchiver", "decodeObject", 0, lambda _: self.pop_value("@"))
        self.on("NSFont", "isEqual:", 1, lambda obj, other: int(obj == other))
        self.at("__NSTileImageWithOperation", self.record_tile)
        self.at("_NSRectFill", lambda: self.ret(self.ops.append(("fill", floats(self.args(4))))))
        self.hook("__NSDrawMacintoshStyleBezel", self.record_bezel)
        self.hook("_GetThemeImage", self.record_lookup)

    def pattern(self, _, image):
        obj = self.obj("NSColor")
        self.patterns[obj] = image
        return obj

    def record_bezel(self, *_):
        x, y, w, h, view, cell, style, tint, state, held, disabled, background, focus = self.args(13)
        assert view == self.view and cell == self.cell and not background
        self.bezel_calls.append((floats((x, y, w, h)), style, tint, state, held, disabled, focus))

    def record_lookup(self, cpu, *_):
        self.keys.append((cpu.reg_read(UC_X86_REG_EAX), cpu.reg_read(UC_X86_REG_EDX)))

    def record_tile(self):
        x, y, w, h, pattern, flipped, px, py, op, alpha = self.args(10)
        ref = self.image_refs[self.patterns.get(pattern, pattern)][:2]
        self.ops.append(("tile", ref, flipped, floats((x, y, w, h)), floats((px, py)), op, f32(alpha)))
        self.ret()

    def pop_value(self, encoding):
        stored, value = self.records.pop(0)
        assert stored.lower() == encoding.lower(), (stored, encoding)
        if isinstance(value, tuple):
            kind, item = value
            if kind == "view":
                return self.view
            if kind == "string":
                return self.string(item)
            assert kind == "font"
            return self.decode_object(item)
        return value or 0

    def decode_types(self, _, types):
        encodings = self.cstring(types)
        for encoding, address in zip(encodings, self.args(len(encodings), 3)):
            value = self.pop_value(encoding)
            formats = {"s": "H", "c": "B"}
            self.write(address, formats.get(encoding, "I"), value & 0xffffffff)

    def prepare(self, row, *, width=None, height=None, tint=1, key=True, main=False, active_appearance=False,
                modal=False, paused=False, enabled=True, held=False, focus=False, default=False, pulse=.4,
                title=None, focus_clip=None, title_metrics=None, cell_tint=0, key_equivalent=None):
        self.fields = row.get("fields", {}).copy()
        self.fields["NSControlView"] = self.view
        self.records = [(encoding, value) for encodings, values in row.get("records", ())
                        for encoding, value in zip(encodings, values)]
        self.versions = row.get("versions")
        self.cpu.mem_write(self.cell, bytes(256))
        self.active, self.main, self.tint, self.flipped = key, main, tint, True
        self.window_style, self.key_appearance, self.modal = 1, active_appearance, modal
        self.focus, self.paused = focus, paused
        self.focus_clip = focus_clip
        self.clip_view = self.obj("NSClipView") if focus_clip else 0
        title = title or self.fields.get("NSContents") or row["records"][1][1][0][1]
        w, h = row["frame"][2:]
        self.bounds = (0., 0., float(w if width is None else width), float(h if height is None else height))
        self.write(self.view + 0x18, "4f", *self.bounds)
        self.write(self.window + 0x78, "I", self.cell if default else self.other_cell)
        self.write(self.app.symbols["_gDefaultControlTint"], "I", 0)
        self.write(self.app.symbols["_gDefaultButtonValue"], "f", pulse)
        self.reset_recording()
        assert self.entry("NSButtonCell", "initWithCoder:", self.coder)[0] == self.cell
        assert not self.records
        self.font_record = self.fields.get("NSSupport") or row["font"]
        self.attributes[self.attrib] = self.string(title)
        self.attributes[self.alt_attrib] = self.string("")
        size = self.font_record["NSSize"]
        self.title_width, self.title_height = title_metrics or (min(45., 6. * len(title)), 16. if size == 13 else 13.)
        self.call("-[NSCell setEnabled:]", self.cell, self.selector("setEnabled:"), int(enabled))
        self.call("-[NSCell setHighlighted:]", self.cell, self.selector("setHighlighted:"), int(held))
        if cell_tint:
            self.call("-[NSCell setControlTint:]", self.cell, self.selector("setControlTint:"), cell_tint)
        if key_equivalent is not None:
            self.entry("NSButtonCell", "setKeyEquivalent:", self.string(key_equivalent))
        self.reset_recording()

    def reset_recording(self):
        self.ops, self.bezel_calls, self.lookups, self.keys, self.calls = [], [], [], [], []

    def draw(self):
        self.call("-[NSControl drawRect:]", self.view, 0, *map(word, self.bounds))
        assert len(self.bezel_calls) == 1, self.bezel_calls
        return {"caller": self.bezel_calls[0], "keys": self.keys, "operations": self.ops}


if __name__ == "__main__":
    rows = [alert_cells()["Cancel"], lists_cells()["Cancel"]]
    button = PushButton(dvd_inputs())
    for row in rows:
        button.prepare(row)
        print("cell", button.entry("NSButtonCell", "bezelStyle"), button.entry("NSButtonCell", "_buttonType"),
              button.call("-[NSCell controlSize]", button.cell, 0)[0], button.font_record)
        print(button.draw())
