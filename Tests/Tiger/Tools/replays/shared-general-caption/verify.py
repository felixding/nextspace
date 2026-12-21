#!/usr/bin/env python3
"""Replay the original AppKit caption runs and the Quartz placement service."""

from collections import defaultdict
import ctypes
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import runpy
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from inspect_draw import ReachedContainerLayout, button_line, fixture, source
from machine import f32
from raster_proof import masks_on_device
from reference_pixels import mask_backing

ROOT = HERE.parents[1]
SCALES = (1., 1.25, 1.5, 1.75, 2.)
STRIKE = ROOT / "src/tiger/caption-glyphs.bin"
RECEIPT = HERE / "original.json"

BUTTONS = (
    ("fitted", "OK…", 62., False, ("en",)),
    ("clipped", "OK…", 15., False, ("en",)),
    ("disabled-clipped", "OK…", 15., True, ("en",)),
    ("composed", "Détails…", 110., False, ("en",)),
    ("decomposed", "De\u0301tails…", 110., False, ("en",)),
    ("ligatures", "office waffles…", 190., False, ("en",)),
    ("greek-cyrillic", "Επιλογές – Отмена", 220., False, ("en",)),
    ("mixed-japanese", "A 保存 Δ", 90., False, ("en",)),
    ("mixed-clipped", "A 取消保存 Δ", 27., True, ("en",)),
    ("traditional-chinese", "A 取消保存 Δ", 160., False, ("zh-Hant",)),
    ("simplified-chinese", "A 取消保存 Δ", 160., False, ("zh-Hans",)),
    ("korean-fallback", "A 取消保存 Δ", 160., False, ("ko",)),
)
POPUPS = (("OK…", 148.), ("De\u0301tails", 148.), ("A 保存 Δ", 148.), ("10", 56.), ("10", 57.))


def button_cases(inputs):
    results = {}
    first = None
    for label, title, width, disabled, locale in BUTTONS:
        if first is None:
            first = fixture(inputs, ("10",), locale)
        replay = first if locale == ("en",) else fixture(inputs, ("10",), locale)
        measure, paint = button_line(replay, title, width, disabled)
        assert paint and all(run["vertical_advances"] == (0.,) * len(run["glyphs"]) for run in paint)
        assert all(run["matrix"] == (13., 0., 0., -13., 0., 0.) and
                   run["font_size"] == 1. and run["rendering_mode"] == 3 for run in paint)
        assert {run["color"] for run in paint} == {
            "disabledControlTextColor" if disabled else "controlTextColor"
        }
        expected_clip = [14., 3., width, 26.] if measure[0] > width else None
        assert all(run["clip"] == expected_clip for run in paint)
        results[label] = {"measure": measure, "runs": paint, "title": title, "width": width, "locale": locale}

    assert results["fitted"]["measure"] == results["clipped"]["measure"] == (31.5859375, 17.)
    assert results["fitted"]["runs"][0]["baseline"] == [29.20703125, 19.]
    assert results["clipped"]["runs"][0]["baseline"] == [13.20703125, 19.]
    assert results["composed"]["runs"] == results["decomposed"]["runs"]
    assert results["traditional-chinese"]["runs"][1]["font"] == "LiHeiPro"
    assert results["simplified-chinese"]["runs"][1]["font"] == "STXihei"
    assert results["korean-fallback"]["runs"][1]["font"] == "AppleGothic"
    assert results["mixed-japanese"]["runs"][1]["glyphs"] == (3629, 2840)
    assert results["mixed-japanese"]["runs"][1]["advances"] == (13., 13.)
    return results


def popup_handoff(inputs):
    results = []
    for text, width in POPUPS:
        replay = fixture(inputs, (text,))
        try:
            row = replay.draw(0, (0., 0., width, 26.))
        except ReachedContainerLayout:
            assert width != 57.
            size = replay.read(replay.popup + 0x58, "2f")
            assert replay.drawing_container_size == (width - 40., 9000000.)
            assert replay.drawing_container_padding == 0.
            route = "text container"
        else:
            assert width == 57. and row["paint"][0]["baseline"] == [11., 17.]
            assert row["paint"][0]["glyphs"] == (20, 19)
            route, size = "fast draw", row["measured"]
        assert tuple(replay.text_bounds[-1]["rect"]) == (11., 3., width - 40., 17.)
        results.append({"title": text, "cell_width": width, "title_size_with_padding": size,
                        "draw": replay.text_bounds[-1], "route": route, "fast_returns": replay.fast_returns})
    assert results[3]["fast_returns"] == [False] and results[4]["fast_returns"] == [True]
    return results


def clip_box(rect, scale, w, h):
    if rect is None:
        return 0, 0, w, h
    x, y, width, height = rect
    return max(0, ceil(x * scale)), max(0, ceil(y * scale)), min(w, ceil((x + width) * scale)), min(h, ceil((y + height) * scale))


def compiled_destination(work):
    source = work / "composite.c"
    library = work / "composite.dylib"
    source.write_text("""
#include "caption_mask.h"
void paint(uint32_t *pixels, unsigned stride, const int box[4], int x, int y,
           const unsigned char *mask, int width, int height, uint32_t ink)
{
    TigerCaptionTarget target = {pixels, stride, {box[0], box[1], box[2], box[3]}};
    tiger_caption_blit(&target, x, y, mask, width, height, ink);
}
""")
    subprocess.run(["cc", "-dynamiclib", "-std=c11", "-O2", "-I", str(ROOT / "desktop"),
                    str(source), "-o", str(library)], check=True)
    native = ctypes.CDLL(str(library))
    native.paint.argtypes = (ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint, ctypes.POINTER(ctypes.c_int),
                             ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                             ctypes.c_uint32)
    native.paint.restype = None
    return native


def quartz_cases(binaries, faces, layouts):
    scale_proof = runpy.run_path(str(HERE.parent / "shared-caption-scale/verify.py"))
    quartz = scale_proof["quantized_quartz"](binaries)
    placement = scale_proof["bitmap_placement"](quartz)
    ids, strikes = scale_proof["read_atlas"](STRIKE.read_bytes())
    index = {glyph: i for i, glyph in enumerate(ids)}
    requests = defaultdict(lambda: defaultdict(set))
    placements = {}
    for label, case in layouts.items():
        for scale in SCALES:
            points = case["runs"][0]["matrix"][0]
            size = points * scale
            phases, _ = strikes[round(size * 4)]
            placed = []
            for run in case["runs"]:
                x, y = run["baseline"]
                vectors = tuple((a, -b) for a, b in zip(run["advances"], run["vertical_advances"]))
                request, positions = placement(points, scale, (x, -y), run["glyphs"], vectors)
                assert request[:2] == (phases, 1) and len(positions) == len(run["glyphs"]) * 2
                placed.append({"positions": positions, "codes": request[2], "face": run["font"]})
                requests[run["font"]][size, phases].update((glyph, phase) for phase, _, glyph in request[2])
            placements[label, scale] = placed

    samples = {}
    with TemporaryDirectory(prefix="tiger-caption-composite-") as tmp:
        work = Path(tmp)
        compiled = compiled_destination(work)
        masks = {}
        atlas_matches = 0
        for face, size, glyph, phase, record in masks_on_device(binaries, faces, requests, work):
            if face == "LucidaGrande" and glyph in index:
                phases, atlas = strikes[round(size * 4)]
                assert record == atlas[index[glyph] * phases + phase], (size, glyph, phase)
                atlas_matches += 1
            masks[face, size, glyph, phase] = record
        for label, case in layouts.items():
            results = {}
            for scale in SCALES:
                width, height = case.get("extent", (case["width"] + 28., 32.))
                w, h = ceil(width * scale), ceil(height * scale)
                rgb = [0xff000000 | ((x * 41 + y * 1917) & 0xffffff) for y in range(h) for x in range(w)]
                local = (ctypes.c_uint32 * len(rgb))(*rgb)
                positioned = placements[label, scale]
                painted = []
                for run, placed in zip(case["runs"], positioned):
                    raster = []
                    clip = clip_box(run["clip"], scale, w, h)
                    gray = 128 if run["color"] == "disabledControlTextColor" else 0
                    positions = placed["positions"]
                    for (x, y), (phase, _, glyph) in zip(zip(positions[::2], positions[1::2]), placed["codes"]):
                        mask = masks[run["font"], run["matrix"][0] * scale, glyph, phase]
                        dx, dy, gw, gh = struct.unpack("<bbBB", mask[:4])
                        alpha = mask[4:]
                        gx, gy = int(x) + dx, -int(y) + dy
                        raster.append((gx, gy, gw, gh, alpha))
                        compiled.paint(local, w, (ctypes.c_int * 4)(*clip), gx, gy, alpha, gw, gh,
                                       0xff000000 | (gray * 0x010101))
                    previous = rgb[:] if "extent" in case else None
                    mask_backing(quartz, rgb, raster, (0, 0, w, h), gray, clip)
                    if previous is not None:
                        painted.append(sum(a != b for a, b in zip(previous, rgb)))
                assert list(local) == rgb
                results[str(scale)] = {"runs": positioned, "pixels": w * h,
                                       "sha256": sha256(struct.pack(f"<{len(rgb)}I", *rgb)).hexdigest()}
                if painted:
                    results[str(scale)]["ink_pixels_per_run"] = painted
            samples[label] = results
    return samples, len(masks), atlas_matches


def verify(record=False):
    inputs = source()
    layouts = button_cases(inputs)
    quartz, masks, atlas_matches = quartz_cases(inputs[0], inputs[3], layouts)
    assert quartz["composed"] == quartz["decomposed"]
    result = {
        "build": "8H1619",
        "atlas_sha256": sha256(STRIKE.read_bytes()).hexdigest(),
        "buttons": layouts,
        "popup_routes": popup_handoff(inputs),
        "quartz": quartz,
        "raster_masks": masks,
        "atlas_matches": atlas_matches,
    }
    encoded = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if record:
        print(encoded, end="")
    else:
        assert json.loads(encoded) == json.loads(RECEIPT.read_text()), "The Intel caption replay changed"
        compared = sum(scale.get("pixels", 0) for case in result["quartz"].values() for scale in case.values())
        count = len(layouts) * len(SCALES)
        print(f"Verified {len(layouts)} Intel AppKit button runs, {len(POPUPS)} closed pop-up routes, "
              f"{count} Quartz placement cases, {masks} raster masks ({atlas_matches} atlas matches), "
              f"and {compared:,} destination pixels.")


if __name__ == "__main__":
    verify(record=sys.argv[1:] == ["--record"])
