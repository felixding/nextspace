"""Recover the English Keyboard & Mouse pane and Lucida Grande from the DVD."""

import hashlib
import json
from bisect import bisect_left
import plistlib
import runpy
import struct
import sys

from trace import DVD, PROJECT, SCRATCH, TigerDVD

sys.path.append(str(SCRATCH / "gtk4/pane-allocation/.build/pillow"))
extract_package = runpy.run_path(str(PROJECT / "preview/extract-desktop.py"))["extract_package"]
artwork = runpy.run_path(str(PROJECT / "preview/extract-artwork.py"))

PANE = "System/Library/PreferencePanes/Keyboard.prefPane/Contents/Resources/English.lproj/Keyboard.nib/keyedobjects.nib"
LABELS = ("Keyboard", "Mouse", "Keyboard Shortcuts")


def keyboard_pane():
    with DVD.open("rb") as disk:
        dvd = TigerDVD(disk)
        archive = dict(extract_package(dvd, "Essentials", (PANE,)))[PANE]
    objects = plistlib.loads(archive)["$objects"]

    def resolve(value):
        return objects[value.data] if isinstance(value, plistlib.UID) else value

    def classname(item):
        return resolve(item["$class"])["$classname"]

    for obj in objects:
        if not isinstance(obj, dict) or "$class" not in obj or classname(obj) != "NSTabView":
            continue
        tabs = [resolve(item) for item in resolve(obj["NSTabViewItems"])["NS.objects"]]
        titles = [resolve(item["NSLabel"]) for item in tabs]
        if all(label in titles for label in LABELS):
            font = resolve(obj["NSFont"])
            keys = ("NSFrame", "NSTvFlags", "NSAllowTruncatedLabels", "NSDrawsBackground")
            fields = {key: resolve(obj[key]) for key in keys}
            fields["NSFont"] = {key: resolve(value) for key, value in font.items() if key != "$class"}
            fields["NSTabViewItems"] = [[resolve(item["NSIdentifier"]), title] for item, title in zip(tabs, titles)]
            if "NSSelectedTabViewItem" in obj:
                fields["NSSelectedTabViewItem"] = resolve(resolve(obj["NSSelectedTabViewItem"])["NSLabel"])
            return hashlib.sha256(archive).hexdigest(), fields
    raise ValueError("Expected the three English Keyboard & Mouse tabs in the DVD nib")


def lucida_regular():
    return artwork["resource"](artwork["lucida_grande"](DVD), b"sfnt", 8715)


def font_tables(font):
    count, = struct.unpack_from(">H", font, 4)
    return {name: font[off:off + size] for name, _sum, off, size in
            struct.iter_unpack(">4sIII", font[12:12 + count * 16])}


class Lucida:
    def __init__(self, size):
        self.data = lucida_regular()
        self.tables = font_tables(self.data)
        self.size = size
        self.em, = struct.unpack_from(">H", self.tables[b"head"], 18)
        self.ascent, self.descent, self.leading = [x * size / self.em for x in
                                                 struct.unpack_from(">hhh", self.tables[b"hhea"], 4)]
        self.count, = struct.unpack_from(">H", self.tables[b"maxp"], 4)
        self.cmap = self.tables[b"cmap"][36:]  # Original Unicode platform, BMP format 4.
        if struct.unpack_from(">H", self.cmap) != (4,):
            raise ValueError("Expected the DVD font's format 4 cmap")
        self.segments = struct.unpack_from(">H", self.cmap, 6)[0] // 2
        self.ends = struct.unpack_from(f">{self.segments}H", self.cmap, 14)
        self.metric_count, = struct.unpack_from(">H", self.tables[b"hhea"], 34)

    def glyph(self, character):
        code = ord(character)
        i = bisect_left(self.ends, code)
        if i == self.segments:
            return 0
        start, = struct.unpack_from(">H", self.cmap, 16 + 2 * (self.segments + i))
        if code < start:
            return 0
        delta, = struct.unpack_from(">h", self.cmap, 16 + 2 * (2 * self.segments + i))
        offset = 16 + 2 * (3 * self.segments + i)
        distance, = struct.unpack_from(">H", self.cmap, offset)
        if not distance:
            return (code + delta) & 0xffff
        glyph, = struct.unpack_from(">H", self.cmap, offset + distance + 2 * (code - start))
        return (glyph + delta) & 0xffff if glyph else 0

    def advance(self, glyph):
        units, = struct.unpack_from(">H", self.tables[b"hmtx"], 4 * min(glyph, self.metric_count - 1))
        return units * self.size / self.em

    def text_advance(self, title):
        return sum(self.advance(self.glyph(char)) for char in title)


if __name__ == "__main__":
    digest, fields = keyboard_pane()
    print(f"8H1619 Essentials/{PANE}\nSHA-256 {digest}")
    print(json.dumps(fields, indent=2, sort_keys=True))
    font = lucida_regular()
    tables = font_tables(font)
    em, = struct.unpack_from(">H", tables[b"head"], 18)
    hhea = struct.unpack_from(">hhh", tables[b"hhea"], 4)
    typo = struct.unpack_from(">hhhHH", tables[b"OS/2"], 68)
    print(f"8H1619 Lucida Grande sfnt 8715 SHA-256 {hashlib.sha256(font).hexdigest()}")
    print(f"unitsPerEm={em} hhea={hhea} OS/2 typo and Win metrics={typo}")
    face = Lucida(fields["NSFont"]["NSSize"])
    for title in LABELS:
        print(f"{title!r} design advance {face.text_advance(title):.9f}")
