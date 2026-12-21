"""Use the DVD strike and compositors with the saved menu geometry and backdrop."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import struct

from native_inputs import PROJECT, SCRATCH, read_dvd, parse_image
from native_replay import Replay
from inputs import Lucida, artwork
from PIL import Image

POP = SCRATCH / "popup-choice-intel-reference/frames"
APPLE = SCRATCH / "tiger-intel-reference/8h1619-boot/gpt-usb-dvd"
BINARIES = ("AppKit", "HIToolbox", "CarbonCore", "HIServices", "CoreText", "CoreGraphics",
            "libCGATS.A.dylib", "libRIP.A.dylib")


def original_inputs():
    data = read_dvd(*BINARIES, "Extras2.rsrc", "AppleMenus")
    extras, apple_menu = (data.pop(name) for name in ("Extras2.rsrc", "AppleMenus"))
    hit = parse_image(data["HIToolbox"])
    # GetIndexedData(-36) indexes the embedded table, before the optional tdat extension.
    kind, _, rid = struct.unpack("<4shh", hit.bytes_at(0x91E76700 + 35 * 16, 8))
    assert (kind[::-1], rid) == (b"layo", 261)
    src = {"colors": artwork["resource"](extras, b"clr#", 384),
           "item_layout": artwork["resource"](extras, kind[::-1], rid),
           "paper": artwork["sprite"](extras, 2061, 8, 8, 1),
           "highlight": artwork["sprite"](extras, 4340, 8, 8, 1)}
    face = Lucida(14)
    binaries = {name: data[name] for name in BINARIES if name not in ("libRIP.A.dylib", "libCGATS.A.dylib")}
    replay = Replay(binaries, src, face)
    assert replay.initialize() == (101, "LucidaGrande", 14., (19, 17, 14, 23, 26, 0))
    return data, src, replay, apple_menu


def shot(path):
    with Image.open(path) as opened:
        assert opened.size == (1024, 768) and opened.mode == "RGB", path
        image = opened.copy()
    if path.parent == APPLE:
        with Image.open(path.with_suffix(".ppm")) as ppm:
            assert image.tobytes() == ppm.tobytes(), path
    return image


def pixels(image, roi):
    return [argb(*rgb, 255) for rgb in image.crop(roi).getdata()]


def argb(r, g, b, a):
    return (a << 24) | (r << 16) | (g << 8) | b


def channels(p):
    return p >> 16 & 255, p >> 8 & 255, p & 255, p >> 24


def atlas_pixel(tile, x, y):
    offset = 4 * ((y % 8) * 8 + x % 8)
    return tile[offset:offset + 4]


def menu_backing(src, origin, bottom, row_top, roi, selected, *, select_phase=1, bias=127):
    left, top, right, stop = roi
    row = []
    for y in range(top, stop):
        for x in range(left, right):
            under = atlas_pixel(src["paper"], x - origin, bottom - 1 - y)
            if selected:
                over = atlas_pixel(src["highlight"], x - origin, row_top + select_phase - y)
                inv = 255 - over[3]
                under = [a + (b * inv + bias) // 255 for a, b in zip(over, under)]
            row.append(argb(*under))
    return row


def placements(replay, strike, text, origin):
    advances = strike.advances(text)
    points = replay.quantize(advances, *origin, strike.phases)
    assert len(points) == len(text)
    return list(strike.placements(text, points))


def mask_backing(replay, tile, glyphs, roi, gray, clip=None):
    left, top, right, bottom = roi
    width, height = right - left, bottom - top
    cl, ct, cr, cb = roi if clip is None else clip
    for x, y, w, h, mask in glyphs:
        if not mask:
            continue
        xs, xe = max(left, x, cl), min(right, x + w, cr)
        ys, ye = max(top, y, ct), min(bottom, y + h, cb)
        if xs >= xe or ys >= ye:
            continue
        sub = []
        cover = bytearray()
        for yy in range(ys, ye):
            dest = (yy - top) * width + xs - left
            source = (yy - y) * w + xs - x
            sub.extend(tile[dest:dest + xe - xs])
            cover.extend(mask[source:source + xe - xs])
        tinted = replay.mask(sub, cover, gray, xe - xs, ye - ys)
        for i, yy in enumerate(range(ys, ye)):
            dest = (yy - top) * width + xs - left
            tile[dest:dest + xe - xs] = tinted[i * (xe - xs):(i + 1) * (xe - xs)]
    return tile


def stats(target, observed):
    return Counter(max(abs(a - b) for a, b in zip(channels(first)[:3], channels(second)[:3]))
                   for first, second in zip(target, observed))
