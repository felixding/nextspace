"""Small i386 AppKit call harness. Missing imports and messages are fatal."""

import re
import struct
import sys
from types import SimpleNamespace

from trace import SCRATCH, parse_image
from tiger_iso import MachO

sys.path.insert(0, str(SCRATCH / "brushed-metal/geometry-shadow/packages/installed"))
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EDX, UC_X86_REG_EIP,
    UC_X86_REG_ESP, UC_X86_REG_FPCW, UC_X86_REG_MXCSR,
)


def f32(word):
    return struct.unpack("<f", struct.pack("<I", word))[0]


def word(value):
    return struct.unpack("<I", struct.pack("<f", value))[0]


class Machine:
    heap = 0x71010000
    stack = 0x71fe0000
    stop = 0x71000000
    real = stop + 0x30
    real_return = stop + 0x10

    def __init__(self, binaries):
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_32)
        self.cpu.mem_map(self.stop, 0x1000000)
        self.cpu.mem_write(self.real_return, b"\xdd\x05" + struct.pack("<I", self.real) + b"\xc3")
        self.cpu.reg_write(UC_X86_REG_FPCW, 0x037f)
        self.cpu.reg_write(UC_X86_REG_MXCSR, 0x1f80)
        self.images = {}
        self.imports = {}
        self.class_names = {}
        regions = []
        parsed = {}
        for name, data in binaries.items():
            parsed[name] = macho = MachO(SimpleNamespace(read_bytes=lambda: data))
            regions.extend((addr & ~4095, (addr + extent + 4095) & ~4095)
                           for _, addr, extent, _, _ in macho.segments if extent)
        merged = []
        for start, end in sorted(regions):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        for start, end in merged:
            self.cpu.mem_map(start, end - start)
        for name, macho in parsed.items():
            image = self.images[name] = parse_image(binaries[name])
            for _, address, _, offset, length in macho.segments:
                if length:
                    self.cpu.mem_write(address, macho.data[offset:offset + length])
            for (segment, section), (address, length, *_other) in image.sections.items():
                if segment == b"__IMPORT" and section == b"__jump_table":
                    self.imports.update((pc, label) for pc, label in image.labels.items()
                                        if address <= pc < address + length)
                    self.cpu.hook_add(UC_HOOK_CODE, self.import_hook, begin=address, end=address + length - 1)
                if section == b"__cls_refs":
                    for ptr in self.read(address, f"{length // 4}I"):
                        self.class_names[ptr] = self.cstring(ptr)
        self.app = self.images["AppKit"]
        self.methods = {}
        self.handlers = {}
        self.functions = {}
        self.objects = {}
        self.cfstring = {}
        self.cf_types = {}
        self.cf_type_names = {}
        self.calls = []
        self.stores = {}

    def reserve(self, size=0x100):
        address = self.heap
        self.heap += (size + 15) & ~15
        if self.heap >= self.stack:
            raise MemoryError("fixture heap exhausted")
        return address

    def obj(self, name, size=0x100):
        address = self.reserve(size)
        self.objects[address] = name
        return address

    def cf_register(self, structure):
        name = self.cstring(self.u32(structure + 4))
        identifier = 10 + len(self.cf_type_names)
        self.cf_type_names[identifier] = name
        return identifier

    def cf_new(self, _allocator, type_id, extra, _category):
        obj = self.reserve(8 + extra)
        self.cf_types[obj] = type_id
        return obj

    def memmove(self, dst, src, count):
        self.cpu.mem_write(dst, bytes(self.cpu.mem_read(src, count)))
        return dst

    def create_store(self, slot, size, count):
        run, records = self.obj("NSRunStorage"), self.reserve((size + 4) * count)
        self.write(run + 4, "11I", count, size, 0, count, 0, 0, records, 0x7fffffff, 0, 0, count)
        self.write(slot, "I", run)
        self.stores[run] = records, size, count, {}

    def replace_elements(self, obj, start, length, value, _coalesces):
        records, size, count, runs = self.stores[obj]
        assert 0 <= start < start + length <= count
        runs[start] = self.read(value, f"{size // 4}I")
        for index, (first, data) in enumerate(sorted(runs.items())):
            self.write(records + index * (size + 4), f"{1 + len(data)}I", first, *data)
        self.write(obj + 0xc, "I", len(runs))
        self.write(obj + 0x20, "I", 0x7fffffff)

    def string(self, text):
        address = self.obj("NSString")
        units = text.encode("utf-16le")
        buffer = self.reserve(len(units) + 2)
        self.cpu.mem_write(buffer, units + b"\0\0")
        self.cfstring[address] = (buffer, len(units) // 2)
        return address

    def string_info(self, address):
        if address in self.cfstring:
            return self.cfstring[address]
        _type, flags, ptr, length = self.read(address, "4I")
        if not length:
            return self.cfstring[self.string("")]
        if flags & 0x10:
            return ptr, length
        text = self.cpu.mem_read(ptr, length).decode("ascii")
        info = self.cfstring[self.string(text)]
        self.cfstring[address] = info
        return info

    def string_value(self, address):
        ptr, length = self.string_info(address)
        return self.cpu.mem_read(ptr, 2 * length).decode("utf-16le")

    def cstring(self, address):
        return self.cpu.mem_read(address, 256).split(b"\0", 1)[0].decode("ascii")

    def read(self, address, fmt):
        return struct.unpack("<" + fmt, self.cpu.mem_read(address, struct.calcsize("<" + fmt)))

    def write(self, address, fmt, *values):
        self.cpu.mem_write(address, struct.pack("<" + fmt, *values))

    def u32(self, address):
        return self.read(address, "I")[0]

    def global_pointer(self, name, value):
        for address, label in self.app.labels.items():
            if label == name and address != self.app.symbols.get(name):
                self.write(address, "I", value)

    def register(self, *symbols):
        for symbol in symbols:
            match = re.fullmatch(r"([+-])\[(\w+)(?:\([^)]*\))? ([^\]]+)\]", symbol)
            self.methods[match.groups()] = self.app.symbols[symbol]

    def hook(self, symbol, callback):
        address = self.app.symbols[symbol]
        return self.cpu.hook_add(UC_HOOK_CODE, callback, begin=address, end=address)

    def args(self, count, skip=0):
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        return self.read(sp + 4 + 4 * skip, f"{count}I")

    def ret(self, value=0, out=0):
        if isinstance(value, float):
            self.write(self.real, "d", value)
            self.cpu.reg_write(UC_X86_REG_EIP, self.real_return)
            return
        if isinstance(value, tuple) and out:
            self.write(out, "4f", *value)
            value = out
        if isinstance(value, tuple):
            a, d = value
            self.cpu.reg_write(UC_X86_REG_EDX, word(d) if isinstance(d, float) else d)
            value = word(a) if isinstance(a, float) else a
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        self.cpu.reg_write(UC_X86_REG_EAX, value or 0)
        self.cpu.reg_write(UC_X86_REG_ESP, sp + (8 if out else 4))
        self.cpu.reg_write(UC_X86_REG_EIP, self.u32(sp))

    def import_hook(self, _cpu, pc, _size, _context):
        symbol = self.imports.get(pc, f"{pc:#x}")
        if symbol.startswith("_objc_msgSend"):
            self.message(symbol)
            return
        if symbol in self.functions:
            argc, callback = self.functions[symbol]
            self.ret(callback(*self.args(argc)))
            return
        native = {
            "_NSInsetRect": "Foundation", "_NSIntersectsRect": "Foundation",
            "_NSMouseInRect": "Foundation",
            "_NSEqualSizes": "Foundation", "_NSIntersectionRect": "Foundation",
            "_CGAffineTransformMakeScale": "CoreGraphics", "_CGFontGetGlyphTransformedAdvances": "CoreGraphics",
            "_CGFontGetPrivateData": "CoreGraphics",
        }
        if symbol in native:
            self.cpu.reg_write(UC_X86_REG_EIP, self.images[native[symbol]].symbols[symbol])
            return
        raise RuntimeError(f"Unresolved import {symbol} at {pc:#x}, caller {self.u32(self.cpu.reg_read(UC_X86_REG_ESP)):#x}")

    def message(self, symbol):
        sp = self.cpu.reg_read(UC_X86_REG_ESP)
        out = self.u32(sp + 4) if "stret" in symbol else 0
        skip = 1 if out else 0
        receiver, selector = self.args(2, skip)
        name = self.cstring(selector)
        if not receiver:
            if out:
                return self.ret((0., 0., 0., 0.), out)
            if "fpret" in symbol:
                return self.ret(0.)
            self.cpu.reg_write(UC_X86_REG_EDX, 0)
            return self.ret(0)
        if "Super" in symbol:
            receiver = self.u32(receiver)
            is_cell_super = self.objects.get(receiver) == "NSTextFieldCell" and name != "init"
            classes = ("NSCell",) if is_cell_super else ("NSObject",)
            self.write(sp + 4 + skip * 4, "I", receiver)
            sign = "-"
        elif receiver in self.class_names:
            classes, sign = (self.class_names[receiver],), "+"
        else:
            owner = self.objects.get(receiver, "NSString")
            classes = (owner, "NSCell") if owner == "NSTextFieldCell" else (owner,)
            sign = "-"
        self.calls.append((classes[0], name))
        for owner in classes + ("*",):
            if (sign, owner, name) in self.methods:
                target = self.methods[sign, owner, name]
                self.cpu.reg_write(UC_X86_REG_EIP, target)
                return
            if (sign, owner, name) in self.handlers:
                argc, callback = self.handlers[sign, owner, name]
                return self.ret(callback(receiver, *self.args(argc, skip + 2)), out)
        raise RuntimeError(f"Unresolved {sign}[{classes[0]} {name}], caller {self.u32(sp):#x}")

    def call(self, symbol, *args):
        entry = self.app.symbols[symbol]
        self.write(self.stack, f"{len(args) + 1}I", self.stop, *args)
        self.cpu.reg_write(UC_X86_REG_ESP, self.stack)
        self.cpu.reg_write(UC_X86_REG_EBP, 0)
        self.cpu.emu_start(entry, self.stop, count=1_000_000)
        if self.cpu.reg_read(UC_X86_REG_EIP) != self.stop:
            raise RuntimeError(f"{symbol} did not return")
        return self.cpu.reg_read(UC_X86_REG_EAX), self.cpu.reg_read(UC_X86_REG_EDX)
