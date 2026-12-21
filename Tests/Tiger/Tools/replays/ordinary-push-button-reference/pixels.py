"""Assemble the original premultiplied parts and compare the retained 1× pixels."""

from hashlib import sha256
import json
import sys

from appkit import art
from original import SCRATCH

sys.path.append(str(SCRATCH / "gtk4/pane-allocation/.build/pillow"))
from PIL import Image

LISTS_QA = SCRATCH / "default-button-intel-qa"
CLOSE_QA = SCRATCH / "window-button-states-intel"


def compose_face(extras, output):
    (_, _, width, height), *_ = output["caller"]
    w, h = int(width), int(height)
    assert (w, h) == (width, height)
    result = bytearray(w * h * 4)
    for kind, *args in output["operations"]:
        if kind not in ("image", "tile"):
            continue
        ref, flipped, dst, src, mode, fraction = args
        assert flipped == 1 and mode == 2 and fraction == 1.
        sw, sh, sprite = art(extras, *ref)
        if kind == "image":
            x, bottom = map(int, dst)
            sx, sy, rw, rh = map(int, src)
            y = bottom - rh
            sy = sh - sy - rh
        else:
            x, y, rw, rh = map(int, dst)
            sx, sy = map(int, src)
        if rw <= 0 or rh <= 0:
            continue
        for dy in range(max(0, -y), min(rh, h - y)):
            for dx in range(max(0, -x), min(rw, w - x)):
                at = ((y + dy) * w + x + dx) * 4
                pos = (((sy + dy) % sh) * sw + (sx + dx) % sw) * 4
                result[at:at + 4] = sprite[pos:pos + 4]
    return bytes(result)


def capture(root, receipt_name, still):
    receipt = json.loads((root / "ui" / (receipt_name + ".json")).read_text())
    item, = [c["result"] for c in receipt["commands"] if c["action"] == "still" and c["args"] == [still]]
    frame = root / item["frame"]
    assert sha256(frame.read_bytes()).hexdigest() == item["png_sha256"]
    return frame


def close_image(name):
    receipt_name = "native-close" if name == "discard-prompt" else "cancel-close-sheet"
    receipt = json.loads((CLOSE_QA / "runs" / (receipt_name + ".json")).read_text())
    item, = [r for r in receipt["frames"] if r["frame"] == name]
    png, ppm = [CLOSE_QA / "frames" / f"{name}.{ext}" for ext in ("png", "ppm")]
    assert sha256(png.read_bytes()).hexdigest() == item["png_sha256"]
    assert sha256(ppm.read_bytes()).hexdigest() == item["ppm_sha256"]
    with Image.open(png) as img, Image.open(ppm) as original:
        assert img.mode == original.mode == "RGB" and img.size == original.size == (1024, 768)
        assert img.tobytes() == original.tobytes()
        return img.copy()


def load_rgb(path):
    with Image.open(path) as image:
        assert image.size == (1024, 768) and image.mode == "RGB"
        return image.copy()


def compare(frame, origin, size, face, masks=(), *, paper_x):
    width, height = map(int, size)
    left, top = origin
    crop = frame.crop((left, top, left + width, top + height)).tobytes()
    paper = [frame.getpixel((paper_x, j)) for j in range(top, top + height)]
    result, image = [], bytearray(width * height * 3)
    for i, (r, g, b, alpha) in enumerate(zip(*(face[c::4] for c in range(4)))):
        for c, source in enumerate((r, g, b)):
            image[3 * i + c] = source + (paper[i // width][c] * (255 - alpha)) // 255
    ink = set()
    for x, y, w, h, mask in masks:
        for i, value in enumerate(mask):
            px, py = x + i % w, y + i // w
            if value and 0 <= px < width and 0 <= py < height:
                index = py * width + px
                ink.add(index)
                for c in range(3):
                    image[3 * index + c] = image[3 * index + c] * (255 - value) // 255
    for i in range(width * height):
        error = max(abs(crop[3 * i + c] - image[3 * i + c]) for c in range(3))
        result.append(error)
    opaque = [e for i, e in enumerate(result) if face[4 * i + 3] == 255 and i not in ink]
    text = [result[i] for i in ink]
    painted = [e for i, e in enumerate(result) if face[4 * i + 3] or i in ink]
    return {"origin": origin, "dimensions": [width, height], "face_sha256": sha256(face).hexdigest(),
            "native_crop_sha256": sha256(crop).hexdigest(), "opaque_bezel_pixels": len(opaque),
            "opaque_bezel_max_error": max(opaque), "ink_pixels": len(text), "ink_max_error": max(text, default=None),
            "painted_pixels": len(painted), "painted_max_error": max(painted),
            "painted_pixels_within_2": sum(e <= 2 for e in painted)}, image


def draw_crops(samples):
    """Put each native and replayed cell side by side at native size."""
    width = max(expected.width for _, expected in samples)
    height = sum(expected.height for _, expected in samples)
    image = Image.new("RGB", (2 * width + 8, height + 8), (225, 230, 237))
    y = 0
    for native, expected in samples:
        image.paste(native, (0, y))
        image.paste(expected, (width + 8, y))
        y += expected.height + 8
    return image
