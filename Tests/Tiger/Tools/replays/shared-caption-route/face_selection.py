"""Replay AppKit's original font matching with the DVD's fallback dictionary."""

from bisect import bisect_left
from hashlib import sha256
import plistlib
import struct

from inputs import artwork, extract_package, font_tables
from machine import word
from trace import DVD, TigerDVD

HAN = "取消保存"
ARABIC = "العربية"
CASCADE_PATH = "Frameworks/AppKit.framework/Versions/C/Resources/NSFontFallbacks.plist"
METHOD = "-[NSFont bestMatchingFontForCharacters:length:attributes:actualCoveredLength:]"

FONTS = (
    ("LucidaGrande", "LucidaGrande.dfont", 8715,
     "4ecb7f96b59ee2a19a5a97b403f93323c67f126ec040ecea07fa632775ebb760"),
    ("HiraKakuPro-W3", "ヒラギノ角ゴ Pro W3.otf", None,
     "0a3595c8c5046c21f0210dcc58f25405a3421798cf75d7a422ad7c515bf3f0a7"),
    ("LiHeiPro", "儷黑 Pro.ttf", None,
     "8f09ecb204be5846ce55f70dd119cb151008c89db2aa62036d30b937d92c4059"),
    ("STXihei", "华文细黑.ttf", None,
     "f20bfae23f986227c2f6e0c199d2ce2ea2dcbd7676d762be7fa8e2b4735e3a6b"),
    ("AppleGothic", "AppleGothic.dfont", 17410,
     "25efc2f642e599fa3da5bb1c1b2e511231c337ecc23463cd4d9b04d7e4ba95ae"),
)

CASES = (
    ((), HAN, None, "HiraKakuPro-W3"),
    (("ja",), HAN, None, "HiraKakuPro-W3"),
    (("zh-Hant", "ja"), HAN, None, "LiHeiPro"),
    (("zh-Hans", "ja"), HAN, None, "STXihei"),
    (("zh_TW",), HAN, None, "LiHeiPro"),
    (("zh-TW",), HAN, None, "STXihei"),
    (("ko",), HAN, None, "AppleGothic"),
    (("zh-Hans",), ARABIC, None, "GeezaPro"),
    (("ja",), HAN, "LiHeiPro", "LiHeiPro"),
)


def includes(table, code):
    cmap_format = struct.unpack_from(">H", table)[0]
    if cmap_format == 12:
        count = struct.unpack_from(">I", table, 12)[0]
        return any(start <= code <= stop and (index or code != start) for start, stop, index in
                   struct.iter_unpack(">3I", table[16:16 + 12 * count]))
    assert cmap_format == 4 and code <= 0xffff
    count = struct.unpack_from(">H", table, 6)[0] // 2
    ends = struct.unpack_from(f">{count}H", table, 14)
    index = bisect_left(ends, code)
    if index == count:
        return False
    start = struct.unpack_from(">H", table, 16 + 2 * (count + index))[0]
    if code < start:
        return False
    delta = struct.unpack_from(">h", table, 16 + 2 * (2 * count + index))[0]
    position = 16 + 2 * (3 * count + index)
    offset = struct.unpack_from(">H", table, position)[0]
    if not offset:
        return bool((code + delta) & 0xffff)
    glyph = struct.unpack_from(">H", table, position + offset + 2 * (code - start))[0]
    return bool(glyph and (glyph + delta) & 0xffff)


def dvd_fonts(dvd):
    for name, path, sfnt, expected in FONTS:
        font = dvd.file("Fonts/" + path)
        if sfnt is not None:
            font = artwork["resource"](font, b"sfnt", sfnt)
        assert sha256(font).hexdigest() == expected, name
        yield name, font


def font_coverage(dvd):
    for name, font in dvd_fonts(dvd):
        yield name, covered_characters(font)
    path = "System/Library/Fonts/Geeza Pro.ttf"
    (_, geeza), = extract_package(dvd, "Essentials", (path,))
    assert sha256(geeza).hexdigest() == "cc1ae045f684e35afec9e72aa803736447c66138735d842cc08baaac0067200b"
    yield "GeezaPro", covered_characters(geeza)


def covered_characters(font):
    cmap = font_tables(font)[b"cmap"]
    count = struct.unpack_from(">H", cmap, 2)[0]
    tables = [cmap[offset:] for platform, encoding, offset in struct.iter_unpack(">2HI", cmap[4:4 + 8 * count])
              if platform == 0 or (platform, encoding) in ((3, 1), (3, 10))]
    assert tables
    sample = set(HAN + ARABIC)
    coverage = {char for char in sample if includes(tables[0], ord(char))}
    for table in tables[1:]:
        assert {char for char in sample if includes(table, ord(char))} == coverage
    return coverage


def verify_face_selection(native, set_preferences):
    with DVD.open("rb") as disk:
        dvd = TigerDVD(disk)
        resource = dvd.file(CASCADE_PATH)
        original_coverage = dict(font_coverage(dvd))
    assert sha256(resource).hexdigest() == "52d9fd60489474ddb98c298c9f532b901c98bf236a279adaad021c72a17b1759"
    dictionaries, arrays, charsets = {}, {}, {}

    def dictionary(items=()):
        value = native.obj("CFDictionary")
        dictionaries[value] = dict(items)
        return value

    def array(items=()):
        value = native.obj("CFArray")
        arrays[value] = list(items)
        return value

    def charset(text):
        value = native.obj("CFCharacterSet")
        charsets[value] = set(map(ord, text))
        return value

    def plist_value(value):
        if isinstance(value, dict):
            return dictionary((key, plist_value(child)) for key, child in value.items())
        if isinstance(value, list):
            return array(plist_value(child) for child in value)
        return native.string(value)

    plist = plist_value(plistlib.loads(resource))
    bundle = native.obj("NSBundle")
    path = native.string("/System/Library/" + CASCADE_PATH)
    requested = []
    face_info, descriptors, coverage, names = {}, {}, {}, {}
    for name, chars in original_coverage.items():
        info = native.obj("__NSFontTypefaceInfo")
        descriptor = native.obj("CTFontDescriptor")
        face_info[name] = info
        descriptors[info] = descriptor
        coverage[descriptor] = charset(chars)
        names[descriptor] = name

    def resource_path(_, name, extension):
        assert native.string_value(name) == "NSFontFallbacks" and native.string_value(extension) == "plist"
        requested.append(native.string_value(path))
        return path

    def read_plist(_, resource_path):
        assert resource_path == path
        return plist

    def font_with_descriptor(_, descriptor, size):
        assert size == word(13.)
        return descriptor

    def dictionary_set(value, key, item):
        dictionaries[value][native.string_value(key)] = item

    def append(value, item):
        arrays[value].append(item)

    charset_key = native.u32(native.u32(0xa210a846))
    cascade_key = native.u32(native.u32(0xa210a836))

    def descriptor_value(descriptor, key):
        if key == charset_key:
            return coverage[descriptor]
        assert key == cascade_key
        return 0

    style = native.string("sans-serif")
    covered = charset(HAN + ARABIC)
    font = native.obj("NSFont")
    instance = native.obj("__NSSharedFontInstanceInfo")
    native.write(font + 0x11, "B", 0x20)
    native.write(font + 0x14, "I", instance)
    native.write(instance + 4, "2I", face_info["LucidaGrande"], native.obj("CTFont"))
    primary = descriptors[face_info["LucidaGrande"]]
    user_cascade = 0

    native.hook("__NSKitBundle", lambda *_: native.ret(bundle))
    native.handlers.update({
        ("-", "NSBundle", "pathForResource:ofType:"): (2, resource_path),
        ("+", "NSDictionary", "dictionaryWithContentsOfFile:"): (1, read_plist),
        ("-", "__NSFontTypefaceInfo", "_fontFallbackType"): (0, lambda _: style),
        ("+", "__NSFontTypefaceInfo", "typefaceInfoForPostscriptName:"):
            (1, lambda _, name: face_info.get(native.string_value(name), 0)),
        ("-", "__NSFontTypefaceInfo", "normalizedFontDescriptor"): (0, lambda info: descriptors[info]),
        ("+", "NSFont", "coveredCharacterCache"): (0, lambda _: covered),
        ("-", "NSFont", "fontDescriptor"): (0, lambda _: primary),
        ("-", "CTFontDescriptor", "symbolicTraits"): (0, lambda _: 0),
        ("-", "NSFont", "pointSize"): (0, lambda _: 13.),
        ("+", "NSFont", "fontWithDescriptor:size:"): (2, font_with_descriptor),
    })
    native.functions.update({
        "_CTFontCopyUserCascadeList": (1, lambda _: user_cascade),
        "_CFDictionaryGetValue": (2, lambda value, key: dictionaries[value].get(native.string_value(key), 0)),
        "_CFDictionarySetValue": (3, dictionary_set),
        "_CFDictionaryCreateMutable": (4, lambda *_: dictionary()),
        "_CFArrayCreateMutable": (3, lambda *_: array()),
        "_CFArrayAppendValue": (2, append),
        "_CFArrayGetTypeID": (0, lambda: 1),
        "_CFGetTypeID": (1, lambda value: 1 if value in arrays else 2),
        "_CFArrayGetCount": (1, lambda value: len(arrays[value])),
        "_CFArrayGetValueAtIndex": (2, lambda value, index: arrays[value][index]),
        "_CTFontDescriptorCopyAttribute": (2, descriptor_value),
        "_CFCharacterSetIsLongCharacterMember": (2, lambda value, point: int(point in charsets[value])),
        "__CFPropertyListCopyShared": (3, lambda *_: 0),
        "__CFPropertyListShare": (3, lambda *_: 0),
        "_CFRetain": (1, lambda value: value),
        "_CFRelease": (1, lambda _: None),
    })
    for languages, text, override, expected in CASES:
        set_preferences(languages)
        user_cascade = array((descriptors[face_info[override]],)) if override else 0
        utf16 = text.encode("utf-16le")
        source = native.reserve(len(utf16))
        native.cpu.mem_write(source, utf16)
        found, _ = native.call(METHOD, font, native.u32(0xa209d6e0), source, len(utf16) // 2, 0, 0)
        assert names.get(found) == expected, (languages, text, names.get(found), expected)
    assert requested == [native.string_value(path)]
    print(f"Verified {len(CASES)} original AppKit face selections using the DVD's fallback dictionary.")
