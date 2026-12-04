#!/usr/bin/env python3
"""Compare production Cairo title paths with the shared SVG at every density."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image
from artwork_reference import assert_not_enlarged

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'Packaging/Sources'))
from vector_art import Artwork, DENSITIES, backing_size

CONTROLS_ARTWORK = REPO / 'Libraries/gnustep/nextspace-theme/Resources/ThemeImages/WindowControls.svg'
GLYPHS = ('window_maker_close', 'window_maker_close_edited', 'window_maker_minimize')
# Face, highlight, inner shadow and glyph for the default solid textures.
WINDOW_MAKER_COLORS = {0: (0, 182, 97, 255), 1: (170, 255, 85, 0), 2: (102, 163, 51, 255)}


def border_pixels(density):
    return (density + 119) // 120


def matches_window_maker_bevel(title, density, width, height, highlight, shadow):
    pixels = lambda value: backing_size(value, density)
    right_edge, bottom = pixels(width), pixels(height)
    if title.size != (right_edge, bottom):
        return False
    rim = border_pixels(density)
    x, y = pixels(40), pixels(5)
    bands = [((x, 0, x + 1, rim), 0), ((x, rim, x + 1, 2 * rim), highlight),
             ((x, bottom - 2 * rim, x + 1, bottom - rim), shadow),
             ((x, bottom - rim, x + 1, bottom), 0),
             ((0, y, rim, y + 1), 0), ((rim, y, 2 * rim, y + 1), highlight)]
    for seam in (pixels(height), pixels(width - height + 1), right_edge):
        bands.extend((((seam - 2 * rim, y, seam - rim, y + 1), shadow),
                      ((seam - rim, y, seam, y + 1), 0)))
        if seam != right_edge:
            bands.append(((seam, y, seam + rim, y + 1), highlight))
    for box, gray in bands:
        if title.crop(box).getextrema() != ((gray, gray),) * 3:
            return False
    return True


def matches_minimize_outline(alpha, density):
    bounds = alpha.getbbox()
    if not bounds:
        return False
    left, top, right, bottom = bounds
    side = right - left
    margin_slack = int(density % 120 == 0)
    if (side != bottom - top or abs(side - backing_size(10, density)) > 1 or
            abs(left + right - alpha.width) > margin_slack or
            abs(top + bottom - alpha.height) > margin_slack):
        return False
    rim, caption = border_pixels(density), backing_size(3, density)
    expected = Image.new('L', (side, side), 255)
    expected.paste(0, (rim, caption, side - rim, side - rim))
    return alpha.crop(bounds).tobytes() == expected.tobytes()


def matches_minimize_button(title, density, height, ink, pressed=False):
    rim = border_pixels(density)
    start = rim * (2 + pressed)
    end = start + backing_size(height, density) - 4 * rim
    alpha = title.crop((start, start, end, end)).convert('L').point(lambda v: 255 if v == ink else 0)
    return matches_minimize_outline(alpha, density)


def run(probe, artifacts):
    probe = probe.resolve()
    artifacts.mkdir(parents=True, exist_ok=True)
    art = Artwork(CONTROLS_ARTWORK)
    records = []
    for index, name in enumerate(GLYPHS):
        frames = []
        for density in DENSITIES:
            size = backing_size(12, density)
            expected = art.render(name, size)
            assert expected.getpixel((size // 2, size // 2)) == (0, 0, 0, 255 if index == 0 else 0)
            for x, y in ((0, 0), (1, 3), (783, 5)):
                path = artifacts / f'{name}-{density}-{x}-{y}.png'
                subprocess.run([str(probe), str(index), str(density), str(x), str(y), str(path)], check=True)
                with Image.open(path) as source:
                    actual = source.convert('RGBA')
                assert actual.size == expected.size
                minimize = name == 'window_maker_minimize'
                if minimize:
                    assert matches_minimize_outline(actual.getchannel('A'), density), (name, density, x, y)
                exact = not minimize or density % 120 == 0
                if exact:
                    assert actual.convert('RGBa').tobytes() == expected.convert('RGBa').tobytes(), (name, density, x, y)
                records.append(dict(symbol=name, density=density, origin=[x, y], pixels_exact=exact))
            frames.append(actual)
        assert_not_enlarged(frames, name)
    report = dict(passed=True, cases=records, scope='Window Maker glyph fidelity and equal minimize borders')
    (artifacts / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Title controls: {len(records)} glyph comparisons PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', type=Path, required=True)
    parser.add_argument('--artifacts', type=Path, required=True)
    options = parser.parse_args()
    run(options.probe, options.artifacts)
