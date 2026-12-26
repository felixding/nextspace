"""Generate glyphs and focus rings with a native translation of Tiger's rasterizer."""
import argparse
import ctypes
import mmap
import struct
import subprocess
import tempfile
from pathlib import Path

from font_translation import compile_font
from tiger_iso import MachO


def binary32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def outlines(font_path, tmp):
    program = tmp / "font-paths"
    subprocess.run(["cc", str(Path(__file__).with_name("font-paths.c")), "-O2", "-framework",
                    "CoreText", "-framework", "CoreGraphics", "-framework", "CoreFoundation",
                    "-o", str(program)], check=True)
    glyphs = {}
    for line in subprocess.check_output([program, font_path], text=True).splitlines():
        tag, *fields = line.split()
        if tag == "font":
            em, *bounds = map(int, fields)
        elif tag == "glyph":
            char, gid, advance, *box = fields
            points = []
            glyphs[char] = (int(gid), int(advance), list(map(int, box)), points)
        else:
            points.append((int(tag), list(map(float, fields))))
    return em, bounds, glyphs


class TigerRasterizer:
    # Addresses below belong to the two checked binaries. The callbacks supply
    # the font outlines, metrics and allocator normally supplied by ATS and libc.
    def __init__(self, images, library, em, bounds, glyphs):
        self.native = ctypes.CDLL(str(library))
        self.native.invoke.argtypes = [ctypes.c_uint32]
        self.native.invoke.restype = ctypes.c_uint32
        self.native.push_real.argtypes = [ctypes.c_double]
        self.native.push_real.restype = None
        self.regs = (ctypes.c_ubyte * 8192).in_dll(self.native, "regs")
        self.memory = mmap.mmap(-1, 1 << 32, flags=mmap.MAP_PRIVATE | mmap.MAP_ANON)
        ctypes.c_void_p.in_dll(self.native, "mem").value = ctypes.addressof(
            ctypes.c_ubyte.from_buffer(self.memory))
        for image in images:
            for name, addr, _, offset, length in image.segments:
                if name == b"__DATA":
                    self.memory[addr:addr + length] = image.data[offset:offset + length]
            for (seg, sec), (addr, length) in image.sections.items():
                if ((seg == b"__IMPORT" and sec == b"__pointers") or
                    (seg == b"__TEXT" and sec in (b"__const", b"__literal4", b"__literal8",
                                                  b"__literal16", b"__cstring"))):
                    self.memory[addr:addr + length] = image.bytes_at(addr, length)
        self.em = em
        self.glyphs = glyphs
        self.heap = 0x1080000
        self.scratch = 0x1010000
        priv, cache = 0x1031000, 0x1032000
        self.write(priv + 0x50, "I", cache)
        for i in range(12):
            self.write(cache + 48 * i + 8, "f", 1000.0)  # Uninitialized size entry.

        services = {}
        def imported(address, argc, function, struct_result=False):
            services[address] = argc, function, struct_result

        def dispatch(address):
            if address not in services:
                return 0
            try:
                argc, function, struct_result = services[address]
                sp, = struct.unpack_from("<I", self.regs, 16)
                result = function(*self.read(sp + 4, "I" * argc))
                if result is not None:
                    struct.pack_into("<I", self.regs, 0, result)
                struct.pack_into("<I", self.regs, 16, sp + (8 if struct_result else 4))
                return 1
            except Exception as exc:
                self.service_error = exc
                return 0

        self.service_error = None
        self.callback = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32)(dispatch)
        ctypes.c_void_p.in_dll(self.native, "service").value = ctypes.cast(
            self.callback, ctypes.c_void_p).value

        def allocate(_ctx, length):
            addr = self.heap
            self.heap += (length + 15) & ~15
            if self.heap >= 0x13e0000:
                raise MemoryError("Tiger rasterizer heap exhausted")
            return addr
        alloc, release, callbacks = 0x1001100, 0x1001150, 0x1001180
        imported(alloc, 2, allocate)
        imported(0x92ab5028, 1, lambda n: allocate(0, n))  # page_heap_malloc
        imported(0x92ae3d6e, 1, lambda _p: None)  # The arena is discarded after generation.
        imported(release, 2, lambda *_: None)
        self.write(callbacks, "2I", alloc, release)
        imported(0xa2aba23a, 2, lambda dst, n: self.put(dst, bytes(n)))  # bzero
        imported(0xa2aba096, 3, lambda dst, c, n: self.put(dst, bytes([c & 255]) * n) or dst)
        for entry in (0xa2aba046, 0xa2aba3ca):
            imported(entry, 3, lambda dst, src, n: self.put(dst, self.memory[src:src+n]) or dst)
        # libCGATS returns CGRect by hidden pointer and CGFloat via x87.
        by_id = {value[0]: value[2] for value in glyphs.values()}
        imported(0xa13a0023, 1, lambda _font: priv)
        imported(0xa13a012c, 2, lambda out, _font: self.write(out, "4f", *bounds) or out, True)
        imported(0xa13a0118, 4, lambda *_rect: 0)  # The supplied font has a bounding box.
        real = lambda u: struct.unpack("<f", struct.pack("<I", u))[0]
        imported(0xa13a0136, 4, lambda x,y,w,h: self.native.push_real(real(y) + real(h)))
        imported(0xa13a0122, 2, lambda _f, s: glyphs[chr(self.memory[s])][0])
        imported(0xa13a0131, 4, lambda _f, gid, _n, out:
                 self.write(out, "4f", *by_id[self.read(gid, "H")[0]]) or 1)
        imported(0xa13a011d, 1, lambda _f: em)
        # Use the original autohinter's outline-metric path for optional stem data.
        imported(0xa13a0127, 2, lambda _font, _descriptor: 0)
        self.write(0xa2a9d788, "I", 1)            # Default CGFontShouldQuantize.
        self.write(0xa2ab90ac, "ii", -1, -1)      # Default CGFontQY and CGFontQX.
        self.write(0xa2ab90a8, "I", 0x92ec21e0)   # _defaultScaleLevel.
        self.shape = self.call(0x92ab4eb6, "III", 0, 0, callbacks)  # aa_create

    def write(self, addr, fmt, *values):
        struct.pack_into("<" + fmt, self.memory, addr, *values)

    def put(self, addr, data):
        self.memory[addr:addr + len(data)] = data

    def read(self, addr, fmt):
        return struct.unpack_from("<" + fmt, self.memory, addr)

    def call(self, pc, fmt, *args):
        stack, end = 0x13efffc, 0x1001000
        struct.pack_into("<I", self.regs, 16, stack)
        self.write(stack, "I" + fmt, end, *args)
        missing = self.native.invoke(pc)
        if missing:
            raise RuntimeError(f"Unresolved font dependency {missing:#x} in {pc:#x}") from self.service_error
        if struct.unpack_from("<I", self.regs, 16)[0] != stack + 4:
            raise RuntimeError(f"Unbalanced font ABI in {pc:#x}")
        return struct.unpack_from("<I", self.regs)[0]

    def set_size(self, size):
        self.size = size
        temp = self.scratch
        self.write(temp, "6f", size, 0, 0, size, 0, 0)
        self.call(0x92ad4447, "II", temp, temp + 32)  # CGFontGetQuantizationLevel
        phases, vertical = self.read(temp + 32, "2I")
        if vertical != 1 or not 1 <= phases <= 5:
            raise ValueError("Unexpected glyph quantization")
        self.write(temp + 40, "I", 0)
        self.hint = self.call(0x913a15f0, "5I", 0x1031000, temp, temp + 40, 0, 0)
        return phases

    def glyph(self, char, phase):
        self.call(0x92ab63ff, "I", self.shape)  # aa_newpath
        temp = self.scratch
        operations = (0x92b0a11b, 0x92b0a70b, 0x92b26904, 0x92b2a174, 0x92b0abb3)
        scale = binary32(binary32(1. / self.em) * binary32(self.size))
        phase = binary32(phase)
        for op, outline in self.glyphs[char][3]:
            points = [binary32(value * scale) for value in outline]
            for i in range(0, len(points), 2):
                points[i] = binary32(points[i] + phase)
                if self.hint:
                    self.write(temp, "ff", points[i], points[i + 1])
                    self.call(0x913a48a4, "II", self.hint, temp)  # apply_autohint_transform
                    points[i:i + 2] = self.read(temp, "ff")
            self.call(operations[op], "I" + "f" * len(points), self.shape, *points)
        self.call(0x92b0c065, "5I", self.shape, temp, temp + 4, temp + 8, temp + 12)
        x, y, right, top = self.read(temp, "4i")
        width, height = right - x, top - y
        stride = (width + 15) & ~15
        buf = temp + 256
        self.put(buf, bytes(stride * height))
        if not self.call(0x92b257c1, "7I", self.shape, 2, buf, stride, 0, 0, 0):
            raise RuntimeError("aa_cache_render failed")
        pixels = self.memory[buf:buf + stride * height]
        return (struct.pack("<bbBB", x, -top, width, height) +
                b"".join(pixels[i:i + width] for i in range(0, len(pixels), stride)))

    def focus_mask(self, width, height, alpha, kernel):
        # libRIP rips_f_DrawRing thresholds the source and marks exterior pixels
        # sharing a side with the shape. Its radius-two kernel is _kernel2.24881.
        def inside(x, y):
            return 0 <= x < width and 0 <= y < height and alpha[y * width + x] >= 127
        edge = bytes(255 if not inside(x, y) and any(inside(x + dx, y + dy) for dx, dy in
                     ((0, -1), (-1, 0), (1, 0), (0, 1))) else 0
                     for y in range(height) for x in range(width))
        src, dst, weights = 0x1060000, 0x1062000, 0x1065000
        stride = width + 4
        self.put(src, edge)
        self.put(dst, bytes(stride * (height + 4)))
        self.write(weights, "3d", *kernel)
        if not self.call(0x92af1110, "9I", width, height, dst, stride, src, width, weights, 2, 0):
            raise RuntimeError("symmetric_convolve failed")
        blurred = self.memory[dst:dst + stride * (height + 4)]
        # RIPLayerResample applies radius + 1 before AppKit's 0.8 opacity.
        return bytes(round(min(255, 3 * blurred[(y + 2) * stride + x + 2]) * 0.8)
                     for y in range(height) for x in range(width))


def slider_focus_mask(engine, atlas, kernel):
    thumb, padding = 21, 3
    size = thumb + 2 * padding
    alpha = bytearray(size * size)
    for y in range(thumb):
        source = y * thumb * 4
        target = (y + padding) * size + padding
        alpha[target:target + thumb] = atlas[source + 3:source + thumb * 4:4]
    return engine.focus_mask(size, size, alpha, kernel)


def extract(font_path, graphics, destination):
    rip_path = graphics.with_name("libRIP.A.dylib")
    rip = MachO(rip_path if rip_path.exists() else graphics.parent / "Resources" / rip_path.name)
    if rip.sha256 != "b5b8a0ed288b8c3bab7659b1a07bbaf51ea37567ef048995f2f4e89560fd2186":
        raise ValueError("Unexpected Tiger focus-ring library")
    kernel = struct.unpack("<3d", rip.bytes_at(rip.symbols["_kernel2.24881"], 24))
    with tempfile.TemporaryDirectory() as tmp:
        em, bounds, glyphs = outlines(font_path, Path(tmp))
        images, library = compile_font(graphics.parent, Path(tmp))
        engine = TigerRasterizer(images, library, em, bounds, glyphs)
    chars = "OKSmalMediuLrg"
    sizes = sorted({size * scale for size in (12, 13, 14) for scale in (4, 5, 6, 7, 8)})
    data = bytearray(b"TGF1" + struct.pack("<HBB", em, len(sizes), len(chars)))
    for char in chars:
        data.extend(struct.pack("<BH", ord(char), glyphs[char][1]))
    for size in sizes:
        phases = engine.set_size(size / 4)
        data.extend(struct.pack("<BB", size, phases))
        for char in chars:
            for phase in range(phases):
                data.extend(engine.glyph(char, phase / phases))
    (destination / "glyphs.bin").write_bytes(data)
    atlas = (destination / "button.rgba").read_bytes()
    cols = list(range(20)) + [20 + x % 8 for x in range(38)] + list(range(28, 48))
    alpha = bytes(atlas[((32 + y) * 48 + x) * 4 + 3] for y in range(32) for x in cols)
    (destination / "focus.a8").write_bytes(engine.focus_mask(78, 32, alpha, kernel))
    alpha = (destination / "popup.rgba").read_bytes()[3:110 * 26 * 4:4]
    (destination / "popup-focus.a8").write_bytes(engine.focus_mask(110, 26, alpha, kernel))
    (destination / "slider-focus.a8").write_bytes(slider_focus_mask(
        engine, (destination / "slider.rgba").read_bytes(), kernel))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path, help="original Lucida Grande sfnt")
    parser.add_argument("graphics", type=Path, help="Tiger CoreGraphics framework executable")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    extract(args.font, args.graphics, args.destination)
