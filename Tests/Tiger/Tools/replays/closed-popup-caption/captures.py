"""Read the frozen 8H1619 Documents caption regions and QMP receipts."""

from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parent
REFERENCE = SCRATCH / "popup-choice-intel-reference"
sys.path.insert(0, str(SCRATCH / "gtk4/pane-allocation/.build/pillow"))
from PIL import Image, ImageChops

CELL = (443, 424, 537, 450)
CAPTION = (453, 428, 511, 445)
FOCUS = (442, 421, 538, 452)
HELD_MENU = (433, 385, 527, 526)
SMOOTHING_CELL = (445, 502, 705, 528)
SMOOTHING_CAPTION = (455, 506, 679, 523)
SMOOTHING_TITLE = "Automatic - best for main display"
CASES = (
    ("rest-10", "10", "active"),
    ("rest-15", "15", "active"),
    ("rest-20", "20", "active"),
    ("storage-20-and-full-keyboard", "20", "inactive"),
    ("documents-focused-20", "20", "focused"),
    ("space-escape-focus-20", "20", "focus-after-escape"),
    ("held-open-10", "10", "covered"),
)


def digest(data):
    return sha256(data).hexdigest()


def read_frame(name):
    with Image.open(REFERENCE / "frames" / f"{name}.png") as image:
        assert (image.mode, image.size) == ("RGB", (1024, 768))
        return image.copy()


def receipts():
    result = {}
    for path in sorted((REFERENCE / "runs").glob("*.json")):
        run = json.loads(path.read_text())
        items = run.get("samples")
        if items is None:
            items = [step["result"] for step in run["actions"] if step["action"] == "shot"]
        for item in items:
            name = Path(item["frame"]).stem
            start, end = item["qmp_ns"]
            assert 0 < start <= end
            entry = [item["png_sha256"], item["ppm_sha256"]]
            assert result.setdefault(name, entry) == entry
    return result


def capture_report():
    captured = receipts()
    base = read_frame("rest-20")
    images = {}
    for name, title, state in CASES:
        image = read_frame(name)
        png = (REFERENCE / "frames" / f"{name}.png").read_bytes()
        ppm = b"P6\n1024 768\n255\n" + image.tobytes()
        assert [digest(png), digest(ppm)] == captured[name], name
        crop = image.crop(CAPTION)
        images[name] = {"title": title, "state": state, "png_sha256": digest(png),
                        "ppm_sha256": digest(ppm), "cell_sha256": digest(image.crop(CELL).tobytes()),
                        "caption_sha256": digest(crop.tobytes())}
        if state in ("inactive", "focused", "focus-after-escape"):
            assert crop.tobytes() == base.crop(CAPTION).tobytes(), name
            roi = ImageChops.difference(image.crop(FOCUS), base.crop(FOCUS))
            bounds = roi.getbbox()
            assert bounds
            images[name]["changed_bounds"] = [edge + FOCUS[i % 2] for i, edge in enumerate(bounds)]
            images[name]["changed_pixels"] = sum(bool(r or g or b) for r, g, b in roi.getdata())
    assert (HELD_MENU[0] <= CAPTION[0] < CAPTION[2] <= HELD_MENU[2] and
            HELD_MENU[1] <= CAPTION[1] < CAPTION[3] <= HELD_MENU[3])
    smoothing = {}
    for name in ("rest-20", "storage-20-and-full-keyboard"):
        image = read_frame(name)
        smoothing[name] = {"cell_sha256": digest(image.crop(SMOOTHING_CELL).tobytes()),
                           "caption_sha256": digest(image.crop(SMOOTHING_CAPTION).tobytes())}
    assert len({frame["caption_sha256"] for frame in smoothing.values()}) == 1
    return {"cell_xyxy": list(CELL), "caption_xyxy": list(CAPTION), "focus_audit_xyxy": list(FOCUS),
            "held_menu_xyxy": list(HELD_MENU), "frames": images,
            "smoothing": {"title": SMOOTHING_TITLE, "cell_xyxy": list(SMOOTHING_CELL),
                          "caption_xyxy": list(SMOOTHING_CAPTION), "frames": smoothing}}
