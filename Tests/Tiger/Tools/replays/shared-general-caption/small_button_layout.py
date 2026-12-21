"""Replay the Intel small-button cell and its general caption path together."""

from math import ceil
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from verify import SCALES, quartz_cases
from inspect_draw import ATTRIBUTED_SIZE, DRAW_CENTERED, fixture, source
from font_sources import FallbackFace
from machine import f32, word

sys.path.insert(0, str(HERE.parent / "ordinary-push-button-reference"))
from original import dvd_inputs, lists_cells
from push_replay import PushButton, floats


CASES = (
    ("fitted", "OK…", 88., 28., True),
    ("clipped", "OK…", 41., 28., True),
    ("disabled", "OK…", 41., 28., False),
    ("composed", "Détails…", 108., 33., True),
    ("decomposed", "De\u0301tails…", 108., 33., True),
    ("ligatures", "office waffles…", 146., 39., True),
    ("greek-cyrillic", "Επιλογές – Отмена", 165., 30., True),
    ("mixed", "A 保存 Δ", 130., 28., True),
    ("mixed-clipped", "A 保存 Δ", 60., 30., False),
)


def small_button_cases():
    binaries, original, unicode_resources, fallback, rules = source()
    row = lists_cells()["Cancel"]
    font = row.get("font") or row["fields"]["NSSupport"]
    assert (font["NSName"], font["NSSize"]) == ("LucidaGrande", 11.)
    faces = {name: FallbackFace(face.data, font["NSSize"]) for name, face in fallback.items()}
    caption = fixture((binaries, {**original, "font": font}, unicode_resources, faces, rules),
                      ("OK", "Cancel", "10"))
    caption.paragraphs[caption.paragraph].update(lineBreakMode=2, alignment=2)
    button = PushButton(dvd_inputs())
    button.enable("NSCell", "cellSize")

    def measure(obj, width, height):
        title = button.string_value(button.attributes[obj])
        caption.init_attributed(caption.attributed, caption.string(title), caption.attrs)
        return tuple(map(f32, caption.call(ATTRIBUTED_SIZE, caption.attributed, 0, width, height)))

    button.on("NSAttributedString", "_sizeWithSize:", 2, measure)
    cases = {}
    for label, title, width, height, enabled in CASES:
        ink = "controlTextColor" if enabled else "disabledControlTextColor"
        caption.attributes["_NSForegroundColorAttributeName"] = next(
            obj for obj, name in caption.colors.items() if name == ink)
        button.prepare(row, title=title, width=width, height=height, enabled=enabled)
        size = measure(button.attrib, word(10000000.), word(10000000.))
        button.title_width, button.title_height = size
        preferred = floats(button.call("-[NSCell cellSize]", button.cell, 0))
        assert preferred == (ceil(size[0]) + 26., 28.) and size[1] == 14.
        title_op, = (op for op in button.draw()["operations"] if op[0] == "title")
        _, content, rect, scroll, _ = title_op
        assert content == title and scroll == 1
        assert rect == button.entry("NSButtonCell", "titleRectForBounds:", *button.bounds, out=True)
        assert rect == (13., ceil((height - 17.) / 2.), width - 26., size[1])

        caption.paints.clear()
        caption.clip = None
        caption.paint = {"font": "LucidaGrande"}
        caption.init_attributed(caption.attributed, caption.string(title), caption.attrs)
        caption.call(DRAW_CENTERED, caption.reserve(16), caption.attributed, 0, *map(word, rect), scroll)
        clip = [rect[0], rect[1] - 3., rect[2], 23.] if size[0] > rect[2] else None
        assert caption.paints
        for run in caption.paints:
            assert run["matrix"] == (11., 0., 0., -11., 0., 0.)
            assert run["color"] == ink and run["baseline"][1] == rect[1] + 11.
            assert run["clip"] == clip and run["rendering_mode"] == 3
        cases[label] = {"title": title, "extent": (width, height), "width": rect[2],
                        "preferred": preferred, "runs": caption.paints[:]}

    assert cases["fitted"]["runs"][0]["baseline"] == [30.63671875, 17.]
    assert cases["clipped"]["runs"][0]["baseline"] == [12.63671875, 17.]
    assert cases["composed"]["runs"] == cases["decomposed"]["runs"]
    ligatures = cases["ligatures"]["runs"][0]["glyphs"]
    assert ligatures[1] == 1280 and ligatures[7] == 1281
    for label in ("mixed", "mixed-clipped"):
        _, run, _ = cases[label]["runs"]
        assert run["font"] == "HiraKakuPro-W3" and run["glyphs"] == (3629, 2840)
        assert run["advances"] == (11., 11.)
    return binaries, faces, cases


def main():
    binaries, faces, cases = small_button_cases()
    # The fallback runs above verify layout. Exact Tiger ATS outlines remain open.
    lucida = {name: case for name, case in cases.items()
              if all(run["font"] == "LucidaGrande" for run in case["runs"])}
    quartz, masks, atlas_matches = quartz_cases(binaries, faces, lucida)
    assert atlas_matches and quartz["composed"] == quartz["decomposed"]
    pixels = sum(frame["pixels"] for case in quartz.values() for frame in case.values())
    print(f"Verified {len(cases)} Intel small-button layouts, {len(lucida) * len(SCALES)} Quartz placements, "
          f"{masks} Lucida masks ({atlas_matches} atlas matches), and {pixels:,} destination pixels.")


if __name__ == "__main__":
    main()
