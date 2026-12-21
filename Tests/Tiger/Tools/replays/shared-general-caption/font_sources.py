"""Read the original fonts named by AppKit's CJK fallback resource."""

from bisect import bisect_left
import struct

from face_selection import dvd_fonts
from inputs import Lucida, font_tables


class FallbackFace(Lucida):
    def __init__(self, data, size):
        self.data, self.size = data, size
        self.tables = font_tables(data)
        self.em, = struct.unpack_from(">H", self.tables[b"head"], 18)
        self.ascent, self.descent, self.leading = [
            value * size / self.em for value in struct.unpack_from(">hhh", self.tables[b"hhea"], 4)
        ]
        self.count, = struct.unpack_from(">H", self.tables[b"maxp"], 4)
        cmap = self.tables[b"cmap"]
        count, = struct.unpack_from(">H", cmap, 2)
        candidates = []
        for platform, encoding, offset in struct.iter_unpack(">HHI", cmap[4:4 + 8 * count]):
            format_, = struct.unpack_from(">H", cmap, offset)
            if (platform == 0 or (platform, encoding) in ((3, 1), (3, 10))) and format_ in (4, 12):
                candidates.append((format_, offset))
        self.cmap_format, offset = max(candidates)
        self.cmap = cmap[offset:]
        if self.cmap_format == 12:
            length, _, count = struct.unpack_from(">3I", self.cmap, 4)
            assert length == 16 + count * 12
            self.groups = tuple(struct.iter_unpack(">3I", self.cmap[16:length]))
            self.ends = tuple(end for _, end, _ in self.groups)
        else:
            self.segments = struct.unpack_from(">H", self.cmap, 6)[0] // 2
            self.ends = struct.unpack_from(f">{self.segments}H", self.cmap, 14)
        self.metric_count, = struct.unpack_from(">H", self.tables[b"hhea"], 34)

    def glyph(self, character):
        if self.cmap_format == 4:
            return super().glyph(character)
        code = ord(character)
        index = bisect_left(self.ends, code)
        if index == len(self.ends):
            return 0
        start, _, glyph = self.groups[index]
        return glyph + code - start if code >= start else 0


def postscript_name(face):
    table = face.tables[b"name"]
    _, count, strings = struct.unpack_from(">3H", table)
    for platform, _, _, kind, length, offset in struct.iter_unpack(">6H", table[6:6 + 12 * count]):
        if kind == 6 and platform in (0, 1, 3):
            return table[strings + offset:strings + offset + length].decode("mac_roman" if platform == 1 else "utf-16be")
    raise ValueError("No PostScript font name")


def fallback_faces(disk, points):
    faces = {}
    for name, data in dvd_fonts(disk):
        if name == "LucidaGrande":
            continue
        face = FallbackFace(data, points)
        assert postscript_name(face) == name
        faces[name] = face
    assert faces.keys() == {"HiraKakuPro-W3", "LiHeiPro", "STXihei", "AppleGothic"}
    return faces
