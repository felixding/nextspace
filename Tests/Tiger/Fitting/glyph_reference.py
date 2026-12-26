"""Measure individual text glyph phases in the private original raster replay.

The returned masks are development-only reference inputs. The generic caption
model fits redistributable, independently sourced outlines to those inputs.
"""

from hashlib import sha256
from pathlib import Path
import string
import sys
import tempfile

import numpy as np


_CHARACTERS = string.digits + string.ascii_letters + "/:.-+ "
_ORIGINAL_FONTS = {
    "regular": (8715, "4ecb7f96b59ee2a19a5a97b403f93323c67f126ec040ecea07fa632775ebb760"),
    "bold": (17832, "06fd64060c60e7f9292ae1c3ed209a9b0925c8a47061363f0cd38722fec5b9b7"),
}
_rasters = {}


def original_raster(task, size, weight):
    key = (str(task.EVIDENCE), size, weight)
    if key in _rasters:
        return _rasters[key][1]
    for name in (
        ".aqua-tab-input/tiger-title-text/title_raster.py",
        ".aqua-tab-input/tiger-title-text/font-outlines.c",
        ".aqua-tab-input/pane-caption-proof/inputs.py",
        "preview/extract-artwork.py",
        "preview/rasterize-tiger.py",
    ):
        task.verify_pin(name)
    sys.path.insert(0, str(task.EVIDENCE / "tiger-title-text"))
    from title_raster import TitleRaster
    import inputs

    resource_id, expected = _ORIGINAL_FONTS[weight]
    font = inputs.artwork["resource"](inputs.artwork["lucida_grande"](inputs.DVD),
                                      b"sfnt", resource_id)
    if sha256(font).hexdigest() != expected:
        raise ValueError("Original text measurement font changed")
    directory = tempfile.TemporaryDirectory()
    # The existing original replay's Lucida class reads its private font
    # through this function. The bold face uses the same raster service.
    regular = inputs.lucida_regular
    inputs.lucida_regular = lambda: font
    try:
        raster = TitleRaster(_CHARACTERS, Path(directory.name), size)
    finally:
        inputs.lucida_regular = regular
    _rasters[key] = (directory, raster)
    return raster


def prepare_reference(case, task):
    settings = case["reference"]
    glyph = case["caption"]
    if len(glyph) != 1 or glyph not in _CHARACTERS or glyph == " ":
        raise ValueError("Expected one supported original caption glyph")
    raster = original_raster(task, settings["point_size"], settings["weight"])
    phase = settings["phase"]
    if not 0 <= phase < raster.phases:
        raise ValueError("Invalid original glyph phase")
    if "phase_count" in settings and raster.phases != settings["phase_count"]:
        raise ValueError("Original text raster phase count changed")
    advance = raster.advances(glyph)[0]
    if "advance" in settings and advance != settings["advance"]:
        raise ValueError("Original caption advance changed")
    dx, dy, width, height, coverage = raster.glyph(glyph, phase)
    x, y = settings["origin"]
    w, h = case["cell_size"]
    x += dx
    y += dy
    if not (0 <= x < x + width <= w and 0 <= y < y + height <= h):
        raise ValueError("Original glyph exceeds its declared evaluation allocation")
    ink = np.zeros((h, w), np.uint8)
    ink[y:y + height, x:x + width] = np.frombuffer(coverage, np.uint8).reshape(height, width)
    backdrop = np.full((h, w), 255, np.uint8)
    reference = np.repeat((255 - ink)[:, :, None], 3, axis=2)
    return {"reference": reference, "backdrop": backdrop, "ink": ink,
            "glyph_ink": ink[None, :, :]}
