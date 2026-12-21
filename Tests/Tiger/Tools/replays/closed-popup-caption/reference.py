"""Compare the DVD AppKit and Quartz instructions with the frozen Intel captures."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from math import floor
from pathlib import Path
import struct
import subprocess
import sys

from captures import (CAPTION, CELL, HERE, SCRATCH, SMOOTHING_CAPTION, SMOOTHING_CELL,
                      capture_report, read_frame)
from native import APPKIT_SHA, Popup

sys.path[:0] = [str(SCRATCH / name) for name in ("tiger-title-text", "menu-caption-reference")]
from title_raster import TitleRaster
from native_inputs import read_dvd, parse_image
from native_replay import Replay as MenuReplay
from reference_pixels import argb, channels, mask_backing
from ligatures import ASCII, LIGATURES, shape
from machine import Machine, f32
from inputs import artwork

ROOT = SCRATCH.parent
CAPTURES = HERE / "capture-regions.json"
TITLE_TRACE = SCRATCH / "popup-choice/title-and-keys.txt"
ATLAS = ROOT / "src/tiger/window-title-glyphs.bin"
STRIKE_CHARS = ASCII + "".join(LIGATURES.values())
LIGATURES_ATLAS = HERE / "ligatures-13.bin"

# All regions and bounds are half open. The window's clip is cell local.
@dataclass(frozen=True)
class Case:
    name: str
    frame: str
    cell: tuple
    roi: tuple
    index: int
    active: bool
    fixture: int = 0

    @property
    def bounds(self):
        return (0, 0, self.cell[2] - self.cell[0], self.cell[3] - self.cell[1])

    @property
    def relative_roi(self):
        return tuple(v - self.cell[i % 2] for i, v in enumerate(self.roi))


CASES = [
    Case("documents-10", "rest-10", CELL, CAPTION, 2, True),
    Case("documents-15", "rest-15", CELL, CAPTION, 3, True),
    Case("documents-20", "rest-20", CELL, CAPTION, 4, True),
    Case("documents-20-inactive", "storage-20-and-full-keyboard", CELL, CAPTION, 4, False),
    Case("smoothing-automatic", "rest-20", SMOOTHING_CELL, SMOOTHING_CAPTION, 0, True, 1),
    Case("smoothing-automatic-inactive", "storage-20-and-full-keyboard", SMOOTHING_CELL,
         SMOOTHING_CAPTION, 0, False, 1),
]


class Quartz(Machine):
    """Reuse the open-menu harness for the common original Quartz functions."""

    address = MenuReplay.address
    run = MenuReplay.run
    quantize = MenuReplay.quantize
    mask = MenuReplay.mask
    frame_composite = MenuReplay.frame_composite

    def __init__(self, binaries):
        super().__init__({name: binaries[name] for name in ("AppKit", "CoreGraphics")})
        self.machine_scratch = self.reserve(0x20000)
        self.functions["_floorf"] = (1, lambda x: float(floor(f32(x))))


def source_inputs():
    captured = capture_report()
    assert captured == json.loads(CAPTURES.read_text()), "Frozen capture regions changed"
    archive = json.loads(subprocess.check_output([sys.executable, "-I", "-B", str(HERE / "appearance.py")]))
    assert archive["documents"]["cell_in_framebuffer_xyxy"] == list(CELL)
    assert archive["fixtures"][1]["bounds"] == [231, 52, 260, 26]
    assert archive["fixtures"][1]["rows"][0] == captured["smoothing"]["title"]
    assert SMOOTHING_CELL == (214 + 231, 580 - 52 - 26, 214 + 231 + 260, 580 - 52)
    binaries = read_dvd("AppKit", "Foundation", "CoreGraphics", "libCGATS.A.dylib", "libRIP.A.dylib",
                        "Extras2.rsrc")
    extras = binaries.pop("Extras2.rsrc")
    images = {name: parse_image(data) for name, data in binaries.items()}
    digests = {name: sha256(image.data).hexdigest() for name, image in images.items()}
    assert digests == {"AppKit": APPKIT_SHA,
                       "Foundation": "cfe093aee1525335833c7c80678b853eedbf094bd94bd8cd530d9e608da4c72e",
                       "CoreGraphics": "f14e33d928b84a55306a9e03cce644905bf5043e897d24da0ac89ebdd6039bc9",
                       "libRIP.A.dylib": "b5b8a0ed288b8c3bab7659b1a07bbaf51ea37567ef048995f2f4e89560fd2186",
                       "libCGATS.A.dylib": "37d3eff68380e1444f7a3644bdd775b62b1e0f8ba6518b39fc14c22d71af7d57"}
    del binaries["libRIP.A.dylib"]
    art = face_art(images["AppKit"], extras)
    return binaries, images, archive, digests, art


def face_art(app, extras):
    rules = json.loads((SCRATCH / "popup-choice/native-branches.reproduced.json").read_text())
    atlas = (ROOT / "src/tiger/popup.rgba").read_bytes()
    arrows = (ROOT / "src/tiger/arrows.rgba").read_bytes()
    sprite, row = artwork["sprite"], artwork["row"]
    base = app.symbols["_gThemeResourceTable"]
    end = min(address for address in app.symbols.values() if address > base)
    resources = {key: (part, frame) for key, part, frame in
                 struct.iter_unpack("<IHH", app.bytes_at(base, end - base))}
    assert resources[0x600000][0] == rules["indicator_resource"] == 350
    assert arrows == sprite(extras, 350, 6, 14, 3)
    states = (("active", 0, 0x501000), ("pressed", 2, 0x501000),
              ("disabled", 4, 0x501000), ("inactive", 0, 0x561000))
    for s, (name, state, trailing) in enumerate(states):
        refs = rules["regular_border_parts_resource_id_and_frame_index"][name]
        assert [tuple(ref) for ref in refs] == [resources[key | state] for key in (0x500000, 0x502000, trailing)]
        planes = [sprite(extras, part, width, 26, count)
                  for (part, _), width, count in zip(refs, (18, 8, 48), (3, 3, 5))]
        for y in range(26):
            left, fill, right = (row(plane, width, ref[1] * 26 + y)
                                 for plane, width, ref in zip(planes, (18, 8, 48), refs))
            assert row(atlas, 110, s * 26 + y) == left[:36] + (fill * 10)[:308] + right[96:]
    return atlas, arrows


def colors(app):
    # Immediate float arguments to NSCachedDeviceWhiteColor/NSCachedWhiteColor.
    result = {}
    for role, source, alpha, gray in (
        ("controlTextColor", "blackDeviceColor", 0x92085e76, 0x92085e7e),
        ("disabledControlTextColor", "grayDeviceColor", 0x920e79fa, 0x920e7a02),
        ("blackColor", "blackColor", 0x92085c95, 0x92085c9d),
    ):
        if role != source:
            address = app.symbols[f"+[NSDynamicSystemColor {role}]"] + 8
            assert app.bytes_at(address, 2) == b"\x8b\x81"
            slot = (address + struct.unpack("<i", app.bytes_at(address + 2, 4))[0]) & 0xffffffff
            name_ptr, = struct.unpack("<I", app.bytes_at(slot, 4))
            assert app.bytes_at(name_ptr, len(source) + 1) == source.encode() + b"\x00"
        assert app.bytes_at(alpha, 4) == b"\xc7\x44\x24\x0c"
        assert app.bytes_at(gray, 4) == b"\xc7\x44\x24\x08"
        result[role] = [struct.unpack("<f", app.bytes_at(at + 4, 4))[0] for at in (gray, alpha)]
    assert result == {"controlTextColor": [0., 1.], "disabledControlTextColor": [.5, 1.],
                      "blackColor": [0., 1.]}
    return result


def over(source, destination):
    """The previously audited resource blend. Both arguments are premultiplied."""
    return tuple(s + (d * (255 - source[3]) + 127) // 255 for s, d in zip(source, destination))


def face(case, image, art):
    atlas, arrows = art
    width, height = case.bounds[2:]
    x = case.cell[2]
    paper = [image.getpixel((x + 1, y)) for y in range(case.cell[1], case.cell[3])]
    assert paper == [image.getpixel((x + 2, y)) for y in range(case.cell[1], case.cell[3])]
    assert set(paper) == {(236,) * 3, (240,) * 3}
    drawn = []
    for y in range(height):
        for x in range(width):
            column = x if x < 9 else 9 + (x - 9) % 8 if x < width - 24 else 110 - (width - x)
            pos = 4 * ((y + (0 if case.active else 3 * 26)) * 110 + column)
            value = atlas[pos:pos + 4]
            if width - 17 <= x < width - 11 and 5 <= y < 19:
                at = 4 * ((y - 5) * 6 + x - (width - 17))
                value = over(arrows[at:at + 4], value)
            drawn.append(argb(*value))
    return drawn, [argb(*p, 255) for p in paper for _ in range(width)]


def flatten(pixel_plane, paper):
    return [argb(*over(channels(src), channels(dst))) for src, dst in zip(pixel_plane, paper)]


def glyph_masks(quartz, strike, paint, text):
    if not paint:
        return []
    glyphs = shape(text.rstrip(" "))
    assert tuple(strike.face.glyph(char) for char in glyphs) == paint["glyphs"], text
    assert tuple(strike.advances(glyphs)) == paint["advances"], text
    if not glyphs:
        return []
    positions = quartz.quantize(paint["advances"], *paint["baseline"], strike.phases)
    assert len(positions) == len(glyphs)
    masks = []
    for char, (left, baseline, phase) in zip(glyphs, positions):
        x, y, w, h, data = strike.glyph(char, phase)
        masks.append((left + x, baseline + y, w, h, data))
    return masks


def compare(case, image, base, painted, masks):
    w, h = case.bounds[2:]
    live = list(image.crop(case.cell).getdata())
    assert len(live) == w * h == len(base) == len(painted)
    left, top, right, bottom = case.relative_roi
    ink = {(x + n % gw, y + n // gw) for x, y, gw, _gh, bitmap in masks
           for n, coverage in enumerate(bitmap) if coverage}
    assert ink and all(left <= x < right and top <= y < bottom for x, y in ink)
    areas = {"cell": Counter(), "caption": Counter(), "ink": Counter(), "clear_bezel": Counter()}
    for i, observed in enumerate(live):
        x, y = i % w, i // w
        delta = max(abs(a - b) for a, b in zip(channels(painted[i]), observed))
        areas["cell"][delta] += 1
        if left <= x < right and top <= y < bottom:
            areas["caption"][delta] += 1
        if (x, y) in ink:
            areas["ink"][delta] += 1
        else:
            assert painted[i] == base[i]
            areas["clear_bezel"][delta] += 1
    return {name: dict(sorted(counts.items())) for name, counts in areas.items()}


def native_cases(binaries, fixtures, quartz, strike):
    documents, smoothing = (Popup(binaries, fixture) for fixture in fixtures)
    result, inputs = {}, []
    for case in CASES:
        popup = smoothing if case.fixture else documents
        draw = popup.draw(case.index, case.bounds, case.active)
        assert draw["state"] == 1 and draw["tint"] == (1 if case.active else 7)
        assert draw["bezel"] == [[list(case.bounds), 1, 1]]
        paint, = draw["paint"]
        assert paint["color"] == "controlTextColor" and paint["clip"] is None and draw["fast_returns"] == [True]
        width = case.bounds[2]
        assert draw["title_frame"] == [[9., 3., width - 36., 17.]]
        assert draw["string_draw"] == [{"text": draw["title"], "rect": [11., 3., width - 40., 17.],
                                        "options": 1, "padding": 2., "scroll": 0}]
        assert paint["baseline"] == [11., 17.]
        geometry = {k: draw[k] for k in ("title", "state", "measured", "title_frame", "string_draw", "fast_draw", "paint")}
        inputs.append((case, geometry, glyph_masks(quartz, strike, paint, draw["title"])))
    result["regular_font_metrics"] = {"ascent": strike.face.ascent, "descender": strike.face.descent,
                                      "leading": strike.face.leading,
                                      "rounded_line_height": documents.read(documents.shared_font + 0x44, "f")[0],
                                      "advance_rounding": "ideal", "phases": strike.phases}
    assert result["regular_font_metrics"]["rounded_line_height"] == 16.
    result["draws"] = {case.name: geometry for case, geometry, _ in inputs}
    return result, inputs


def original_probes(binaries, documents, quartz, strike):
    popup = Popup(binaries, documents)
    default = popup.draw(0)["paint"][0]
    assert default["glyphs"] == tuple(map(strike.face.glyph, "None"))
    assert default["color"] == "controlTextColor"
    states = {}
    for name, settings, color, tint in (
        ("held", {"held": True}, "blackColor", 1),
        ("disabled_item", {"disabled": True}, "disabledControlTextColor", 1),
        ("inactive_held", {"active": False, "held": True}, "blackColor", 7),
    ):
        draw = popup.draw(4, **settings)
        assert draw["paint"][0]["color"] == color and draw["tint"] == tint
        states[name] = [color, tint]
    heights = {str(h): popup.draw(2, (0, 0, 94, h))["paint"][0]["baseline"][1]
               for h in (25, 26, 27, 28)}
    assert heights == {"25": 16., "26": 17., "27": 17., "28": 18.}
    tight = popup.draw(2, (0, 0, 57, 26))
    assert tight["fast_returns"] == [True] and tight["string_draw"][0]["rect"][2] == 17.
    empty = popup.draw(2, (0, 0, 40, 26))
    assert empty["fast_returns"] == [] and not empty["paint"]
    clipped = popup.draw(2, view_bounds=(0., 0., 40., 18.))
    assert clipped["string_draw"][0]["rect"] == [11., 3., 54., 15.]
    assert clipped["paint"][0]["clip"] == [9., 3., 58., 15.]
    overflow = popup.draw(2, (0, 0, 56, 26), probe_rejection=True)
    assert overflow["fast_returns"] == [False] and overflow["string_draw"][0]["rect"][2] == 16.
    assert not overflow["paint"]

    # Exercise the actual AppKit mapping table and greedy ligature branch, including repeated f.
    strings = ["".join(chars) for n in range(1, 5) for chars in product("filX", repeat=n)]
    strings += [ASCII[i:i + 22] for i in range(0, len(ASCII), 22)]
    strings += ["office waffles", "ffiffiffl", "ffffff", "fI Ff Fl fL", "AV 11 rg"]
    ligature_popup = Popup(binaries, {**documents, "rows": strings})
    for i, text in enumerate(strings):
        draw = ligature_popup.draw(i, (0, 0, 400, 26))
        assert draw["fast_returns"] == [True]
        glyph_masks(quartz, strike, draw["paint"][0], text)

    return {"archived_default_paint": default, "source_states": states, "baselines_by_cell_height": heights,
            "width_57": tight["string_draw"][0]["rect"], "width_40": "empty inset",
            "width_56": "original fast draw declines", "view_40x18_text_rect": clipped["string_draw"][0]["rect"],
            "view_40x18_quartz_clip": clipped["paint"][0]["clip"],
            "ligature_and_ascii_probes": len(strings)}


def atlas_payload(strike, text):
    data = bytearray()
    for char in text:
        advance = strike.face.advance(strike.face.glyph(char)) * 2048 / 13
        assert advance == int(advance)
        data += struct.pack("<H", int(advance))
        for phase in range(strike.phases):
            x, y, w, h, mask = strike.glyph(char, phase)
            data += struct.pack("<bbBB", x, y, w, h) + mask
    return bytes(data)


def source_sites(images):
    app, quartz, rip = (images[n] for n in ("AppKit", "CoreGraphics", "libRIP.A.dylib"))
    sites = {}
    for image, sym, expected_pc in (
        (app, "-[NSPopUpButtonCell drawWithFrame:inView:]", 0x9211df87),
        (app, "-[NSPopUpButtonCell titleRectForBounds:]", 0x92123f6b),
        (app, "-[NSMenuItemCell drawTitleWithFrame:inView:]", 0x9212399b),
        (app, "-[NSMenuItemCell _rectsForBounds:]", 0x92122c31),
        (app, "__NXDrawTextCell", 0x92106b0d),
        (quartz, "_CGContextShowGlyphsWithAdvances", 0x92ee632c),
        (quartz, "_CGFontQuantizeAdvances", 0x92ad4d51),
        (quartz, "_argb32_mark", 0x92ac147b),
        (quartz, "_CGSColorMaskCopyARGB8888", 0x92af5ee0),
        (rip, "_ripc_DrawGlyphs", 0x9141d398),
    ):
        assert image.symbols[sym] == expected_pc
        sites[sym] = f"{expected_pc:#x}"
    assert quartz.bytes_at(0x92ac1a1e, 5) == bytes.fromhex("e8bd440300")
    assert app.bytes_at(0x921072e3, 6) == bytes.fromhex("81fe00010000")
    assert sha256(TITLE_TRACE.read_bytes()).hexdigest() == (
        "08ae321c1da0457911a0b335b25fa89439c50bcb7156dcdb2beb83d113bf5a96")
    return sites


def reference(work):
    binaries, images, archive, digests, art = source_inputs()
    quartz = Quartz(binaries)
    strike = TitleRaster(STRIKE_CHARS + "…", work)
    assert strike.face.em == 2048 and strike.phases == 3 and strike.face.size == 13
    assert sha256(strike.face.data).hexdigest() == "4ecb7f96b59ee2a19a5a97b403f93323c67f126ec040ecea07fa632775ebb760"
    assert b"ATC1" + atlas_payload(strike, ASCII + "…") == ATLAS.read_bytes()
    result, draws = native_cases(binaries, archive["fixtures"], quartz, strike)
    result.update(archive=archive, i386_sha256=digests, colors=colors(images["AppKit"]),
                  source_sites=source_sites(images),
                  title_and_keys_trace_sha256=sha256(TITLE_TRACE.read_bytes()).hexdigest(),
                  title_atlas_sha256=sha256(ATLAS.read_bytes()).hexdigest(),
                  ligature_atlas_sha256=sha256(b"ATL1" + atlas_payload(strike, "".join(LIGATURES.values()))).hexdigest())
    result["probes"] = original_probes(binaries, archive["fixtures"][0], quartz, strike)
    cases = []
    result["capture_diff"] = {}
    for case, draw, masks in draws:
        image = read_frame(case.frame)
        backing, paper = face(case, image, art)
        painted = mask_backing(quartz, backing[:], masks, case.bounds, 0)
        for i, (before, after) in enumerate(zip(backing, painted)):
            if before != after:
                assert before >> 24 == after >> 24 == 255, (case.name, i)
        counts = compare(case, image, flatten(backing, paper), flatten(painted, paper), masks)
        assert set(counts["caption"]) == {0}, (case.name, counts)
        assert max(counts["clear_bezel"]) <= 1, (case.name, counts)
        result["capture_diff"][case.name] = counts
        cases.append((case, draw, backing, painted, masks))
    return result, cases, quartz, strike, binaries
