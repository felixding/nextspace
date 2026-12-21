"""Run the distinct regular HIPushButton and HITheme draw path from 8H1619."""

from original import dvd_inputs
from hitoolbox import CheckBox
from appkit import floats
from unicorn.x86_const import UC_X86_REG_EIP


INFO = "__ZN12HIPushButton22GetThemeButtonDrawInfoEP21HIThemeButtonDrawInfo"


class CarbonButton(CheckBox):
    def __init__(self, inputs):
        super().__init__(inputs)
        self.at("_HLTBGetEnvironmentVariable", lambda: self.ret(0))
        self.cache_dicts = {}
        self.functions.update({
            "_CFAbsoluteTimeGetCurrent": (0, lambda: 100.),
            "_CFDictionaryCreateMutable": (4, self.create_dict),
            "_CFDictionaryGetValue": (2, lambda obj, key: self.cache_dicts[obj].get(key, 0)),
            "_CFDictionaryAddValue": (3, lambda obj, key, val: self.cache_dicts[obj].update({key: val})),
            "_CGDataProviderCreateWithData": (4, lambda *_: self.reserve()),
            "_CGDataProviderRelease": (1, lambda _: 0),
            "_CGImageCreate": (10, lambda *_: self.reserve()),
            "_CGImageSetSharedIdentifier": (2, lambda *_: 0),
            "_CGPatternCreateWithImage": (2, lambda *_: self.reserve()),
            "_CGColorSpaceCreatePattern": (1, lambda *_: self.reserve()),
            "_CGColorCreateWithPattern": (3, lambda *_: self.reserve()),
            "_CGPatternRelease": (1, lambda _: 0),
            "_CGContextSetPatternPhase": (3, lambda _, x, y: self.cg_ops.append(("pattern-phase", floats((x, y))))),
            "_CGContextSetFillColorWithColor": (2, lambda *_: 0),
            "_CGContextGetAllowsDithering": (1, lambda _: 1),
            "_CGContextSetAllowsDithering": (2, lambda *_: 0),
            "_CGContextFillRect": (5, lambda _, *r: self.cg_ops.append(("fill", floats(r)))),
        })

    def import_hook(self, cpu, pc, size, context):
        name = self.imports[pc]
        if name == "_CGContextGetBaseCTM":
            out, _ = self.args(2)
            self.write(out, "6f", 1., 0., 0., 1., 0., 0.)
            return self.ret(out, out=out)
        if name in ("_CGAffineTransformInvert", "_CGAffineTransformConcat", "_CGPointApplyAffineTransform"):
            cpu.reg_write(UC_X86_REG_EIP, self.images["CoreGraphics"].symbols[name])
            return
        return super().import_hook(cpu, pc, size, context)

    def create_dict(self, *_):
        obj = self.reserve()
        self.cache_dicts[obj] = {}
        return obj

    def at(self, name, callback):
        if name == "__ZN6HIView18GetSyntheticHiliteEv":
            callback = lambda: self.ret(10 if self.held else 0)
        return super().at(name, callback)

    def capture_info(self):
        # The base fixture observes HIView's public draw call before continuing.
        rect, info, _, orientation, _ = self.args(5)
        values = self.read(info, "II3H")
        if values[2] == 25:  # kThemePushButton, regular.
            self.draw_info_calls.append((self.read(rect, "4f"), values, orientation))

    def regular(self, *, focused=False, **settings):
        self.configure_check(value=0, focused=focused, bounds=(20., 30., 96., 20.), **settings)
        self.write(self.checkbox + 0x194, "B", 0)
        self.call_carbon(INFO, self.checkbox, self.info)
        info = self.read(self.info, "II3H")
        bounds = self.background_bounds()
        assert self.draw_theme() == 0
        return {"draw_info": info, "background": bounds, "label_bounds": self.read(self.out, "4f"),
                "mappings": self.mappings, "resources": self.asset_requests,
                "descriptors": self.paint, "graphics": self.cg_ops}


if __name__ == "__main__":
    print(CarbonButton(dvd_inputs()).regular())
