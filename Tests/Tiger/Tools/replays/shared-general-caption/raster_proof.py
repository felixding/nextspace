"""Replay the original A8 raster for the glyphs selected by the caption layouts."""

from contextlib import redirect_stdout
from pathlib import Path
import runpy
import struct
import subprocess
import sys

from inputs import Lucida

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CGATS = "libCGATS.A.dylib"


def read_outlines(program, font_path, face, glyph_ids):
    # The original autohinter asks for the design bounds of these two glyphs.
    named = {char: face.glyph(char) for char in "oX"}
    assert all(named.values())
    glyphs = {}
    for line in subprocess.check_output([program, font_path, *map(str, sorted(glyph_ids | set(named.values())))],
                                        text=True).splitlines():
        tag, *fields = line.split()
        if tag == "font":
            em, *bounds = map(int, fields)
            assert em == face.em
        elif tag == "glyph":
            glyph, advance, *box = map(int, fields)
            assert abs(face.advance(glyph) * em / face.size - advance) < 1e-6
            points = []
            glyphs[glyph] = (glyph, advance, box, points)
        else:
            points.append((int(tag), list(map(float, fields))))
    glyphs.update({char: glyphs[glyph] for char, glyph in named.items()})
    return em, bounds, glyphs


def masks_on_device(binaries, fallback_faces, requests, work):
    faces = {"LucidaGrande": Lucida(13), **fallback_faces}
    for name in ("CoreGraphics", CGATS):
        (work / name).write_bytes(binaries[name])
    program = work / "font-outlines"
    outlines = HERE.parent / "tiger-title-text/font-outlines.c"
    subprocess.run(["cc", "-O2", str(outlines), "-framework", "CoreText", "-framework", "CoreGraphics",
                    "-framework", "CoreFoundation", "-o", str(program)], check=True)
    raster = runpy.run_path(str(ROOT / "preview/rasterize-tiger.py"))
    with redirect_stdout(sys.stderr):
        images, library = raster["compile_font"](work, work)

    for name, strikes in requests.items():
        face = faces[name]
        font_path = work / name
        font_path.write_bytes(face.data)
        glyph_ids = {glyph for requested in strikes.values() for glyph, _ in requested}
        em, bounds, glyphs = read_outlines(program, font_path, face, glyph_ids)
        engine = raster["TigerRasterizer"](images, library, em, bounds, glyphs)
        for (size, phases), requested in sorted(strikes.items()):
            assert engine.set_size(size) == phases
            for glyph, phase in sorted(requested):
                if glyphs[glyph][3]:
                    record = engine.glyph(glyph, phase / phases)
                else:
                    record = struct.pack("<bbBB", 0, 0, 0, 0)
                yield name, size, glyph, phase, record
