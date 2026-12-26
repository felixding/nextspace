"""Pass the replayed title rectangle through Tiger's attributed drawing path."""

import runpy

from original import SCRATCH
from push_replay import floats, word
from trace import dvd_inputs as framework_inputs

Pane = runpy.run_path(str(SCRATCH / "pane-caption-proof/replay.py"))["Pane"]


class Caption(Pane):
    def __init__(self, font):
        binaries = framework_inputs("AppKit", "Foundation", "CoreGraphics", "libCGATS.A.dylib")
        super().__init__(binaries, font, ("Cancel",), 94, 0, True)
        self.attributed = self.obj("NSAttributedString")
        self.paragraphs[self.paragraph]["alignment"] = 2
        self.ink = "controlTextColor"
        self.attributes = {
            "_NSFontAttributeName": self.font,
            "_NSParagraphStyleAttributeName": self.paragraph,
            "_NSForegroundColorAttributeName": next(obj for obj, name in self.colors.items() if name == self.ink),
        }
        self.register("-[NSAttributedString(NSStringDrawingExtension) _drawCenteredVerticallyInRect:scrollable:]")
        self.method("NSAttributedString", "string", 0, lambda _: self.text)
        self.method("NSAttributedString", "length", 0, lambda _: self.string_info(self.text)[1])
        self.method("NSAttributedString", "attributesAtIndex:effectiveRange:", 2, self.attributes_at)
        self.method("NSAttributedString", "attribute:atIndex:effectiveRange:", 3, self.attribute_at)
        self.method("NSAttributedString", "boundingRectWithSize:options:", 3, self.measure_bounds)
        self.method("NSAttributedString", "_isAttributedString", 0, lambda _: 1)
        self.method("NSAttributedString", "isKindOfClass:", 1, lambda *_: 1)
        self.method("NSFont", "_ascenderDeltaForBehavior:", 1, lambda *_: 0.)

    def attributes_at(self, _, index, effective):
        assert index == 0
        if effective:
            self.write(effective, "2I", 0, self.string_info(self.text)[1])
        return self.attrs

    def drawing_core(self, *_):
        string, _, options, *rect, pad, scroll = self.args(9)
        if string == self.attributed:
            string = self.text
        self.text_bounds.append({"text": self.string_value(string), "rect": floats(rect),
                                 "options": options, "padding": floats((pad,))[0], "scroll": scroll})

    def attribute_at(self, obj, key, index, effective):
        self.attributes_at(obj, index, effective)
        return self.attributes.get(self.string_value(key), 0)

    def measure_bounds(self, _, width, height, options):
        # The fitted captions are a single complete Latin run. This supplies
        # ideal font metrics if the general AppKit layout service is called.
        self.metrics_service = (floats((width, height)), options)
        return (0., -self.face.ascent, self.face.text_advance(self.string_value(self.text)), self.line_height(0, 0))

    def render(self, text, rect, scrollable):
        self.text = self.string(text)
        self.paints, self.measurements, self.text_bounds = [], [], []
        self.metrics_service = None
        out = self.reserve(16)
        self.call("-[NSAttributedString(NSStringDrawingExtension) _drawCenteredVerticallyInRect:scrollable:]",
                  out, self.attributed, 0, *map(word, rect), scrollable)
        return {"position": self.paints, "fast_calls": self.measurements,
                "metrics_service": self.metrics_service, "returned_rect": self.read(out, "4f")}
