#!/usr/bin/env python3
"""Verify Tiger's stock rounded-button layout for fitting Lucida Grande captions."""

import json
import sys
from math import floor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from original import alert_cells, digest, dvd_inputs, lists_cells
from caption import Caption
from check_native import title_op
from push_replay import PushButton, f32, floats, word


MEASURE = "-[NSAttributedString(NSStringDrawingExtension) _sizeWithSize:]"
METHODS = (
    "-[NSCell cellSize]",
    "-[NSButtonCell cellSizeForBounds:]",
    "-[NSButtonCell titleRectForBounds:]",
    MEASURE,
    "-[NSAttributedString(NSExtendedStringDrawing) boundingRectWithSize:options:]",
    "-[NSAttributedString(NSStringDrawingExtension) _drawCenteredVerticallyInRect:scrollable:]",
)
LABELS = ("OK", "Apply", "Cancel", "Résumé", "Keep Editing")
ALLOCATIONS = ((122., 28., 17.), (123., 29., 17.), (122.25, 35.5, 21.), (119., 39., 22.))
STATES = ({}, {"enabled": False}, {"held": True}, {"default": True}, {"key": False})
FONT_SHA256 = "4ecb7f96b59ee2a19a5a97b403f93323c67f126ec040ecea07fa632775ebb760"


def binary32(value):
    return f32(word(value))


def verify():
    button = PushButton(dvd_inputs())
    button.enable("NSCell", "cellSize")
    cases = []
    for row, points, inset, cell_height, title_height, widths in (
        (alert_cells()["Cancel"], 13, 14, 32, 17, (47., 64., 70., 78., 108.)),
        (lists_cells()["Cancel"], 11, 13, 28, 14, (42., 57., 62., 68., 93.)),
    ):
        font = row.get("font") or row["fields"]["NSSupport"]
        assert (font["NSName"], font["NSSize"]) == ("LucidaGrande", points)
        caption = Caption(font)
        assert digest(caption.face.data) == FONT_SHA256
        caption.register(*METHODS[3:5])

        def measure(obj, width, height):
            title = button.string_value(button.attributes[obj])
            if not title:
                return (0., 0.)
            caption.text = caption.string(title)
            return floats(caption.call(MEASURE, caption.attributed, 0, width, height))

        button.on("NSAttributedString", "_sizeWithSize:", 2, measure)
        assert len(LABELS) == len(widths)
        for label, preferred_width in zip(LABELS, widths):
            glyphs = tuple(caption.face.glyph(char) for char in label)
            advances = tuple(caption.face.advance(glyph) for glyph in glyphs)
            assert all(glyphs)
            for width, height, baseline_y in ALLOCATIONS:
                for state in STATES:
                    button.prepare(row, title=label, width=width, height=height, **state,
                                   title_metrics=(0., caption.line_height(None, 0)))
                    preferred = floats(button.call(METHODS[0], button.cell, 0))
                    assert preferred == (preferred_width, cell_height)
                    narrow = floats(button.entry("NSButtonCell", "cellSizeForBounds:", 0., 0., 16., 20.))
                    assert narrow == (2 * inset, cell_height)
                    title = title_op(button.draw())
                    rect = button.entry("NSButtonCell", "titleRectForBounds:", *button.bounds, out=True)
                    assert rect == title[2] == (inset, baseline_y - (14 if points == 13 else 11),
                                                width - 2 * inset, title_height)
                    assert title[1] == label
                    color = "disabledControlTextColor" if not state.get("enabled", True) else "controlTextColor"
                    assert title[4] == ("normal archive attributes" if color == "controlTextColor" else color)
                    caption.attributes["_NSForegroundColorAttributeName"] = next(
                        obj for obj, name in caption.colors.items() if name == color)
                    result = caption.render(label, rect, title[3])
                    paint, = result["position"]
                    fast, = result["fast_calls"]
                    assert fast["baseline_mode"] and fast["screen_font"] and result["metrics_service"] is None
                    assert (paint["glyphs"], paint["advances"], paint["color"]) == (glyphs, advances, color)
                    # The original drawing routine does the centering subtraction at 40000
                    # in binary32 before snapping to the view's coordinate grid.
                    advance = sum(advances)
                    anchor = binary32((40000. - advance) * .5)
                    center = binary32((rect[2] - advance) * .5)
                    x = binary32(inset + anchor + floor(binary32(center - anchor)))
                    assert paint["baseline"] == [x, baseline_y], (
                        points, label, width, height, state, paint)
                    cases.append({"label": label, "points": points, "allocation": [width, height], "state": state,
                                  "preferred": preferred, "title_rect": rect,
                                  "fast_call": caption.fast_arguments[-1], **paint})
    return {"build": "8H1619", "appkit_sha256": digest(button.app.data), "font_sha256": FONT_SHA256,
            "methods": {method: hex(button.app.symbols[method]) for method in METHODS}, "cases": cases}


if __name__ == "__main__":
    result = verify()
    if sys.argv[1:] == ["--json"]:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Verified Intel {result['build']} button size, title rectangle, and Lucida Grande glyph runs "
              f"in {len(result['cases'])} original AppKit replays.")
