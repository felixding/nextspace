"""Generate 8H1619 A8 caption masks from the original font and raster routines."""

from contextlib import redirect_stdout
from math import floor
from pathlib import Path
import runpy
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parent
sys.path[:0] = [str(SCRATCH / "pane-caption-proof"),
                str(SCRATCH / "scroller-implementation/.build")]
from inputs import Lucida
from trace import PROJECT, dvd_inputs

raster = runpy.run_path(str(PROJECT / "preview/rasterize-tiger.py"))


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


class TitleRaster:
    def __init__(self, characters, work, point_size=13):
        self.face = Lucida(point_size)
        self.characters = dict.fromkeys(characters + "oX")
        for character in self.characters:
            self.characters[character] = self.face.glyph(character)
            if not self.characters[character]:
                raise ValueError(f"No DVD Lucida Grande glyph for {character!r}")
        for name, data in dvd_inputs("CoreGraphics", "libCGATS.A.dylib").items():
            (work / name).write_bytes(data)
        font_path = work / "LucidaGrande.ttf"
        font_path.write_bytes(self.face.data)
        program = work / "font-outlines"
        subprocess.run(["cc", "-O2", str(HERE / "font-outlines.c"), "-framework", "CoreText",
                        "-framework", "CoreGraphics", "-framework", "CoreFoundation",
                        "-o", str(program)], check=True)
        ids = dict.fromkeys(self.characters.values())
        output = subprocess.check_output([program, font_path, *map(str, ids)], text=True)
        outlines = {}
        for line in output.splitlines():
            tag, *fields = line.split()
            if tag == "font":
                em, *bounds = map(int, fields)
                assert em == self.face.em
            elif tag == "glyph":
                gid, advance, *box = map(int, fields)
                assert self.face.advance(gid) * em / point_size == advance
                points = []
                outlines[gid] = (gid, advance, box, points)
            else:
                points.append((int(tag), list(map(float, fields))))
        self.glyphs = {char: outlines[gid] for char, gid in self.characters.items()}
        with redirect_stdout(sys.stderr):
            images, library = raster["compile_font"](work, work)
        self.engine = raster["TigerRasterizer"](images, library, em, bounds, self.glyphs)
        self.phases = self.engine.set_size(point_size)
        self.cache = {}

    def glyph(self, char, phase):
        if not self.glyphs[char][3]:
            return (0, 0, 0, 0, b"")
        key = (char, phase)
        if key not in self.cache:
            data = self.engine.glyph(char, phase / self.phases)
            self.cache[key] = (*struct.unpack("<bbBB", data[:4]), data[4:])
        return self.cache[key]

    def advances(self, text):
        return [self.face.advance(self.characters[char]) for char in text]

    def masks(self, text, x, baseline):
        # _CGFontQuantizeAdvances accumulates binary32 origins. CGATS adds the
        # selected phase to the font outline before invoking its autohinter.
        for char, advance in zip(text, self.advances(text)):
            left = floor(x)
            phase = int(f32((x - left) * self.phases))
            dx, dy, w, h, pixels = self.glyph(char, phase)
            if pixels:
                yield left + dx, baseline + dy, w, h, pixels
            x = f32(x + advance)
