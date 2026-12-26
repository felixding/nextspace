"""Run the pinned AppKit caption instructions with the existing i386 text services."""

from hashlib import sha256
import os
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
os.environ.setdefault("LIBUNICORN_PATH", str(HERE.parent / "scroller-trace"))
sys.path.insert(0, str(HERE.parent / "pane-caption-proof"))
from replay import Pane
from machine import UC_X86_REG_EAX, UC_X86_REG_ESP, UC_X86_REG_EIP, f32, word
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_INVALID

APPKIT_SHA = "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8"
POPUP = "NSPopUpButtonCell"
ITEM_CELL = "NSMenuItemCell"
TEXT_CELL = "NSTextFieldCell"
SUPERS = {
    POPUP: (ITEM_CELL, "NSButtonCell", "NSActionCell", "NSCell", "NSObject"),
    ITEM_CELL: ("NSButtonCell", "NSActionCell", "NSCell", "NSObject"),
    TEXT_CELL: ("NSActionCell", "NSCell", "NSObject"),
    "NSButtonCell": ("NSActionCell", "NSCell", "NSObject"),
    "NSActionCell": ("NSCell", "NSObject"),
    "NSCell": ("NSObject",),
    "NSPopUpButton": ("NSControl", "NSView", "NSObject"),
}


class Popup(Pane):
    def __init__(self, binaries, fixture):
        super().__init__(binaries, fixture["font"], ["10"], 94, 0, True)
        assert sha256(self.app.data).hexdigest() == APPKIT_SHA
        self.button = self.obj("NSPopUpButton")
        self.popup = self.obj(POPUP)
        self.coder = self.obj("NSUnarchiver")
        self.menu = self.obj("NSMenu")
        self.impl = self.obj("NSCarbonMenuImpl")
        self.popup_items = [self.obj("NSMenuItem") for _ in fixture["rows"]]
        self.item_array = self.array(self.popup_items)
        self.item_titles = dict(zip(self.popup_items, (self.string(s) for s in fixture["rows"])))
        self.item_states = dict.fromkeys(self.popup_items, 0)
        self.item_states[self.popup_items[fixture["index"]]] = 1
        self.commpage = self.reserve()
        # Supply the ordinary AppKit initialization condition at the host service boundary.
        self.write(self.commpage + 0x84, "B", 0x72)
        self.global_pointer("_kCFAllocatorMallocZone", self.reserve(4))
        self.enabled_item = True
        self.fixture = fixture
        self.coder_reads = []
        self.bezels = []
        self.title_frames = []
        self.fast_returns = []
        self.probe_rejection = False
        self.bind_popup()
        self.cpu.hook_add(UC_HOOK_MEM_INVALID, self.unmapped)
        self.call("-[NSPopUpButtonCell initWithCoder:]", self.popup, 0, self.coder)
        assert self.read(self.popup + 0x78, "i")[0] == fixture["index"]
        assert self.call("-[NSPopUpButtonCell usesItemFromMenu]", self.popup, 0)[0] == 1
        assert self.call("-[NSPopUpButtonCell pullsDown]", self.popup, 0)[0] == 0
        self.call("-[NSPopUpButtonCell synchronizeTitleAndSelectedItem]", self.popup, 0)

    def unmapped(self, cpu, _access, address, _size, _value, _user):
        print(f"Unmapped i386 address {address:#x} at {cpu.reg_read(UC_X86_REG_EIP):#x}, "
              f"after {self.calls[-4:]}", file=sys.stderr)
        return False

    def message(self, symbol):
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        out = self.u32(sp + 4) if "stret" in symbol else 0
        skip = bool(out)
        receiver, selector = self.args(2, skip)
        if not receiver:
            return super().message(symbol)
        name = self.cstring(selector)
        if "Super" in symbol:
            receiver, cls = self.read(receiver, "2I")
            if self.objects.get(receiver) not in SUPERS:
                return super().message(symbol)
            name_of_super = self.cstring(cls)
            classes = (name_of_super, *SUPERS.get(name_of_super, ()))
            self.write(sp + 4 + 4 * skip, "I", receiver)
            sign = "-"
        elif receiver in self.class_names:
            classes, sign = (self.class_names[receiver],), "+"
        else:
            owner = self.objects.get(receiver, "NSString")
            classes = (owner, *SUPERS.get(owner, ()))
            sign = "-"
        self.calls.append((classes[0], name))
        for owner in (*classes, "*"):
            key = sign, owner, name
            if key in self.methods:
                self.cpu.reg_write(UC_X86_REG_EIP, self.methods[key])
                return
            if key in self.handlers:
                argc, callback = self.handlers[key]
                return self.ret(callback(receiver, *self.args(argc, 2 + skip)), out)
        caller = self.u32(sp)
        raise ValueError(f"Unresolved {sign}[{classes[0]} {name}] at {caller:#x}")

    def bind_popup(self):
        registrations = {
            POPUP: ("initWithCoder: drawWithFrame:inView: _rawSetSelectedIndex: selectItemAtIndex: "
                    "synchronizeTitleAndSelectedItem menuView setMenuItem: _obeysHiddenBit usesItemFromMenu "
                    "menu pullsDown preferredEdge arrowPosition drawBorderAndBackgroundWithFrame:inView: "
                    "_drawThemePopUpBorderWithFrame:inView:bordered:style: "
                    "drawingRectForBounds: titleRectForBounds: stateImageRectForBounds: "
                    "_extraWidthForCellHeight: _highlightTextColor"),
            ITEM_CELL: ("initWithCoder: drawWithFrame:inView: drawInteriorWithFrame:inView: "
                        "needsSizing setNeedsSizing: menuItem setMenuItem: isHighlighted setHighlighted: "
                        "calcSize _rectsForBounds: titleRectForBounds: stateImageWidth _resetMeasuredCell "
                        "drawStateImageWithFrame:inView: drawImageWithFrame:inView: drawTitleWithFrame:inView: "
                        "drawKeyEquivalentWithFrame:inView: stateImageRectForBounds: imageRectForBounds: "
                        "keyEquivalentRectForBounds: keyEquivalentAttributedString _borderInset _sharedTextCell"),
            "NSButtonCell": "initWithCoder: _commonInit isBordered keyEquivalent setKeyEquivalent:",
            "NSActionCell": "initWithCoder: controlView setControlView:",
            "NSCell": ("initWithCoder: isBordered setBordered: setBezeled: font "
                       "_centerInnerBounds: setLineBreakMode: showsFirstResponder"),
            TEXT_CELL: "setBezeled:",
            "NSMenu": "menuRepresentation",
        }
        for owner, names in registrations.items():
            self.register(*(f"-[{owner} {name}]" for name in names.split()))
        self.register("-[NSCell(NSCellControlTint) _realControlTint]",
                      "-[NSButtonCell(NSButtonCellBezelStyles) bezelStyle]",
                      "-[NSButtonCell(NSButtonCellPrivate) _buttonType]",
                      "-[NSButtonCell(NSDefaultButtonIndicatorPrivate) _wantsHeartBeat]",
                      "-[NSFont _latin1MappingTable:]",
                      "-[NSFont _baseLineHeightForFont:]", "-[NSFont _defaultLineHeightForUILayout]",
                      "-[NSFont ascender]", "-[NSFont descender]", "-[NSFont _leading]",
                      "-[__NSSharedFontInstanceInfo _defaultLineHeight:]",
                      "-[__NSSharedFontInstanceInfo _typographicLeading]",
                      "-[__NSFontTypefaceInfo _latin1MappingTableWithPlatformFont:hasKernPair:]")
        self.bind_popup_objects()
        self.bind_font_services()
        self.functions.update({
            "_NSEqualRects": (8, lambda *p: tuple(map(f32, p[:4])) == tuple(map(f32, p[4:]))),
            "_memmove": (3, self.memmove),
            "___commpage_dsmos": (0, lambda: self.commpage),
            "_CFArrayCreateMutable": (3, lambda *_: self.array()),
            "_CFArrayAppendValue": (2, lambda arr, val: self.lists[arr].append(val)),
        })
        for selector, callback in (
            ("-[NSPopUpButtonCell _drawThemePopUpBorderWithFrame:inView:bordered:style:]", self.themed_bezel),
            ("-[NSTextFieldCell drawWithFrame:inView:]", self.record_shared_frame),
        ):
            self.hook(selector, callback)
        # The return from the faster single-line screen draw inside __NSStringDrawingCore.
        pc = 0x921073ad
        assert self.app.bytes_at(pc, 6) == bytes.fromhex("84c07430e9f1")
        self.cpu.hook_add(UC_HOOK_CODE, self.fast_return, begin=pc, end=pc)

    def bind_popup_objects(self):
        add, fixed = self.method, self.fixed
        fixed("NSUnarchiver", "allowsKeyedCoding", 0, "-")
        add("NSUnarchiver", "versionForClassName:", 1, self.coder_version)
        add("NSUnarchiver", "decodeValuesOfObjCTypes:", 1, self.decode_values)
        add("NSUnarchiver", "decodeObject", 0, self.decode_action_object)
        fixed("NSUnarchiver", "systemVersion", 1040, "-")
        add("*", "isKindOfClass:", 1, lambda obj, cls: self.class_names.get(cls) in
            (self.objects.get(obj), *SUPERS.get(self.objects.get(obj), ())))
        fixed("*", "zone", 0, "-")
        fixed("NSCell", "setBaseWritingDirection:", 0, "-")
        fixed("NSCell", "setFormatter:", 0, "-")
        fixed("NSCell", "setRepresentedObject:", 0, "-")
        fixed("NSCell", "setMnemonicLocation:", 0, "-")
        add("NSCell", "setFont:", 1, self.store_popup_font)
        add("NSString", "copyWithZone:", 1, lambda obj, _zone: obj)
        add("NSString", "isEqual:", 1, lambda obj, other: other != 0 and
            self.string_value(obj) == self.string_value(other))
        add(POPUP, "setMenu:", 1, lambda obj, menu: self.write(obj + 0x74, "I", menu))
        add(POPUP, "setFont:", 1, self.store_popup_font)
        add("NSMenu", "itemAtIndex:", 1, lambda _, i: self.popup_items[i])
        fixed("NSMenu", "numberOfItems", len(self.popup_items), "-")
        fixed("NSMenu", "itemArray", self.item_array, "-")
        fixed("NSMenu", "_menuImpl", self.impl, "-")
        fixed("NSMenu", "menuZone", 0)
        empty = self.string("")
        add("NSMutableAttributedString", "allocWithZone:", 1, lambda *_: self.obj("NSMutableAttributedString"), "+")
        add("NSMutableAttributedString", "init", 0, lambda obj: obj)
        fixed("NSMutableAttributedString", "string", empty, "-")
        fixed("NSPopUpButton", "isFlipped", 1, "-")
        fixed("NSPopUpButton", "window", self.window, "-")
        fixed("NSPopUpButton", "inLiveResize", 0, "-")
        add("NSPopUpButton", "bounds", 0, lambda _: self.bounds)
        add("NSPopUpButton", "convertRect:toView:", 5, lambda _, x, y, w, h, _view: tuple(map(f32, (x, y, w, h))))
        fixed("NSPopUpButton", "updateCell:", 0, "-")
        fixed("__NSFontTypefaceInfo", "_isLucidaGrande", 1, "-")
        add("NSMenuItem", "title", 0, lambda item: self.item_titles[item])
        add("NSMenuItem", "isEnabled", 0, lambda _: self.enabled_item)
        add("NSMenuItem", "state", 0, lambda item: self.item_states[item])
        add("NSMenuItem", "setState:", 1, lambda item, state: self.item_states.update({item: state}))
        fixed("NSMenuItem", "menu", self.menu, "-")
        for name in ("attributedTitle", "submenu", "image", "_iconRef", "_isHidden", "hasSubmenu",
                     "isSeparatorItem", "offStateImage", "_setHidden:"):
            fixed("NSMenuItem", name, 0, "-")
        sizes = {}
        for selector, name, address in (
            ("onStateImage", "NSMenuCheckmark", 0xa2084290),
            ("mixedStateImage", "NSMenuMixedState", 0xa2084380),
        ):
            string, _x, _y, width, height, kind = self.read(address, "I4HI")
            assert self.cstring(string) == name and kind == 6
            image = self.obj("NSImage")
            sizes[image] = (float(width), float(height))
            fixed("NSMenuItem", selector, image, "-")
        add("NSImage", "size", 0, lambda image: sizes[image])
        fixed("NSMenuItem", "keyEquivalent", empty, "-")
        fixed(ITEM_CELL, "respondsToSelector:", 0, "-")
        add("NSExtraMICData", "alloc", 0, lambda _: self.obj("NSExtraMICData"), "+")
        fixed(TEXT_CELL, "allocWithZone:", self.cell)
        fixed(TEXT_CELL, "setMnemonicLocation:", 0, "-")
        self.attributes["_NSParagraphStyleAttributeName"] = self.paragraph

    def bind_font_services(self):
        self.write(self.typeface + 0x24, "B", 0x80)  # Lucida Grande, from the original face.
        self.write(self.shared_font + 8, "I", self.cgfont)
        self.fixed("__NSSharedFontInstanceInfo", "_platformFont", self.cgfont, "-")
        self.fixed("__NSSharedFontInstanceInfo", "_characterCoverage", self.font, "-")
        self.fixed("__NSFontTypefaceInfo", "_familyName", self.string("Lucida Grande"), "-")
        self.fixed("NSTypesetter", "defaultTypesetterBehavior", 2)
        self.functions.update({
            "_CTFontGetPlatformFont": (2, lambda font, _flags: font),
            "_CTFontGetAscent": (1, lambda _: self.face.ascent),
            "_CTFontGetDescent": (1, lambda _: -self.face.descent),
            "_CTFontGetLeading": (1, lambda _: self.face.leading),
            "_CTFontGetNumberOfGlyphs": (1, lambda _: self.face.count),
            "_CTFontGetSymbolicTraits": (1, lambda _: 0),
            "_CFCharacterSetIsLongCharacterMember": (2, lambda _, char: bool(self.face.glyph(chr(char)))),
            "_CTFontGetGlyphsForCharacters": (4, self.ct_glyphs),
            "_CGRectGetMaxY": (4, lambda _, y, _w, h: float(f32(y) + f32(h))),
            "_CGRectGetMinY": (4, lambda _, y, _w, _h: f32(y)),
            "_NSZoneMalloc": (2, lambda _zone, size: self.reserve(size)),
            "_CGFontGetGlyphsForUnicodes": (4, self.unicode_glyphs),
            "_ATSFontGetTable": (6, self.font_table),
            "__spin_lock_try": (1, lambda _: 1),
            "__spin_unlock": (1, lambda _: None),
        })

    def import_hook(self, cpu, pc, size, ctx):
        name = self.imports.get(pc)
        if name == "_CTFontGetBoundingBox":
            out, _font = self.args(2)
            bounds = struct.unpack_from(">4h", self.face.tables[b"head"], 36)
        elif name == "_CTFontGetBoundingRectsForGlyphs":
            out, _font, ids, array, count = self.args(5)
            assert not array and count == 1
            glyph, = self.read(ids, "H")
            assert glyph == self.face.glyph("À")
            tables = self.face.tables
            long_offsets = struct.unpack_from(">h", tables[b"head"], 50)[0] == 1
            offset = struct.unpack_from(">I" if long_offsets else ">H", tables[b"loca"],
                                        (4 if long_offsets else 2) * glyph)[0]
            bounds = struct.unpack_from(">4h", tables[b"glyf"], (offset if long_offsets else 2 * offset) + 2)
        else:
            return super().import_hook(cpu, pc, size, ctx)
        x0, y0, x1, y1 = bounds
        return self.ret(tuple(v * self.face.size / self.face.em for v in (x0, y0, x1 - x0, y1 - y0)), out)

    def ct_glyphs(self, _font, chars, out, count):
        glyphs = [self.face.glyph(chr(char)) for char in self.read(chars, f"{count}H")]
        self.write(out, f"{count}H", *glyphs)
        return all(glyphs)

    def unicode_glyphs(self, font, chars, out, count):
        assert font == self.cgfont and count == 197
        units = self.read(chars, "197H")
        assert units[-5:] == tuple(range(0xfb00, 0xfb05))
        self.write(out, "197H", *(self.face.glyph(chr(char)) for char in units))
        return 1

    def font_table(self, font, tag, offset, length, data, size):
        assert font == self.cgfont and not any((offset, length, data))
        table = self.face.tables.get(tag.to_bytes(4, "big"))
        if table is None:
            return -1
        self.write(size, "I", len(table))
        return 0

    def coder_version(self, _coder, name):
        return self.fixture["versions"][self.string_value(name)]

    def store_popup_font(self, cell, font):
        self.write(cell + 0x10, "I", self.attrs)
        self.attributes["_NSFontAttributeName"] = font

    def decode_action_object(self, _coder):
        self.coder_reads.append("object")
        count = self.coder_reads.count("object")
        assert count in (1, 2)
        return self.button if count == 2 else 0

    def decode_values(self, _coder, encoding):
        fmt = self.cstring(encoding)
        self.coder_reads.append(fmt)
        if fmt == "ii":
            values = self.fixture["flags"]
        elif fmt == "@@@@":
            values = (0, self.font, 0, 0)
        elif fmt == "i:":
            values = (0, 0)
        elif fmt == "@@":
            values = (self.popup_items[self.fixture["index"]], 0)
        elif fmt == "i@i":
            values = (self.fixture["popup_flags"], self.menu, self.fixture["index"])
        elif fmt == "ssii@@@@@":
            initial, period, flags, other_flags = self.fixture["button_words"]
            empty = self.string("")
            values = (initial, period, flags, other_flags, empty, empty, 0, self.font, 0)
        else:
            raise ValueError(f"Unexpected document archive group {fmt}")
        for kind, ptr, value in zip(fmt, self.args(len(values), 3), values):
            self.write(ptr, "H" if kind == "s" else "I", value)

    def record_shared_frame(self, *_):
        cell, _, *frame = self.args(6)
        assert cell == self.cell
        self.title_frames.append(list(map(f32, frame)))

    def fast_return(self, cpu, *_):
        self.fast_returns.append(bool(cpu.reg_read(UC_X86_REG_EAX) & 0xff))
        if self.probe_rejection and not self.fast_returns[-1]:
            raise FastDrawDeclined

    def themed_bezel(self, *_):
        _cell, _selector, *frame, view, bordered, style = self.args(9)
        assert view == self.button
        self.bezels.append([list(map(f32, frame)), bordered, style])
        self.ret()

    def draw(self, index, bounds=(0., 0., 94., 26.), active=True, held=False,
             disabled=False, view_bounds=None, probe_rejection=False):
        self.bounds = bounds if view_bounds is None else view_bounds
        self.active = active
        self.fixed("NSWindow", "_hasActiveControls", int(active), "-")
        self.call("-[NSPopUpButtonCell selectItemAtIndex:]", self.popup, 0, index)
        self.call("-[NSMenuItemCell setHighlighted:]", self.popup, 0, int(held))
        self.enabled_item = not disabled
        self.text_bounds.clear()
        self.title_frames.clear()
        self.paints.clear()
        self.bezels.clear()
        self.measurements.clear()
        self.calls.clear()
        self.fast_returns.clear()
        self.probe_rejection = probe_rejection
        try:
            self.call("-[NSPopUpButtonCell drawWithFrame:inView:]", self.popup, 0,
                      *map(word, bounds), self.button)
        except FastDrawDeclined:
            assert probe_rejection
        assert [idx for idx, item in enumerate(self.popup_items) if self.item_states[item] == 1] == [index]
        return {"title": self.string_value(self.item_titles[self.popup_items[index]]),
                "state": self.item_states[self.popup_items[index]],
                "measured": self.read(self.popup + 0x58, "2f"),
                "tint": self.call("-[NSCell(NSCellControlTint) _realControlTint]", self.popup, 0)[0],
                "bezel": self.bezels[:], "title_frame": self.title_frames[:],
                "string_draw": self.text_bounds[:], "fast_draw": self.measurements[:],
                "fast_returns": self.fast_returns[:],
                "paint": self.paints[:]}


class FastDrawDeclined(Exception):
    """The out-of-scope slow path is reached after the original fast draw rejects."""
