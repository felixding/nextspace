"""Read-only disassembly of the local Intel 8H1619 pane-caption paths."""

import argparse
from bisect import bisect_right
import hashlib
from pathlib import Path
import plistlib
import re
import runpy
import struct
import sys
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parent
PROJECT = SCRATCH.parent
DVD = PROJECT / "isos/Mac OS X Tiger 10.4.5 (Intel).iso"
sys.path.insert(0, str(PROJECT / "preview"))
from tiger_iso import TigerDVD

Inspector = runpy.run_path(str(SCRATCH / "brushed-metal/unfocused-shadow/inspect-macho.py"))["MachO"]
from capstone.x86 import X86_OP_MEM, X86_REG_INVALID

FRAMEWORKS = "Frameworks/"
SERVICES = FRAMEWORKS + "ApplicationServices.framework/Versions/A/Frameworks/"
INPUTS = {
    "AppKit": FRAMEWORKS + "AppKit.framework/Versions/C/AppKit",
    "Foundation": FRAMEWORKS + "Foundation.framework/Versions/C/Foundation",
    "HIToolbox": FRAMEWORKS + "Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/HIToolbox",
    "CoreGraphics": SERVICES + "CoreGraphics.framework/Versions/A/CoreGraphics",
    "CoreText": SERVICES + "CoreText.framework/Versions/A/CoreText",
    "libCGATS.A.dylib": SERVICES + "CoreGraphics.framework/Versions/A/Resources/libCGATS.A.dylib",
    "ATS": SERVICES + "ATS.framework/Versions/A/ATS",
    "LucidaGrande.dfont": "Fonts/LucidaGrande.dfont",
}


def dvd_inputs(*names):
    with DVD.open("rb") as disk:
        dvd = TigerDVD(disk)
        version = plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))
        if (version["ProductVersion"], version["ProductBuildVersion"]) != ("10.4.5", "8H1619"):
            raise ValueError(f"Unexpected DVD version {version}")
        return {name: dvd.file(INPUTS[name]) for name in names}


def parse_image(data):
    return Inspector(SimpleNamespace(read_bytes=lambda: data))


def c_string(image, address):
    start = image.offset(address)
    return image.data[start:image.data.index(b"\0", start)].decode("ascii")


def describe(image, address):
    if address in image.labels:
        name = image.labels[address]
    else:
        name = ""
    for (segment, section), (start, size, *_other) in image.sections.items():
        if not start <= address < start + size:
            continue
        try:
            if section in (b"__message_refs", b"__cls_refs"):
                ptr, = struct.unpack("<I", image.bytes_at(address, 4))
                value = c_string(image, ptr)
                if value and value.isprintable():
                    return f"{'sel' if section == b'__message_refs' else 'class'} {value}"
            if section in (b"__cstring", b"__meth_var_names", b"__class_names"):
                return repr(c_string(image, address))
            if section == b"__literal4":
                return str(struct.unpack("<f", image.bytes_at(address, 4))[0])
            if section == b"__literal8":
                return str(struct.unpack("<d", image.bytes_at(address, 8))[0])
        except (ValueError, struct.error):
            pass
        return name or section.decode()
    return name


def instructions(image, address):
    following = image.sorted_symbols[bisect_right(image.sorted_symbols, address)]
    return image.instructions(address, following - address)


def annotated(image, address):
    # Tiger's i386 PIC methods load the address after their get_pc_thunk call.
    bases = {}
    for insn in instructions(image, address):
        target = image.direct_target(insn)
        target_name = image.labels.get(target, "")
        notes = [target_name] if target_name else []
        for operand in insn.operands:
            if operand.type != X86_OP_MEM or operand.mem.index != X86_REG_INVALID:
                continue
            base = insn.reg_name(operand.mem.base)
            if base in bases or operand.mem.base == X86_REG_INVALID:
                addr = (bases.get(base, 0) + operand.mem.disp) & 0xffffffff
                label = describe(image, addr)
                if label:
                    notes.append(f"{addr:08x} {label}")
        if "get_pc_thunk." in target_name:
            bases["e" + target_name.rsplit(".", 1)[1]] = insn.address + insn.size
        yield insn, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pattern", help="regular expression for i386 symbols")
    parser.add_argument("--image", choices=tuple(INPUTS)[:-1], default="AppKit")
    style = parser.add_mutually_exclusive_group()
    style.add_argument("--symbols", action="store_true")
    style.add_argument("--calls", action="store_true", help="show named calls and selector references")
    args = parser.parse_args()
    binary = dvd_inputs(args.image)[args.image]
    image = parse_image(binary)
    print(f"Intel 8H1619 {args.image} i386 SHA-256 {hashlib.sha256(image.data).hexdigest()}")
    pattern = re.compile(args.pattern)
    found = False
    for name, address in sorted(image.symbols.items(), key=lambda item: item[1]):
        if not pattern.search(name):
            continue
        found = True
        print(f"{address:08x} {name}")
        if args.symbols:
            continue
        for insn, notes in annotated(image, address):
            if args.calls and not (notes and (insn.mnemonic in ("call", "jmp") or
                                             any("sel " in note or "class " in note for note in notes))):
                continue
            suffix = f"  {' | '.join(notes)}" if notes else ""
            print(f"  {insn.address:08x} {insn.mnemonic:8s} {insn.op_str:32s}{suffix}".rstrip())
    if not found:
        parser.error("no matching symbol")


if __name__ == "__main__":
    main()
