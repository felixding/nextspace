"""Execute the stock HICheckBox and HITheme draw instructions against DVD resources."""

import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from appkit import HASHES, HERE, art, dvd_inputs, f32
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EIP

sys.path.insert(0, str(HERE.parent / "scroller-trace"))
from carbon import Carbon

DRAW = "__ZN10HICheckBox8DrawSelfEsPK9__HIShapeP9CGContext"
INFO = "__ZN10HICheckBox22GetThemeButtonDrawInfoEP21HIThemeButtonDrawInfo"


class CheckBox(Carbon):
    def __init__(self, inputs):
        binaries = {name: inputs[name] for name in ("AppKit", "HIToolbox", "CoreGraphics", "QD", "HIServices")}
        super().__init__(binaries, inputs["Extras2.rsrc"])
        assert hashlib.sha256(self.carbon.data).hexdigest() == HASHES["HIToolbox"]
        self.services = self.images["HIServices"]
        assert hashlib.sha256(self.services.data).hexdigest() == HASHES["HIServices"]
        self.checkbox = self.obj("HICheckBox", 0x300)
        self.bar = self.checkbox  # Reuse the existing mock HIObject encoded-ref service.
        self.table = self.reserve(0x200)
        self.focus_entry = self.reserve()
        self.focus_window = self.reserve()
        self.other_window = self.reserve()
        self.write(self.checkbox, "I", self.table)
        self.write(self.table + 0x120, "I", self.focus_entry)
        self.cpu.hook_add(UC_HOOK_CODE, lambda *_: self.ret(11 if self.focused else 0),
                          begin=self.focus_entry, end=self.focus_entry)
        self.title = self.string("Ignore Case")
        self.rect = self.reserve()
        self.cg_ops = []
        self.mappings = []
        self.asset_requests = []
        self.font_calls = []
        self.draw_info_calls = []
        self.cg_images = {}
        self.colors = {}
        self.variant_header = self.reserve()
        self.variant_data = self.dvd_resource(b"tvar", 128)
        self.write(self.variant_header + 2, "H", struct.unpack_from("<H", self.variant_data, 4)[0])
        self.write(self.theme + 0x54, "I", self.variant_header)
        self.pref_number = self.reserve()
        self.variant_maps = {
            variant: {(kind[::-1], alias): ident
                      for kind, alias, ident, _ in struct.iter_unpack("<4shh8s", self.dvd_resource(b"tdat", variant + 1))}
            for variant in (0, 1, 2)
        }
        self.at("__ZN6HIView18GetSyntheticHiliteEv", lambda: self.ret(11 if self.held else 0))
        self.at("_GetUserFocusWindow", lambda: self.ret(self.focus_window if self.key else self.other_window))
        self.at("__ZN6HIView10FindHIViewEP16OpaqueControlRef",
                lambda: self.ret(self.checkbox if self.args(1)[0] == self.checkbox else 0))
        self.at("_HIWindowGetScaleMode", self.window_scale)
        self.at("_CreateCGImageFromPixMapList", self.create_image)
        self.at("_HIThemeDrawTextBox", self.text_box)
        self.at("_HIThemeDrawButton", self.capture_info)
        self.at("__ThemeImageMapToActual", self.map_input)
        for symbol, count in (("_CGContextSaveGState", 1), ("_CGContextRestoreGState", 1),
                              ("_CGContextClipToRect", 5)):
            self.functions[symbol] = count, lambda _, *args, name=symbol: self.cg_ops.append((name, tuple(map(f32, args))))
        self.functions.update({
            "_CGContextTranslateCTM": (3, self.translate_ctm),
            "_CGContextScaleCTM": (3, self.scale_ctm),
            "_CFStringCreateCopy": (2, lambda _a, string: string),
            "_CFStringGetLength": (1, lambda string: self.string_info(string)[1]),
            "_GetSysDirection": (0, lambda: 0xffffffff if self.rtl else 1),
            "_CGImageGetWidth": (1, lambda image: self.cg_images[image][2]),
            "_CGImageGetHeight": (1, lambda image: self.cg_images[image][3]),
            "_CGImageRelease": (1, lambda _: 0),
            "_CGContextDrawImage": (6, self.cg_image),
            "_CGColorSpaceCreateDisplayRGB": (0, lambda: self.context),
            "_CGColorCreate": (2, self.make_color),
            "_CGColorSpaceRelease": (1, lambda _: 0),
            "_CGColorRelease": (1, lambda _: 0),
            "_CGStyleRelease": (1, lambda _: 0),
            "_CGStyleCreateFocusRingWithColor": (2, self.capture_style),
            "_CGContextSetStyle": (2, lambda *_: 0),
            "_CGContextBeginTransparencyLayer": (2, lambda *_: self.cg_ops.append(("begin-layer",))),
            "_CGContextEndTransparencyLayer": (1, lambda *_: self.cg_ops.append(("end-layer",))),
            "_GetPortTextFont": (1, lambda _: 0),
            "_GetPortTextSize": (1, lambda _: 0),
            "_GetPortTextFace": (1, lambda _: 0),
            "_GetPortTextMode": (1, lambda _: 1),
            "_GetPortPenPixPatDirect": (1, lambda _: 0),
            "_GetPortBackPixPatDirect": (1, lambda _: 0),
            "_QDGetPatternOrigin": (1, lambda out: self.write(out, "I", 0)),
            "_GetPenState": (1, lambda out: self.cpu.mem_write(out, bytes(18))),
            "_CGContextSetRGBFillColor": (5, lambda _, *rgba: self.cg_ops.append(("text-color", tuple(map(f32, rgba))))),
            "_CFPreferencesCopyAppValue": (2, self.tint_preference),
            "_CFNumberGetValue": (3, self.preference_number),
            "_GetTextEncodingBase": (1, lambda encoding: encoding & 0xffff),
        })
        for name in ("_TextFont", "_TextSize", "_TextFace", "_TextMode"):
            self.functions[name] = 1, lambda val, trap=name: self.font_calls.append((trap, val))
        self.global_pointers()

    def dvd_resource(self, kind, ident):
        from appkit import RESOURCE
        return RESOURCE["resource"](self.extras, kind, ident)

    def import_hook(self, cpu, pc, size, context):
        name = self.imports.get(pc)
        if name in ("_CGContextGetClipBoundingBox", "_CGContextGetCTM"):
            out, port = self.args(2)
            assert port == self.context
            values = self.user_clip() if name == "_CGContextGetClipBoundingBox" else self.ctm
            self.write(out, f"{len(values)}f", *values)
            return self.ret(out, out=out)
        qd = self.images["QD"]
        if name in ("_SetRect", "_OffsetRect", "_InsetRect", "_SectRect") and name in qd.symbols:
            cpu.reg_write(UC_X86_REG_EIP, qd.symbols[name])
            return
        return super().import_hook(cpu, pc, size, context)

    def global_pointers(self):
        pointers = {"_CGRectZero": (0., 0., 0., 0.), "_CGPointZero": (0., 0.),
                    "_CGRectNull": (float("inf"), float("inf"), 0., 0.),
                    "_kCFPreferencesCurrentApplication": (0.,)}
        for symbol, values in pointers.items():
            entry = self.reserve()
            self.write(entry, f"{len(values)}f", *values)
            for addr, label in self.carbon.labels.items():
                if label == symbol:
                    self.write(addr, "I", entry)

    def capture_info(self):
        rect, info, _, orient, _ = self.args(5)
        self.draw_info_calls.append((self.read(rect, "4f"), self.read(info, "II3H"), orient))

    def window_scale(self):
        _, mode, factor = self.args(3)
        self.write(mode, "I", 1)
        self.write(factor, "f", 1.)
        self.ret(0)

    def tint_preference(self, key, _application):
        assert self.string_value(key) == "AppleAquaColorVariant"
        return self.pref_number if self.tint is not None else 0

    def preference_number(self, number, kind, out):
        assert number == self.pref_number and kind == 3
        self.write(out, "I", self.tint)
        return 1

    def map_input(self):
        self.mappings.append(self.args(3))

    def create_image(self):
        ident, frame, variant, out = self.args(4)
        assert variant == 10000
        key = b"pxm#", ident
        variant_index = self.read(self.theme + 0x80, "H")[0]
        actual = self.variant_maps[variant_index].get(key, self.default_resources.get(key, ident))
        w, h, _ = art(self.extras, actual, frame)
        image = self.reserve()
        self.cg_images[image] = (actual, frame, w, h)
        self.asset_requests.append((ident, variant, actual, frame))
        self.write(out, "I", image)
        self.ret(0)

    def cg_image(self, port, x, y, w, h, image):
        assert port == self.context
        self.cg_ops.append(("image", self.cg_images[image][:2], tuple(map(f32, (x, y, w, h)))))

    def translate_ctm(self, port, x, y):
        assert port == self.context
        x, y = f32(x), f32(y)
        a, b, c, d, tx, ty = self.ctm
        assert b == c == 0
        self.ctm = a, b, c, d, tx + a * x, ty + d * y
        self.cg_ops.append(("_CGContextTranslateCTM", (x, y)))

    def scale_ctm(self, port, x, y):
        assert port == self.context
        x, y = f32(x), f32(y)
        a, b, c, d, tx, ty = self.ctm
        assert b == c == 0
        self.ctm = a * x, b, c, d * y, tx, ty
        self.cg_ops.append(("_CGContextScaleCTM", (x, y)))

    def user_clip(self):
        x, y, w, h = self.device_clip
        a, b, c, d, tx, ty = self.ctm
        assert b == c == 0
        left, right = sorted(((x - tx) / a, (x + w - tx) / a))
        top, bottom = sorted(((y - ty) / d, (y + h - ty) / d))
        return left, top, right - left, bottom - top

    def make_color(self, _, rgba):
        color = self.reserve()
        self.colors[color] = self.read(rgba, "4f")
        return color

    def capture_style(self, params, color):
        self.cg_ops.append(("focus", self.read(params, "3I7fi"), self.colors[color]))
        return self.reserve()

    def text_box(self):
        title, rect, info, port, orientation = self.args(5)
        assert port == self.context
        self.font_calls.append((self.string_value(title), self.read(rect, "4f"), self.read(info, "IIH5I"), orientation))
        self.ret(0)

    def pixmap(self):
        ident, out, _ = self.args(3)
        actual = self.default_resources.get((b"pxm#", ident), ident)
        self.asset_requests.append((ident, actual))
        super().pixmap()

    def draw_descriptors(self):
        start, count, focus, context = self.args(4)
        assert self.context == context
        self.paint.append((focus, [self.read(start + i * 0x38, "3I4fI") for i in range(count)]))

    def configure_check(self, *, value=1, active=True, enabled=True, held=False, key=True,
                        focused=False, size=0, tint=1, rtl=False, bounds=(20., 30., 97., 18.),
                        device_clip=(0., 0., 250., 150.)):
        self.focused, self.held, self.key, self.tint, self.rtl = focused, held, key, tint, rtl
        self.device_clip = device_clip
        self.ctm = 1., 0., 0., 1., 0., 0.
        self.paint, self.layout_data, self.cg_ops = [], [], []
        self.mappings, self.asset_requests, self.font_calls, self.draw_info_calls = [], [], [], []
        self.cpu.mem_write(self.checkbox, bytes(0x300))
        self.write(self.checkbox, "I", self.table)
        self.write(self.checkbox + 0x28, "4f", *bounds)
        self.write(self.checkbox + 0x38, "4f", *bounds)
        self.write(self.checkbox + 0x54, "I", value)
        self.write(self.checkbox + 0x8c, "I", self.title)
        self.write(self.checkbox + 0xa0, "I", self.focus_window)
        self.write(self.checkbox + 0xc8, "2H", enabled, active)
        self.write(self.checkbox + 0xcc, "H", 1)
        self.write(self.checkbox + 0xd2, "H", 1)  # Composited HIView uses local bounds.
        self.write(self.checkbox + 0x122, "H", size)
        self.write(self.rect, "4f", *bounds)
        self.call_carbon("__ZN6TTheme19SetVariantFromPrefsEv", self.theme)

    def button_info(self):
        self.call_carbon(INFO, self.checkbox, self.info)
        return self.read(self.info, "II3H")

    def draw_check(self):
        self.call_carbon(DRAW, self.checkbox, 0, 0, self.context)

    def background_bounds(self):
        assert self.call_carbon("_HIThemeGetButtonBackgroundBounds", self.rect, self.info, self.out) == 0
        return self.read(self.out, "4f")

    def draw_theme(self, orientation=0):
        return self.call_carbon("_HIThemeDrawButton", self.rect, self.info, self.context, orientation, self.out)

    def font_choice(self, font_id):
        # HIServices resolves Roman encoding and the first font fallback.
        saved, self.app = self.app, self.services
        try:
            self.call("_CoreAppearanceGetFontSize", font_id, 0)
            code, value = self.stop + 0x50, self.stop + 0x60
            self.cpu.mem_write(code, b"\xdd\x1d" + struct.pack("<I", value))
            self.cpu.emu_start(code, code + 6, count=1)
            size = self.read(value, "d")[0]
            name, _ = self.call("__Z36CoreAppearanceGetIndFontFallbackCoretmm", font_id, 0, 1)
            return size, self.cstring(name)
        finally:
            self.app = saved


if __name__ == "__main__":
    theme = CheckBox(dvd_inputs())
    theme.configure_check(focused=True)
    print("info", theme.button_info())
    try:
        print("background", theme.background_bounds())
        print("draw", theme.draw_theme())
        print("returned", theme.read(theme.out, "4f"))
        print("font", theme.font_choice(0))
    finally:
        print(json.dumps({key: getattr(theme, key) for key in ("draw_info_calls", "paint", "layout_data",
                                                               "asset_requests", "mappings", "cg_ops")}, indent=2))
