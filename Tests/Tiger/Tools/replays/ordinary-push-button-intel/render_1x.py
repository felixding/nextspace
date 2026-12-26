"""Render the sealed AppKit and Quartz draw paths against native 1× backing rows."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
INPUT = HERE.parent
sys.path.insert(0, str(INPUT / "ordinary-push-button-reference"))
from original import alert_cells, dvd_inputs, lists_cells
from caption import Caption
from check_native import surface_ops, title_op
from inputs import Lucida
from modal import font_metrics
from pixels import Image, compose_face
from push_replay import PushButton

sys.path[:0] = [str(INPUT / "tiger-title-text"), str(INPUT / "checkbox-focus-exact")]
from title_raster import TitleRaster
import quartz_probe

ROLES = {
    "regular-cancel": ("Cancel", 13, 96, 34, False),
    "regular-save": ("Save", 13, 91, 34, True),
    "small-cancel": ("Cancel", 11, 68, 28, False),
    "small-ok": ("OK", 11, 68, 28, True),
}
MARGIN = 3


class RoundedFocus(quartz_probe.WindowFocus):
    """Use the existing original Quartz window blitter with a regular-size bezel."""

    def __init__(self, inputs, encoding):
        quartz_probe.IMAGE_BOUNDS = (20, 20, 96, 34)
        quartz_probe.RING_BOUNDS = (17, 17, 102, 40)
        super().__init__(inputs, encoding)
        self.target_pixels = self.reserve(102 * 40 * 4)

    def composite(self, face, style, color, backing):
        encoded = bytes((*pixel, 255)[channel] for pixel in backing for channel in self.byte_order)
        self.write(self.target + 0x28, "2I", 102 * 4, self.target_pixels)
        self.cpu.mem_write(self.target_pixels, encoded)
        self.blit_calls.clear()
        ring = self.source_ring(face[3::4], quartz_probe.IMAGE_BOUNDS, quartz_probe.IMAGE_BOUNDS, style, color)
        assert self.allocated == [(19, 19, 98, 36), (17, 17, 102, 40)]
        assert self.draws[-1] == ("halo", False, (17, 17, 102, 40), 2, style[3])
        assert self.blit_calls == self.expected_blit_calls
        output = self.cpu.mem_read(self.target_pixels, len(encoded))
        return ([tuple(output[i + k] for k in self.channel_indices) for i in range(0, len(output), 4)],
                sha256(ring).hexdigest())


class Replay:
    def __init__(self, work):
        self.inputs = dvd_inputs()
        self.button = PushButton(self.inputs)
        self.strike = TitleRaster("CancelSaveOK", work)
        alert, lists = alert_cells(), lists_cells()
        self.cells = {"regular-cancel": alert["Cancel"], "regular-save": alert["Yes"],
                      "small-cancel": lists["Cancel"], "small-ok": lists["OK"]}
        self.ring = None

    @lru_cache(maxsize=None)
    def parts(self, role, tint, state, focus):
        title, size, width, height, default = ROLES[role]
        row = self.cells[role]
        regular_cancel = role == "regular-cancel"
        self.button.prepare(row, width=width, height=height, title=title, tint=tint,
                            held=state in ("held", "held-paused"), enabled=state != "disabled", key=state != "inactive",
                            paused=state in ("paused", "held-paused"), cell_tint=7 if regular_cancel else 0,
                            key_equivalent="\033" if regular_cancel else None,
                            default=default, pulse=float(state == "high"), focus=focus,
                            title_metrics=font_metrics(size, title))
        drawing = self.button.draw()
        font = row.get("font") or row["fields"]["NSSupport"]
        operation = title_op(drawing)
        caption, = Caption(font).render(operation[1], operation[2], operation[3])["position"]
        x, y = caption["baseline"]
        self.strike.phases = self.strike.engine.set_size(size)
        self.strike.face = Lucida(size)
        self.strike.cache.clear()
        ink = {}
        for px, py, w, _h, mask in self.strike.masks(title, x, int(y)):
            for i, alpha in enumerate(mask):
                if alpha:
                    point = (px + i % w, py + i // w)
                    assert point not in ink
                    ink[point] = alpha
        face = compose_face(self.inputs["Extras2.rsrc"], drawing)
        rings = [action[1:] for action in drawing["operations"] if action[0] == "focus"]
        assert len(rings) == int(focus)
        return face, ink, [op[1] for op in surface_ops(drawing)], rings

    def render(self, role, tint, state, focus, paper, *, phase=None, disabled_ink=None):
        _, _, width, height, _ = ROLES[role]
        span = width + 2 * MARGIN
        face, ink, art, rings = self.parts(role, tint, "low" if state == "pulse" else state, focus)
        if state == "pulse":
            high, _, high_art, _ = self.parts(role, tint, "high", focus)
            face = bytes(round(a + (b - a) * phase) for a, b in zip(face, high))
            art = [*art, *high_art]
        backing = [row for row in paper for _ in range(span)]
        alpha = {}
        for i in range(width * height):
            y, x = divmod(i, width)
            *rgb, coverage = face[i * 4:i * 4 + 4]
            alpha[x, y] = coverage
            k = (y + MARGIN) * span + x + MARGIN
            backing[k] = tuple(a + b * (255 - coverage) // 255 for a, b in zip(rgb, backing[k]))
        ring_hash = None
        halo = set()
        if rings:
            if self.ring is None:
                self.ring = RoundedFocus(self.inputs, 0x1004)
            focused, ring_hash = self.ring.composite(face, *rings[0], backing)
            halo = {(i % span - MARGIN, i // span - MARGIN)
                    for i, (before, after) in enumerate(zip(backing, focused)) if before != after}
            backing = focused
        for (x, y), coverage in ink.items():
            if not (0 <= x < width and 0 <= y < height):
                continue
            k = (y + MARGIN) * span + x + MARGIN
            bg = backing[k]
            if disabled_ink:
                *color, opacity = disabled_ink
                backing[k] = tuple(int(a + (b * 255 - a) * opacity * coverage / 255) for a, b in zip(bg, color))
            else:
                backing[k] = tuple(channel * (255 - coverage) // 255 for channel in bg)
        image = Image.frombytes("RGB", (span, len(paper)), bytes(c for pixel in backing for c in pixel))
        return image, alpha, ink, halo, ring_hash, art
