"""Compile Intel Tiger caption layout and bind its Lucida Grande data."""

from bisect import bisect_left
from hashlib import sha256
from pathlib import Path
import plistlib
import struct
import sys
import tempfile
from types import SimpleNamespace

import pypcode

from appkit_translation import (APPKIT_SHA256, THUNKS, cstring, data_at, emit_data,
                                in_section, lift_routines, pic_references)
from font_translation import emit_native
from tiger_iso import MachO, TigerDVD


FAST = "+[NSStringDrawingTextStorage _fastDrawString:"
FONT_SHA = "4ecb7f96b59ee2a19a5a97b403f93323c67f126ec040ecea07fa632775ebb760"
HITOOLBOX_SHA = "6d70d901126783a519d789b0e3f070d9dccbb6adb1946d25c150ce5fe6de7222"
ICU_DATA_SHA = "a2dce8c09d43463dd3e06b6f0583f39c69f51d782d8f93cb35acbbf6ffda6f4b"
SELECTORS = {
    "ATTRIBUTE": "objectForKey:", "SCREEN_FONT": "screenFontWithRenderingMode:",
    "POINT_SIZE": "pointSize", "ATTRIBUTES_COUNT": "count",
    "SUITABLE_PARAGRAPH": "_isSuitableForFastStringDrawingWithAlignment:lineBreakMode:tighteningFactorForTruncation:",
    "LATIN1_MAPPING": "_latin1MappingTable:", "IS_HIRAGINO": "_isHiraginoFont",
    "SYSTEM_FONT": "systemFontOfSize:", "BASELINE_HEIGHT": "_baseLineHeightForFont:",
    "ASCENDER_DELTA": "_ascenderDeltaForBehavior:", "ASCENDER": "ascender",
    "DESCENDER": "descender", "LEADING": "_leading", "GRAPHICS_PORT": "graphicsPort",
    "IS_FLIPPED": "isFlipped", "TOTAL_ADVANCES": "_totalAdvancementForNativeGlyphs:count:",
    "GLYPH_ADVANCES": "getAdvancements:forPackedGlyphs:length:", "SET_COLOR": "set",
    "SET_IN_CONTEXT": "setInContext:", "FONT_BOUNDS": "boundingRectForFont",
}
IMPORTS = {
    "OBJC_SEND": "_objc_msgSend", "OBJC_SEND_REAL": "_objc_msgSend_fpret",
    "OBJC_SEND_STRUCT": "_objc_msgSend_stret", "FLOOR_F": "_floorf", "CEIL_F": "_ceilf",
    "FLOOR_D": "_floor", "CEIL_D": "_ceil", "CHARACTERS_PTR": "_CFStringGetCharactersPtr",
    "CHARACTERS_COPY": "_CFStringGetCharacters", "CHARACTER_SPACING": "_CGContextSetCharacterSpacing",
    "TEXT_POSITION": "_CGContextSetTextPosition", "SHOW_GLYPHS": "_CGContextShowGlyphsWithAdvances",
}
ATTRIBUTES = ("_NSFontAttributeName", "_NSOriginalFontAttributeName", "_NSForegroundColorAttributeName",
              "_NSBaselineOffsetAttributeName", "_NSKernAttributeName")


def emit_font(out, font):
    if sha256(font).hexdigest() != FONT_SHA:
        raise ValueError("Expected the original Intel 8H1619 Lucida Grande Regular face")
    count, = struct.unpack_from(">H", font, 4)
    tables = {name: font[offset:offset + length] for name, _, offset, length in
              struct.iter_unpack(">4sIII", font[12:12 + 16 * count])}
    cmap = tables[b"cmap"][36:]  # Unicode BMP subtable in the pinned face.
    assert struct.unpack_from(">H", cmap) == (4,)
    segments = struct.unpack_from(">H", cmap, 6)[0] // 2
    ends = struct.unpack_from(f">{segments}H", cmap, 14)

    def glyph(code):
        index = bisect_left(ends, code)
        start, = struct.unpack_from(">H", cmap, 16 + 2 * (segments + index))
        if code < start:
            return 0
        delta, = struct.unpack_from(">h", cmap, 16 + 2 * (2 * segments + index))
        offset = 16 + 2 * (3 * segments + index)
        distance, = struct.unpack_from(">H", cmap, offset)
        if not distance:
            return (code + delta) & 0xffff
        mapped, = struct.unpack_from(">H", cmap, offset + distance + 2 * (code - start))
        return (mapped + delta) & 0xffff if mapped else 0

    # The original NSFont mapping takes 192 character slots and five ligatures.
    codes = (*range(32, 128), *range(160, 256), *range(0xfb00, 0xfb05))
    mapping = [glyph(code) for code in codes]
    em, = struct.unpack_from(">H", tables[b"head"], 18)
    count, = struct.unpack_from(">H", tables[b"maxp"], 4)
    metric_count, = struct.unpack_from(">H", tables[b"hhea"], 34)
    ascent, descent, leading = struct.unpack_from(">3h", tables[b"hhea"], 4)
    for name, value in (("EM", em), ("ASCENT", ascent), ("DESCENT", descent), ("LEADING", leading)):
        print(f"#define FONT_{name} ({value})", file=out)
    x, y, right, top = struct.unpack_from(">4h", tables[b"head"], 36)
    print(f"static const int font_bounds[] = {{{x}, {y}, {right - x}, {top - y}}};", file=out)
    advances = [struct.unpack_from(">H", tables[b"hmtx"], 4 * min(gid, metric_count - 1))[0]
                for gid in range(count)]
    for name, values in (("latin1_map", mapping), ("font_advances", advances)):
        print(f"static const U2 {name}[] = {{", file=out)
        for start in range(0, len(values), 16):
            print("    " + ", ".join(map(str, values[start:start + 16])) + ",", file=out)
        print("};", file=out)
    print("static const U2 menu_cmap[][2] = {", file=out)
    for code in (*range(32, 0x250), *range(0x370, 0x530), *range(0x1e00, 0x2500), 0xf8ff, *range(0xfb00, 0xfb05)):
        mapped = glyph(code)
        if mapped:
            print(f"    {{{code:#06x}, {mapped}}},", file=out)
    print("};", file=out)


def emit_menu_modifiers(hit, out):
    if hit.sha256 != HITOOLBOX_SHA:
        raise ValueError("Expected the original Intel Tiger 8H1619 HIToolbox slice")
    strings = hit.symbols["__ZZ15GetCmdKeyStringmhE16kModifierStrings"]
    # MeasureCmdKeyModifiers uses this signed adjustment table for role 101.
    adjust = struct.unpack("<16i", hit.bytes_at(0x91e7ccc0, 64))
    print("#define TIGER_MENU_MODIFIERS", file=out)
    print("static const U2 menu_modifier_strings[16][5] = {", file=out)
    for i in range(16):
        words = struct.unpack("<16H", hit.bytes_at(strings + 32 * i, 32))
        count = words.index(0)
        assert count <= 4
        print("    {" + ", ".join(map(str, words[:count + 1])) + "},", file=out)
    print("};", file=out)
    print("static const int menu_modifier_adjustments[16] = {"
          + ", ".join(map(str, adjust)) + "};", file=out)


def emit_line_breaks(out, data):
    """Extract the default ICU 3.2 line iterator that AppKit calls through CarbonCore."""
    if sha256(data).hexdigest() != ICU_DATA_SHA:
        raise ValueError("Expected the original Intel Tiger ICU 3.2 data")
    base, = struct.unpack_from("<H", data)
    count, = struct.unpack_from("<I", data, base)
    offset, = (start for index in range(count)
               for name, start in (struct.unpack_from("<2I", data, base + 4 + 8 * index),)
               if data.startswith(b"icudt32l/line.brk\0", base + name))
    entry = base + offset
    header, = struct.unpack_from("<H", data, entry)
    rules = entry + header
    magic, version, _, categories, forward, _ = struct.unpack_from("<6I", data, rules)
    trie, extent = struct.unpack_from("<2I", data, rules + 48)
    states, row_bytes, flags = struct.unpack_from("<3I", data, rules + forward)
    assert (magic, version, row_bytes, flags) == (0xb1a0, 1, 2 * (4 + categories), 1)
    print(f"static const U2 caption_line_states[{states}][{1 + categories}] = {{", file=out)
    for state in range(states):
        accepted, lookahead, _, _, *transitions = struct.unpack_from(
            f"<{4 + categories}h", data, rules + forward + 16 + state * row_bytes)
        assert lookahead == 0 and accepted in (-1, 0)
        print("    {" + ", ".join(map(str, [int(accepted == -1), *transitions])) + "},", file=out)
    print("};", file=out)
    signature, options, indices, values = struct.unpack_from("<4I", data, rules + trie)
    assert (signature, options, extent) == (0x54726965, 0x225, 16 + 2 * (indices + values))
    words = struct.unpack_from(f"<{indices + values}H", data, rules + trie + 16)
    print(f"#define CAPTION_LINE_TRIE_INITIAL {indices}", file=out)
    print("static const U2 caption_line_trie[] = {", file=out)
    for start in range(0, len(words), 16):
        print("    " + ", ".join(map(str, words[start:start + 16])) + ",", file=out)
    print("};", file=out)


def emit_caption(app, font, out, hit, break_data):
    if app.sha256 != APPKIT_SHA256:
        raise ValueError("Expected the Intel Tiger 8H1619 AppKit slice")
    decoder = pypcode.Context("x86:LE:32:default")
    fast, = (name for name in app.symbols if name.startswith(FAST))
    routines = {"FAST_DRAW": fast, "CONTAINER_ORIGIN": "__NSCalculateContainerOrigin"}
    compiled = {}
    thunks = {}
    imports = {}
    references = set()
    entries = {}
    import_names = {app.symbols[name]: name for name in IMPORTS.values()}
    for key, name, start, machine, ops in lift_routines(app, routines, decoder):
        entries[key] = start
        compiled[start] = name, ops
        for op in ops:
            if op.opcode.name != "CALL":
                continue
            site = op.inputs[0].offset
            stub = app.bytes_at(site, 4)
            if stub in THUNKS:
                thunks[site] = THUNKS[stub]
                compiled[site] = ("i386 PIC thunk", decoder.translate(stub, site).ops)
            elif stub[0] == 0xe9:
                displacement, = struct.unpack("<i", app.bytes_at(site + 1, 4))
                name = import_names.get((site + 5 + displacement) & 0xffffffff)
                if name:
                    imports[name] = site
        references.update(pic_references(decoder.disassemble(machine, start).instructions, thunks))
    slots = [app.symbols[name] for name in ATTRIBUTES]
    defaults = app.symbols["_readFastStringDrawingDefaults"]
    selectors = {}
    for address in references:
        if in_section(app, b"__OBJC", b"__message_refs", address):
            pointer, = struct.unpack("<I", app.bytes_at(address, 4))
            selectors[cstring(app, pointer)] = pointer

    print("#define _GNU_SOURCE\n#define TIGER_CAPTION_RUNTIME", file=out)
    emit_native(out, compiled)
    for key, start in entries.items():
        print(f"#define {key} {start:#x}u", file=out)
    print(f"#define DEFAULTS_READ {defaults:#x}u", file=out)
    for names, addresses in ((SELECTORS, selectors), (IMPORTS, imports)):
        for name, symbol in names.items():
            print(f"#define {name} {addresses[symbol]:#x}u", file=out)
    emit_data(out, {address: data_at(app, address, 16) for address in references | set(slots) | {defaults}})
    print("static const U4 attribute_slots[] = {" + ", ".join(map(hex, slots)) + "};", file=out)
    emit_font(out, font)
    emit_menu_modifiers(hit, out)
    emit_line_breaks(out, break_data)
    print('#include "caption-host.inc"', file=out)


def generate(iso, font, output):
    with iso.open("rb") as disk:
        dvd = TigerDVD(disk)
        if plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))["ProductBuildVersion"] != "8H1619":
            raise ValueError("Expected Intel Tiger build 8H1619")
        app = MachO(SimpleNamespace(read_bytes=lambda: dvd.file("Frameworks/AppKit.framework/Versions/C/AppKit")))
        hit = MachO(SimpleNamespace(read_bytes=lambda: dvd.file(
            "Frameworks/Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/HIToolbox")))
        break_data = dvd.fork(dvd.entries["usr/share/icu/icudt32l.dat"])
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        source = Path(work) / "caption.c"
        with source.open("w") as out:
            emit_caption(app, font.read_bytes(), out, hit, break_data)
        source.replace(output)


if __name__ == "__main__":
    generate(*(Path(arg) for arg in sys.argv[1:]))
