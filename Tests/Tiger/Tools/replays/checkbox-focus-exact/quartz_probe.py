"""Run the DVD's Quartz focus path against an in-memory capture fixture."""

from hashlib import md5, sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

EVIDENCE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("checkbox_focus_transition", EVIDENCE / "checkbox-focus-transition/verify.py")
transition = module_from_spec(spec)
spec.loader.exec_module(transition)
sys.path.insert(0, str(EVIDENCE / "tiger-square-field-provider"))

from appkit import Machine
from source_replay import QuartzFocus
from trace import DVD, INPUTS, TigerDVD
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP

same = transition.same
RING_BOUNDS = (117, 76, 24, 24)
IMAGE_BOUNDS = (120, 79, 18, 18)

# Format values supplied by CGSDeviceGetGeometry. Byte indexes give the order
# of components in the original in-memory backing, starting with RGBA input.
FORMATS = {
    0x1004: ("argb32", (2, 1, 0, 3), "argb32"),
    4: ("ARGB32", (3, 0, 1, 2), "rgba32"),
}


class WindowFocus(transition.Ring, QuartzFocus):
    """Preserve the original color and blit dispatch with explicit service boundaries."""

    def __init__(self, inputs, window_format):
        super().__init__(inputs)
        self.dictionaries = {}
        self.named_space = self.reserve()
        self.write(self.named_space + 0xc, "3I", 6, 1, 3)
        self.write(self.named_space + 0x20, "4I", 4, 0, 0, 0)
        self.cms_transform = self.reserve()
        self.cms_calls = []
        self.conversion_calls = []
        self.cache_hits = []
        self.install_window_services()
        self.create_window_transform()

        self.encoding_name, self.byte_order, marker = FORMATS[window_format]
        self.expected_blit_calls = ["_ripl_BltShape", f"_{self.encoding_name}_pattern", "_CGBlt_initialize",
                                    "_ripd_Mark", f"_{marker}_mark", f"_{marker}_mark_constantmask"]
        self.channel_indices = tuple(self.byte_order.index(channel) for channel in range(3))
        geometry = self.reserve()
        self.write(geometry + 0x1c, "4iI", *RING_BOUNDS, window_format)
        self.cpu.reg_write(UC_X86_REG_EAX, self.target)
        self.cpu.reg_write(UC_X86_REG_EDX, geometry)
        same(self.call_in(self.rip, "_ripd_UpdateGeometry"), 1, "native device format lookup")
        same(self.u32(self.target + 0x1c), self.cg.symbols[f"_{self.encoding_name}_depth"],
             "CGS device format selects the original CGBlt depth")
        self.write(self.u32(self.target) + 0x38, "I", self.rip.symbols["_ripd_Mark"])
        self.functions["_CGSIsObjKindOfCls"] = (2, self.is_capture_layer)
        self.hook_at(self.rip.symbols["_rips_f_BltImage"], self.set_color_parameters)

        self.blit_calls = []
        for symbol in ("_ripl_BltShape", "_ripd_Mark"):
            self.hook_at(self.rip.symbols[symbol], lambda name=symbol: self.blit_calls.append(name))
        for symbol in ("_argb32_pattern", "_ARGB32_pattern", "_CGBlt_initialize",
                       "_argb32_mark", "_rgba32_mark", "_argb32_mark_constantmask",
                       "_rgba32_mark_constantmask"):
            self.hook_at(self.cg.symbols[symbol], lambda name=symbol: self.blit_calls.append(name))
        self.hook_at(self.cg.symbols["_CGBlt_initialize"], self.observe_pattern)

    def install_window_services(self):
        # CoreFoundation ownership and collections hold fixture objects. The
        # original CoreGraphics code constructs and resolves the transform.
        for address, label in self.cg.labels.items():
            if label in {"_kCFTypeDictionaryValueCallBacks", "_kCFTypeDictionaryKeyCallBacks", "_CGSizeZero"}:
                self.write(address, "I", self.reserve())
        self.functions.update({
            "_CFRetain": (1, lambda obj: obj),
            "_CFRelease": (1, lambda _: 0),
            "_CFGetRetainCount": (1, lambda _: 2),
            "_CFGetTypeID": (1, lambda _: 0),
            "_calloc": (2, lambda count, size: self.reserve(count * size)),
            "_memset": (3, self.memset),
            "_strcmp": (2, self.compare_strings),
            "_pthread_once": (2, lambda *_: 0),
            "_pthread_mutex_init": (2, lambda *_: 0),
            "_pthread_mutexattr_init": (1, lambda _: 0),
            "_pthread_mutexattr_settype": (2, lambda *_: 0),
            "_pthread_mutexattr_destroy": (1, lambda _: 0),
            "_CFDictionaryCreateMutable": (4, self.make_dictionary),
            "_CFDictionaryGetValue": (2, lambda table, key: self.dictionaries[table].get(key, 0)),
            "_CFDictionarySetValue": (3, self.set_dictionary_value),
            "_CFDictionaryGetCount": (1, lambda table: len(self.dictionaries[table])),
            "_CFDictionaryGetKeysAndValues": (3, self.dictionary_items),
            "_CGColorGetColorSpace": (1, lambda _: self.named_space),
        })
        self.hook_at(self.cg.symbols["_CGColorSpaceCreateWithName"], self.lookup_named_space)
        self.hook_at(self.cg.symbols["_CGSGetOnlineDisplayList"], self.one_display)
        self.hook_at(self.cg.symbols["_CGCMSUtilsCalculateMD5"], self.hash_transform_cache_key)
        self.hook_at(0x92ad5e82, lambda: self.cache_hits.append(True))

        interface = self.reserve()
        for slot, callback in ((0, self.create_cms_transform), (0x14, self.convert_same_space)):
            address = self.reserve()
            self.hook_at(address, callback)
            self.write(interface + slot, "I", address)
        self.write(self.cg.symbols["_transf.18813"], "I", interface)

    def create_window_transform(self):
        connection, window = 123, 456  # Opaque CGS handles for the archived window fixture.
        self.transform = self.call_in(self.cg, "_CGWindowColorTransformCreate", connection, window, 0)
        same(self.read(self.transform + 0x50, "4I"), (2, connection, window, 0), "window transform subclass")
        same(self.call_in(self.cg, "_CGColorSpaceCreateDisplayRGB"), self.named_space, "focus source space")
        same(self.call_in(self.cg, "_CGWindowColorTransformUpdateDisplayInfo", self.transform), 0,
             "single-display update keeps the RGB destination")
        destination = self.call_in(self.cg, "_CGColorTransformGetColorSpace", self.transform)
        same(destination, self.named_space, "window destination space")
        self.color_model = self.call_in(self.cg, "_CGColorSpaceGetColorSpaceModel", destination)

        gstate = self.reserve()
        self.call_in(self.cg, "_CGGStateRenderingReset", gstate)
        self.intent = self.call_in(self.cg, "_CGGStateGetRenderingIntent", gstate)
        self.icc_intent = self.call_in(self.cg, "_CGCMSInterfaceGetICCIntent", self.intent)
        same((self.color_model, self.intent, self.icc_intent), (1, 2, 1), "native 1× window color parameters")

    def cg_allocate(self, allocator, type_id, extra, category):
        return self.reserve(8 + extra)

    def memset(self, address, value, size):
        self.cpu.mem_write(address, bytes([value]) * size)
        return address

    def compare_strings(self, first, second):
        left, right = self.cstring(first), self.cstring(second)
        return (left > right) - (left < right)

    def make_dictionary(self, *_):
        table = self.reserve()
        self.dictionaries[table] = {}
        return table

    def set_dictionary_value(self, table, key, value):
        self.dictionaries[table][key] = value

    def dictionary_items(self, table, keys, values):
        items = self.dictionaries[table]
        if keys:
            self.write(keys, f"{len(items)}I", *items)
        if values:
            self.write(values, f"{len(items)}I", *items.values())

    def hash_transform_cache_key(self):
        output, data, length = self.args(3)
        self.cpu.mem_write(output, md5(self.cpu.mem_read(data, length)).digest())
        self.ret(1)

    def lookup_named_space(self):
        same(self.args(1), (self.u32(self.cg.symbols["_kCGColorSpaceDisplayRGB"]),), "named DisplayRGB request")
        self.ret(self.named_space)

    def one_display(self):
        capacity, displays, count = self.args(3)
        same((capacity, displays), (0, 0), "online display count query")
        self.write(count, "I", 1)
        self.ret(0)

    def create_cms_transform(self):
        same(self.args(1), (self.named_space,), "CMS destination for the window transform")
        self.ret(self.cms_transform)

    def convert_same_space(self):
        # Stop at the source-selected ColorSync service. Only its equal-space
        # case is modeled here. The guest's ICC bytes are absent from the capture.
        descriptor, source, destination = self.args(3)
        base, _, resolved, target, intent, _, _, _, bpc, _ = self.read(descriptor, "10I")
        same((base, resolved, target, intent, bpc),
             (self.cms_transform, self.named_space, self.named_space, self.icc_intent, 0),
             "resolved source and destination share the DisplayRGB profile selector")
        self.cms_calls.append(self.read(source, "3f"))
        self.memcpy(destination, source, 12)
        self.ret(1)

    def set_color_parameters(self):
        params = self.args(6)[-1]
        same(params, self.parameters, "RIP focus image parameters")
        self.write(params + 3, "B3I", self.intent, self.transform, self.color_model, 0)

    def import_hook(self, cpu, pc, size, context):
        name = self.imports.get(pc)
        if name == "_CGColorTransformConvertColorComponents":
            transform, space, intent, color, _ = self.args(5)
            same((transform, space, intent), (self.transform, self.named_space, self.intent), "RIP CMS call arguments")
            self.conversion_calls.append(self.read(color, "3f"))
            same(self.u32(cpu.reg_read(UC_X86_REG_ESP)), 0x9142654d, "RIP focus CMS call site")
            cpu.reg_write(UC_X86_REG_EIP, self.cg.symbols[name])
            return
        if name == "_CGBlt_depth":
            cpu.reg_write(UC_X86_REG_EIP, self.cg.symbols[name])
            return
        return super().import_hook(cpu, pc, size, context)

    def is_capture_layer(self, obj, kind):
        return obj == self.destination and kind == self.rip.symbols["__ripl_class"]

    def get_layer_bytes(self):
        layer, flags, bounds = self.args(3)
        if layer == self.destination:
            same((flags, self.read(bounds, "4i")), (0, RING_BOUNDS), "destination blitter reads native A8")
            self.ret(self.output)
        else:
            super().get_layer_bytes()

    def blit_ring(self):
        stack = self.cpu.reg_read(UC_X86_REG_ESP)
        same(self.u32(stack), 0x914265c7, "final RIP halo dispatch site")
        super().blit_ring()
        self.write(stack + 4, "I", self.target)
        self.cpu.reg_write(UC_X86_REG_ESP, stack)
        self.cpu.reg_write(UC_X86_REG_EIP, self.rip.symbols["_ripl_BltShape"])

    def observe_pattern(self):
        params, = self.args(1)
        color = self.read(self.u32(params + 0x44), "4B")
        self.pattern_rgba = tuple(color[self.byte_order.index(channel)] for channel in range(4))

    def paint(self, paint, sprite, damage, backing):
        encoded = bytes((*pixel, 255)[channel] for pixel in backing for channel in self.byte_order)
        stride = RING_BOUNDS[2] * 4
        self.write(self.target + 0x28, "2I", stride, self.target_pixels)
        self.cpu.mem_write(self.target_pixels, encoded)
        self.blit_calls.clear()
        self.cms_calls.clear()
        self.conversion_calls.clear()
        self.cache_hits.clear()
        mask = self.source_ring(sprite[3::4], IMAGE_BOUNDS, damage, paint["style"], paint["color"])
        same(self.allocated, [(119, 78, 20, 20), RING_BOUNDS], "native A8 capture and convolved extents")
        same(self.draws[-1], ("halo", False, RING_BOUNDS, 2, paint["style"][3]), "native halo destination arguments")
        same(self.blit_calls, self.expected_blit_calls, "native window blitter through the constant mask")
        same(self.conversion_calls, [paint["color"][:3]], "Quartz receives the selected appearance's source RGB")
        same(len(self.cms_calls) + len(self.cache_hits), 1, "native color conversion or cache hit")
        output = self.cpu.mem_read(self.target_pixels, len(encoded))
        pixels = tuple(tuple(output[i + k] for k in self.channel_indices) for i in range(0, len(output), 4))
        return pixels, {
            "a8_sha256": sha256(mask).hexdigest(),
            "pattern_premultiplied_rgba": self.pattern_rgba,
            "blitter_calls": self.blit_calls.copy(),
            "quartz_color_cache_hit": bool(self.cache_hits),
        }


def profile_route(inputs):
    """Verify the ColorSync profile lookup separately from its missing guest data."""
    path = INPUTS["libCGATS.A.dylib"].replace("libCGATS", "libCSync")
    with DVD.open("rb") as stream:
        library = TigerDVD(stream).file(path)
    machine = Machine({"AppKit": inputs["AppKit"], "libCSync": library})
    machine.app = machine.images["libCSync"]
    library_hash = sha256(machine.app.data).hexdigest()
    same(library_hash, "c53941b7ec0c91b3fa433ece75e0351635b83db4b2d9d5b3eeaf27daf4ee40cb", "8H1619 i386 libCSync")
    lookups = []
    profile = machine.reserve()

    def open_shmem(name, flags, mode):
        lookups.append(("shared profile", machine.cstring(name)))
        same((flags, mode), (0, 0x124), "read-only profile lookup")
        return 0xffffffff  # Exercise the missing-object fallback without touching host shmem.

    def system_profile(out):
        lookups.append(("fallback", "CMGetSystemProfile"))
        machine.write(out, "I", profile)
        return 0

    def copy_profile(out, location, original):
        same((location, original), (0, profile), "copy the system profile")
        machine.write(out, "I", profile)
        return 0

    machine.functions.update({
        "_pthread_mutex_lock": (1, lambda _: 0),
        "_pthread_mutex_unlock": (1, lambda _: 0),
        "_shm_open": (3, open_shmem),
        "_CMGetSystemProfile": (1, system_profile),
        "_CMCopyProfile": (3, copy_profile),
        "_CMCloseProfile": (1, lambda _: 0),
        "_CMCloneProfileRef": (1, lambda _: 0),
    })
    same(machine.call("_CMSGetDisplayProfile", 0)[0], profile, "ID zero resolves through the system profile route")
    same(lookups, [("shared profile", "_CGSYSPROFILE"), ("fallback", "CMGetSystemProfile")], "DisplayRGB lookup")
    return {
        "libCSync_i386_sha256": library_hash,
        "display_id": 0,
        "lookups": lookups,
        "icc_bytes": None,
    }
