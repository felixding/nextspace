"""Read-only Intel AppKit caption investigation using the existing popup fixture."""

import os
from hashlib import sha256
from math import ceil, exp
from pathlib import Path
import plistlib
import struct
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
os.environ.setdefault("LIBUNICORN_PATH", str(EVIDENCE / "scroller-trace"))
sys.path[:0] = [str(EVIDENCE / name) for name in
                ("closed-popup-caption", "pane-caption-proof", "shared-caption-route")]

from face_selection import CASCADE_PATH
from reference import Popup, source_inputs
from font_sources import fallback_faces
from machine import f32, word
from unicorn import UC_HOOK_CODE
from trace import DVD, TigerDVD, INPUTS, parse_image
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESP


TYPES = ("NSSingleLineTypesetter", "NSATSTypesetter", "NSTypesetter")
ATTRIBUTED = "_NSCachedAttributedString"
ATTRIBUTED_KIT = "NSMutableAttributedString"
GUTS = "_NSATSTypesetterGuts"
FRAGMENT = "NSATSLineFragment"
CONTEXT = "NSLineFragmentRenderingContext"
STORAGE = "NSATSGlyphStorage"
GENERATOR = "NSConcreteGlyphGenerator"
SEGMENT = "__NSATSStringSegment"
DRAW_STORAGE = "NSStringDrawingTextStorage"
DRAW_CENTERED = "-[NSAttributedString(NSStringDrawingExtension) _drawCenteredVerticallyInRect:scrollable:]"
ATTRIBUTED_BOUNDS = "-[NSAttributedString(NSExtendedStringDrawing) boundingRectWithSize:options:]"
ATTRIBUTED_SIZE = "-[NSAttributedString(NSStringDrawingExtension) _sizeWithSize:]"
LAYOUT_BINARIES = {
    "CoreFoundation": ("Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation",
                       "3da63306e0d1f550fcedd5d2290a10a8b6b749aeaa9aaec3c51f45649989fa0a"),
    "CoreText": (INPUTS["CoreText"], "4674ea788407f1e1f52e65b341d3c32207c7dedb118a65ae7c55317dd2da7d37"),
}
UNICODE_RESOURCE_DIGESTS = {
    "CFUniCharPropertyDatabase.data": "221e00018d19ad6212598b6cc6fcd9f5d8d8d90a945a54d09d56a99c73516ed2",
    "CFCharacterSetBitmaps.bitmap": "4a1e8e5c97eeddb57b41a687448ffddfe78b241ffc127b49a758fe72ad6620a5",
}


class ReachedContainerLayout(Exception):
    pass


class General(Popup):
    def __init__(self, binaries, fixture, unicode_resources):
        super().__init__(binaries, fixture)
        self.unicode_resources = {}
        cf = self.images["CoreFoundation"]
        for name, content in unicode_resources.items():
            addr = self.reserve(len(content))
            self.cpu.mem_write(addr, content)
            self.unicode_resources[name] = addr
        self.cpu.hook_add(UC_HOOK_CODE, self.unicode_file, begin=cf.symbols["___CFUniCharLoadFile"],
                          end=cf.symbols["___CFUniCharLoadFile"])
        self.cpu.hook_add(UC_HOOK_CODE, self.cf_alloc, begin=cf.symbols["_CFAllocatorAllocate"],
                          end=cf.symbols["_CFAllocatorAllocate"])
        for name, read in (("_CFStringGetLength", lambda obj: self.string_info(obj)[1]),
                           ("_CFStringGetCharactersPtr", lambda obj: self.string_info(obj)[0])):
            address = cf.symbols[name]
            self.cpu.hook_add(UC_HOOK_CODE, lambda *_, read=read: self.ret(read(*self.args(1))),
                              begin=address, end=address)

    def unicode_file(self, cpu, *_):
        name = self.cstring(cpu.reg_read(UC_X86_REG_EAX))
        self.write(cpu.reg_read(UC_X86_REG_EDX), "I", self.unicode_resources[name])
        self.ret(1)

    def cf_alloc(self, *_):
        _, length, _ = self.args(3)
        self.ret(self.reserve(length))

    def unmapped(self, cpu, access, address, size, value, user):
        frame = cpu.reg_read(UC_X86_REG_EBP)
        while self.heap < frame < self.stack:
            frame, caller = self.read(frame, "2I")
            self.events.append(("frame", hex(caller)))
        return super().unmapped(cpu, access, address, size, value, user)

    def import_hook(self, cpu, pc, size, context):
        symbol = self.imports.get(pc, "")
        if symbol in ("_CFUniCharGetBitmapPtrForPlane", "_CFUniCharGetUnicodePropertyDataForPlane"):
            cpu.reg_write(UC_X86_REG_EIP, self.images["CoreFoundation"].symbols[symbol])
            return
        if symbol == "_CFStringGetRangeOfCharacterClusterAtIndex":
            self.enter_cluster(*self.args(3))
            return
        if symbol.startswith(("_CTGlyphStorage", "_CTRun", "_CTLine", "_CTTypesetter")):
            cpu.reg_write(UC_X86_REG_EIP, self.images["CoreText"].symbols[symbol])
            return
        return super().import_hook(cpu, pc, size, context)

    def bind_general(self, fallbacks, fallback_rules, locales):
        add, fixed, native = self.method, self.fixed, self.register
        self.layouts = {}
        self.attributed_dictionaries = {}
        self.typesetter = self.obj(TYPES[0], 0x200)
        self.typesetter_aux = self.reserve(0x400)
        self.guts = self.obj(GUTS, 0x200)
        self.guts_aux = self.typesetter_aux
        self.generator = self.obj(GENERATOR, 0x200)
        self.ctfont = self.reserve()
        self.tfont = self.reserve(0x200)
        self.write(self.ctfont + 0x10, "I", self.tfont)
        self.write(self.tfont + 4, "d", self.face.size)
        # TFont::GetScaleFactor divides the point size by the strike's units per em.
        self.write(self.tfont + 0x18, "3fI", self.face.ascent, -self.face.descent, self.face.leading, self.face.em)
        self.font_slots = {self.font: (self.face, self.cgfont, self.ctfont, "LucidaGrande")}
        self.platform_slots = {self.cgfont: self.face, self.ctfont: self.face}
        self.strike_faces = {self.u32(self.cgfont + 0x38): self.face}
        self.ct_graphics = {self.cgfont: self.cgfont, self.ctfont: self.cgfont}
        self.paint = {"font": "LucidaGrande"}
        self.tfont_slots = {self.tfont: self.face}
        self.font_descriptors = {}
        self.fonts_by_name = {}
        self.typeface_descriptors = {self.typeface: self.obj("NSFontDescriptor")}
        self.typeface_advances = {self.typeface: self.reserve(4 * self.face.count)}
        self.cxx_guards = set()
        self.dictionaries = {}
        self.dictionary_keys = set()
        self.sets = {}
        self.sfnt_data = {}
        self.sfnt_tables = {}
        self.events = []
        self.write(self.guts + 0x14, "I", self.guts_aux)
        self.write(self.typesetter + 4, "I", self.typesetter_aux)
        self.write(self.typesetter_aux, "I", self.typesetter + 0xc)
        self.write(self.typesetter_aux + 0x70, "3B", 0x32, 0x80, 0)
        self.write(self.typesetter + 0x60, "I", self.guts)
        self.write(self.commpage + 0x80, "I", 0x20746168)
        self.attributed = self.obj(ATTRIBUTED, 0x200)
        self.font_manager = self.obj("NSFontManager")
        self.default_font = self.obj("NSFont")
        self.coverage_cache = self.obj("NSCharacterSet")
        self.add_container_methods()
        self.scope_fonts = tuple(fallbacks.values())
        self.descriptor_coverage = self.string("CTFontCharacterSetAttribute")
        coverage_slot = self.reserve(4)
        self.write(coverage_slot, "I", self.descriptor_coverage)
        self.global_pointer("_kCTFontCharacterSetAttribute", coverage_slot)
        for name, face in fallbacks.items():
            self.install_face(name, face)
        self.fallback_rules = self.property_value(fallback_rules)

        for cls in (ATTRIBUTED, FRAGMENT, CONTEXT, STORAGE, SEGMENT):
            add(cls, "allocWithZone:", 1, lambda _cls, _zone, cls=cls: self.obj(cls, 0x200), "+")
        add(ATTRIBUTED, "initWithString:attributes:", 2, self.init_attributed)
        add(ATTRIBUTED, "initWithAttributedString:", 1, self.copy_attributed)
        add(SEGMENT, "initWithOriginalString:range:", 3, self.init_segment)
        add(SEGMENT, "_setOriginalString:range:", 3, self.init_segment)
        add(ATTRIBUTED, "length", 0, lambda obj: self.string_info(self.layouts[obj])[1])
        add(ATTRIBUTED, "string", 0, lambda obj: self.layouts[obj])
        fixed(ATTRIBUTED, "copyCachedInstance", 0, "-")
        fixed(ATTRIBUTED, "cache", 0, "-")
        fixed(ATTRIBUTED, "_isStringDrawingTextStorage", 0, "-")
        fixed(ATTRIBUTED, "_baselineMode", 0, "-")
        add(ATTRIBUTED, "attributesAtIndex:effectiveRange:", 2, self.attributed_attrs)
        add(ATTRIBUTED, "attributesAtIndex:longestEffectiveRange:inRange:", 4, self.attributed_attrs)
        add(ATTRIBUTED, "attribute:atIndex:longestEffectiveRange:inRange:", 5, self.attributed_attribute)
        add(ATTRIBUTED, "attribute:atIndex:effectiveRange:", 3,
            lambda obj, name, index, out: self.attributed_attribute(obj, name, index, out))
        add(ATTRIBUTED, "addAttribute:value:range:", 4, self.set_attributed_attribute)
        add("NSDictionary", "objectForKey:", 1, self.dict_get)
        for name in ("fixGlyphInfoAttributeInRange:", "fixParagraphStyleAttributeInRange:",
                     "fixAttachmentAttributeInRange:"):
            fixed(ATTRIBUTED, name, 0, "-")
        fixed("NSFontManager", "sharedFontManager", self.font_manager)
        fixed("NSFontManager", "traitsOfFont:", 0, "-")
        add("NSFont", "coveredCharacterSet", 0, lambda obj: obj)
        fixed("NSFont", "coveredCharacterCache", self.coverage_cache)
        add("NSFont", "fontWithName:size:", 2, self.font_with_name, "+")

        fixed("NSSingleLineTypesetter", "singleLineTypesetter", self.typesetter)
        fixed("NSSingleLineTypesetter", "_getAuxData", self.typesetter_aux, "-")
        fixed("NSSingleLineTypesetter", "_getATSTypesetterGuts", self.guts, "-")
        add("NSSingleLineTypesetter", "setAttributedString:", 1,
            lambda obj, attrs: self.write(obj + 0xc, "I", attrs))
        add("NSSingleLineTypesetter", "_baseWritingDirection", 0, lambda _: 0)
        for name in ("endParagraph", "_flushCachedObjects", "done", "beginLineWithGlyphAtIndex:", "endLineWithGlyphRange:"):
            fixed("NSSingleLineTypesetter", name, 0, "-")
        fixed("NSSingleLineTypesetter", "_bidiLevels", 0, "-")
        fixed("NSSingleLineTypesetter", "layoutManager", 0, "-")
        fixed("NSSingleLineTypesetter", "currentTextContainer", 0, "-")
        add("NSParagraphStyle", "copyWithZone:", 1, lambda obj, _: obj)
        add("NSParagraphStyle", "isEqual:", 1, lambda obj, other: obj == other)
        add("NSString", "characterAtIndex:", 1,
            lambda obj, index: self.read(self.string_info(obj)[0] + 2 * index, "H")[0])
        add("NSString", "substringToIndex:", 1,
            lambda obj, end: self.string(self.string_value(obj)[:end]))
        for name in ("firstLineHeadIndent", "headIndent", "tailIndent", "lineSpacing", "paragraphSpacing",
                     "paragraphSpacingBefore", "minimumLineHeight", "maximumLineHeight", "lineHeightMultiple"):
            fixed("NSParagraphStyle", name, 0., "-")
        fixed("NSFont", "_ascenderDeltaForBehavior:", 0., "-")
        fixed("NSFont", "_defaultLineHeightForTypesetterBehavior:", self.face.ascent - self.face.descent, "-")
        fixed("NSFont", "_isDefaultFace", 0, "-")
        add("NSFont", "_backingCGSFont", 0, lambda font: self.font_slots[font][1])
        add("NSFont", "screenFontWithRenderingMode:", 1, lambda font, _: font)
        add("NSFont", "screenFont", 0, lambda font: font)
        add("NSFont", "_isHiraginoFont", 0, lambda font: self.font_slots[font][3].startswith("Hira"))
        add("NSFont", "numberOfGlyphs", 0, lambda font: self.font_slots[font][0].count)
        add("NSFont", "ascender", 0, lambda font: self.font_slots[font][0].ascent)
        add("NSFont", "descender", 0, lambda font: self.font_slots[font][0].descent)
        add("NSFont", "advancementForGlyph:", 1,
            lambda font, glyph: (float(self.font_slots[font][0].advance(glyph)), 0.))
        add("NSFont", "fontDescriptor", 0, self.font_descriptor)
        add("NSFont", "fontWithDescriptor:size:", 2, lambda _, desc, size: self.font_descriptors[desc], "+")
        fixed("NSGraphicsContext", "focusStack", 0, "-")
        fixed("NSView", "focusView", 0)
        fixed("__NSFontTypefaceInfo", "_isDefaultFace", 0, "-")
        add("__NSFontTypefaceInfo", "typefaceInfoForPostscriptName:", 1, self.typeface_for_name, "+")
        add("__NSFontTypefaceInfo", "normalizedFontDescriptor", 0, lambda obj: self.typeface_descriptors[obj])
        add("__NSFontTypefaceInfo", "_glyphAdvancementCache:", 1,
            lambda obj, _: self.typeface_advances[obj])
        add("__NSFontTypefaceInfo", "_glyphAdvancementCache:renderingMode:", 2,
            lambda obj, *_: self.typeface_advances[obj])
        add("NSFontDescriptor", "symbolicTraits", 0, lambda _: 0)
        add("__NSFontTypefaceInfo", "_fontFallbackType", 0, lambda _: self.string("sans-serif"))
        add("__NSSharedFontInstanceInfo", "_platformFont", 0, lambda info: self.u32(info + 8))
        fixed("NSGlyphGenerator", "sharedGlyphGenerator", self.generator)
        fixed("NSGlyphGenerator", "sharedGlyphGeneratorForTypesetterBehavior:", self.generator)
        add("NSSingleLineTypesetter", "methodForSelector:", 1,
            lambda _obj, selector: self.methods["-", TYPES[0], self.cstring(selector)])

        general_methods = {
            TYPES[0]: ("init createRenderingContextForCharacterRange:typesetterBehavior:usesScreenFonts:hasStrongRight:maximumWidth: "
                       "attributedString characterRangeForGlyphRange:actualGlyphRange: "
                       "getLineFragmentRect:usedRect:remainingRect:forStartingGlyphAtIndex:proposedRect:lineSpacing:paragraphSpacingBefore:paragraphSpacingAfter: "
                       "getGlyphsInRange:glyphs:characterIndexes:glyphInscriptions:elasticBits:bidiLevels: "
                       "layoutOptions insertGlyphs:length:forStartingGlyphAtIndex:characterIndex: "
                       "substituteFontForFont: glyphRangeForCharacterRange:actualCharacterRange: "
                       "setIntAttribute:value:forGlyphAtIndex: setLineFragmentRect:forGlyphRange:usedRect:baselineOffset: _usesScreenFonts"),
            TYPES[1]: ("_layoutLineFragmentStartingWithGlyphAtIndex:characterIndex:atPoint:renderingContext: "
                       "_ctTypesetter beginParagraph _setBaselineRenderingMode: _baselineRenderingMode"),
            TYPES[2]: ("setParagraphGlyphRange:separatorGlyphRange: paragraphCharacterRange "
                       "paragraphSeparatorCharacterRange paragraphGlyphRange setTypesetterBehavior: typesetterBehavior "
                       "lineFragmentPadding _updateParagraphStyleCache: beginParagraph "
                       "setUsesFontLeading: usesFontLeading _setForceOriginalFontBaseline: _forceOriginalFontBaseline"),
            FRAGMENT: ("initWithTypesetter: layoutForStartingGlyphAtIndex:characterIndex:minPosition:maxPosition:lineFragmentRect: "
                       "_copyRenderingContextWithGlyphOrigin: lineWidthForType: glyphRange characterRange "
                       "_invalidate getTypographicLineHeight:baselineOffset:leading: "
                       "hasElasticRange saveMorphedGlyphs: saveWithGlyphOrigin: "
                       "_charIndexToBreakLineByWordWrappingAtIndex:lineFragmentWidth:hyphenate:"),
            CONTEXT: ("initWithRuns:glyphOrigin:lineFragmentWidth:elasticWidth:usesScreenFonts:isRTL: "
                      "lineFragmentWidth sizeWithBehavior:usesFontLeading:baselineDelta: "
                      "drawAtPoint:inContext: elasticWidth isRTL getMaximumAscender:minimumDescender:"),
            STORAGE: ("initWithTypesetter: setGlyphRange:characterRange: createCTTypesetter "
                      "_collectElasticRangeSurroundingCharacterAtIndex:minimumCharacterIndex: "
                      "setProps:forIndex: setGlyphID:forIndex: getCustomAdvance:forIndex: setAdvance:forIndex: "
                      "setAbsorbedCount:forIndex: moveGlyphsTo:from: setStringIndex:forIndex: "
                      "swapGlyph:withIndex: insertGlyphs: initGlyphStack: pushGlyph: popGlyph: disposeGlyphStack "
                      "_resolvePositionalStakeGlyphsForLineFragment:lineFragmentRect:minPosition:maxPosition:maxLineFragmentWidth:breakHint: "
                      "_widthForStringRange: _attributeRunForCharacterAtIndex:"),
            GENERATOR: "generateGlyphsForGlyphStorage:desiredNumberOfCharacters:glyphIndex:characterIndex:",
        }
        for cls, methods in general_methods.items():
            native(*(f"-[{cls} {selector}]" for selector in methods.split()))
        native("-[NSFont getAdvancements:forGlyphs:count:]")
        native("-[NSFont boundingRectForFont]", "-[NSFont renderingMode]", "-[NSFont matrix]", "-[NSFont setInContext:]")
        native(DRAW_CENTERED, ATTRIBUTED_BOUNDS, ATTRIBUTED_SIZE)
        native("+[NSFont findFontLike:traits:forCharacters:length:inLanguage:checkCoveredCache:]",
               "+[NSFont setLocaleListForDefaultFontFallback:]",
               "-[NSFont bestMatchingFontForCharacters:length:attributes:actualCoveredLength:]")
        native("+[NSSingleLineTypesetter _validateAttributes:]")
        native("+[NSSingleLineTypesetter initialize]")
        native("+[NSString(NSStringDrawing) setUsesFontLeading:]",
               "+[NSString(NSStringDrawing) setUsesScreenFonts:]", "+[NSLayoutManager _usesScreenFonts]")
        native("-[NSMutableAttributedString(NSMutableAttributedStringKitAdditions) fixAttributesInRange:]",
               "-[NSMutableAttributedString(NSMutableAttributedStringKitAdditions) fixFontAttributeInRange:]")
        table_fn = self.images["CoreText"].symbols["__ZNK5TFont9CopyTableEPK10__CFString"]
        self.cpu.hook_add(UC_HOOK_CODE, self.font_table_data, begin=table_fn, end=table_fn)
        for address in (0x9021fd87, 0x9021fe7e, 0x9021fa33, 0x9021fa97, 0x92135fc4):
            self.cpu.hook_add(UC_HOOK_CODE, lambda cpu, address, *_:
                              self.events.append((hex(address), hex(cpu.reg_read(UC_X86_REG_EAX)))),
                              begin=address, end=address)
        for image, routine, argc in (
            ("AppKit", "+[NSFont findFontLike:traits:forCharacters:length:inLanguage:checkCoveredCache:]", 8),
            ("AppKit", "-[NSLineFragmentRenderingContext drawAtPoint:inContext:]", 5),
            ("AppKit", "-[NSStringDrawingTextStorage textContainerForAttributedString:containerSize:lineFragmentPadding:]", 6),
            ("AppKit", "-[NSStringDrawingTextStorage drawTextContainer:withRect:graphicsContext:baselineMode:scrollable:padding:]", 11),
            ("CoreText", "_CTRunCreateMutableRunsWithStorageAndOptions", 8),
            ("CoreText", "_CTTypesetterSuggestClusterBreak", 4),
            ("CoreText", "_CTTypesetterCreateLine", 3),
            ("AppKit", "-[NSATSLineFragment layoutForStartingGlyphAtIndex:characterIndex:minPosition:maxPosition:lineFragmentRect:]", 10),
            ("AppKit", "-[NSFont getAdvancements:forGlyphs:count:]", 5),
        ):
            address = self.images[image].symbols[routine]
            self.cpu.hook_add(UC_HOOK_CODE, lambda *_, routine=routine, argc=argc:
                              self.events.append((routine, self.args(argc))), begin=address, end=address)

        # The rendering context owns the Cocoa layout decisions. Keep the host
        # object lifetimes, mutable attribute store and allocator outside it.
        self.functions.update({
            "_CFRetain": (1, lambda obj: obj),
            "_CFRelease": (1, lambda _: 0),
            "_CFSetRemoveAllValues": (1, lambda _: 0),
            "_CFSetCreate": (4, self.cf_set),
            "_CFSetContainsValue": (2, lambda obj, key: self.string_value(key) in self.sets[obj]),
            "_CFArrayRemoveAllValues": (1, lambda obj: self.lists[obj].clear()),
            "_ceil": (2, lambda a, b: float(ceil(struct.unpack("<d", struct.pack("<2I", a, b))[0]))),
            "_exp": (2, lambda a, b: exp(struct.unpack("<d", struct.pack("<2I", a, b))[0])),
            "_objc_assign_ivar": (3, lambda data, obj, offset: self.write(obj + offset, "I", data) or data),
            "_objc_assign_strongCast": (2, lambda data, target: self.write(target, "I", data) or data),
            "_objc_assign_global": (2, lambda data, target: self.write(target, "I", data) or data),
            "_NSAllocateCollectable": (2, lambda length, _options: self.reserve(length)),
            "_NSZoneFree": (2, lambda _zone, _address: 0),
            "_NSZoneCalloc": (3, lambda _zone, count, length: self.reserve(count * length)),
            "_CFArrayGetCount": (1, lambda obj: len(self.lists[obj])),
            "_CFArrayGetValueAtIndex": (2, lambda obj, index: self.lists[obj][index]),
            "_CFArrayAppendValue": (2, lambda obj, value: self.lists[obj].append(value)),
            "_CFArrayReplaceValues": (5, self.array_replace),
            "_CFArrayAppendArray": (4, lambda obj, other, start, length:
                                   self.lists[obj].extend(self.lists[other][start:start + length])),
            "_CFArrayCreateMutable": (3, lambda _alloc, _capacity, _callbacks: self.array()),
            "_CFArrayCreate": (4, lambda _alloc, values, count, _callbacks: self.array(self.read(values, f"{count}I"))),
            "_CFArrayGetTypeID": (0, lambda: 1),
            "_CFDictionaryGetValue": (2, self.cf_dict_get),
            "_CFDictionarySetValue": (3, self.dict_set),
            "_CFDictionaryCreateMutable": (4, lambda *_: self.dict_new()),
            "_CFDictionaryCreateMutableCopy": (3, lambda _, _capacity, original: self.dict_new(original)),
            "_CFDictionaryGetCount": (1, lambda obj: len(self.dictionaries.get(obj, self.attributes))),
            "_CFDictionaryGetValueIfPresent": (3, self.dict_present),
            "_CFDictionaryContainsKey": (2, lambda obj, key: key in self.dictionaries[obj]),
            "_CFDictionaryRemoveAllValues": (1, lambda obj: self.dictionaries[obj].clear()),
            "_CFDictionaryGetKeysAndValues": (3, self.dict_values),
            "_CFStringGetCString": (4, self.copy_string),
            "_OSAtomicCompareAndSwap32": (3, self.compare_and_swap),
            "_OSAtomicCompareAndSwap32Barrier": (3, self.compare_and_swap),
            "_CFAllocatorAllocate": (3, lambda _, length, __: self.reserve(length)),
            "_CFAllocatorDeallocate": (2, lambda *_: 0),
            "_CFGetTypeID": (1, lambda obj: 1 if obj in self.lists else self.cf_types.get(obj, 0)),
            "_CFEqual": (2, lambda a, b: a == b or
                         (a in self.dictionaries and b in self.dictionaries and
                          self.dictionaries[a] == self.dictionaries[b])),
            "_CFDataGetBytePtr": (1, lambda obj: self.sfnt_data[obj][0]),
            "_CFDataGetLength": (1, lambda obj: self.sfnt_data[obj][1]),
            "__CFRuntimeRegisterClass": (1, self.cf_register),
            "__CFRuntimeCreateInstance": (4, self.cf_new),
            "___cxa_guard_acquire": (1, lambda guard: guard not in self.cxx_guards),
            "___cxa_guard_release": (1, lambda guard: self.cxx_guards.add(guard)),
            "___cxa_atexit": (3, lambda *_: 0),
            "__Znwm": (1, self.reserve),
            "__ZdlPv": (1, lambda _: 0),
            "_malloc": (1, self.reserve),
            "_free": (1, lambda _: 0),
            "_CFStringGetCharacterAtIndex": (2, lambda obj, index: self.read(self.string_info(obj)[0] + 2 * index, "H")[0]),
            "_CFStringGetCharacters": (4, lambda obj, start, length, dest:
                                      self.memmove(dest, self.string_info(obj)[0] + 2 * start, 2 * length)),
            "_CFCharacterSetIsLongCharacterMember": (2, self.covers),
            "_CTFontCopyUserCascadeList": (1, lambda _: 0),
            "_CTFontDescriptorCopyAttribute": (2, self.descriptor_attribute),
            "__CFPropertyListCopyShared": (3, lambda *_: self.fallback_rules),
            "_strcasecmp": (2, lambda a, b: (self.cstring(a).lower() > self.cstring(b).lower()) -
                            (self.cstring(a).lower() < self.cstring(b).lower())),
            "_CGFontGetGlyphsForUnicodes": (4, self.map_glyphs),
            "_CTFontGetGraphicsFont": (2, lambda ct, _traits: self.ct_graphics[ct]),
            "_CTFontGetNumberOfGlyphs": (1, lambda obj: self.platform_slots[obj].count),
            "_CGSizeEqualToSize": (4, lambda w, h, u, v: f32(w) == f32(u) and f32(h) == f32(v)),
            "_CTFontGetTransformedAdvancesForGlyphs": (7, self.ct_advances),
            "_memcpy": (3, self.memmove),
            "_memset": (3, lambda to, byte, size: self.cpu.mem_write(to, bytes([byte & 255]) * size) or to),
            "_CGContextSetTextMatrix": (7, lambda _, *matrix:
                                        self.paint.update(matrix=tuple(map(f32, matrix)))),
            "_CGContextSetFont": (2, lambda _, font: self.paint.update(font=next(
                name for _, graphics, _, name in self.font_slots.values() if graphics == font))),
            "_CGContextSetFontSize": (2, lambda _, points: self.paint.update(font_size=f32(points))),
            "_CGContextSetFontRenderingMode": (2, lambda _, mode: self.paint.update(rendering_mode=mode)),
            "__spin_lock": (1, lambda _: 0),
        })
        for attr in ("Link", "MarkedClauseSegment", "SpellingState", "UnderlineColor", "UnderlineStyle",
                     "StrikethroughStyle", "StrikethroughColor", "BackgroundColor"):
            name = "_NS" + attr + "AttributeName"
            pointer = self.reserve(4)
            self.write(pointer, "I", self.string(name))
            self.global_pointer(name, pointer)
        self.call("+[NSSingleLineTypesetter initialize]", self.class_address(TYPES[0]), 0)
        self.call("-[NSSingleLineTypesetter init]", self.typesetter, 0)
        self.call("+[NSFont setLocaleListForDefaultFontFallback:]", self.class_address("NSFont"), 0,
                  self.array(self.string(tag) for tag in locales))

    def install_face(self, name, face):
        font = self.obj("NSFont")
        info = self.obj("__NSSharedFontInstanceInfo")
        typeface = self.obj("__NSFontTypefaceInfo")
        descriptor = self.obj("NSFontDescriptor")
        quartz = self.reserve()
        ctfont = self.reserve()
        tfont = self.reserve()
        self.write(font + 8, "f", face.size)
        self.write(font + 0x10, "2I", self.u32(self.font + 0x10), info)
        self.write(info + 4, "2I", typeface, ctfont)
        self.write(quartz + 8, "I", self.u32(self.cgfont + 8))
        self.write(quartz + 0x38, "I", self.reserve())
        self.write(ctfont + 0x10, "I", tfont)
        self.write(tfont + 4, "d", face.size)
        self.write(tfont + 0x18, "3fI", face.ascent, -face.descent, face.leading, face.em)
        self.font_slots[font] = face, quartz, ctfont, name
        self.platform_slots.update({quartz: face, ctfont: face})
        self.strike_faces[self.u32(quartz + 0x38)] = face
        self.ct_graphics[ctfont] = quartz
        self.tfont_slots[tfont] = face
        self.font_descriptors[descriptor] = font
        self.typeface_descriptors[typeface] = descriptor
        self.typeface_advances[typeface] = self.reserve(4 * face.count)
        self.fonts_by_name[name] = font

    def add_container_methods(self):
        add, fixed, native = self.method, self.fixed, self.register
        self.drawing_storage = self.obj(DRAW_STORAGE, 0x200)
        self.drawing_data = self.obj("NSTextStorage", 0x200)
        self.drawing_manager = self.obj("NSLayoutManager", 0x400)
        self.drawing_container = self.obj("NSTextContainer", 0x200)
        fixed(DRAW_STORAGE, "allocWithZone:", self.drawing_storage)
        add(DRAW_STORAGE, "init", 0, self.init_drawing_storage)
        add(DRAW_STORAGE, "length", 0, lambda _: self.string_info(self.layouts[self.drawing_data])[1])
        add("NSTextStorage", "length", 0, lambda _: self.string_info(self.layouts[self.drawing_data])[1])
        add("NSTextStorage", "replaceCharactersInRange:withAttributedString:", 3,
            self.replace_drawing_contents)
        add("NSTextContainer", "setContainerSize:", 2,
            lambda _, width, height: setattr(self, "drawing_container_size", (f32(width), f32(height))))
        add("NSTextContainer", "containerSize", 0, lambda _: self.drawing_container_size)
        add("NSTextContainer", "setLineFragmentPadding:", 1,
            lambda _, amount: setattr(self, "drawing_container_padding", f32(amount)))
        add("NSLayoutManager", "glyphRangeForTextContainer:", 1, self.observe_container_layout)
        fixed(ATTRIBUTED, "alloc", self.attributed)
        fixed(ATTRIBUTED, "containsAttachments", 0, "-")
        add(ATTRIBUTED, "hash", 0, lambda obj: sum(self.read(*self.cached_hash_args(obj))))
        native("-[NSStringDrawingTextStorage textContainerForAttributedString:containerSize:lineFragmentPadding:]",
               "-[NSStringDrawingTextStorage drawTextContainer:withRect:graphicsContext:baselineMode:scrollable:padding:]",
               "-[NSStringDrawingTextStorage _setBaselineMode:]")

    def observe_container_layout(self, manager, container):
        assert manager == self.drawing_manager and container == self.drawing_container
        assert self.u32(self.cpu.reg_read(UC_X86_REG_ESP)) == 0x92129779
        raise ReachedContainerLayout

    def cached_hash_args(self, obj):
        buf, length = self.string_info(self.layouts[obj])
        return buf, f"{length}H"

    def init_drawing_storage(self, obj):
        self.write(obj + 0x1c, "5I", self.drawing_data, self.drawing_manager,
                   self.drawing_container, 0, self.dict_new())
        self.write(obj + 0x34, "I", self.drawing_container)
        self.layouts[self.drawing_data] = self.string("")
        return obj

    def replace_drawing_contents(self, obj, start, length, attributed):
        assert start == 0 and self.string_info(self.layouts[obj])[1] == length
        self.layouts[obj] = self.layouts[attributed]
        self.attributed_dictionaries[obj] = self.attributed_dictionaries[attributed]

    def typeface_for_name(self, _, obj):
        name = self.string_value(obj) if obj else ""
        font = self.fonts_by_name.get(name, self.font if name == "LucidaGrande" else 0)
        return self.u32(self.u32(font + 0x14) + 4) if font else 0

    def font_descriptor(self, font):
        return self.typeface_descriptors[self.u32(self.u32(font + 0x14) + 4)]

    def descriptor_attribute(self, descriptor, key):
        # The original matching loop asks for character coverage first and
        # checks the descriptor's user cascade only after a coverage miss.
        return self.font_descriptors.get(descriptor, self.font) if key == self.descriptor_coverage else 0

    def property_value(self, value):
        if isinstance(value, list):
            return self.array(map(self.property_value, value))
        if isinstance(value, dict):
            obj = self.dict_new()
            self.dictionaries[obj] = {self.string(name): self.property_value(item) for name, item in value.items()}
            return obj
        return self.string(value)

    def covers(self, obj, code):
        if obj == self.coverage_cache:
            faces = (self.face, *self.scope_fonts)
            return any(face.glyph(chr(code)) for face in faces)
        slot = self.font_slots.get(obj)
        return bool(slot and slot[0].glyph(chr(code)))

    def copy_string(self, obj, buf, size, _encoding):
        data = self.string_value(obj).encode("utf-8")
        if len(data) >= size:
            return 0
        self.cpu.mem_write(buf, data + b"\0")
        return 1

    def init_attributed(self, obj, string, attrs):
        self.layouts[obj] = string
        self.attributed_dictionaries[obj] = [attrs] * self.string_info(string)[1]
        return obj

    def copy_attributed(self, obj, original):
        self.layouts[obj] = self.layouts[original]
        self.attributed_dictionaries[obj] = self.attributed_dictionaries[original][:]
        return obj

    def string_info(self, address):
        return super().string_info(getattr(self, "layouts", {}).get(address, address))

    def draw_glyphs(self, ctx, glyphs, advancements, count):
        super().draw_glyphs(ctx, glyphs, advancements, count)
        self.paints[-1].update(self.paint, vertical_advances=self.read(advancements, f"{count * 2}f")[1::2])

    def font_with_name(self, _cls, name, size):
        assert self.string_value(name) == "Helvetica" and f32(size) == 12.
        return self.default_font

    def init_segment(self, obj, string, start, length):
        ptr, count = self.string_info(string)
        assert start + length <= count
        self.cfstring[obj] = ptr + start * 2, length
        return obj

    def array_replace(self, obj, start, length, elements, count):
        self.lists[obj][start:start + length] = list(self.read(elements, f"{count}I"))

    def attributed_attrs(self, obj, index, out, start=0, length=None):
        dictionaries = self.attributed_dictionaries[obj]
        end = len(dictionaries) if length is None else start + length
        dictionary = dictionaries[index]
        if out:
            first, last = index, index + 1
            while first > start and dictionaries[first - 1] == dictionary:
                first -= 1
            while last < end and dictionaries[last] == dictionary:
                last += 1
            self.write(out, "2I", first, last - first)
        return dictionary

    def attributed_attribute(self, obj, name, index, out, start=None, length=None):
        return self.dict_get(self.attributed_attrs(obj, index, out, start or 0, length), name)

    def set_attributed_attribute(self, obj, key, value, start, length):
        self.events.append(("attribute", self.string_value(key), self.font_slots[value][3]
                            if value in self.font_slots else value, start, length))
        data = self.attributed_dictionaries[obj]
        replacements = {}
        for index in range(start, start + length):
            original = data[index]
            if original not in replacements:
                target = self.dict_new(original)
                self.dict_set(target, key, value)
                replacements[original] = target
            data[index] = replacements[original]

    def enter_cluster(self, obj, index, mode):
        assert obj in self.cfstring
        self.write(obj + 4, "B", 0x10)  # The fixture's backing store is UTF-16.
        self.write(self.cpu.reg_read(UC_X86_REG_ESP) + 4, "3I", obj, index, mode)
        self.cpu.reg_write(UC_X86_REG_EIP, self.images["CoreFoundation"].symbols[
            "_CFStringGetRangeOfCharacterClusterAtIndex"])

    def set_paragraph(self, _, start, length, separator, separator_length):
        self.paragraph_range = start, length
        self.separator_range = separator, separator_length

    def map_glyphs(self, font, chars, out, count):
        face = self.platform_slots[font]
        self.write(out, f"{count}H", *(face.glyph(chr(code)) for code in self.read(chars, f"{count}H")))
        return 1

    def ct_advances(self, *args):
        raise ValueError(f"CTFontGetTransformedAdvancesForGlyphs arguments {tuple(map(hex, args))}")

    def cf_set(self, _allocator, keys, count, _callbacks):
        obj = self.reserve()
        self.sets[obj] = {self.string_value(key) for key in self.read(keys, f"{count}I")}
        return obj

    def font_table_data(self, *_):
        font, key = self.args(2)
        name = self.string_value(key).encode("ascii")
        table = self.tfont_slots[font].tables.get(name)
        self.events.append(("font table", name.decode("ascii"), len(table or b"")))
        if not table:
            return self.ret()
        if (font, name) not in self.sfnt_tables:
            obj = self.reserve()
            buffer = self.reserve(len(table))
            self.cpu.mem_write(buffer, table)
            self.sfnt_data[obj] = buffer, len(table)
            self.sfnt_tables[font, name] = obj
        self.ret(self.sfnt_tables[font, name])

    def dict_get(self, obj, key):
        self.dictionary_keys.add((obj, key, self.string_value(key) if key else None))
        if not obj or not key:
            return 0
        name = self.string_value(key)
        data = self.dictionaries.get(obj)
        if data is not None:
            return next((value for pointer, value in data.items() if self.string_value(pointer) == name), 0)
        return self.attributes.get(name, 0)

    def cf_dict_get(self, obj, key):
        name = self.string_value(key) if key else ""
        if name in ("NSFont", "CTFont"):
            value = self.dict_get(obj, self.string("_NSFontAttributeName"))
            return self.font_slots[value][2] if value in self.font_slots else self.ctfont
        return self.dict_get(obj, key)

    def strike_key(self, _cpu, *_):
        font, *_ = self.args(6)
        self.strike_face = getattr(self, "strike_faces", {}).get(font, self.face)
        if hasattr(self, "events"):
            self.events.append(("graphics strike", hex(font), self.strike_face is self.face))
        super().strike_key(_cpu, *_)

    def ideal_metrics(self, strike, count, glyphs, callback, out, flags):
        original = self.face
        self.face = self.strike_face
        try:
            return super().ideal_metrics(strike, count, glyphs, callback, out, flags)
        finally:
            self.face = original

    def dict_new(self, original=None):
        obj = self.obj("NSDictionary")
        if original == self.attrs:
            self.dictionaries[obj] = {self.string(name): value for name, value in self.attributes.items()}
        else:
            self.dictionaries[obj] = dict(self.dictionaries[original]) if original else {}
        return obj

    def dict_values(self, obj, keys, values):
        assert obj == self.attrs or obj in self.dictionaries
        items = self.dictionaries.get(obj)
        if items is None:
            items = {self.string(name): value for name, value in self.attributes.items()}
        if keys:
            self.write(keys, f"{len(items)}I", *items)
        if values:
            self.write(values, f"{len(items)}I", *items.values())

    def dict_set(self, obj, key, value):
        values = self.dictionaries[obj]
        if self.objects.get(key) == ATTRIBUTED:
            values[key] = value
            return
        name = self.string_value(key)
        old = next((ptr for ptr in values if self.string_value(ptr) == name), key)
        values[old] = value

    def dict_present(self, obj, key, output):
        if key not in self.dictionaries[obj]:
            return 0
        self.write(output, "I", self.dictionaries[obj][key])
        return 1

    def compare_and_swap(self, old, new, address):
        if self.u32(address) != old:
            return 0
        self.write(address, "I", new)
        return 1

    def message(self, symbol):
        receiver, selector = self.args(2, int("stret" in symbol))
        name = self.cstring(selector)
        if self.objects.get(receiver) == "NSString" and name == "rangeOfComposedCharacterSequenceAtIndex:":
            self.cpu.reg_write(UC_X86_REG_EIP, self.images["Foundation"].symbols[
                "-[NSString rangeOfComposedCharacterSequenceAtIndex:]"])
            return
        if "Super" in symbol and self.objects.get(self.u32(receiver)) == TYPES[0]:
            if name == "init":
                return self.ret(self.u32(receiver))
            assert name == "beginParagraph"
            self.write(self.cpu.reg_read(UC_X86_REG_ESP) + 4, "I", self.u32(receiver))
            self.calls.append((TYPES[2], name))
            self.cpu.reg_write(UC_X86_REG_EIP, self.methods["-", TYPES[2], name])
            return
        if self.objects.get(receiver) == TYPES[0]:
            for owner in TYPES[1:]:
                if ("-", owner, name) in self.methods:
                    self.calls.append((owner, name))
                    self.cpu.reg_write(UC_X86_REG_EIP, self.methods["-", owner, name])
                    return
        if self.objects.get(receiver) == ATTRIBUTED and ("-", ATTRIBUTED_KIT, name) in self.methods:
            self.calls.append((ATTRIBUTED_KIT, name))
            self.cpu.reg_write(UC_X86_REG_EIP, self.methods["-", ATTRIBUTED_KIT, name])
            return
        if self.objects.get(receiver) == ATTRIBUTED and ("-", "NSAttributedString", name) in self.methods:
            self.calls.append(("NSAttributedString", name))
            self.cpu.reg_write(UC_X86_REG_EIP, self.methods["-", "NSAttributedString", name])
            return
        return super().message(symbol)


def source():
    binaries, _, archive, _, _ = source_inputs()
    with DVD.open("rb") as stream:
        disk = TigerDVD(stream)
        for name, (path, digest) in LAYOUT_BINARIES.items():
            data = disk.file(path)
            assert sha256(parse_image(data).data).hexdigest() == digest, name
            binaries[name] = data
        unicode_resources = {}
        for name, digest in UNICODE_RESOURCE_DIGESTS.items():
            data = disk.file("CoreServices/CharacterSets/" + name)
            assert sha256(data).hexdigest() == digest, name
            unicode_resources[name] = data
        cascade = disk.file(CASCADE_PATH)
        assert sha256(cascade).hexdigest() == "52d9fd60489474ddb98c298c9f532b901c98bf236a279adaad021c72a17b1759"
        fallback_rules = plistlib.loads(cascade)
        fallbacks = fallback_faces(disk, archive["fixtures"][0]["font"]["NSSize"])
    return binaries, archive["fixtures"][0], unicode_resources, fallbacks, fallback_rules


def fixture(inputs, rows, locales=("en",)):
    binaries, original, unicode_resources, fallbacks, fallback_rules = inputs
    replica = {**original, "rows": tuple(rows)}
    popup = General(binaries, replica, unicode_resources)
    popup.bind_general(fallbacks, fallback_rules, locales)
    return popup


def button_line(popup, title, width, disabled=False):
    popup.paints.clear()
    popup.events.clear()
    popup.calls.clear()
    popup.text_bounds.clear()
    popup.fast_returns.clear()
    popup.clip = None
    popup.paint = {"font": "LucidaGrande"}
    popup.paragraphs[popup.paragraph].update(lineBreakMode=2, alignment=2)
    color = "disabledControlTextColor" if disabled else "controlTextColor"
    popup.attributes["_NSForegroundColorAttributeName"] = next(
        obj for obj, name in popup.colors.items() if name == color)
    popup.init_attributed(popup.attributed, popup.string(title), popup.attrs)
    size = tuple(map(f32, popup.call(ATTRIBUTED_SIZE, popup.attributed, 0, word(10000000.), word(10000000.))))
    out = popup.reserve(16)
    popup.call(DRAW_CENTERED, out, popup.attributed, 0, *map(word, (14., 5., width, 17.)), 1)
    return size, popup.paints[:]
