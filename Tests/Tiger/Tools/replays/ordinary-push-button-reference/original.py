"""Read the two stock Cocoa button callers from the 8H1619 DVD."""

from functools import cache
from hashlib import sha256
from pathlib import Path
import plistlib
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parent
ROOT = SCRATCH.parent
sys.path.insert(0, str(SCRATCH / "checkbox-draw-trace"))
from appkit import DVD, TigerDVD, dvd_inputs

RESOURCES = "Frameworks/AppKit.framework/Versions/C/Resources/English.lproj/"
FILES = {
    "alert": ("NSAlertPanel.nib/keyedobjects.nib",
              "424316280b7289cf33a8a7646f8cd2362925421165933997af6214b3ff819634"),
    "lists": ("NSTextRulerOptions.nib/objects.nib",
              "da7c3b5a6f81c797b5e7837da82f3bd10bd130844e29928aeec9792a1c1cf4e0"),
}
PARSER = SCRATCH / "popup-choice/intel-log-reference/pytypedstream-0.1.0-py3-none-any.whl"
PARSER_SHA = "499920d4cb8bec8fd9d9cdd4c6312765eb418c398c10371ab1c9c0051104d278"
TEXTEDIT = "Applications/TextEdit.app/Contents/"


def english_strings(raw):
    return {key.replace("\\\\", "\\"): value for key, value in
            re.findall(r'^"([^"]+)"\s*=\s*"([^"]*)";', raw.decode("utf-16"), re.M)}


@cache
def textedit_inputs():
    names = ("MacOS/TextEdit", "Info.plist", "Resources/English.lproj/Localizable.strings")
    paths = [TEXTEDIT + name for name in names]
    # Reuse the appearance verifier's filtered Essentials reader.
    sys.path.insert(0, str(SCRATCH / "appearance-tint-trace"))
    try:
        recipe = runpy.run_path(str(SCRATCH / "appearance-tint-trace/inputs.py"))
    finally:
        sys.path.pop(0)
    recipe["ESSENTIALS_FILES"].update(zip(paths, paths))
    with DVD.open("rb") as stream:
        dvd = TigerDVD(stream)
        files = dict(recipe["read_essentials"](dvd, paths))
        common = english_strings(dvd.file(RESOURCES + "Common.strings"))
    binary, info, strings = (files[path] for path in paths)
    info = plistlib.loads(info)
    assert (info["CFBundleIdentifier"], info["CFBundleVersion"], info["CFBundleShortVersionString"]) == (
        "com.apple.TextEdit", "220", "1.4")
    assert binary == (SCRATCH / "popup-viewport-intel/TextEdit").read_bytes()
    return binary, english_strings(strings), common


def digest(data):
    return sha256(data).hexdigest()


@cache
def archives():
    with DVD.open("rb") as stream:
        dvd = TigerDVD(stream)
        result = {name: dvd.file(RESOURCES + file) for name, (file, _) in FILES.items()}
    for name, data in result.items():
        assert digest(data) == FILES[name][1], name
    return result


def alert_cells():
    archive = plistlib.loads(archives()["alert"])
    objects = archive["$objects"]

    def get(value):
        return objects[value.data] if isinstance(value, plistlib.UID) else value

    def decode(value):
        value = get(value)
        if not isinstance(value, dict):
            return value
        name = get(value["$class"])["$classname"]
        if name in ("NSString", "NSMutableString"):
            return get(value["NS.string"])
        assert name == "NSFont", (name, value)
        return {"class": name, **{k: get(v) for k, v in value.items() if k != "$class"}}

    assert archive["$archiver"] == "NSKeyedArchiver"
    assert decode(objects[2]["NSClassName"]) == "NSAlert"
    assert get(objects[48]["NSWindowClass"]) == "NSPanel"
    result = {}
    for button_id, cell_id, outlet_id, action_id in ((11, 14, 10, 40), (28, 30, 27, 43),
                                                    (34, 36, 33, 45)):
        button, cell, outlet, action = (objects[i] for i in (button_id, cell_id, outlet_id, action_id))
        assert get(button["NSCell"]) is cell and get(cell["NSControlView"]) is button
        assert get(button["$class"])["$classname"] == "NSButton"
        assert get(cell["$class"])["$classname"] == "NSButtonCell" and button["NSEnabled"]
        assert get(outlet["NSSource"]) is objects[2] and get(outlet["NSDestination"]) is button
        assert get(action["NSSource"]) is button and get(action["NSDestination"]) is objects[2]
        fields = {k: decode(v) for k, v in cell.items() if k not in ("$class", "NSControlView")}
        assert fields["NSAlternateImage"]["class"] == "NSFont"
        title = fields["NSContents"]
        result[title] = {"view_id": button_id, "cell_id": cell_id, "fields": fields,
                         "outlet": decode(outlet["NSLabel"]), "action": decode(action["NSLabel"]),
                         "frame": tuple(map(float, re.findall(r"[-\d.]+", decode(button["NSFrame"]))))}
    assert [(k, r["outlet"], r["action"], r["fields"]["NSKeyEquivalent"]) for k, r in result.items()] == [
        ("Cancel", "_third", "buttonPressed:", ""), ("No", "_second", "buttonPressed:", ""),
        ("Yes", "_first", "buttonPressed:", "\r")]
    return result


def lists_cells():
    assert digest(PARSER.read_bytes()) == PARSER_SHA
    sys.path.insert(0, str(PARSER))
    try:
        import typedstream
    finally:
        sys.path.pop(0)
    registry = typedstream.archived_classes_by_name
    saved = registry.copy()
    registry.clear()
    try:
        root = typedstream.unarchive_from_data(archives()["lists"])
    finally:
        registry.update(saved)
    objects = {g.values[1]: g.values[0] for g in root.contents if g.encodings == [b"@", b"i"]}

    def values(obj, types):
        group, = [g.values for g in obj.contents if b"".join(g.encodings) == types]
        return group

    def string(obj):
        return obj.contents[0].values[0].decode("ascii")

    owner, panel, name = values(objects[263], b"@@@")
    assert owner is objects[1] and panel is objects[214] and string(name) == "listPanel"
    assert string(values(owner, b"@@")[0]) == "NSTextRulerOptions"
    window = values(panel, b"iiffffi@@@@@c")
    assert (window[0], window[4:6], string(window[8]), window[10] is objects[205]) == (
        1, [220., 119.], "NSPanel", True)
    result = {}
    for button_id, connection_id in ((213, 269), (208, 270)):
        button = objects[button_id]
        source, target, action = values(objects[connection_id], b"@@@")
        assert source is button and target is owner and button.clazz.name == b"NSButton"
        frame = values(button, b"@@@@ffffffff")
        assert frame[-4:] == [0., 0., 68., 28.]
        tag, enabled, ignores_mouse, cell = values(button, b"icc@")
        assert (tag, enabled, ignores_mouse) == (0, 1, 0)
        versions, cls = {}, cell.clazz
        while cls:
            versions[cls.name.decode()] = cls.version
            cls = cls.superclass
        assert versions == {"NSButtonCell": 63, "NSActionCell": 17, "NSCell": 65, "NSObject": 0}

        def decode(item):
            if item is button:
                return "view", None
            if not hasattr(item, "clazz"):
                return item
            if item.clazz.name in (b"NSString", b"NSMutableString"):
                return "string", string(item)
            assert item.clazz.name == b"NSFont"
            length, raw_name, points, *flags = [g.values[0] for g in item.contents]
            data = bytes(raw_name.elements)
            assert len(data) == length
            return "font", {"class": "NSFont", "NSName": data[8:].decode("utf-16").rstrip("\0"),
                            "NSSize": points, "NSfFlags": flags[-1]}

        records = [(b"".join(g.encodings).decode(), tuple(map(decode, g.values))) for g in cell.contents]
        title = records[1][1][0][1]
        result[title] = {"view_id": button_id, "action": string(action), "frame": tuple(frame[4:8]),
                         "versions": versions, "records": records,
                         "font": records[1][1][1][1], "key": records[-1][1][5][1]}
    assert [(k, r["action"], r["key"]) for k, r in result.items()] == [
        ("Cancel", "cancelSheet:", ""), ("OK", "confirmSheet:", "\r")]
    return result
