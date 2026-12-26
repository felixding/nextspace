"""Extract original Aqua control and window artwork from Tiger 8H1619."""

import argparse
from functools import lru_cache
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace


def resource(container, kind, resource_id):
    data_offset, map_offset = struct.unpack_from(">II", container)
    types = map_offset + struct.unpack_from(">H", container, map_offset + 24)[0]
    type_count = 1 + struct.unpack_from(">H", container, types)[0]
    for index in range(type_count):
        tag, last, refs = struct.unpack_from(">4sHH", container, types + 2 + 8 * index)
        if tag != kind:
            continue
        for slot in range(last + 1):
            ident, _, flags = struct.unpack_from(">hHI", container, types + refs + 12 * slot)
            if ident == resource_id:
                pos = data_offset + (flags & 0xffffff)
                size = struct.unpack_from(">I", container, pos)[0]
                return container[pos + 4:pos + 4 + size]
    raise ValueError(f"Missing {kind!r} resource {resource_id}")


def sprite(container, resource_id, width, height, frames, depth=32, color_table=0):
    data = resource(container, b"pxm#", resource_id)
    header = struct.unpack_from("<12H", data)
    depths = (depth, depth) if isinstance(depth, int) else depth
    if header[0] != 3 or header[4:] != (height, width, *depths, 0, 0, color_table, frames):
        raise ValueError(f"Unexpected format for Intel Tiger resource {resource_id}")
    mask_frames = 1 if header[1] & 1 else frames
    masks_size = mask_frames * height * ((width + 15) // 16) * 2
    pixels = data[24 + masks_size:]
    if len(pixels) != frames * height * width * 4:
        raise ValueError(f"Unexpected pixel count for resource {resource_id}")
    return pixels


# Frames selected by the regular AppKit draw path in Intel 8H1619.
SCROLLER_FRAMES = {
    **dict.fromkeys((321, 322, 331, 332), (0, 1, 2)),
    **dict.fromkeys((323, 324, 333, 334), (0, 1, 3, 4)),
    **dict.fromkeys((2032, 2040), (0, 1)),
    **dict.fromkeys((2033, 2041, 2237, 2239), range(16)),
    **dict.fromkeys((325, 326, 335, 336, 2031, 2036, 2039, 2044, 2045, 2106,
                     2123, 2138, 2238, 2240), (0,)),
    **dict.fromkeys((2281, 2282, 2286, 2287, 2355, 2356, 2361, 2362), (1,)),
    **dict.fromkeys(range(13126, 13134), (1, 4)),
}


def intel_theme_resources(iso):
    from tiger_iso import TigerDVD

    with iso.open("rb") as file:
        disc = TigerDVD(file)
        extras = disc.file("Frameworks/Carbon.framework/Versions/A/Frameworks/"
                           "HIToolbox.framework/Versions/A/Resources/Extras2.rsrc")
    if hashlib.sha256(extras).hexdigest() != "aad3205af202d3dea740b360f6bc7635866cc8b2f0275dbd8e67eb31a92d0f7e":
        raise ValueError("Expected the Intel Tiger 8H1619 theme resources")
    return extras



def search_field_artwork(iso, output):
    from tiger_iso import MachO, TigerDVD
    from struct import iter_unpack, unpack_from

    buttons = [(part + offset, variant) for part in (131, 331, 531)
               for offset, variant in ((0, 0), (1, 0), (2, 0), (2, 2))]
    bezels = [(part, state + fragment) for part in (60, 260, 460, 61)
              for state in (0, 4) for fragment in (0, 0x1000, 0x2000)]
    with iso.open("rb") as disk:
        data = TigerDVD(disk).file("Frameworks/AppKit.framework/Versions/C/AppKit")
    app = MachO(SimpleNamespace(read_bytes=lambda: data))
    if app.sha256 != "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8":
        raise ValueError("Expected Intel Tiger 8H1619 AppKit")
    start = app.symbols["_gThemeResourceTable"]
    end = min(address for address in app.symbols.values() if address > start)
    entries = {key: (resource, frame) for key, resource, frame in
               iter_unpack("<IHH", app.bytes_at(start, end - start)) if resource}
    extras = intel_theme_resources(iso)
    rows = []
    with output.open("w") as header:
        for index, (part, variant) in enumerate(buttons + bezels):
            key = (part << 19) + variant
            resource_id, frame = entries[key]
            data = resource(extras, b"pxm#", resource_id)
            height, width, depth, mask, _, _, palette, count = unpack_from("<8H", data, 8)
            pixels = sprite(extras, resource_id, width, height, count, (depth, mask), palette)
            stride = width * height * 4
            image = pixels[frame * stride:(frame + 1) * stride]
            if len(image) != stride:
                raise ValueError(f"Invalid frame {frame} in resource {resource_id}")
            print(f"static const unsigned char search_image_{index}[] = {{", file=header)
            for offset in range(0, len(image), 16):
                print("    " + ", ".join(f"0x{byte:02x}" for byte in image[offset:offset + 16]) + ",", file=header)
            print("};", file=header)
            rows.append(f"    {{{width}, {height}, {width * 4}, search_image_{index}}},")
        print("static const NXSBitmap search_images[] = {", *rows[:12], "};", sep="\n", file=header)
        print("static const NXSBitmap search_bezels[] = {", *rows[12:], "};", sep="\n", file=header)


# Resource dimensions and frame counts selected by the Intel progress draw paths.
PROGRESS_ART = {
    390: (16, 16, 24), 392: (32, 32, 24),
    2262: (4, 12, 2), 2263: (8, 12, 2),
    2264: (8, 10, 8), 2265: (8, 10, 8),
    2331: (16, 10, 16), 2332: (16, 10, 16), 2590: (8, 10, 2),
    2800: (8, 20, 2), 2810: (8, 20, 2),
    2820: (16, 16, 16), 2830: (16, 16, 16), 2840: (8, 16, 2),
    2850: (8, 20, 2), 2860: (8, 20, 2),
    2870: (32, 16, 32), 2880: (32, 16, 32),
    10031: (8, 10, 8), 10041: (16, 10, 16), 10071: (8, 10, 2),
    10091: (16, 16, 16), 10101: (8, 16, 2), 10111: (32, 16, 32),
}


def progress_artwork(iso, output):
    extras = intel_theme_resources(iso)
    with output.open("w") as header:
        for ident, dimensions in PROGRESS_ART.items():
            width, height, _ = dimensions
            if ident in (390, 392):
                pixels = sprite(extras, ident, *dimensions, depth=width)
            else:
                frames = 2 if ident in (2262, 2263, 2590, 2800, 2810, 2840, 2850, 2860) else 1
                pixels = sprite(extras, ident, *dimensions)[:frames * width * height * 4]
            print(f"static const uint8_t progress_pixels_{ident}[] = {{", file=header)
            for start in range(0, len(pixels), 32):
                print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
            print("};", file=header)
            print(f"static const ProgressImage progress_{ident} = "
                  f"{{{width}, {height}, progress_pixels_{ident}}};", file=header)


def regular_stepper_artwork(iso, output):
    extras = intel_theme_resources(iso)
    stride = 19 * 27 * 4
    aqua = sprite(extras, 2307, 19, 27, 4)
    graphite = sprite(extras, 2323, 19, 27, 4)
    pixels = aqua + graphite[stride:3 * stride]
    with output.open("w") as header:
        print("static const uint8_t tiger_stepper_art[] = {", file=header)
        for start in range(0, len(pixels), 32):
            print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
        print("};", file=header)


def regular_pane_artwork(iso, output):
    from tiger_iso import MachO, TigerDVD

    extras = intel_theme_resources(iso)
    pattern = resource(extras, b"ppat", 2125)
    pixmap, plane = struct.unpack_from(">II", pattern, 2)
    stride, top, left, bottom, right = struct.unpack_from(">H4h", pattern, pixmap + 4)
    stride &= 0x3fff
    palette = struct.unpack_from(">I", pattern, pixmap + 42)[0]
    if top or left or min(bottom, right) < 8 or struct.unpack_from(">H", pattern, pixmap + 32)[0] != 2:
        raise ValueError("Unexpected Intel regular window pattern")
    colors = {i: (r >> 8, g >> 8, b >> 8, 255) for i, r, g, b in
              struct.iter_unpack(">4H", pattern[palette + 8:])}
    window = bytes(c for y in range(8) for x in range(8) for c in
                   colors[(pattern[plane + y * stride + x // 4] >> (6 - 2 * (x % 4))) & 3])
    pane = sprite(extras, 5390, 11, 11, 9)
    with iso.open("rb") as source:
        app = TigerDVD(source).file("Frameworks/AppKit.framework/Versions/C/AppKit")
    app = MachO(SimpleNamespace(read_bytes=lambda: app))
    if app.sha256 != "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8":
        raise ValueError("Expected the Intel Tiger 8H1619 AppKit pane resources")
    start = app.symbols["_gThemeResourceTable"]
    end = min(value for value in app.symbols.values() if value > start)
    entries = {key: (ident, index) for key, ident, index in
               struct.iter_unpack("<IHH", app.bytes_at(start, end - start)) if ident}
    images, tiles = bytearray(), []
    source_data = {}
    for size in range(3):
        for axis in range(2):
            # Left cap, fill, right cap, and seam in view coordinates.
            parts = (0x1100, 0x2100, 0x100, 0x6100) if axis else (0, 0x2000, 0x1000, 0x6000)
            for part, tint, state in ((139, 0, 0), (138, 0, 0), (138, 6, 3), (139, 0, 2), (138, 5, 0)):
                for slot in parts:
                    ident, index = entries[((part + size * 200) << 19) | (tint << 16) | slot | state]
                    if ident not in source_data:
                        height, width, depth, mask, _, _, colors, count = struct.unpack_from(
                            "<8H", resource(extras, b"pxm#", ident), 8)
                        source_data[ident] = (width, height, sprite(extras, ident, width, height, count,
                                                                   (depth, mask), colors))
                    width, height, pixels = source_data[ident]
                    span = width * height * 4
                    tiles.append((width, height, len(images)))
                    images.extend(pixels[index * span:(index + 1) * span])
    with output.open("w") as header:
        for name, pixels in (("regular_window_art", window), ("regular_pane_art", pane), ("pane_tab_art", images)):
            print(f"static const uint8_t {name}[] = {{", file=header)
            for start in range(0, len(pixels), 16):
                print("    " + ", ".join(str(byte) for byte in pixels[start:start + 16]) + ",", file=header)
            print("};", file=header)
        print("static const struct { unsigned width, height, offset; } pane_tab_frames[][4] = {", file=header)
        for i in range(0, len(tiles), 4):
            print("    {" + ", ".join("{" + ", ".join(map(str, frame)) + "}" for frame in tiles[i:i + 4]) + "},",
                  file=header)
        print("};", file=header)


def scroller_artwork(iso, output):
    extras = intel_theme_resources(iso)
    pixels = bytearray()
    records = []
    for ident, selected in sorted(SCROLLER_FRAMES.items()):
        header = struct.unpack_from("<12H", resource(extras, b"pxm#", ident))
        height, width, depth, mask_depth, _, _, color_table, count = header[4:]
        plane = sprite(extras, ident, width, height, count, (depth, mask_depth), color_table)
        size = width * height * 4
        for frame in selected:
            if not 0 <= frame < count:
                raise ValueError(f"Invalid scroller resource frame {ident}:{frame}")
            records.append((ident, frame, width, height, len(pixels)))
            pixels.extend(plane[frame * size:(frame + 1) * size])
    with output.open("w") as header:
        print("static const struct { unsigned id, frame, width, height, offset; } scroller_art[] = {", file=header)
        for record in records:
            print("    {" + ", ".join(map(str, record)) + "},", file=header)
        print("};\nstatic const unsigned char scroller_pixels[] = {", file=header)
        for start in range(0, len(pixels), 32):
            print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
        print("};", file=header)


def radio_artwork(iso, output):
    extras = intel_theme_resources(iso)
    size = 18 * 18 * 4
    regular = (0, 1, 3, 4)
    with output.open("w") as header:
        print("static const uint8_t tiger_radio_art[] = {", file=header)
        for ident, frames in ((310, regular), (2232, regular), (2073, regular + (6, 7))):
            plane = sprite(extras, ident, 18, 18, 9)
            for frame in frames:
                pixels = plane[frame * size:(frame + 1) * size]
                for start in range(0, size, 32):
                    print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
        print("};", file=header)


def row(image, width, y):
    return image[y * width * 4:(y + 1) * width * 4]


def button_atlas(extras, frames, cap, height, count):
    @lru_cache(None)
    def part(ident, width):
        return sprite(extras, ident, width, height, count)

    def frame(ref, width):
        ident, index = ref
        if not 0 <= index < count:
            raise ValueError(f"Invalid push button frame {ident}:{index}")
        size = width * height * 4
        return part(ident, width)[index * size:(index + 1) * size]

    atlas = bytearray()
    for cap_ref, fill_ref in frames:
        caps = frame(cap_ref, 2 * cap)
        fill = frame(fill_ref, 8)
        for y in range(height):
            ends = row(caps, 2 * cap, y)
            atlas.extend(ends[:cap * 4] + row(fill, 8, y) + ends[cap * 4:])
    return bytes(atlas)


def ordinary_button_artwork(iso, output):
    from tiger_iso import TigerDVD

    with iso.open("rb") as file:
        extras = TigerDVD(file).file("Frameworks/Carbon.framework/Versions/A/Frameworks/"
                                    "HIToolbox.framework/Versions/A/Resources/Extras2.rsrc")
    if hashlib.sha256(extras).hexdigest() != "aad3205af202d3dea740b360f6bc7635866cc8b2f0275dbd8e67eb31a92d0f7e":
        raise ValueError("Expected the Intel Tiger 8H1619 theme resources")
    # The checked regular atlas already contains the Clear-equivalent rest/disabled
    # frames and the Aqua press. Export the missing Graphite and small parts.
    graphite = button_atlas(extras, [((2233, phase), (2234, phase)) for phase in (1, 3)], 20, 32, 5)
    clear = button_atlas(extras, [((2083, phase), (2088, phase)) for phase in (1, 3)], 20, 32, 5)
    small_frames = [((2980, phase), (2990, phase)) for phase in (0, 1, 2, 3)]
    small = button_atlas(extras, small_frames, 18, 28, 4)
    small_graphite = button_atlas(extras, [((10401, phase), (10411, phase)) for phase in (1, 3)], 18, 28, 4)
    small_clear = button_atlas(extras, [((10402, phase), (10412, phase)) for phase in (1, 3)], 18, 28, 4)
    with output.open("w") as header:
        for name, pixels in (("button_graphite", graphite), ("button_clear", clear),
                             ("button_small", small), ("button_small_graphite", small_graphite),
                             ("button_small_clear", small_clear)):
            print(f"static const uint8_t tiger_{name}_art[] = {{", file=header)
            for start in range(0, len(pixels), 32):
                print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
            print("};", file=header)


# Each family is Aqua, inactive/disabled, Graphite, ordered by tick side.
SLIDER_KNOBS = (
    (((2056, 2188, 2246), (2011, 2093, 2235), (2055, 2183, 2245)),
     ((2528, 2540, 2541), (2532, 2542, 2543), (2534, 2544, 2545)),
     ((4850, 13202, 13203), (4870, 13206, 13207), (4860, 13204, 13205))),
    (((2056, 2188, 2246), (2059, 2193, 2247), (2060, 2198, 2248)),
     ((2528, 2540, 2541), (2536, 2546, 2547), (2538, 2548, 2549)),
     ((4850, 13202, 13203), (4910, 13210, 13211), (4900, 13208, 13209))),
)
SLIDER_RAILS = (((2012, 2013), (2526, 2527), (4830, 4840)),
                ((2057, 2058), (2530, 2531), (4880, 4890)))
SLIDER_KNOB_SIZES = (((21, 21), (19, 22), (19, 22)),
                     ((15, 15), (13, 14), (13, 15)),
                     ((12, 12), (11, 11), (11, 11)))


def linear_slider_artwork(iso, output, masks, dial_face=None, dial_focus=None):
    extras = intel_theme_resources(iso)
    focus = masks.read_bytes()
    focus_offset = 0
    with output.open("w") as header:
        def array(name, pixels):
            print(f"static const uint8_t {name}[] = {{", file=header)
            for start in range(0, len(pixels), 32):
                print("    " + ", ".join(map(str, pixels[start:start + 32])) + ",", file=header)
            print("};", file=header)

        rows = []
        for vertical, sizes in enumerate(SLIDER_KNOBS):
            for size, variants in enumerate(sizes):
                cap, fill = SLIDER_RAILS[vertical][size]
                thickness = (7, 5, 4)[size]
                tile = (8, 8, 4)[size]
                for ident, length in ((cap, 8), (fill, tile)):
                    dimensions = (thickness, length) if vertical else (length, thickness)
                    array(f"slider_pixels_{ident}", sprite(extras, ident, *dimensions, 2))
                for ticks, ids in enumerate(variants):
                    width, height = SLIDER_KNOB_SIZES[size][ticks]
                    if vertical and ticks:
                        width, height = ((22, 20), (15, 14), (11, 11))[size]
                    names = [f"slider_pixels_{ident}" for ident in ids]
                    for ident, name in zip(ids, names):
                        if vertical and not ticks:
                            continue  # the unticked round knob is shared across axes
                        frames = sprite(extras, ident, width, height, 5 if size == 2 else 4)
                        array(name, frames[:width * height * 4 * 3])
                    mask_name = f"slider_focus_{vertical}_{size}_{ticks}"
                    end = focus_offset + 4 * (width + 6) * (height + 6)
                    array(mask_name, focus[focus_offset:end])
                    focus_offset = end
                    rows.append(f"    {{{{{', '.join(names)}}}, {mask_name}, "
                                f"slider_pixels_{cap}, slider_pixels_{fill}, {tile}}},")
        if focus_offset != len(focus):
            raise ValueError("Unexpected linear slider focus atlas size")
        print("static const AppKitSliderArt slider_art[18] = {", *rows, "};", sep="\n", file=header)
        array("slider_dial_face", sprite(extras, 5480, 18, 20, 2))
        array("slider_dial_knob", sprite(extras, 5490, 7, 7, 2))
        dial_face = dial_face or masks.with_name("slider-dial-face.rgba")
        dial_focus = dial_focus or masks.with_name("slider-dial-focus.a8")
        scaled, halo = dial_face.read_bytes(), dial_focus.read_bytes()
        if hashlib.sha256(scaled).hexdigest() != "3a1c620a03505edf01efe8133870dc0b733e766fe0e607c4f611eb148f04e87f":
            raise ValueError("Unexpected Intel Quartz circular slider faces")
        if hashlib.sha256(halo).hexdigest() != "3b843ef3c95c18ba6270823d8c68c822c2efc57388561ce1f09803ab386b7b76":
            raise ValueError("Unexpected Intel Quartz circular slider focus masks")
        array("slider_dial_scaled_face", scaled)
        array("slider_dial_focus", halo)


def slider_artwork(extras, pictures):
    parts = ((21, 21, 4), (8, 7, 2), (8, 7, 2), (7, 8, 2), (7, 8, 2))
    if len(pictures) != len(parts):
        raise ValueError("Unexpected Tiger slider parts")
    atlas = bytearray()
    for (width, height, count), frames in zip(parts, pictures):
        size = width * height * 4
        for ident, index in frames:
            if not 0 <= index < count:
                raise ValueError(f"Invalid slider frame {index} for resource {ident}")
            pixels = sprite(extras, ident, width, height, count)
            atlas.extend(pixels[index * size:(index + 1) * size])
    return bytes(atlas)


def window_artwork(frame, titles, controls):
    """Pack each title tile and widget sprite in a 32 by 22 pixel slot."""
    atlas = bytearray()
    for caps_ref, fill_ref in titles:
        caps, fill = frame(caps_ref, 24, 22, 3), frame(fill_ref, 8, 22, 3)
        for y in range(22):
            ends = row(caps, 24, y)
            atlas.extend(ends[:48] + row(fill, 8, y) + ends[48:])
    width, height = 14, 16
    for count, states in zip((12, 7, 7), controls):
        for ref in states:
            image = frame(ref, width, height, count)
            for y in range(height):
                atlas.extend(row(image, width, y) + bytes((32 - width) * 4))
            atlas.extend(bytes((22 - height) * 32 * 4))
    return bytes(atlas)


def tab_artwork(frame, states):
    """Pack the original regular NSTabView caps, fill and junction."""
    atlas = bytearray()
    for left, fill, right, seam in states:
        widths = (12, 6, 12, 1)
        images = [frame(ref, width, 24, count)
                  for ref, width, count in zip((left, fill, right, seam), widths, (12, 6, 12, 6))]
        for y in range(24):
            for image, width in zip(images, widths):
                atlas.extend(row(image, width, y))
    # The opaque Aqua tab-box fill is the backdrop when the host draws only the strip.
    background = frame((5820, 0), 11, 11, 1)
    atlas.extend(row(background, 11, 5)[20:24])
    return bytes(atlas)


def menu_bar_artwork(plane, parts):
    caps_id, fill_id, selection_id, apple_id = parts
    caps = plane(caps_id, 16, 22, 1)
    fill = plane(fill_id, 8, 22, 1)
    selection = plane(selection_id, 8, 22, 1)
    apple = plane(apple_id, 19, 22, 2)
    return b"".join(row(caps, 16, y)[:32] + row(fill, 8, y) + row(caps, 16, y)[32:] +
                    row(selection, 8, y) + row(apple, 19, y) + row(apple, 19, y + 22)
                    for y in range(22))


def lucida_grande(iso):
    from tiger_iso import TigerDVD

    with iso.open("rb") as source:
        font = TigerDVD(source).file("Fonts/LucidaGrande.dfont")
    if hashlib.sha256(font).hexdigest() != "8ee33b8fbdaa51f73999e5190840e96c70bc8586f18d4340f23352b1ee490d2a":
        raise ValueError("Expected the Intel Tiger 8H1619 Lucida Grande font")
    return font


def extract(extras, font, destination, graphics=None, theme=None):
    destination.mkdir(parents=True, exist_ok=True)
    # The standalone artwork exporter also accepts an already isolated resource
    # file. The ISO build always passes the tables recovered from its frameworks.
    if theme is None:
        theme = {"button": [((2009, f), (2010, f)) for f in range(4)],
                 "checkbox": [(part, f) for part, count in ((300, 6), (2231, 6), (2068, 9))
                              for f in range(count)],
                 "popup": [((2014, f), (2015, f), (end, f))
                           for end, f in ((2016, 0), (2016, 1), (2016, 2), (2098, 0))],
                 "popup-inactive-pressed": (2098, 1),
                 "slider": [[(2056, f) for f in range(3)]] +
                           [[(part, f) for f in range(2)] for part in (2012, 2013, 2057, 2058)],
                 "window-title": [((2004, f), (2005, f)) for f in range(3)],
                 "window-metal": ((4450, 0), (4460, 0)),
                 "window-metal-frame": [(4440, f) for f in range(8)] + [(4430, f) for f in range(4)],
                 "window-controls": [[(part, f) for f in range(count)] for part, count in ((4690, 9), (4700, 6), (4710, 6))],
                 "tabs": [((5410, 0), (5420, 0), (5410, 6), (5430, 0)),
                          ((5410, 3), (5420, 3), (5410, 9), (5430, 3)),
                          ((13246, 5), (13248, 5), (13246, 11), (13250, 5)),
                          ((5410, 2), (5420, 2), (5410, 8), (5430, 2))],
                 "arrows": 350, "menu-mark": 260, "menu-fill": 2061, "menu-selection": 4340,
                 "menu-arrow": 250, "menu-divider": 5400, "menu-scroll-up": 251, "menu-scroll-down": 252,
                 "menu-bar": (2028, 2029, 2062, 2030)}
    @lru_cache(None)
    def plane(ident, w, h, count, depth=32, color_table=0):
        return sprite(extras, ident, w, h, count, depth, color_table)

    def frame(resource_frame, w, h, count, depth=32, color_table=0):
        ident, index = resource_frame
        if not 0 <= index < count:
            raise ValueError(f"Invalid frame {index} for resource {ident}")
        size = w * h * 4
        return plane(ident, w, h, count, depth, color_table)[index * size:(index + 1) * size]

    (destination / "button.rgba").write_bytes(button_atlas(extras, theme["button"], 20, 32, 5))
    (destination / "checkbox.rgba").write_bytes(b"".join(
        frame(ref, 18, 18, 9) for ref in theme["checkbox"]))
    popup = bytearray()
    for left_ref, fill_ref, end_ref in theme["popup"]:
        left = frame(left_ref, 18, 26, 3)
        middle = frame(fill_ref, 8, 26, 3)
        end = frame(end_ref, 48, 26, 5)
        for y in range(26):
            popup.extend(row(left, 18, y)[:9 * 4])
            popup.extend((row(middle, 8, y) * 10)[:(110 - 9 - 24) * 4])
            popup.extend(row(end, 48, y)[24 * 4:])
    (destination / "popup.rgba").write_bytes(popup)
    pressed = frame(theme["popup-inactive-pressed"], 48, 26, 5)
    (destination / "popup-inactive-pressed.rgba").write_bytes(b"".join(
        row(pressed, 48, y)[24 * 4:] for y in range(26)))
    (destination / "slider.rgba").write_bytes(slider_artwork(extras, theme["slider"]))
    (destination / "window-frame.rgba").write_bytes(window_artwork(frame, theme["window-title"], theme["window-controls"]))
    gradient, texture = theme["window-metal"]
    # Tiger's indexed texture also includes a premultiplied RGBA plane.
    (destination / "window-metal.rgba").write_bytes(
        frame(gradient, 512, 1, 1) + frame(texture, 128, 128, 1, 8, 2002))
    (destination / "window-metal-frame.rgba").write_bytes(b"".join(
        frame(ref, 11, 11, count, (2, 8), palette)
        for ref, (count, palette) in zip(theme["window-metal-frame"], [(16, 2004)] * 8 + [(8, 2002)] * 4)
    ))
    (destination / "tabs.rgba").write_bytes(tab_artwork(frame, theme["tabs"]))
    (destination / "menu-bar.rgba").write_bytes(menu_bar_artwork(plane, theme["menu-bar"]))
    for name, w, h, frames in (("arrows", 6, 14, 3), ("menu-mark", 12, 12, 3),
                               ("menu-fill", 8, 8, 1), ("menu-selection", 8, 8, 1),
                               ("menu-arrow", 8, 10, 6), ("menu-divider", 16, 2, 1),
                               ("menu-scroll-up", 12, 12, 3), ("menu-scroll-down", 12, 12, 3)):
        (destination / f"{name}.rgba").write_bytes(plane(theme[name], w, h, frames))
    with tempfile.TemporaryDirectory() as tmp:
        ttf = Path(tmp) / "original.ttf"
        ttf.write_bytes(resource(font, b"sfnt", 8715))
        if graphics:
            subprocess.run([sys.executable, str(Path(__file__).with_name("rasterize-tiger.py")),
                            str(ttf), str(graphics), str(destination)], check=True)
        subprocess.run(["hb-subset", str(ttf), "--text= OKSmallMediumLarge", "--name-legacy",
                        "--name-languages=*", "--name-IDs=*",
                        f"--output-file={destination / 'label.ttf'}"], check=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--linear-slider"]:
        linear_slider_artwork(*(Path(arg) for arg in sys.argv[2:]))
        sys.exit()
    if sys.argv[1:2] == ["--progress"]:
        progress_artwork(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit(0)
    if sys.argv[1:2] == ["--search-field"]:
        search_field_artwork(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit(0)
    if sys.argv[1:2] == ["--regular-stepper"]:
        regular_stepper_artwork(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit()
    if sys.argv[1:2] == ["--regular-pane"]:
        regular_pane_artwork(Path(sys.argv[2]), Path(sys.argv[3]))
        sys.exit()
    if sys.argv[1:2] == ["--ordinary-buttons"]:
        parser = argparse.ArgumentParser(description="Extract the ordinary AppKit push button resources")
        parser.add_argument("iso", type=Path)
        parser.add_argument("output", type=Path)
        args = parser.parse_args(sys.argv[2:])
        ordinary_button_artwork(args.iso, args.output)
        sys.exit()
    artwork = {"--scroller": scroller_artwork, "--radio": radio_artwork}
    if len(sys.argv) > 1 and sys.argv[1] in artwork:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("iso", type=Path)
        parser.add_argument("output", type=Path)
        args = parser.parse_args(sys.argv[2:])
        artwork[sys.argv[1]](args.iso, args.output)
        sys.exit()
    if sys.argv[1:2] == ["--title-font"]:
        parser = argparse.ArgumentParser(description="Extract Tiger's Lucida Grande Bold title font")
        parser.add_argument("iso", type=Path)
        parser.add_argument("output", type=Path)
        parser.add_argument("regular", type=Path, nargs="?")
        args = parser.parse_args(sys.argv[2:])
        font = lucida_grande(args.iso)
        args.output.write_bytes(resource(font, b"sfnt", 17832))
        if args.regular:
            args.regular.write_bytes(resource(font, b"sfnt", 8715))
        sys.exit()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extras", type=Path, help="HIToolbox Resources/Extras2.rsrc")
    parser.add_argument("font", type=Path, help="System/Library/Fonts/LucidaGrande.dfont")
    parser.add_argument("--graphics", type=Path, help="regenerate glyphs and focus rings with Tiger CoreGraphics")
    args = parser.parse_args()
    extract(args.extras.read_bytes(), args.font.read_bytes(),
            Path(__file__).resolve().parents[1] / "src" / "tiger", args.graphics)
