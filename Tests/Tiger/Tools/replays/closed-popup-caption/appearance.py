"""Decode the two stock regular controls from the pinned Appearance archive."""

from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "popup-choice-intel-reference"
NIB_SHA = "da34432803521a07b77a8d35d2f2c6308dc81950776e12852d48a87fa5a8579f"


def read():
    ref = runpy.run_path(str(REFERENCE / "verify.py"))
    with ref["ISO"].open("rb") as source:
        dvd = ref["TigerDVD"](source)
        nib = dict(ref["read_essentials"](dvd, {"objects.nib"}))["objects.nib"]
    assert sha256(nib).hexdigest() == NIB_SHA
    documents = ref["source_archive"](nib)
    import typedstream
    registered = typedstream.archived_classes_by_name.copy()
    typedstream.archived_classes_by_name.clear()
    try:
        root = typedstream.unarchive_from_data(nib)
    finally:
        typedstream.archived_classes_by_name.update(registered)
    objects = {e.values[1]: e.values[0] for e in root.contents if e.encodings == [b"@", b"i"]}
    return {"nib_sha256": NIB_SHA, "documents": documents,
            "fixtures": [control(objects[i], ref) for i in (390, 473)]}


def control(button, ref):
    group, string = ref["group"], ref["nsstring"]
    cell = group(button, b"icc@")[-1]
    assert button.clazz.name == b"NSPopUpButton" and cell.clazz.name == b"NSPopUpButtonCell"
    versions = {}
    cls = cell.clazz
    while cls:
        versions[cls.name.decode()] = cls.version
        cls = cls.superclass
    popup_flags, menu, index = group(cell, b"i@i")
    flags = [value & 0xffffffff for value in group(cell, b"ii")]
    assert (flags, popup_flags, index) == ([0x8441fe00, 0x08000000], 0x3d000000, 0)
    nil_title, font, formatter, represented = group(cell, b"@@@@")
    assert nil_title is formatter is represented is None
    assert ref["font_name_and_size"](font) == ["LucidaGrande", 13.]
    font_coder_flags = tuple(g.values[0] for g in font.contents if g.encodings == [b"c"])
    assert font.clazz.version == 21 and font_coder_flags == (0, 1, 0, 4)
    *button_words, key, alternate, sound, key_font, background = group(cell, b"ssii@@@@@")
    assert ref["font_name_and_size"](key_font) == ["LucidaGrande", 13.]
    assert string(key) == string(alternate) == "" and sound is background is None
    assert group(cell, b"i:") == [0, None]
    archived_cell_item, second = group(cell, b"@@")
    assert second is None
    menu_items = group(menu, b"i@@@")[2]
    rows = []
    for item in menu_items.contents:
        if item.encodings != [b"@"]:
            continue
        fields = group(item.values[0], b"i@@IIi@@@@:i@")
        assert fields[0] == 0 and fields[3] == 1048576 and string(fields[2]) == ""
        assert fields[6] is fields[8] is fields[12] is None
        assert fields[5] == (1 if not rows else 0)
        if not rows:
            assert item.values[0] is archived_cell_item
        for image, name in ((fields[7], "NSMenuCheckmark"), (fields[9], "NSMenuMixedState")):
            assert image.clazz.name == b"NSCustomResource"
            assert [string(value) for value in group(image, b"@@")] == ["NSImage", name]
        rows.append(string(fields[1]))
    return {"bounds": ref["frame"](button), "flags": flags, "popup_flags": popup_flags,
            "button_words": button_words, "versions": versions, "index": index, "rows": rows,
            "font": {"NSSize": 13, "NSfFlags": font_coder_flags[-1], "archive_flags": font_coder_flags}}


if __name__ == "__main__":
    print(json.dumps(read()))
