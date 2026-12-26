"""Read-only replay of the 8H1619 stock NSButtonCell drawing path."""

from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib
import runpy
import struct
import sys

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
os.environ.setdefault("LIBUNICORN_PATH", str(HERE.parent / "scroller-trace"))
sys.path.insert(0, str(HERE.parent / "pane-caption-proof"))
from machine import Machine, f32, word
from trace import DVD, INPUTS, TigerDVD
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESP

RESOURCE = runpy.run_path(str(PROJECT / "preview/extract-artwork.py"))
NIB = runpy.run_path(str(PROJECT / "tests/tiger-nib-check.py"))
EXTRAS = INPUTS["HIToolbox"].rsplit("/", 1)[0] + "/Resources/Extras2.rsrc"
OWNERS = {
    "find": NIB["FIND"],
    "disk-images": NIB["DISK_IMAGES"] + "/DiskImagesPrefsPane.nib",
    "terminal": NIB["TERMINAL_COMMAND"],
}
HASHES = {
    "AppKit": "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8",
    "HIToolbox": "6d70d901126783a519d789b0e3f070d9dccbb6adb1946d25c150ce5fe6de7222",
    "HIServices": "bbe616011b98fa1d428f9af6c5b12756d905b6d6f9c46a9ee9aaa20286d57c4a",
}
GEOMETRY = frozenset(("_NSIntegralRect", "_NSOffsetRect", "_NSIsEmptyRect", "_NSInsetRect",
                      "_NSIntersectionRect", "_NSIntersectsRect", "_NSUnionRect", "_NSContainsRect"))


@lru_cache(None)
def dvd_inputs():
    with DVD.open("rb") as stream:
        dvd = TigerDVD(stream)
        version = plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))
        assert (version["ProductVersion"], version["ProductBuildVersion"]) == ("10.4.5", "8H1619")
        names = ("AppKit", "Foundation", "HIToolbox", "CoreGraphics", "LucidaGrande.dfont")
        inputs = {key: dvd.file(INPUTS[key]) for key in names}
        inputs["Extras2.rsrc"] = dvd.file(EXTRAS)
        inputs["libRIP.A.dylib"] = dvd.file(INPUTS["libCGATS.A.dylib"].replace("libCGATS", "libRIP"))
        inputs["QD"] = dvd.file(INPUTS["CoreGraphics"].replace("CoreGraphics", "QD"))
        inputs["HIServices"] = dvd.file(INPUTS["CoreGraphics"].replace("CoreGraphics", "HIServices"))
        for key, path in OWNERS.items():
            inputs[key] = dvd.fork(dvd.entries[path + "/keyedobjects.nib"])
    return inputs


def switch_cells(data):
    archive = plistlib.loads(data)
    assert archive["$archiver"] == "NSKeyedArchiver"
    objects = archive["$objects"]

    def value(ref):
        return objects[ref.data] if ref.data else None

    def resolve(item):
        if isinstance(item, plistlib.UID):
            item = value(item)
        if not isinstance(item, dict):
            return item
        kind = value(item["$class"])["$classname"]
        keys = {
            "NSString": ("NS.string",),
            "NSMutableString": ("NS.string",),
            "NSFont": ("NSName", "NSSize", "NSfFlags"),
            "NSButtonImageSource": ("NSImageName",),
            "NSCustomResource": ("NSResourceName", "NSClassName"),
        }[kind]
        return {"class": kind, **{key: resolve(item[key]) for key in keys if key in item}}

    result = []
    for index, cell in enumerate(objects):
        if not isinstance(cell, dict) or "$class" not in cell:
            continue
        if value(cell["$class"])["$classname"] != "NSButtonCell":
            continue
        image = value(cell["NSAlternateImage"]) if "NSAlternateImage" in cell else None
        if not isinstance(image, dict) or "NSImageName" not in image:
            continue
        if resolve(image["NSImageName"]) != "NSSwitch":
            continue
        view = value(cell["NSControlView"])
        # Supply the coder with the real key values. Control ownership is a host service.
        fields = {key: resolve(ref) for key, ref in cell.items()
                  if key not in ("$class", "NSControlView", "NSTarget")}
        result.append((index, resolve(view["NSFrame"]), fields))
    return result


def art(extras, ident, index):
    data = RESOURCE["resource"](extras, b"pxm#", ident)
    _, _, _, _, h, w, _d1, _d2, _, _, palette, count = struct.unpack_from("<12H", data)
    assert 0 <= index < count
    pixels = RESOURCE["sprite"](extras, ident, w, h, count, (_d1, _d2), palette)
    n = w * h * 4
    return w, h, pixels[index * n:(index + 1) * n]


def floats(values):
    return tuple(map(f32, values))


class Button(Machine):
    def __init__(self, inputs):
        super().__init__({key: inputs[key] for key in ("AppKit", "Foundation", "CoreGraphics")})
        assert hashlib.sha256(self.app.data).hexdigest() == HASHES["AppKit"]
        self.extras = inputs["Extras2.rsrc"]
        self.cell = self.obj("NSButtonCell")
        self.view = self.obj("NSButton", 0x200)
        self.window = self.obj("NSWindow", 0x300)
        self.window_flags = self.reserve(0x200)
        self.write(self.window + 0x80, "I", self.window_flags)
        self.context = self.obj("NSGraphicsContext")
        self.defaults = self.obj("NSUserDefaults")
        self.application = self.obj("NSApplication")
        self.write(self.app.symbols["_NSApp"], "I", self.application)
        self.coder = self.obj("NSKeyedUnarchiver")
        self.source = self.obj("NSButtonImageSource")
        self.font = self.obj("NSFont")
        self.attrib = self.obj("NSAttributedString")
        self.alt_attrib = self.obj("NSAttributedString")
        self.out = self.reserve()
        self.port = self.reserve()
        self.zero = self.reserve()
        self.selectors = {}
        self.image_refs = {}
        self.images_by_ref = {}
        self.attributes = {}
        self.text_colors = {}
        self.cgcolors = {}
        self.focus_styles = {}
        self.methods_by_owner = {}
        self.classes = {name: pc for pc, name in self.class_names.items()}
        self.super_class = {}
        for name in ("NSCell", "NSActionCell", "NSButtonCell"):
            ref = self.classes[name]
            self.super_class[ref] = {"NSButtonCell": "NSActionCell",
                                     "NSActionCell": "NSCell", "NSCell": "NSObject"}[name]
        table = self.app.symbols["_gThemeResourceTable"]
        end = min(pc for pc in self.app.symbols.values() if pc > table)
        self.resources = {key: (rid, index)
                          for key, rid, index in struct.iter_unpack("<IHH", self.app.bytes_at(table, end - table))
                          if key}
        for name in ("_NSZeroRect", "_NSZeroSize", "_NSZeroPoint", "_NSObjectMapValueCallBacks",
                     "_NSIntMapKeyCallBacks", "_NSNonOwnedPointerMapValueCallBacks",
                     "_NSNonRetainedObjectMapKeyCallBacks"):
            self.global_pointer(name, self.zero)
        self.global_pointer("_NSForegroundColorAttributeName", self.reserve())
        self.tables = {}
        for symbol in self.app.symbols:
            for owner in ("NSButtonCell", "NSCell", "NSActionCell", "NSButtonImageSource",
                          "NSButton", "NSWindow", "NSFont"):
                if not symbol.startswith(("-[" + owner + " ", "-[" + owner + "(",
                                          "+[" + owner + " ", "+[" + owner + "(")):
                    continue
                sign, name = symbol[0], symbol.rsplit(" ", 1)[1][:-1]
                self.methods_by_owner[sign, owner, name] = symbol
        self.enable("NSButtonCell",
                    "drawWithFrame:inView:", "drawInteriorWithFrame:inView:", "drawImage:withFrame:inView:",
                    "drawBezelWithFrame:inView:", "drawTitle:withFrame:inView:", "drawingRectForBounds:",
                    "imageRectForBounds:", "titleRectForBounds:", "cellSizeForBounds:", "_leading",
                    "_imageRectWithRect:", "_imageSizeWithSize:", "_insetRect:", "_hasTitle", "_hasImage",
                    "_buttonImageSource", "_buttonType", "initWithCoder:", "keyEquivalent", "keyEquivalentFont", "bezelStyle",
                    "_centerTitle:inRect:", "_alignedTitleRectWithRect:", "_titleSizeWithSize:", "_backgroundColor", "_needsOutline",
                    "_textDimColor", "_textHighlightColor", "isOpaque", "isEnabled", "setFont:",
                    "_commonInit", "setKeyEquivalent:", "backgroundColor")
        self.enable("NSCell", "initWithCoder:", "focusRingType", "+defaultFocusRingType",
                    "_effectiveFocusRingType", "_realControlTint", "state", "setShowsFirstResponder:",
                    "setHighlighted:", "controlSize", "setMnemonicLocation:", "baseWritingDirection",
                    "setBaseWritingDirection:", "setFormatter:", "formatter", "setRepresentedObject:", "setFont:",
                    "_needsHighlightedTextHint", "_usingAlternateHighlightColorWithFrame:inView:")
        self.enable("NSActionCell", "initWithCoder:", "setBaseWritingDirection:")
        self.enable("NSButtonImageSource", "imageSize", "initWithCoder:")
        self.enable("NSWindow", "_hasActiveControls")
        self.enable("NSButton", "isFlipped")
        self.enable("NSFont", "+systemFontSizeForControlSize:", "+systemFontSize", "+smallSystemFontSize")

        self.functions.update({
            "_objc_assign_ivar": (3, self.assign_ivar),
            "_objc_assign_global": (2, self.assign_global),
            "_floorf": (1, lambda x: float(math.floor(f32(x)))),
            "_ceilf": (1, lambda x: float(math.ceil(f32(x)))),
            "_floor": (2, lambda low, high: self.round_double(math.floor, low, high)),
            "_ceil": (2, lambda low, high: self.round_double(math.ceil, low, high)),
            "_NSCreateMapTable": (0, lambda: 0),
            "_NSCreateMapTableWithZone": (0, self.create_map),
            "_NSZoneMalloc": (2, lambda _, n: self.reserve(n)),
            "_NSMapGet": (2, lambda table, key: self.tables[table].get(key, 0)),
            "_NSMapInsertKnownAbsent": (3, lambda table, key, val: self.tables[table].__setitem__(key, val)),
            "__spin_lock_try": (1, lambda _: 1),
            "__spin_unlock": (1, lambda _: 0),
            "_CGColorSpaceCreateDisplayRGB": (0, lambda: self.zero),
            "_NSClassFromString": (1, lambda _: 0),
            "_CGColorCreate": (2, self.cgcolor),
            "_CGStyleCreateFocusRingWithColor": (2, self.cgstyle),
            "_CGContextSetStyle": (2, self.set_style),
            "_CGContextBeginTransparencyLayer": (2, lambda *_: self.ops.append(("begin-layer",))),
            "_CGContextEndTransparencyLayer": (1, lambda *_: self.ops.append(("end-layer",))),
            "_CGColorSpaceRelease": (1, lambda _: 0),
            "_CGColorRelease": (1, lambda _: 0),
            "_CGStyleRelease": (1, lambda _: 0),
        })
        self.at("___NSHasDisplayScaleFactor", lambda: self.ret(0))
        self.at("__NSReadThemeImageFromRsrc", self.theme_image)
        for lock in ("__NSAppKitLock", "__NSAppKitUnlock", "__NSAppKitThemeLock", "__NSAppKitThemeUnlock"):
            self.at(lock, lambda: self.ret(0))
        self.at("__NXAppZone", lambda: self.ret(0))
        self.set_handlers()

    def enable(self, owner, *selectors):
        for selector in selectors:
            sign, name = ("+", selector[1:]) if selector.startswith("+") else ("-", selector)
            symbol = self.methods_by_owner.get((sign, owner, name))
            if symbol:
                self.register(symbol)

    def at(self, symbol, callback):
        address = self.app.symbols[symbol]
        self.cpu.hook_add(UC_HOOK_CODE, lambda *_: callback(), begin=address, end=address)

    def selector(self, name):
        if name not in self.selectors:
            data = name.encode("ascii") + b"\0"
            self.selectors[name] = self.reserve(len(data))
            self.cpu.mem_write(self.selectors[name], data)
        return self.selectors[name]

    def entry(self, owner, name, *values, out=False, sign="-"):
        receiver = {"NSButtonCell": self.cell, "NSWindow": self.window}.get(owner) if sign == "-" else self.classes[owner]
        params = tuple(word(value) if isinstance(value, float) else value & 0xffffffff for value in values)
        args = (receiver, self.selector(name), *params)
        result = self.call(self.methods_by_owner[sign, owner, name], *((self.out, *args) if out else args))
        return self.read(self.out, "4f") if out else result

    def import_hook(self, cpu, pc, size, context):
        name = self.imports.get(pc)
        if name in GEOMETRY:
            cpu.reg_write(UC_X86_REG_EIP, self.images["Foundation"].symbols[name])
            return
        return super().import_hook(cpu, pc, size, context)

    def message(self, symbol):
        # Dispatch the original keyed init super calls and inherited NSCell methods.
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        skip = int("stret" in symbol)
        out = self.args(1)[0] if skip else 0
        receiver, selector = self.args(2, skip)
        if not receiver:
            return super().message(symbol)
        name = self.cstring(selector)
        if "Super" in symbol:
            receiver, super_ref = self.read(receiver, "II")
            owner = self.super_class.get(super_ref, "NSObject")
            classes, sign = (owner,), "-"
            self.write(sp + 4 + 4 * skip, "I", receiver)
        elif receiver in self.class_names:
            owner, sign = self.class_names[receiver], "+"
            classes = (owner, "NSCell") if owner == "NSButtonCell" else (owner,)
        else:
            owner = self.objects.get(receiver, "NSString")
            classes = (owner, "NSActionCell", "NSCell") if owner == "NSButtonCell" else (owner,)
            sign = "-"
        self.calls.append((classes[0], name))
        for owner in (*classes, "*"):
            if (sign, owner, name) in self.methods:
                self.cpu.reg_write(UC_X86_REG_EIP, self.methods[sign, owner, name])
                return
            if (sign, owner, name) in self.handlers:
                count, fn = self.handlers[sign, owner, name]
                return self.ret(fn(receiver, *self.args(count, skip + 2)), out)
        raise RuntimeError(f"Unresolved {sign}[{classes[0]} {name}], caller {self.u32(sp):#x}")

    def on(self, owner, selector, argc, fn, sign="-"):
        self.handlers[sign, owner, selector] = argc, fn

    def set_handlers(self):
        for name in ("retain", "autorelease", "copy", "init"):
            self.on("*", name, 0, lambda obj: obj)
        self.on("*", "release", 0, lambda _: 0)
        self.on("*", "zone", 0, lambda _: 0)
        self.on("*", "isEqual:", 1, lambda obj, other: int(obj == other))
        self.on("NSString", "isEqualToString:", 1, lambda obj, other: int(self.string_value(obj) == self.string_value(other)))
        self.on("NSString", "length", 0, lambda obj: self.string_info(obj)[1])
        self.on("NSString", "copyWithZone:", 1, lambda obj, _: obj)
        self.on("NSButtonCell", "class", 0, lambda _: self.classes["NSButtonCell"])
        self.on("NSButtonCell", "controlView", 0, lambda _: self.u32(self.cell + 0x20))
        self.on("NSButtonCell", "setControlView:", 1, lambda _, view: self.write(self.cell + 0x20, "I", view))
        self.on("NSButtonCell", "_setTextAttributeParaStyleNeedsRecalc", 0, lambda _: 0)
        self.on("NSButtonCell", "accessibilityDecodeOverriddenAttributes:", 1, lambda *_: 0)
        self.on("NSButtonCell", "attributedTitle", 0, lambda _: self.attrib)
        self.on("NSButtonCell", "attributedAlternateTitle", 0, lambda _: self.alt_attrib)
        self.on("NSButtonCell", "font", 0, lambda _: self.font)
        self.on("NSButtonCell", "isEnabled", 0, lambda _: int(not (self.read(self.cell + 8, "B")[0] & 4)))
        self.on("NSButton", "window", 0, lambda _: self.window)
        self.on("NSButton", "selectedCell", 0, lambda _: self.cell)
        self.on("NSButton", "cell", 0, lambda _: self.cell)
        self.on("NSButton", "abortEditing", 0, lambda _: 0)
        self.on("NSButton", "updateCell:", 1, lambda *_: 0)
        self.on("NSButton", "updateCellInside:", 1, lambda *_: 0)
        self.on("NSButton", "_clipViewAncestor", 0, lambda _: self.clip_view)
        self.on("NSView", "focusView", 0, lambda _: self.view, "+")
        self.on("NSClipView", "_focusRingVisibleRect", 0, lambda _: self.focus_clip)
        self.on("NSClipView", "convertRect:toView:", 5, lambda _, *a: floats(a[:4]))
        for name, callback in (("isKeyWindow", lambda: self.active), ("styleMask", lambda: self.window_style),
                               ("_hasKeyAppearance", lambda: self.key_appearance), ("_runningDocModal", lambda: self.modal)):
            self.on("NSWindow", name, 0, lambda _, fn=callback: int(fn()))
        self.on("NSKeyedUnarchiver", "allowsKeyedCoding", 0, lambda _: 1)
        self.on("NSKeyedUnarchiver", "decodeIntForKey:", 1, lambda _, key: self.fields.get(self.string_value(key), 0) & 0xffffffff)
        self.on("NSKeyedUnarchiver", "decodeObjectForKey:", 1, lambda _, key: self.decode_object(self.fields.get(self.string_value(key))))
        self.on("NSKeyedUnarchiver", "containsValueForKey:", 1, lambda _, key: int(self.string_value(key) in self.fields))
        self.on("NSButtonImageSource", "buttonImageSourceWithName:", 1, self.named_source, "+")
        self.on("NSImage", "size", 0, lambda img: tuple(map(float, self.image_refs[img][2:])))
        self.on("NSImage", "_compositeFlipped:atPoint:fromRect:operation:fraction:", 9, self.composite)
        self.on("NSGraphicsContext", "currentContext", 0, lambda _: self.context, "+")
        self.on("NSGraphicsContext", "isFlipped", 0, lambda _: int(self.flipped))
        self.on("NSGraphicsContext", "graphicsPort", 0, lambda _: self.port)
        self.on("NSGraphicsContext", "saveGraphicsState", 0, lambda _: self.ops.append(("save",)), "+")
        self.on("NSGraphicsContext", "restoreGraphicsState", 0, lambda _: self.ops.append(("restore",)), "+")
        self.on("NSUserDefaults", "standardUserDefaults", 0, lambda _: self.defaults, "+")
        self.on("NSUserDefaults", "integerForKey:", 1, self.integer_preference)
        self.on("NSUserDefaults", "boolForKey:", 1, lambda *_: 0)
        self.on("NSMutableDictionary", "allocWithZone:", 1, lambda *_: self.obj("NSMutableDictionary"), "+")
        self.on("NSMutableDictionary", "initWithCapacity:", 1, lambda obj, _: obj)
        self.on("NSMutableDictionary", "setObject:forKey:", 2, lambda *_: 0)
        self.on("NSMutableDictionary", "removeObjectForKey:", 1, lambda *_: 0)
        self.on("NSAttributedString", "string", 0, lambda obj: self.attributes[obj])
        self.on("NSAttributedString", "mutableCopyWithZone:", 1, self.copy_title)
        self.on("NSAttributedString", "length", 0, lambda obj: self.string_info(self.attributes[obj])[1])
        self.on("NSAttributedString", "addAttribute:value:range:", 4, self.set_title_color)
        self.on("NSAttributedString", "_sizeWithSize:", 2, lambda _, w, h: (min(f32(w), self.title_width), self.title_height))
        self.on("NSAttributedString", "_drawCenteredVerticallyInRect:scrollable:", 5, self.draw_title)
        self.on("NSFont", "descender", 0, lambda _: -3.)
        self.on("NSFont", "ascender", 0, lambda _: 13.)
        self.on("NSFont", "__isSystemFont", 0, lambda _: 1)
        self.on("NSFont", "pointSize", 0, lambda _: self.font_record["NSSize"])
        self.on("NSFont", "_defaultLineHeightForUILayout", 0, lambda _: self.title_height)
        for name in ("controlTextColor", "disabledControlTextColor", "alternateSelectedControlTextColor"):
            color = self.obj(name)
            self.on("NSColor", name, 0, lambda _, obj=color: obj, "+")
        self.on("NSColor", "class", 0, lambda obj: obj, "+")
        self.on("NSColor", "respondsToSelector:", 1, lambda *_: 0, "+")

    def assign_ivar(self, value, obj, offset):
        self.write(obj + offset, "I", value)
        return value

    def assign_global(self, value, dest):
        self.write(dest, "I", value)
        return value

    def create_map(self):
        handle = self.reserve()
        self.tables[handle] = {}
        return handle

    @staticmethod
    def round_double(fn, low, high):
        return float(fn(struct.unpack("<d", struct.pack("<II", low, high))[0]))

    def decode_object(self, item):
        if item is None:
            return 0
        if item == self.view:
            return self.view
        if isinstance(item, str):
            return self.string(item)
        if item["class"] in ("NSString", "NSMutableString"):
            return self.string(item["NS.string"])
        if item["class"] == "NSFont":
            self.font_record = item
            return self.font
        if item["class"] == "NSCustomResource":
            assert item == {"class": "NSCustomResource", "NSResourceName": "NSSwitch", "NSClassName": "NSImage"}
            return self.images_by_ref[300, 0]
        assert item == {"class": "NSButtonImageSource", "NSImageName": "NSSwitch"}
        return self.source

    def named_source(self, _class, name):
        return self.source if self.string_value(name) == "NSSwitch" else 0

    def integer_preference(self, _, key):
        assert self.string_value(key) == "AppleAquaColorVariant"
        return self.tint

    def theme_image(self):
        key = self.cpu.reg_read(UC_X86_REG_EDI)
        ident, frame = self.args(2)
        assert self.resources[key] == (ident, frame)
        ref = ident, frame
        if ref not in self.images_by_ref:
            img = self.obj("NSImage")
            self.images_by_ref[ref] = img
            self.image_refs[img] = (*ref, *art(self.extras, *ref)[:2])
        self.lookups.append((key, ident, frame))
        self.ret(self.images_by_ref[ref])

    def composite(self, image, flipped, x, y, sx, sy, w, h, op, alpha):
        self.ops.append(("image", self.image_refs[image][:2], flipped, floats((x, y)), floats((sx, sy, w, h)),
                         op, f32(alpha)))

    def draw_title(self, obj, x, y, w, h, scrollable):
        rect = floats((x, y, w, h))
        self.ops.append(("title", self.string_value(self.attributes[obj]), rect, scrollable,
                         self.text_colors.get(obj, "normal archive attributes")))
        return rect

    def copy_title(self, obj, _zone):
        copy = self.obj("NSAttributedString")
        self.attributes[copy] = self.attributes[obj]
        return copy

    def set_title_color(self, obj, _attribute, color, location, length):
        assert (location, length) == (0, self.string_info(self.attributes[obj])[1])
        self.text_colors[obj] = self.objects[color]

    def cgcolor(self, _, values):
        color = self.reserve()
        self.cgcolors[color] = self.read(values, "4f")
        return color

    def cgstyle(self, params, color):
        style = self.reserve()
        self.focus_styles[style] = (self.read(params, "3I7fi"), self.cgcolors[color])
        return style

    def set_style(self, port, style):
        assert port == self.port
        self.ops.append(("focus", *self.focus_styles[style]))

    def configure(self, fields, *, state=None, enabled=True, held=False, focus=False, active=True, tint=1,
                  flipped=True, focus_clip=None, title_metrics=(52., 16.), window_style=0,
                  key_appearance=False, modal=False, forced_controls=False, cell_tint=0, focus_type=0):
        self.fields = fields.copy()
        self.fields["NSControlView"] = self.view
        self.active, self.tint, self.flipped = active, tint, flipped
        self.window_style, self.key_appearance, self.modal = window_style, key_appearance, modal
        self.write(self.window_flags + 0xb0, "B", 2 * forced_controls)
        self.focus_clip = focus_clip
        self.clip_view = self.obj("NSClipView") if focus_clip else 0
        self.title_width, self.title_height = title_metrics
        self.ops, self.lookups, self.calls = [], [], []
        self.cpu.mem_write(self.cell, bytes(256))
        self.write(self.app.symbols["_gDefaultControlTint"], "I", 0)
        self.attributes[self.attrib] = self.decode_object(fields["NSContents"])
        self.attributes[self.alt_attrib] = self.decode_object(fields.get("NSAlternateContents"))
        # Resolve the stock named image's size from the same native theme lookup.
        switch = self.call("__NSGetThemeButtonImage", 1, 0, 0)[0]
        self.write(self.source + 8, "2f", *self.image_refs[switch][2:])
        assert self.entry("NSButtonCell", "initWithCoder:", self.coder)[0] == self.cell
        if state is not None:
            assert state in (-1, 0, 1)
            bits = self.read(self.cell + 8, "B")[0]
            self.write(self.cell + 8, "B", (bits & ~1) | int(state == 1))
            bits = self.read(self.cell + 0xe, "B")[0]
            self.write(self.cell + 0xe, "B", (bits & ~0x18) | (0x18 if state == -1 else 0))
        if not enabled:
            bits = self.read(self.cell + 8, "B")[0]
            self.write(self.cell + 8, "B", bits | 4)
        self.call("-[NSCell setHighlighted:]", self.cell, self.selector("setHighlighted:"), int(held))
        self.call("-[NSCell setShowsFirstResponder:]", self.cell, self.selector("setShowsFirstResponder:"), int(focus))
        if cell_tint:
            self.call("-[NSCell setControlTint:]", self.cell, self.selector("setControlTint:"), cell_tint)
        if focus_type:
            self.call("-[NSCell setFocusRingType:]", self.cell, self.selector("setFocusRingType:"), focus_type)
        self.ops, self.lookups, self.calls = [], [], []


def main():
    inputs = dvd_inputs()
    button = Button(inputs)
    _, _, fields = switch_cells(inputs["find"])[1]
    button.configure(fields, state=1)
    r = 0., 0., 97., 18.
    for name in ("drawingRectForBounds:", "imageRectForBounds:", "titleRectForBounds:"):
        print(name, button.entry("NSButtonCell", name, *r, out=True))
    button.entry("NSButtonCell", "drawWithFrame:inView:", *r, button.view)
    print(json.dumps({"lookups": button.lookups, "draw": button.ops}, indent=2))


if __name__ == "__main__":
    main()
