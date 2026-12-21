"""Host services for Tiger's original CarbonCore and ICU text breaks."""

from hashlib import sha256
from pathlib import Path
import re

from trace import parse_image
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EIP


CARBON_CORE = ("System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/"
               "CarbonCore.framework/Versions/A/CarbonCore")
LIBRARIES = {
    "CarbonCore": (CARBON_CORE, "7130a7b574c1afde11b129cd6174c5acfca29e64317273bfee1933e1a230eed1"),
    "libicucore": ("usr/lib/libicucore.A.dylib", "cb969ad1fbaf5fa5996c4953de621d040bf180b1c1ff102b02fbcef08f7ade6d"),
}


def load_text_breaks(disc, binaries):
    for name, (path, digest) in LIBRARIES.items():
        data = disc.fork(disc.entries[path])
        assert sha256(parse_image(data).data).hexdigest() == digest
        binaries[name] = data
    rules = disc.fork(disc.entries["usr/share/icu/icudt32l.dat"])
    assert sha256(rules).hexdigest() == "a2dce8c09d43463dd3e06b6f0583f39c69f51d782d8f93cb35acbbf6ffda6f4b"
    return rules


def route_text_break(machine, cpu, symbol):
    if symbol.startswith("_ubrk_"):
        image = "libicucore"
    elif symbol in ("_UCCreateTextBreakLocator", "_UCFindTextBreak"):
        image = "CarbonCore"
    else:
        return False
    cpu.reg_write(UC_X86_REG_EIP, machine.images[image].symbols[symbol])
    return True


def bind_text_breaks(machine, rules, locale_name="en_US"):
    def copy_string(destination, origin, count=None):
        data = bytearray()
        while count is None or len(data) < count:
            byte = machine.cpu.mem_read(origin + len(data), 1)[0]
            if not byte:
                break
            data.append(byte)
        data = bytes(data)
        machine.cpu.mem_write(destination, data + b"\0" if count is None else data.ljust(count, b"\0"))
        return destination

    def find(pointer, char, reverse=False):
        value = machine.cstring(pointer) + "\0"
        offset = (value.rfind if reverse else value.find)(chr(char))
        return pointer + offset if offset >= 0 else 0

    def compare(left, right, count, binary):
        if binary:
            a, b = bytes(machine.cpu.mem_read(left, count)), bytes(machine.cpu.mem_read(right, count))
        else:
            a, b = machine.cstring(left)[:count], machine.cstring(right)[:count]
        return int(a > b) - int(a < b)

    def parse_decimal(pointer, end, base):
        assert base == 10
        match = re.match(r"\s*[+-]?\d+", machine.cstring(pointer))
        if end:
            machine.write(end, "I", pointer + (match.end() if match else 0))
        return int(match[0]) if match else 0

    def stat(path, output):
        if Path(machine.cstring(path)).name != "icudt32l.dat":
            return 0xffffffff
        machine.write(output + 0x30, "Q", len(rules))
        return 0

    def mmap_rules(address, length, protection, flags, fd, offset, high):
        assert (address, length, protection, flags, fd, offset, high) == (0, len(rules), 1, 1, 3, 0, 0)
        return data

    data = machine.reserve(len(rules))
    machine.cpu.mem_write(data, rules)
    locale = machine.reserve()
    machine.cpu.mem_write(locale + 0x3c, locale_name.split("_", 1)[0].encode("ascii") + b"\0")
    machine.cpu.mem_write(locale + 0x50, locale_name.encode("ascii") + b"\0")
    machine.functions.update({
        "_pthread_mutex_lock": (1, lambda _: 0), "_pthread_mutex_unlock": (1, lambda _: 0),
        "_pthread_mutex_init": (2, lambda *_: 0), "_setlocale": (2, lambda _, __: locale + 0x50),
        "_strcpy": (2, copy_string), "_strncpy": (3, copy_string), "_strchr": (2, find),
        "_strrchr": (2, lambda address, char: find(address, char, True)),
        "_strlen": (1, lambda address: len(machine.cstring(address))),
        "_strcmp": (2, lambda a, b: compare(a, b, None, False)),
        "_strncmp": (3, lambda a, b, n: compare(a, b, n, False)),
        "_memcmp": (3, lambda a, b, n: compare(a, b, n, True)),
        "_strcat": (2, lambda dst, src: copy_string(dst + len(machine.cstring(dst)), src) and dst),
        "_strtol": (3, parse_decimal), "_getenv": (1, lambda _: 0),
        "_malloc": (1, machine.reserve), "_free": (1, lambda _: 0),
        "_memcpy": (3, machine.memmove), "_memmove": (3, machine.memmove),
        "_memset": (3, lambda to, byte, size: machine.cpu.mem_write(to, bytes([byte & 255]) * size) or to),
        "_calloc": (2, lambda count, size: machine.reserve(count * size)),
        "_stat": (2, stat), "_open": (2, lambda _, flags: 3 if flags == 0 else 0xffffffff),
        "_mmap": (7, mmap_rules), "_close": (1, lambda _: 0), "_munmap": (2, lambda *_: 0),
    })
    carbon = machine.images["CarbonCore"]
    for name, value in (("_UCRefreshThreadGlobals", locale), ("_LocaleLoadPlugIn", 0)):
        address = carbon.symbols[name]
        machine.cpu.hook_add(UC_HOOK_CODE, lambda *_, value=value: machine.ret(value), begin=address, end=address)
