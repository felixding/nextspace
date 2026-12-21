#!/usr/bin/env python3
"""Replay the original Tiger raster paths at the missing 175% caption sizes."""

from hashlib import sha256
from math import floor
import os
from pathlib import Path
import struct
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
sys.path[:0] = [str(EVIDENCE / name) for name in (
    "closed-popup-caption", "pane-caption-proof", "tiger-title-text")]

from reference import Quartz
from machine import Machine, f32, word
from native_inputs import read_dvd
from title_raster import Lucida, TitleRaster
from trace import dvd_inputs
from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_EIP

ARCHIVE = EVIDENCE / "shared-caption-installed/source-changes.tar.gz"
ATLAS = HERE / "caption-glyphs-175.bin"
DONOR_HASH = "d393bf09cff39fb0d393fbc9df41294c40c978b9f4f1bacc7930388a108c6a02"


class BitmapRequest(Exception):
    pass


def binary32(value):
    return f32(word(value))


def supply_memmove(quartz):
    def move(destination, source, length):
        quartz.cpu.mem_write(destination, bytes(quartz.cpu.mem_read(source, length)))
        return destination

    quartz.functions["_memmove"] = (3, move)


def read_atlas(data):
    magic, count, strike_count, reserved = struct.unpack_from("<4sHBB", data)
    assert magic == b"PBG1" and count and reserved == 0
    glyphs = struct.unpack_from(f"<{count}H", data, 8)
    assert glyphs == tuple(sorted(set(glyphs)))
    strikes = {}
    cursor = 8 + 2 * count
    for _ in range(strike_count):
        quarters, phases, reserved = struct.unpack_from("<BBH", data, cursor)
        assert reserved == 0 and phases > 0 and quarters not in strikes
        total = count * phases
        offsets = struct.unpack_from(f"<{total}I", data, cursor + 4)
        cursor += 4 + 4 * total
        records = []
        for offset in offsets:
            assert offset == cursor and cursor + 4 <= len(data)
            width, height = data[cursor + 2:cursor + 4]
            end = cursor + 4 + width * height
            records.append(data[cursor:end])
            cursor = end
        strikes[quarters] = phases, records
    assert cursor == len(data)
    return glyphs, strikes


def bitmap_placement(quartz):
    cg = "CoreGraphics"

    def observe(*_):
        horizontal, vertical, codes, count, _bitmaps = quartz.args(5)
        glyphs = [quartz.read(codes + 4 * i, "2BH") for i in range(count)]
        raise BitmapRequest(horizontal, vertical, glyphs)

    entry = quartz.address(cg, "_lock_bitmaps")
    quartz.cpu.hook_add(UC_HOOK_CODE, observe, begin=entry, end=entry)
    supply_memmove(quartz)
    font, key, matrix, lock = [quartz.reserve() for _ in range(4)]
    capacity = 0
    ids = advances = positions = bitmaps = 0
    quartz.write(font + 0x10, "H", 1)  # Identity of the cached Lucida Grande face.

    def position(points, scale, origin, glyphs, vectors):
        nonlocal capacity, ids, advances, positions, bitmaps
        # The origin and advance vectors are in y-up Quartz coordinates.
        assert len(glyphs) == len(vectors)
        count = len(glyphs)
        if count > capacity:
            capacity = count
            ids, advances, positions, bitmaps = (quartz.reserve(count * size) for size in (2, 8, 8, 4))
        size = points * scale
        quartz.write(matrix, "6f", size, 0., 0., size, 0., 0.)
        assert quartz.run(cg, "_CGFontKeyCreate", key, font, matrix, 0, 3) == key
        quartz.write(ids, f"{count}H", *glyphs)
        quartz.write(advances, f"{2*count}f", *(part * scale for vector in vectors for part in vector))
        x, y = origin
        try:
            quartz.run(cg, "_CGFontLockBitmaps", lock, key, word(x * scale), word(y * scale),
                       ids, advances, count, positions, bitmaps)
        except BitmapRequest as request:
            return request.args, quartz.read(positions, f"{2*count}f")
        raise AssertionError("The original glyph run never reached the bitmap cache")

    return position


def verify_bitmap_placement(quartz, phases):
    position = bitmap_placement(quartz)
    # The original 13-point pop-up title "10" starts at (11, -17) in Quartz.
    for scale, xy, horizontal_phases in (
        (1., (11., -17., 19., -17.), (0, 0)),
        (1.25, (13., -22., 24., -22.), (2, 0)),
        (1.5, (16., -26., 28., -26.), (1, 1)),
        (1.75, (19., -30., 33., -30.), (0, 1)),
        (2., (22., -34., 38., -34.), (0, 0)),
    ):
        request, actual = position(13, scale, (11, -17), (20, 19), ((8.22021484375, 0.),) * 2)
        assert request == (phases[13 * scale], 1, [(horizontal_phases[0], 0, 20),
                                                   (horizontal_phases[1], 0, 19)])
        assert actual == xy

    # Exercise forward and backward movement, a raised glyph that returns to
    # the baseline, and values on either side of a device-pixel boundary.
    samples = (
        ((11, -17), ((8.22021484375, 0), (-2.125, 2.375), (2.125, -2.375), (0, 0))),
        ((-0.25, 0.625), ((-0.8125, -1.625), (1.666666667, 0.75), (0, 0.5), (0, 0))),
        ((17.99999999, -17.00000001), ((0.00000105, -0.9999999), (-0.75000012, 1.0000001), (1.25, 0), (0, 0))),
    )
    glyphs = (20, 19, 20, 19)

    for scale in (1., 1.25, 1.5, 1.75, 2.):
        columns = phases[13 * scale]
        for origin, vectors in samples:
            request, actual = position(13, scale, origin, glyphs, vectors)
            x, y = (binary32(part * scale) for part in origin)
            expected = []
            codes = []
            for glyph, (dx, dy) in zip(glyphs, vectors):
                left, bottom = floor(x), floor(y)
                phase = min(columns - 1, int(binary32(binary32(x - left) * columns)))
                expected.extend((left, bottom))
                codes.append((phase, 0, glyph))
                x = binary32(x + binary32(dx * scale))
                y = binary32(y + binary32(dy * scale))
            assert request == (columns, 1, codes) and actual == tuple(expected), (scale, origin, request, actual)


class GlyphContext(Quartz):
    def __init__(self, binaries):
        Machine.__init__(self, binaries)

    def import_hook(self, cpu, pc, size, context):
        target = self.images["CoreGraphics"].symbols.get(self.imports.get(pc))
        if target and target != pc:
            cpu.reg_write(UC_X86_REG_EIP, target)
        else:
            super().import_hook(cpu, pc, size, context)


def verify_draw_transform():
    cg, rip = "CoreGraphics", "libRIP.A.dylib"
    quartz = GlyphContext(read_dvd("AppKit", cg, rip))
    supply_memmove(quartz)
    context, state, text, options, render, font, delegate, table, ids, advances = (
        quartz.reserve() for _ in range(10))
    quartz.write(context + 8, "I", 0x43545854)
    quartz.write(context + 0x5c, "2I", render, state)
    quartz.write(context + 0x80, "I", delegate)
    quartz.write(state + 0x40, "I", options)
    quartz.write(state + 0x50, "I", text)
    quartz.write(options + 0x24, "B", 1)
    quartz.write(render + 8, "2f", 72., 72.)
    quartz.write(render + 0x34, "B", 1)
    quartz.write(font + 0x10, "H", 1)
    quartz.write(delegate + 8, "I", table)
    quartz.write(delegate + 0x10, "I", context)
    quartz.write(table + 0x1c, "I", quartz.address(rip, "_ripc_DrawGlyphs"))
    quartz.write(text + 0x18, "2I", 0, font)
    quartz.write(text + 0x20, "fI", 13., 3)
    quartz.write(ids, "3H", 20, 19, 20)
    vectors = ((8.22021484375, 0.), (-2.125, 2.375), (2.125, -2.375))
    quartz.write(advances, "6f", *(n for vector in vectors for n in vector))

    def observe(image, symbol, callback):
        entry = quartz.address(image, symbol)
        quartz.cpu.hook_add(UC_HOOK_CODE, lambda *_: callback(), begin=entry, end=entry)

    def clip():
        # Supply the destination clip. Replay the actual transforms up to the
        # bitmap lock, where verify_bitmap_placement picks up the device vectors.
        output, = quartz.args(1)
        quartz.write(output + 0x14, "4i", -1024, -1024, 2048, 2048)
        quartz.ret(1)

    def key():
        _, face, matrix, resolution, mode = quartz.args(5)
        assert face == font and mode == 3 and quartz.read(resolution, "2f") == (72., 72.)
        matrices.append(quartz.read(matrix, "6f"))

    def lock():
        _, _, x, y, glyphs, device, count, _, _ = quartz.args(9)
        assert glyphs == ids and count == len(vectors)
        raise BitmapRequest((f32(x), f32(y)), quartz.read(device, "6f"))

    matrices = []
    observe(rip, "_ripc_GetRenderingState", clip)
    observe(cg, "_CGFontKeyCreate", key)
    observe(cg, "_CGFontLockBitmaps", lock)
    for scale in (1., 1.25, 1.5, 1.75, 2.):
        for ctm, glyph_matrix, horizontal_scale, rise in (
            ((scale, 0., 0., scale), (1., 0., 0., 1.), 1., 0.),
            ((scale, 0., 0., -scale), (1., 0., 0., -1.), 1., 0.),
            ((scale, .125, -.175, -scale), (1.125, .25, -.375, -.875), .83333, 1.625),
        ):
            quartz.write(state + 4, "6f", *ctm, 4.25, -.625)
            quartz.write(text + 0xc, "f", horizontal_scale)
            quartz.write(text + 0x14, "f", rise)
            quartz.run(cg, "_CGContextSetTextMatrix", context, *map(word, (*glyph_matrix, 13.75, 21.25)))
            quartz.run(cg, "_CGContextSetTextPosition", context, word(11.), word(17.))

            u, v, w, z = map(binary32, ctm)
            a, b, c, d = glyph_matrix
            first = (binary32(binary32(a * 13.) * binary32(horizontal_scale)),
                     binary32(binary32(b * 13.) * binary32(horizontal_scale)))
            second = (binary32(c * 13.), binary32(d * 13.))
            x, y = binary32(11. + binary32(c * rise)), binary32(17. + binary32(d * rise))
            origin = (binary32(u * x + w * y + 4.25), binary32(v * x + z * y - .625))
            columns = [binary32(value) for h, k in (first, second) for value in (u * h + w * k, v * h + z * k)]
            device_vectors = tuple(binary32(value) for dx, dy in vectors for value in (u * dx + w * dy, v * dx + z * dy))
            try:
                quartz.run(cg, "_CGContextShowGlyphsWithAdvances", context, ids, advances, len(vectors))
            except BitmapRequest as request:
                assert request.args == (origin, device_vectors), (scale, ctm, request.args)
            else:
                raise AssertionError("The original glyph run never reached the bitmap lock")
            assert matrices == [(*columns, *origin)], matrices
            matrices.clear()


def quantized_quartz(binaries):
    quartz = Quartz(binaries)
    cg = "CoreGraphics"
    settings = {}

    def default_preference(*_):
        name, value = quartz.args(2)
        settings[quartz.cstring(name)] = value
        quartz.ret(value)

    for symbol in ("_CGDefaultsGetIntegerValue", "_CGDefaultsGetBooleanValue"):
        entry = quartz.address(cg, symbol)
        quartz.cpu.hook_add(UC_HOOK_CODE, default_preference, begin=entry, end=entry)
    quartz.run(cg, "_initializeQuantizationParameters")
    assert settings == {"CGFontQX": 0xffffffff, "CGFontQY": 0xffffffff,
                        "CGFontShouldQuantize": 1, "CGFontQuantizationMinScale": 6}
    return quartz


def original_phases(sizes):
    cg = "CoreGraphics"
    quartz = quantized_quartz(dvd_inputs("AppKit", "CoreGraphics"))
    transform, result = quartz.reserve(), quartz.reserve()
    phases = {}
    for size in sizes:
        quartz.write(transform, "6f", size, 0., 0., size, 0., 0.)
        quartz.run(cg, "_CGFontGetQuantizationLevel", transform, result)
        phases[size], vertical = quartz.read(result, "2I")
        assert vertical == 1 and phases[size] > 0
    verify_bitmap_placement(quartz, phases)
    return phases


def generated_atlas(data):
    glyphs, strikes = read_atlas(data)
    face = Lucida(13)
    characters = {}
    requested = set(glyphs)
    for code in range(32, 0xfffe):
        char = chr(code)
        glyph = face.glyph(char)
        if glyph in requested:
            characters.setdefault(glyph, char)
    assert characters.keys() == requested
    ordered = [characters[glyph] for glyph in glyphs]
    base_sizes = (44, 52)
    additional = (77, 91)
    phases = original_phases([size / 4 for size in (44, 52, 65, 78, 77, 91, 104)])
    assert (phases[19.25], phases[22.75]) == (2, 2)

    candidate = bytearray(data)
    candidate[6] += len(additional)
    comparisons = generated = 0
    with TemporaryDirectory(prefix="tiger-caption-strikes-") as temp:
        raster = TitleRaster("".join(ordered), Path(temp))
        for quarters in (*base_sizes, *additional):
            size = quarters / 4
            raster.phases = raster.engine.set_size(size)
            raster.cache.clear()
            assert raster.phases == phases[size]
            masks = []
            for char in ordered:
                for phase in range(raster.phases):
                    x, y, width, height, mask = raster.glyph(char, phase)
                    masks.append(struct.pack("<bbBB", x, y, width, height) + mask)
            if quarters in base_sizes:
                assert strikes[quarters] == (raster.phases, masks), quarters
                comparisons += len(masks)
                continue
            assert quarters not in strikes
            candidate += struct.pack("<BBH", quarters, raster.phases, 0)
            offsets = len(candidate)
            candidate += bytes(4 * len(masks))
            for index, mask in enumerate(masks):
                struct.pack_into("<I", candidate, offsets + index * 4, len(candidate))
                candidate += mask
            generated += len(masks)

    assert candidate[7:len(data)] == data[7:]
    ids, output_strikes = read_atlas(candidate)
    assert ids == glyphs and len(output_strikes) == len(strikes) + len(additional)
    assert all(output_strikes[size] == strike for size, strike in strikes.items())
    return bytes(candidate), comparisons, generated


def main():
    verify_draw_transform()
    with tarfile.open(ARCHIVE) as archive:
        data = archive.extractfile("src/tiger/caption-glyphs.bin").read()
    assert sha256(data).hexdigest() == DONOR_HASH, "The caption provider candidate changed"
    candidate, comparisons, generated = generated_atlas(data)
    if sys.argv[1:] == ["--stage"]:
        ATLAS.write_bytes(candidate)
    else:
        assert not sys.argv[1:] and ATLAS.read_bytes() == candidate
    print(f"Verified native glyph transforms and bitmap placement at five scales, matched {comparisons:,} existing masks, "
          f"and replayed {generated:,} new masks at 175%.")
    print(f"Candidate atlas SHA-256 {sha256(candidate).hexdigest()}")


if __name__ == "__main__":
    main()
