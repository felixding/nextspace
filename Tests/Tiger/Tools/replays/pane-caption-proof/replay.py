"""Replay Intel Tiger pane measurement, layout and on-screen drawing calls."""

import argparse
import json
from math import ceil, floor, isfinite
import struct

from inputs import LABELS, Lucida, keyboard_pane
from machine import Machine, UC_HOOK_CODE, UC_X86_REG_EAX, UC_X86_REG_EDX, f32, word
from trace import dvd_inputs


VIEW = "_layoutTabs _doLayoutTabs: _tabHeight _endTabWidth _hasTabs _tabOrientation tabViewType " \
       "_hasHorizontalOrientation font numberOfTabViewItems tabViewItems tabViewItemAtIndex: " \
       "_totalNominalTabsLengthWithOverlap: _totalTabsLength:overlap: _nominalSizeNeedForTabItemLabel: " \
       "_minimumSizeNeedForTabItemLabel: _tabRectForTabViewItem: _titleRectForTabViewItem: " \
       "_labelRectForTabRect:forItem: _drawTabViewItem:inRect: _drawThemeTab:withState:inRect: " \
       "allowsTruncatedLabels isFlipped contentRect _hasBezelBorder _themeContentRect _realControlTint"
ITEM = "label sizeOfLabel: _computeNominalDisplayedLabelSize _computeDisplayedSizeOfString: _allocAuxiliaryStorage " \
       "_computeMinimumDisplayedLabelSize _computeMinimumDisplayedLabelForWidth: _invalidLabelSize " \
       "_setTabRect: _tabRect tabState _isTabEnabled _drawOrientedLabel:inRect: drawLabel:inRect: " \
       "_displayedLabelForRect: _computeDisplayedLabelForRect: _labelColor _rotateCoordsForDrawLabelInRect: " \
       "_rangeOfPrefixOfString:fittingWidth:withFont:"
CELL = "initTextCell: _commonInit cellSize cellSizeForBounds: alignment _typesetterBehavior " \
       "lineBreakMode setWraps: wraps _setLineBreakMode: setLineBreakMode: setScrollable: isScrollable " \
       "drawingRectForBounds: controlView setControlView: _textAttributes _lineBreakMode isEnabled"
TEXT_CELL = "initTextCell: cellSizeForBounds: drawWithFrame:inView: drawInteriorWithFrame:inView: " \
            "drawingRectForBounds: _typesetterBehavior _drawKeyboardFocusRingWithFrame:inView: " \
            "_textAttributes _getTextColor:backgroundColor: textColor"


class Pane(Machine):
    def __init__(self, binaries, font_input, titles, width, selected, active, disabled=None, truncates=True, pressed=None):
        super().__init__(binaries)
        size = font_input["NSSize"]
        self.face = Lucida(size)
        self.view = self.obj("NSTabView")
        self.window = self.obj("NSWindow")
        self.ctx = self.obj("NSGraphicsContext")
        self.cell = self.obj("NSTextFieldCell")
        self.font = self.obj("NSFont")
        self.shared_font = self.obj("__NSSharedFontInstanceInfo")
        self.typeface = self.obj("__NSFontTypefaceInfo")
        self.cgfont = self.reserve()
        vtable = self.reserve()
        self.write(self.cgfont + 8, "I", vtable)
        self.write(self.cgfont + 0x38, "I", self.reserve())
        self.write(vtable + 0x68, "I", self.images["libCGATS.A.dylib"].symbols["_ats_glyph_get_advances"])
        self.write(self.shared_font + 4, "2I", self.typeface, self.cgfont)
        self.write(self.font + 0x10, "2I", (1 << 14) | 0x2000 | ((font_input["NSfFlags"] & 15) << 1),
                   self.shared_font)
        self.write(self.font + 8, "f", size)
        self.titles = {}
        self.lists = {}
        self.iterators = {}
        self.colors = {}
        self.paints = []
        self.themes = []
        self.bezel = None
        self.measurements = []
        self.fast_arguments = []
        self.strike_modes = []
        self.strike = self.reserve()
        self.text_bounds = []
        self.clip = None
        self.active = active
        self.width = width
        self.tls = self.reserve()
        self.write(self.tls + 0x6c, "i", -1)
        self.attrs = self.obj("NSDictionary")
        self.attributes = {}
        self.write(self.cell + 0x10, "I", self.attrs)
        self.paragraph = self.obj("NSParagraphStyle")
        self.paragraphs = {self.paragraph: {}}
        self.prefix_attributes = self.obj("NSMutableDictionary")
        self.prefix_storage = self.obj("NSTextStorage")
        self.prefix_layout = self.obj("NSLayoutManager")
        self.prefix_container = self.obj("NSTextContainer")
        self.prefixes = []
        self.bitmap = self.reserve(8192)
        self.glyph_table = self.reserve(384)
        self.advance_cache = self.reserve(4 * min(2000, self.face.count))
        # AppKit's table omits the two 32-entry ranges of Latin-1 control codes.
        self.write(self.glyph_table, "192H", *(self.face.glyph(chr(c)) for c in
                   (*range(32, 128), *range(160, 256))))

        for owner, selectors in (("NSTabView", VIEW), ("NSTabViewItem", ITEM), ("NSCell", CELL),
                                 ("NSTextFieldCell", TEXT_CELL), ("NSFont", "pointSize __isSystemFont "
                                  "screenFontWithRenderingMode: _ascenderDeltaForBehavior: "
                                  "_totalAdvancementForNativeGlyphs:count: getAdvancements:forPackedGlyphs:length:")):
            self.register(*(f"-[{owner} {selector}]" for selector in selectors.split()))
        self.register("+[NSTypesetter defaultStringDrawingTypesetterBehavior]",
                      "+[NSString(NSStringDrawing) typesetterBehavior]",
                      "+[NSString(NSStringDrawing) setTypesetterBehavior:]",
                      "-[NSString(NSExtendedStringDrawing) boundingRectWithSize:options:attributes:]")
        fast = next(symbol for symbol in self.app.symbols if symbol.startswith("+[NSStringDrawingTextStorage _fastDrawString:"))
        self.register(fast)
        self.hook("__NSStringDrawingCore", self.drawing_core)
        self.hook("_GetThemePattern", lambda cpu, *_: self.record_theme("pattern", cpu))
        self.hook("_GetThemeImage", lambda cpu, *_: self.record_theme("image", cpu))
        self.hook("__NSDefaultControlTint", lambda *_: self.ret(1))
        self.hook("__NSDrawThreeSectionImage", self.bezel_rect)
        ats = self.images["libCGATS.A.dylib"].symbols["_ats_strike_key_create"]
        self.cpu.hook_add(UC_HOOK_CODE, self.strike_key, begin=ats, end=ats)
        self.hook(fast, self.fast_string)

        self.bind_services()
        self.bind_messages()
        self.call("+[NSTabView initialize]", self.class_address("NSTabView"), 0)
        for index, title in enumerate(titles):
            item = self.obj("NSTabViewItem")
            self.titles[item] = self.string(title)
            self.write(item + 8, "I", self.titles[item])
            self.write(item + 0x18, "I", self.view)
            state = 2 if pressed == index else 0 if index == selected else 1
            self.call("-[NSTabViewItem _setTabState:]", item, 0, state)
            self.call("-[NSTabViewItem _allocAuxiliaryStorage]", item, 0)
            self.call("-[NSTabViewItem _invalidLabelSize]", item, 0)
            if index == disabled:
                self.write(item + 0x24, "B", self.read(item + 0x24, "B")[0] | 8)
        self.items = list(self.titles)
        self.write(self.view + 0x50, "3I", self.array(self.items), self.items[selected], self.font)
        self.write(self.view + 0x60, "B", int(truncates))
        self.write(self.view + 0x78, "i", -1)  # NSTabView._commonInit invalidates the height cache.

    def class_address(self, name):
        return next(address for address, class_name in self.class_names.items() if name == class_name)

    def method(self, owner, name, argc, callback, sign="-"):
        self.handlers[sign, owner, name] = argc, callback

    def fixed(self, owner, name, result, sign="+"):
        self.method(owner, name, 0, lambda _obj: result, sign)

    def array(self, values=()):
        obj = self.obj("NSMutableArray")
        self.lists[obj] = list(values)
        return obj

    def bind_services(self):
        self.functions.update({
            "_objc_assign_ivar": (3, lambda val, obj, off: self.write(obj + off, "I", val) or val),
            "_objc_assign_global": (2, lambda val, ptr: self.write(ptr, "I", val) or val),
            "_objc_assign_strongCast": (2, lambda val, ptr: self.write(ptr, "I", val) or val),
            "_pthread_getspecific": (1, lambda _key: self.tls),
            "__CFExecutableLinkedOnOrAfter": (1, lambda _version: 1),
            "_ceilf": (1, lambda x: float(ceil(f32(x)))),
            "_floorf": (1, lambda x: float(floor(f32(x)))),
            "_ceil": (2, lambda a, b: float(ceil(struct.unpack("<d", struct.pack("<2I", a, b))[0]))),
            "_floor": (2, lambda a, b: float(floor(struct.unpack("<d", struct.pack("<2I", a, b))[0]))),
            "_CFStringGetLength": (1, lambda string: self.string_info(string)[1]),
            "_CFStringGetCharactersPtr": (1, lambda string: self.string_info(string)[0]),
            "_CFUniCharGetBitmapPtrForPlane": (3, lambda *_args: self.bitmap),  # All fixture strings are LTR.
            "_CTFontGetGraphicsFont": (2, lambda _font, _traits: self.cgfont),
            "_GCGetGlyphIdealMetrics": (6, self.ideal_metrics),
            "_GCReleaseStrikeKey": (1, lambda _: 0),
            "_CGContextSetTextPosition": (3, self.text_position),
            "_CGContextShowGlyphsWithAdvances": (4, self.draw_glyphs),
            "_CGContextSetCharacterSpacing": (2, lambda *_args: 0),
            "_CGContextSaveGState": (1, lambda _ctx: 0),
            "_CGContextRestoreGState": (1, lambda _ctx: setattr(self, "clip", None)),
            "_CGContextClipToRect": (5, lambda _ctx, *rect: setattr(self, "clip", list(map(f32, rect)))),
        })
        for name in ("_NSFontAttributeName", "_NSOriginalFontAttributeName", "_NSForegroundColorAttributeName",
                     "_NSParagraphStyleAttributeName", "_NSBaselineOffsetAttributeName", "_NSKernAttributeName"):
            pointer = self.reserve(4)
            self.write(pointer, "I", self.string(name))
            self.global_pointer(name, pointer)
        for name in ("__NSAppKitGlobalLock", "_NSZeroRect", "_NSZeroSize", "_NSZeroPoint"):
            self.global_pointer(name, self.reserve(16))
        self.global_pointer("__NSTabViewFloatingCell", self.app.symbols["__NSTabViewFloatingCell"])

    def bind_messages(self):
        add, fixed = self.method, self.fixed
        add("*", "retain", 0, lambda obj: obj)
        add("*", "autorelease", 0, lambda obj: obj)
        fixed("*", "release", 0, "-")
        add("*", "class", 0, lambda obj: obj, "+")
        add("NSObject", "init", 0, lambda obj: obj)
        add("_NSTabViewItemAuxiliary", "alloc", 0, lambda _: self.obj("_NSTabViewItemAuxiliary"), "+")
        add("_NSTabViewItemAuxiliary", "init", 0, lambda obj: obj)
        fixed("NSTextFieldCell", "alloc", self.cell)
        fixed("NSFont", "userFontOfSize:", self.font)
        fixed("NSFont", "systemFontOfSize:", self.font)
        fixed("NSFont", "messageFontOfSize:", self.font)
        fixed("NSFont", "systemFontSizeForControlSize:", 9.)
        fixed("NSFont", "_isHiraginoFont", 0, "-")
        add("NSFont", "familyName", 0, lambda _: self.string("Lucida Grande"))
        add("NSFont", "_latin1MappingTable:", 1, lambda _, out: self.write(out, "B", 0) or self.glyph_table)
        fixed("NSFont", "numberOfGlyphs", self.face.count, "-")
        fixed("__NSSharedFontInstanceInfo", "_hasNonNominalDescriptor", 0, "-")
        fixed("__NSFontTypefaceInfo", "_isDefaultFixedPitch", 0, "-")
        fixed("__NSFontTypefaceInfo", "_glyphAdvancementCache:", self.advance_cache, "-")
        add("NSFont", "_baseLineHeightForFont:", 1, self.line_height)
        add("NSFont", "_defaultLineHeightForUILayout", 0, lambda font: self.line_height(font, 0))
        fixed("NSFont", "ascender", self.face.ascent, "-")
        fixed("NSFont", "descender", self.face.descent, "-")
        fixed("NSFont", "_leading", self.face.leading, "-")
        fixed("NSFont", "setInContext:", 0, "-")
        for name in ("controlTextColor", "disabledControlTextColor", "textBackgroundColor", "blackColor"):
            obj = self.obj("NSColor")
            self.colors[obj] = name
            fixed("NSColor", name, obj)
        fixed("NSColor", "setInContext:", 0, "-")
        add("NSColor", "set", 0, lambda color: setattr(self, "ink", self.colors[color]))
        add("NSColor", "isEqual:", 1, lambda color, other: color == other)
        add("NSColor", "colorUsingColorSpaceName:", 1, lambda color, _space: color)
        add("NSTextFieldCell", "setStringValue:", 1, self.cell_string)
        add("NSTextFieldCell", "setFont:", 1, self.cell_font)
        add("NSTextFieldCell", "font", 0, lambda cell: self.u32(cell + 0x18) or self.font)
        add("NSTextFieldCell", "setTextColor:", 1, lambda cell, color: self.write(cell + 0x28, "I", color))
        fixed("NSTextFieldCell", "setBackgroundColor:", 0, "-")
        fixed("NSTextFieldCell", "setSendsActionOnEndEditing:", 0, "-")
        fixed("NSTextFieldCell", "drawsBackground", 0, "-")
        fixed("NSCell", "_hasAttributedStringValue", 0, "-")
        add("NSCell", "_contents", 0, lambda cell: self.u32(cell + 4))
        add("NSCell", "_formatObjectValue:invalid:", 2, lambda _, obj, _invalid: obj)
        fixed("NSCell", "baseWritingDirection", 0xffffffff, "-")  # Natural writing direction.
        fixed("NSCell", "_setTextAttributeParaStyleNeedsRecalc", 0, "-")
        fixed("NSTabView", "setVersion:", 0)
        fixed("NSTabView", "_effectiveFocusRingType", 1, "-")
        fixed("NSTabView", "window", self.window, "-")
        fixed("NSTabView", "setNeedsDisplay:", 0, "-")
        fixed("NSTabView", "inLiveResize", 1, "-")
        fixed("NSTabView", "isKindOfClass:", 0, "-")
        add("NSTabView", "bounds", 0, lambda _: (0., 0., float(self.width), 449.))
        add("NSTabView", "indexOfTabViewItem:", 1, lambda _, item: self.items.index(item))
        fixed("NSWindow", "_hasActiveControls", int(self.active), "-")
        fixed("NSGraphicsContext", "currentContextDrawingToScreen", 1)
        fixed("NSGraphicsContext", "currentContext", self.ctx)
        fixed("NSGraphicsContext", "isDrawingToScreen", 1, "-")
        fixed("NSGraphicsContext", "isFlipped", 1, "-")
        fixed("NSGraphicsContext", "graphicsPort", self.ctx, "-")
        fixed("NSUserDefaults", "standardUserDefaults", self.obj("NSUserDefaults"))
        fixed("NSUserDefaults", "objectForKey:", 0, "-")
        fixed("NSUserDefaults", "boolForKey:", 0, "-")
        fixed("NSParagraphStyle", "defaultWritingDirectionForLanguage:", 0)
        add("NSParagraphStyle", "_isSuitableForFastStringDrawingWithAlignment:lineBreakMode:tighteningFactorForTruncation:",
            3, self.fast_paragraph)
        fixed("NSParagraphStyle", "defaultParagraphStyle", self.paragraph)
        add("NSParagraphStyle", "mutableCopyWithZone:", 1, self.copy_paragraph)
        for name in ("LineBreakMode", "Alignment", "BaseWritingDirection"):
            key = name[0].lower() + name[1:]
            add("NSParagraphStyle", "set" + name + ":", 1,
                lambda obj, value, key=key: self.paragraphs[obj].update({key: value}))
            add("NSParagraphStyle", key, 0, lambda obj, key=key: self.paragraphs[obj].get(key, 0))
        add("NSDictionary", "objectForKey:", 1, lambda _, key: self.attributes.get(self.string_value(key), 0))
        add("NSDictionary", "count", 0, lambda _: len(self.attributes))
        add("NSDictionary", "setObject:forKey:", 2,
            lambda _, value, key: self.attributes.update({self.string_value(key): value}))
        fixed("NSMutableDictionary", "dictionary", self.prefix_attributes)
        add("NSMutableDictionary", "setObject:forKey:", 2, self.set_prefix_attribute)
        for name, obj in (("NSTextStorage", self.prefix_storage), ("NSLayoutManager", self.prefix_layout),
                          ("NSTextContainer", self.prefix_container)):
            fixed(name, "alloc", obj)
            add(name, "init", 0, lambda obj: obj)
        add("NSTextStorage", "initWithString:attributes:", 2, self.prefix_text)
        fixed("NSTextStorage", "addLayoutManager:", 0, "-")
        fixed("NSLayoutManager", "addTextContainer:", 0, "-")
        add("NSLayoutManager", "lineFragmentRectForGlyphAtIndex:effectiveRange:", 2, self.first_fragment)
        add("NSLayoutManager", "characterRangeForGlyphRange:actualGlyphRange:", 3, self.as_characters)
        add("NSTextContainer", "setContainerSize:", 2, lambda _, width, height: self.container_size(width, height))
        add("NSTextContainer", "setLineFragmentPadding:", 1, lambda _, pad: setattr(self, "prefix_pad", f32(pad)))
        add("NSString", "isEqualToString:", 1, lambda lhs, rhs: self.string_value(lhs) == self.string_value(rhs))
        add("NSString", "length", 0, lambda obj: self.string_info(obj)[1])
        add("NSString", "substringWithRange:", 2, lambda obj, start, n: self.string(self.string_value(obj)[start:start + n]))
        add("NSString", "stringWithFormat:", 2, self.format_label, "+")
        add("NSString", "stringWithCharacters:length:", 2,
            lambda _, chars, n: self.string(self.cpu.mem_read(chars, 2 * n).decode("utf-16le")), "+")
        add("NSString", "mutableCopy", 0, lambda obj: self.string(self.string_value(obj)))
        add("NSString", "replaceOccurrencesOfString:withString:options:range:", 5, self.replace_characters)
        add("NSArray", "arrayWithArray:", 1, lambda _, arr: self.array(self.lists[arr]), "+")
        add("NSMutableArray", "arrayWithArray:", 1, lambda _, arr: self.array(self.lists[arr]), "+")
        add("NSMutableArray", "array", 0, lambda _: self.array(), "+")
        add("NSMutableArray", "count", 0, lambda obj: len(self.lists[obj]))
        add("NSMutableArray", "objectAtIndex:", 1, lambda arr, idx: self.lists[arr][idx])
        add("NSMutableArray", "addObject:", 1, lambda arr, obj: self.lists[arr].append(obj))
        add("NSMutableArray", "removeObjectIdenticalTo:", 1, lambda arr, obj: self.lists[arr].remove(obj))
        add("NSMutableArray", "removeObjectAtIndex:", 1, lambda arr, i: self.lists[arr].pop(i))
        add("NSMutableArray", "sortUsingFunction:context:", 2, self.sort_tabs)
        add("NSMutableArray", "objectEnumerator", 0, self.enumerator)
        add("NSEnumerator", "nextObject", 0, lambda obj: next(self.iterators[obj], 0))

    def cell_string(self, cell, string):
        self.write(cell + 4, "I", string)
        flags, = self.read(cell + 8, "B")
        self.write(cell + 8, "B", (flags & 0xcf) | 0x10)  # NSCell's text-value type.

    def cell_font(self, cell, font):
        self.write(cell + 0x18, "I", font)
        self.attributes["_NSFontAttributeName"] = font

    def copy_paragraph(self, obj, _zone):
        copy = self.obj("NSParagraphStyle")
        self.paragraphs[copy] = dict(self.paragraphs[obj])
        return copy

    def fast_paragraph(self, obj, out, _breakmode, _tightening):
        self.write(out, "I", self.paragraphs[obj].get("alignment", 0))
        return 1

    def set_prefix_attribute(self, _obj, value, key):
        if self.string_value(key) == "_NSParagraphStyleAttributeName":
            self.prefix_mode = self.paragraphs[value]["lineBreakMode"]

    def enumerator(self, arr):
        obj = self.obj("NSEnumerator")
        self.iterators[obj] = iter(self.lists[arr][:])
        return obj

    def sort_tabs(self, arr, compare, context):
        if compare != self.app.symbols["__compareTabViewItemWidth"] or context:
            raise ValueError("Unexpected AppKit tab sort comparator")
        self.lists[arr].sort(key=lambda item: self.read(item + 0x38, "f")[0], reverse=True)

    def format_label(self, _class, fmt, prefix):
        pattern = self.string_value(fmt)
        if pattern != "%@...":
            raise ValueError(f"Unexpected caption format {pattern!r}")
        return self.string(pattern.replace("%@", self.string_value(prefix)))

    def replace_characters(self, obj, source, replacement, options, start, length):
        text = self.string_value(obj)
        if options or start or length != len(text):
            raise ValueError("Expected an entire plain LTR title")
        source_text = self.string_value(source)
        self.cfstring[obj] = self.string_info(self.string(text.replace(source_text, self.string_value(replacement))))
        return text.count(source_text)

    def prefix_text(self, obj, title, _attrs):
        self.prefix_title = self.string_value(title)
        return obj

    def container_size(self, width, height):
        self.prefix_width = f32(width)
        if self.prefix_width < 1 or f32(height) != 9_000_000:
            raise ValueError("Unexpected Tiger text container size")

    def first_fragment(self, _obj, glyph, result):
        # Same advances as the original ASCII fast path, with no shaping or bidi.
        # TextKit owns glyph generation and cluster ranges outside this fixture.
        if glyph or self.prefix_mode != 1 or self.prefix_pad:
            raise ValueError("Expected the first fragment with character wrapping and zero padding")
        count = 0
        advance = 0
        for char in self.prefix_title:
            value = self.face.advance(self.face.glyph(char))
            if count and advance + value > self.prefix_width:
                break
            count += 1
            advance += value
        self.write(result, "2I", 0, count)
        self.prefixes.append({"text": self.prefix_title, "width": self.prefix_width, "first_fragment": count})
        return 0., 0., self.prefix_width, self.line_height(None, 0)

    def as_characters(self, _obj, start, count, actual):
        if actual:
            self.write(actual, "2I", start, count)
        return start, count

    def record_theme(self, kind, cpu):
        part = cpu.reg_read(UC_X86_REG_EAX)
        self.themes.append({"kind": kind, "key": f"{part:#x}", "tint": cpu.reg_read(UC_X86_REG_EDX)})
        self.ret(0)

    def bezel_rect(self, *_):
        self.bezel = list(map(f32, self.args(4)))
        self.ret(0)

    def line_height(self, _font, leading):
        return float(floor(self.face.ascent + 0.5) + floor(-self.face.descent + 0.5) +
                     (floor(self.face.leading + 0.5) if leading else 0))

    def strike_key(self, *_):
        _font, _scale, device, _phase, matrix, _mode = self.args(6)
        transform = self.read(matrix, "6f")
        self.strike_size = transform[0]
        if (device or self.strike_size not in (self.face.size, 1000.) or
                transform != (self.strike_size, 0., 0., self.strike_size, 0., 0.)):
            raise ValueError(f"Unexpected strike ({device}, {transform})")
        self.strike_modes.append(transform)
        self.ret(self.strike)

    def ideal_metrics(self, strike, count, glyphs, callback, out, _flags):
        if strike != self.strike or callback != self.images["libCGATS.A.dylib"].symbols["_idealMetricsCallbacks"]:
            raise ValueError("Expected the Tiger ideal advance callback")
        ids = self.read(glyphs, f"{count}H")
        for i, glyph in enumerate(ids):
            self.write(out + 8 * i, "2f", self.face.advance(glyph) * self.strike_size / self.face.size, 0.)
        return 0

    def drawing_core(self, _cpu, _pc, _size, _context):
        string, _, options, *rect, pad, scroll = self.args(9)
        self.text_bounds.append({"text": self.string_value(string), "rect": list(map(f32, rect)),
                                 "options": options, "padding": f32(pad), "scroll": scroll})

    def fast_string(self, _cpu, _pc, _size, _context):
        _obj, _selector, string, _attrs, _length, *args = self.args(19)
        call = {"text": self.string_value(string), "rect": list(map(f32, args[:4])),
                "context": bool(args[4]), "baseline_mode": bool(args[5]),
                "leading": bool(args[6]), "screen_font": bool(args[7]),
                "typesetter": args[8], "line_break": args[10], "measure": bool(args[11])}
        self.measurements.append(call)
        paragraph = self.paragraphs.get(args[9])
        alignment = paragraph.get("alignment", 0) if paragraph is not None else (None if args[9] else 0)
        self.fast_arguments.append(dict(call, alignment=alignment,
                                        padding=f32(args[12]), scrollable=bool(args[13])))

    def text_position(self, _ctx, x, y):
        self.paints.append({"baseline": [f32(x), f32(y)], "color": self.ink, "clip": self.clip})

    def draw_glyphs(self, _ctx, glyphs, advancements, count):
        self.paints[-1].update(glyphs=self.read(glyphs, f"{count}H"),
                               advances=self.read(advancements, f"{count * 2}f")[::2])

    def rect(self, name, receiver, *args):
        out = self.reserve(16)
        self.call(name, out, receiver, 0, *args)
        return self.read(out, "4f")

    def run(self):
        self.call("-[NSTabView _layoutTabs]", self.view, 0)
        result = []
        for item in self.items:
            title = self.string_value(self.titles[item])
            full = self.call("-[NSTabViewItem sizeOfLabel:]", item, 0, 0)
            rect = self.rect("-[NSTabViewItem _tabRect]", item)
            paint_rect = self.rect("-[NSTabView _tabRectForTabViewItem:]", self.view, item)
            label_rect = self.rect("-[NSTabView _titleRectForTabViewItem:]", self.view, item)
            result.append({"title": title, "cell_size": list(map(f32, full)), "tab": rect,
                           "paint_pick": paint_rect, "label": label_rect})
        for tab, item in zip(result, self.items):
            self.paints.clear()
            self.themes.clear()
            self.text_bounds.clear()
            self.bezel = None
            self.call("-[NSTabView _drawTabViewItem:inRect:]", self.view, 0, item,
                      word(0.), word(0.), word(self.width), word(449.))
            tab.update(paints=self.paints[:], text_bounds=self.text_bounds[:], theme=self.themes[:], bezel=self.bezel)
        return {"view_width": self.width, "tabs": result, "text_trace": self.measurements,
                "prefix_fragments": self.prefixes, "ideal_strikes": sorted(set(self.strike_modes))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", action="store_true", help="run and check the saved comparison cases")
    parser.add_argument("--width", type=float, default=575.)
    parser.add_argument("--inactive", action="store_true")
    parser.add_argument("--disabled", type=int, choices=range(len(LABELS)))
    parser.add_argument("--selected", type=int, choices=range(len(LABELS)), default=0)
    parser.add_argument("--pressed", type=int, choices=range(len(LABELS)))
    parser.add_argument("--no-truncation", action="store_true", help="clear the nib's NSAllowTruncatedLabels flag")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if not isfinite(args.width) or args.width <= 0:
        parser.error("width must be positive and finite")
    digest, nib = keyboard_pane()
    binaries = dvd_inputs("AppKit", "Foundation", "CoreGraphics", "libCGATS.A.dylib")
    if args.matrix:
        print(json.dumps({"keyboard_nib_sha256": digest, "keyboard_nib": nib,
                          "cases": check_matrix(binaries, nib)}, indent=2))
        return
    fixture = Pane(binaries, nib["NSFont"], LABELS, args.width, args.selected, not args.inactive, args.disabled,
                   nib["NSAllowTruncatedLabels"] and not args.no_truncation, args.pressed)
    result = fixture.run()
    if args.summary:
        for tab in result["tabs"]:
            print(tab["title"], tab["cell_size"], tab["tab"], tab["label"], tab["text_bounds"],
                  [(paint["baseline"], paint["color"], paint["clip"]) for paint in tab["paints"]])
    else:
        print(json.dumps(result, indent=2))


def check_matrix(binaries, nib):
    variants = {
        "regular": {}, "second_selected": {"selected": 1}, "inactive": {"active": False},
        "pressed": {"pressed": 1}, "disabled": {"disabled": 1},
        "fit_boundary": {"width": 313.}, "first_reduction": {"width": 312.},
        "constrained_250": {"width": 250.}, "constrained_195": {"width": 195.},
        "clipped_90": {"width": 90.}, "truncation_off": {"width": 195., "truncates": False},
        "single": {"titles": LABELS[:1]},
    }
    defaults = {"titles": LABELS, "width": 575., "selected": 0, "active": True,
                "truncates": nib["NSAllowTruncatedLabels"]}
    cases = {name: Pane(binaries, nib["NSFont"], **(defaults | args)).run() for name, args in variants.items()}
    regular = cases["regular"]["tabs"]
    assert [tab["cell_size"] for tab in regular] == [[63.36962890625, 17.], [45.1201171875, 17.], [126.93505859375, 17.]]
    assert [tab["paints"][0]["baseline"] for tab in regular] == [[153., 21.], [235., 21.], [299., 21.]]
    assert [tab["tab"][2] for tab in regular] == [82., 64., 145.]
    assert [tab["paint_pick"][2] for tab in regular] == [86., 64., 149.]
    for name in ("second_selected", "inactive", "pressed", "disabled"):
        tabs = cases[name]["tabs"]
        assert [tab["tab"] for tab in tabs] == [tab["tab"] for tab in regular]
        for i, (tab, reference) in enumerate(zip(tabs, regular)):
            assert tab["paints"][0]["baseline"] == reference["paints"][0]["baseline"]
            assert tab["paints"][0]["advances"] == reference["paints"][0]["advances"]
            assert tab["paints"][0]["color"] == ("disabledControlTextColor" if name == "disabled" and i == 1
                                                 else "controlTextColor")
    assert cases["inactive"]["tabs"][0]["theme"][0] == {"kind": "pattern", "key": "0x4502003", "tint": 7}
    assert cases["pressed"]["tabs"][1]["theme"][0]["key"] == "0x4582002"
    assert [tab["tab"][2] for tab in cases["fit_boundary"]["tabs"]] == [82., 64., 145.]
    assert [tab["tab"][2] for tab in cases["first_reduction"]["tabs"]] == [82., 64., 144.]
    for name, labels in (("constrained_250", ["Keyboard", "Mouse", "Keyboa..."]),
                         ("constrained_195", ["Keyb...", "Mouse", "Keyb..."]),
                         ("truncation_off", list(LABELS))):
        assert [tab["text_bounds"][0]["text"] for tab in cases[name]["tabs"]] == labels
    assert cases["clipped_90"]["tabs"][2]["paints"] == []
    return cases


if __name__ == "__main__":
    main()
