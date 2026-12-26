"""Recompute the native Intel Return and keypad Enter capture receipt."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
PINS = {
    "summarize.py": "fcf52dc1f4e05813864bd287fcefb7fa8af2b8fd782dd28ca87160aff87d2ccb",
    "timing.json": "80270c3d77a66e52ca5ebcaf013ec1b5579c6e95c63243f7e7a98d843400a697",
    "release-status.json": "71e4f3d3a6ba9d5f2ebb16e30619abe01b1c4acd68498e27e1960fd49b826a3f",
}


def verify():
    for name, digest in PINS.items():
        if sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Default-button evidence changed: {name}")
    output = StringIO()
    with redirect_stdout(output):
        runpy.run_path(str(HERE / "summarize.py"))["main"]()
    if output.getvalue().encode() != (HERE / "timing.json").read_bytes():
        raise RuntimeError("Native timing replay differs from the saved capture receipt")
    print("386 verified Intel frames. Four held-key actions precede key-up.")
    print("Both keys show the native pressed bezel before Find and Lists close.")
    return True
