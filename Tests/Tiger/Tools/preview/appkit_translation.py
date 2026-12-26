"""Compile Tiger 8H1619 AppKit and HIToolbox routines from the local Intel DVD."""
import argparse
import json
import plistlib
import re
import struct
import tempfile
from pathlib import Path

import pypcode

from font_translation import emit_native
from tiger_iso import MachO, TigerDVD


APPKIT_SHA256 = "163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8"
FOUNDATION_SHA256 = "cfe093aee1525335833c7c80678b853eedbf094bd94bd8cd530d9e608da4c72e"
HITOOLBOX_SHA256 = "6d70d901126783a519d789b0e3f070d9dccbb6adb1946d25c150ce5fe6de7222"
QD_SHA256 = "2510b7a55535ed517846aecc1ef8823de6f798fe6a19f39d3c40a095cd0ce948"
APPKIT = {
    "MOUSE_DOWN": "-[NSControl mouseDown:]",
    "TRACK_BUTTON": "-[NSButtonCell trackMouse:inRect:ofView:untilMouseUp:]",
    "TRACK_CELL": "-[NSCell trackMouse:inRect:ofView:untilMouseUp:]",
    "KEY_EQUIVALENT": "-[NSButton performKeyEquivalent:]",
    "KEY_MATCH": "-[NSEvent _matchesKeyEquivalent:modifierMask:]",
    "KEY_MODIFIERS": "__NSKeyEquivalentModifierMaskMatchesModifierFlags",
    "MATRIX_KEY": "-[NSMatrix performKeyEquivalent:]",
    "CONTROL_CLICK": "-[NSControl performClick:]",
    "BUTTON_CLICK": "-[NSButtonCell performClick:]",
    "HEART_BEAT": "-[NSButtonCell(NSDefaultButtonIndicatorPrivate) heartBeat:]",
    "HEART_BEAT_VALUE": "_gDefaultButtonValue",
    "PUSH_IMAGE_CACHED": "__isPushButtonImageCached",
    "FINISH_TRACKING": "+[NSButtonCell(NSDefaultButtonIndicatorPrivate) _finishHitTracking:]",
    "SEND_ACTION": "-[NSCell _sendActionFrom:]",
    "UPDATE_CELL_INSIDE": "-[NSControl updateCellInside:]",
    "ACTION_MASK": "-[NSCell sendActionOn:]",
    "SET_NEXT_STATE": "-[NSCell(NSCellMixedState) setNextState]",
    "BUTTON_NEXT_STATE": "-[NSButtonCell nextState]",
    "CELL_NEXT_STATE": "-[NSCell(NSCellMixedState) nextState]",
    "CELL_STATE": "-[NSCell state]",
    "CELL_SET_STATE": "-[NSCell setState:]",
    "HIGHLIGHT_BUTTON": "-[NSButtonCell highlight:withFrame:inView:]",
    "FIRST_RESPONDER": "-[NSCell setShowsFirstResponder:]",
    "PREFERS_UNTIL_UP": "+[NSCell prefersTrackingUntilMouseUp]",
    "MOUSE_DOWN_FLAGS": "-[NSCell _setMouseDownFlags:]",
    "START_TRACKING": "-[NSCell startTrackingAt:inView:]",
    "CONTINUE_TRACKING": "-[NSCell continueTracking:at:inView:]",
    "STOP_TRACKING": "-[NSCell stopTracking:at:inView:mouseIsUp:]",
    "TAB_MOUSE_DOWN": "-[NSTabView mouseDown:]",
    "TAB_PRESSED_ITEM": "-[NSTabView _setPressedTabViewItem:]",
    "TAB_BEGIN": "-[NSTabView mouseTracker:shouldStartTrackingWithEvent:]",
    "TAB_MOVE": "-[NSTabView mouseTracker:shouldContinueTrackingWithEvent:]",
    "TAB_END": "-[NSTabView mouseTracker:didStopTrackingWithEvent:]",
    "MOUSE_TRACKER_INIT": "-[NSMouseTracker init]",
    "MOUSE_TRACKER_TRACK": "-[NSMouseTracker trackWithEvent:inView:withDelegate:]",
    "MOUSE_TRACKER_START": "-[NSMouseTracker startTrackingWithEvent:inView:withDelegate:]",
    "MOUSE_TRACKER_CONTINUE": "-[NSMouseTracker continueTrackingWithEvent:]",
    "MOUSE_TRACKER_STOP": "-[NSMouseTracker stopTrackingWithEvent:]",
    "MOUSE_TRACKER_DELEGATE": "-[NSMouseTracker _setDelegate:]",
    "MOUSE_TRACKER_CLEAR": "-[NSMouseTracker _releaseEvents]",
    "MOUSE_TRACKER_EVENT": "-[NSMouseTracker nextEventForWindow:]",
    "MOUSE_TRACKER_LOCATION": "-[NSMouseTracker _getLocalPoint:]",
    "MOUSE_TRACKER_CONSTRAIN": "-[NSMouseTracker _constrainPoint:withEvent:]",
    "MOUSE_TRACKER_INITIAL": "-[NSMouseTracker initialPoint]",
    "MOUSE_TRACKER_CURRENT": "-[NSMouseTracker currentPoint]",
    "SLIDER_RIGHT": "-[NSSlider moveRight:]",
    "SLIDER_LEFT": "-[NSSlider moveLeft:]",
    "SLIDER_UP": "-[NSSlider moveUp:]",
    "SLIDER_DOWN": "-[NSSlider moveDown:]",
    "SLIDER_PAGE_UP": "-[NSSlider pageUp:]",
    "SLIDER_PAGE_DOWN": "-[NSSlider pageDown:]",
    "SLIDER_MOVE": "-[NSSlider _moveInDirection:]",
    "SLIDER_CELL_MOVE": "-[NSSliderCell _moveInDirection:]",
    "SLIDER_ALT": "-[NSSliderCell altIncrementValue]",
    "SLIDER_MIN": "-[NSSliderCell minValue]",
    "SLIDER_MAX": "-[NSSliderCell maxValue]",
    "SLIDER_VALUE": "-[NSSliderCell doubleValue]",
    "SLIDER_DRAW_INSIDE": "_drawcellinside",
    "SLIDER_SET_VALUE": "-[NSSliderCell setDoubleValue:]",
    "SLIDER_MOUSE_DOWN": "-[NSSlider mouseDown:]",
    "TRACK_SLIDER": "-[NSSliderCell trackMouse:inRect:ofView:untilMouseUp:]",
    "SLIDER_START": "-[NSSliderCell startTrackingAt:inView:]",
    "SLIDER_CONTINUE": "-[NSSliderCell continueTracking:at:inView:]",
    "SLIDER_STOP": "-[NSSliderCell stopTracking:at:inView:mouseIsUp:]",
    "SLIDER_LAYOUT": "-[NSSliderCell _calcTrackRect:andAdjustRect:]",
    "SLIDER_SIZE": "-[NSSliderCell cellSizeForBounds:]",
    "SLIDER_TYPE": "-[NSSliderCell sliderType]",
    "SLIDER_SET_TYPE": "-[NSSliderCell setSliderType:]",
    "SLIDER_VERTICAL": "-[NSSliderCell isVertical]",
    "SLIDER_FLIPPED": "-[NSSlider isFlipped]",
    "SLIDER_CONTINUOUS": "-[NSSliderCell setContinuous:]",
    "SLIDER_KNOB": "-[NSSliderCell knobRectFlipped:]",
    "SLIDER_KNOB_THICKNESS": "-[NSSliderCell knobThickness]",
    "SLIDER_SET_KNOB_THICKNESS": "-[NSSliderCell _setKnobThickness:usingInsetRect:]",
    "SLIDER_BAR_BOUNDS": "_getBarBounds",
    "SLIDER_KNOB_SIZE": "_knobSizeAlongBar",
    "SLIDER_OVERHANG": "_knobOverhang",
    "SLIDER_PREFERS_UNTIL_UP": "+[NSSliderCell prefersTrackingUntilMouseUp]",
    "SLIDER_TICKS": "-[NSSliderCell numberOfTickMarks]",
    "SLIDER_TICKS_ONLY": "-[NSSliderCell allowsTickMarkValuesOnly]",
    "SLIDER_SET_TICK_SIDE": "-[NSSliderCell setTickMarkPosition:]",
    "SLIDER_TICK_RECT": "-[NSSliderCell rectOfTickMarkAtIndex:]",
    "SLIDER_TICK_VALUE": "-[NSSliderCell tickMarkValueAtIndex:]",
    "SLIDER_TICK_NEAREST": "-[NSSliderCell closestTickMarkValueToValue:]",
    "FOCUS_FOLLOWING": "-[NSWindow selectKeyViewFollowingView:]",
    "FOCUS_PRECEDING": "-[NSWindow selectKeyViewPrecedingView:]",
    "FOCUS_NEXT_VALID": "-[NSView nextValidKeyView]",
    "FOCUS_PREVIOUS_VALID": "-[NSView previousValidKeyView]",
    "FOCUS_ELIGIBLE": "-[NSView canBecomeKeyView]",
    "FOCUS_REPLACEMENT": "__replacementKeyViewAlongKeyViewPath",
    "FOCUS_FULL_TABBING": "__NSKeyboardUISelectAnyValidResponder",
    "FIND_PANEL_ACTION": "-[NSTextFinder performFindPanelAction:]",
    "FIND_CLIENT_ACTION": "-[NSTextView performFindPanelAction:]",
    "FIND_TEXT_OBJECT": "-[NSTextFinder textObjectToSearchIn]",
    "FIND_ACTION": "-[NSTextFinder performFindPanelAction:forClient:]",
    "FIND_SHOW_PANEL": "-[NSTextFinder orderFrontFindPanel:]",
    "FIND_ACTIVATE": "-[NSTextFinder appDidActivate:]",
    "FIND_EDIT": "-[NSTextFinder controlTextDidChange:]",
    "FIND_GET_STRING": "-[NSTextFinder findString]",
    "FIND_SET_STRING": "-[NSTextFinder setFindString:writeToPasteboard:updateUI:]",
    "FIND_READ_PASTEBOARD": "-[NSTextFinder loadFindStringFromPasteboard]",
    "FIND_WRITE_PASTEBOARD": "-[NSTextFinder loadFindStringToPasteboard]",
    "FIND_TAKE_SELECTION": "-[NSTextFinder takeFindStringFromView:]",
    "FIND_OPTIONS": "-[NSTextFinder optionsFromPanel]",
    "FIND_IN_VIEW": "-[NSTextFinder findInView:forward:]",
    "FIND_NEXT_AND_CLOSE": "-[NSTextFinder findNextAndOrderFindPanelOut:]",
    "FIND_REPLACE": "-[NSTextFinder replaceInView:]",
    "FIND_REPLACE_AND_FIND": "-[NSTextFinder replaceAndFindInView:]",
    "FIND_REPLACE_ALL": "-[NSTextFinder replaceAllInView:selectionOnly:]",
    "FIND_IN_STORAGE": "-[NSTextStorage(NSFindAndReplace) findString:selectedRange:options:]",
    "FIND_REPLACE_RANGES": "-[NSTextStorage(NSFindAndReplace) replaceString:withString:ranges:options:inView:replacementRange:]",
    "FIND_MATCH": "__findStringAux",
}
FOUNDATION = ("_NSMouseInRect", "_NSInsetRect", "_NSOffsetRect", "_NSEqualRects", "_NSEqualPoints", "_NSPointInRect", "_NSIsEmptyRect",
              "_NSUnionRange", "_NSIntersectionRange")
SCROLLER = {
    "SC_INIT": "-[NSScroller initWithFrame:]",
    "SC_WIDTH": "+[NSScroller scrollerWidth]",
    "SC_CONTENT": "+[NSScrollView contentSizeForFrameSize:hasHorizontalScroller:hasVerticalScroller:borderType:]",
    "SC_HORIZONTAL": "+[NSScrollView(NSPrivate) _horizontalScrollerClass]",
    "SC_VERTICAL": "+[NSScrollView(NSPrivate) _verticalScrollerClass]",
    "SC_FLIPPED": "-[NSScroller isFlipped]",
    "SC_SPACE": "-[NSScroller checkSpaceForParts]",
    "SC_ENABLE": "-[NSScroller setEnabled:]",
    "SC_SET_VALUE": "-[NSScroller setFloatValue:knobProportion:]",
    "SC_VALUE": "-[NSScroller floatValue]",
    "SC_USABLE": "-[NSScroller usableParts]",
    "SC_PART": "-[NSScroller rectForPart:]",
    "SC_DRAW_PART": "-[NSScroller _drawingRectForPart:]",
    "SC_SEPARATE": "-[NSScroller _hasSeparateArrows]",
    "SC_PARTS": "-[NSScroller _getPartStruct:numberOfParts:withInnerBounds:]",
    "SC_DRAW": "-[NSScroller drawRect:]",
    "SC_SLOT": "-[NSScroller drawKnobSlotInRect:highlight:]",
    "SC_ARROW": "-[NSScroller drawArrow:highlightPart:]",
    "SC_KNOB": "-[NSScroller drawKnob]",
    "SC_TINT": "-[NSScroller _realControlTint]",
    "SC_CONTROL_TINT": "-[NSScroller controlTint]",
    "SC_HIGHLIGHT": "-[NSScroller highlight:]",
    "SC_TEST": "-[NSScroller testPart:]",
    "SC_DOWN": "-[NSScroller mouseDown:]",
    "SC_TRACK_KNOB": "-[NSScroller trackKnob:]",
    "SC_TRACK_ARROWS": "-[NSScroller trackScrollButtons:]",
    "SC_TRACK_PAGE": "-[NSScroller trackPagingArea:]",
    "SC_DESTINATION": "-[NSScroller _testPartUsingDestinationFloatValue:]",
    "SC_HIT": "-[NSScroller hitPart]",
    "SC_REPEAT": "-[NSScroller _repeatTime]",
    "SC_ACTION": "-[NSScroller sendAction:to:]",
    "SC_END_CAP": "+[NSScroller _drawEndCapInRect:]",
    "SC_POINT_IN_ARROW": "__PointInArrow",
    "SC_READ_VARIANT": "___NSSetScrollerVariant",
    "SC_IMAGE": "_GetThemeImage",
    "SC_TRACK_PATTERN": "__NSGetThemeTrackPattern",
    "SC_TRACK_IMAGES": "__NSGetThemeTrackImages",
    "SC_COLOR_PATTERN": "__NSGetThemeTrackColorPattern",
    "SC_COLOR_IMAGES": "__NSGetThemeTrackColorImages",
    "SC_THUMB_COLORS": "__NSGetThemeThumbColorImages",
    "SC_SLIDER_COLORS": "__NSGetThemeSliderColorImage",
    "SC_PATTERN": "_GetThemePattern",
    "SC_TILE": "__NSTileImage",
    "SC_THREE_IMAGES": "__NSDrawThreePartImage",
    "SC_THREE_OPERATION": "__NSDrawThreePartImageWithOperation",
    "SC_THREE_DRAW": "_Draw3PartImage",
    "SC_APP": "_NSApp",
    "SC_MODE": "_NSEventTrackingRunLoopMode",
    "SC_VARIANT": "___NSScrollerArrowConfig",
    "SC_JUMP": "_gClickInKnobSlotJumps",
}
SCROLLER_FOUNDATION = ("_NSMouseInRect", "_NSInsetRect", "_NSEqualRects", "_NSEqualPoints",
                       "_NSPointInRect", "_NSIsEmptyRect", "_NSIntersectionRect", "_NSUnionRect",
                       "_NSContainsRect", "_NSDivideRect")
# Inline relative code offsets in the pinned AppKit slice. The last value is
# the return address of the PIC thunk relative to the start of the function.
APPKIT_JUMP_TABLES = {"FIND_ACTION": (0x2a, 11 * 4, 12),
                      "SC_DRAW_PART": (0xc3, 7 * 4, 0x11)}
DISK_UTILITY = "Applications/Utilities/Disk Utility.app/Contents/MacOS/Disk Utility"
DISK_UTILITY_SHA256 = "283fb5cbac9f860fa13a23197999afe7091ea664ab785e8e5d7fc4a2fc6a45a0"
# The application strips local symbols. These ranges come from its Objective-C method lists.
LOG_METHODS = {
    "LOG_LOAD": (0x26884, 0x268f8, "-[DULogController load:]"),
    "LOG_CANCEL": (0x385fe, 0x38653, "-[DULogController cancelLoad:]"),
    "LOG_FILTER": (0x26954, 0x26a3c, "-[DULogController applyFilter:]"),
    "LOG_SET_FILTER": (0x1c698, 0x1c6f4, "-[DULogController setFilterString:]"),
    "LOG_RELOAD": (0x1d210, 0x1d379, "-[DULogController reload]"),
    "LOG_UPDATE": (0x1d379, 0x1dc19, "-[DULogController updateNotification:]"),
    "LOG_SET_FONT": (0x1dc19, 0x1dc7e, "-[DULogController setFont:]"),
    "LOG_PATH": (0x1d151, 0x1d15c, "-[DULogFile path]"),
    "LOG_ENCODING": (0x1d15c, 0x1d169, "-[DULogFile stringEncoding]"),
}
LOG_IMPORTS = {0x49131: "_du_log_resetChangedFlag", 0x49136: "_objc_msgSend_fpret", 0x49181: "_objc_msgSend"}
CARBON = {
    "BUTTON_PART": "__ZN12HIPushButton14GetPartHitSelfERK7CGPoint",
    "RECT_CONTAINS": "_HIRectContainsPoint",
    "SIMULATE_HIT": "__ZN6HIView15SimulateHitSelfEsmPs",
    "ENCODED_REF": "__ZNK8HIObject13GetEncodedRefEv",
    "TRACK_CONTROL": "_TrackControl",
    "CLICK_INTERNAL": "__ZN6HIView13ClickInternalERK7CGPointmPFvP16OpaqueControlRefsEP14OpaqueEventRefb",
    "CLICKABLE": "__ZN6HIView20IsCurrentlyClickableEb",
    "TRACK": "__ZN6HIView5TrackERK7CGPointPmPFvP16OpaqueControlRefsEP14OpaqueEventRefPs",
    "TRACK_EVENT": "__Z19SendControlDefTrackP6HIViewRK7CGPointPmPFvP16OpaqueControlRefsEP14OpaqueEventRefPs",
    "TRACK_SELF": "__ZN6HIView9TrackSelfEP14OpaqueEventRefPs",
    "TRACK_BASIC": "__ZN6HIView18BasicTrackInternalERK7CGPointmsPFvP16OpaqueControlRefsEhPK10GlyphStatePm",
    "TRACK_BUTTON": "__ZN12HIPushButton19ControlTrackHandlerEP25OpaqueEventHandlerCallRefP14OpaqueEventRefPv",
    "SYNC_BUTTON_TIMER": "__ZN12HIPushButton31SyncDefaultButtonAnimationTimerEh",
    "TRACK_WINDOW": "__Z15GetWindowForTMLP6HIView",
    "FROM_QD_POINT": "_HIPointFromQDPoint",
    "RAW_PART": "__ZN6HIView13GetRawPartHitERK7CGPoint",
    "HIT_TEST": "__ZN6HIView11SendHitTestERK7CGPointPs",
    "HIT_BY_POINT": "__ZN6HIView16IsHitByPointSelfERK7CGPointPs",
    "NOTIFY_HIT": "__ZN6HIView16NotifyControlHitEsm",
    "SEND_HIT": "__Z14SendControlHitP6HIViewsm",
    "CREATE_CONTROL_EVENT": "__ZN6HIView18CreateControlEventEmdPS_PP14OpaqueEventRef",
}
CARBON_SERVICES = {
    "QUICKDRAW_PORT": "__ZN6HIView9GetQDPortEv",
    "HIGHLIGHT": "_HiliteControl",
    "REDRAW": "__HIViewRender",
    "WAIT": "_RunCurrentEventLoop",
    "ACTION_PART": "__Z31SendControlDefGetActionProcPartP6HIViewsmPsPh",
    "ACTION": "_InvokeControlActionUPP",
    "FIND_VIEW": "__ZN6HIView10FindHIViewEP16OpaqueControlRef",
    "VIEW_WINDOW": "__ZN6HIView12GetWindowRefEv",
    "WINDOW_VISIBLE": "_IsWindowVisible",
    "CAPTURE_WINDOW": "_ShouldPassMouseDownWindowToTrackMouseLocationWithOptions",
    "CONVERT_POINT": "__ZN6HIView20ConvertPointFromViewER7CGPointPS_",
    "DEFAULT_BUTTON": "_GetWindowDefaultButton",
    "CLICK_WITHOUT_WINDOW": "_ShouldIgnoreVisibilityForControlTracking",
    "OVERRIDDEN_HANDLER": "__ZN6HIView22IsOurHandlerOverriddenEmmm",
    "AUTO_TOGGLE": "__ZN6HIView18GetAutoToggleValueEsPl",
    "SCROLL_TO_POINT": "__Z39SendControlDefGetScrollToHereStartPointP6HIViewRK7CGPointmPS1_",
    "EVENT_TARGET": "__ZN8HIObject14GetEventTargetEv",
    "EVENT_INSTALL": "_InstallEventHandler",
    "EVENT_REMOVE": "_RemoveEventHandler",
    "EVENT_CREATE": "_CreateEvent",
    "EVENT_GET": "_GetEventParameter",
    "EVENT_SET": "_SetEventParameter",
    "EVENT_RELEASE": "_ReleaseEvent",
    "EVENT_SEND": "_SendEventToEventTarget",
    "EVENT_SEND_WITH_OPTIONS": "_SendEventToEventTargetWithOptions",
    "EVENT_NEXT": "_CallNextEventHandler",
    "EVENT_TIME": "_GetCurrentEventTime",
    "MODIFIERS": "_GetCurrentKeyModifiers",
    "BUTTON_STATE": "_GetCurrentEventButtonState",
    "POINTER_TRACK": "_TrackMouseLocationWithOptions",
    "COALESCING_PUSH": "__PushMouseCoalescingState",
    "COALESCING_POP": "__RemoveMouseCoalescingState",
    "POOL_PUSH": "_HIPushAutoreleasePool",
    "POOL_POP": "_HIPopAutoreleasePool",
    "GLYPH_NORMALIZE": "_NormalizeGlyphState",
    "GLYPH_RESTORE": "_RestoreGlyphState",
    "ANIMATION_TIMEOUT": "_RecordAnimationTimeout",
    "GET_PORT": "_GetPort",
    "SET_PORT": "_SetPort",
}
MENU = {
    "MENU_PARAMETERS": "_HIMouseTrackingGetParameters",
    "MENU_MODE": "__Z15SetTrackingModeP14MenuSelectData9TrackMode",
    "MENU_FLASH": "__Z13FlashFeedbackP14MenuSelectData",
    "MENU_SELECT": "__ZN10HIMenuView15SimulateHitSelfEsmPs",
    "MENU_ENCODED_REF": CARBON["ENCODED_REF"],
}
MENU_SERVICES = {
    "MENU_EVENT_TIME": "_GetEventTime",
    "MENU_TRACKING_STATUS": "__Z18SendTrackingStatusmP8MenuDatammmmh",
    "MENU_PRIMARY_VIEW": "__ZN8MenuData14GetPrimaryViewEv",
    "MENU_VIEW_PROPERTY": "_GetControlSystemProperty",
    "MENU_VIEW_CLICK": "_HIViewSimulateClick",
    "MENU_OWNER": "_GetControlOwner",
    "MENU_FOCUS": "_SetKeyboardFocus",
    "MENU_FLUSH": "_HIWindowFlush",
    "MENU_WAIT": "_RunCurrentEventLoopInMode",
}
HITOOLBOX = "Frameworks/Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/HIToolbox"
QD = "Frameworks/ApplicationServices.framework/Versions/A/Frameworks/QD.framework/Versions/A/QD"
PIC = re.compile(r"\[(E[BCD]X)\s*\+\s*(0x[0-9a-f]+|\d+)(?:\]|\s)")
THUNKS = {bytes.fromhex(code): register for code, register in (
    ("8b1c24c3", "EBX"), ("8b0c24c3", "ECX"), ("8b1424c3", "EDX"))}


def in_section(image, segment, section, address):
    start, size = image.sections.get((segment, section), (0, 0))
    return start <= address < start + size


def data_at(image, address, size):
    for _, base, mem_size, offset, file_size in image.segments:
        relative = address - base
        if 0 <= relative < mem_size and relative + size <= mem_size:
            length = max(0, min(size, file_size - relative))
            return image.data[offset + relative:offset + relative + length].ljust(size, b"\0")
    raise ValueError(f"Data reference outside the image at {address:#x}")


def cstring(image, address):
    return data_at(image, address, 192).split(b"\0", 1)[0].decode("ascii")


def code_blocks(label, address, machine):
    if label in APPKIT_JUMP_TABLES:
        start, length, _ = APPKIT_JUMP_TABLES[label]
        return ((address, machine[:start]), (address + start + length, machine[start + length:]))
    return ((address, machine),)


def lift_routines(image, selected, context):
    start, size = image.sections[b"__TEXT", b"__text"]
    boundaries = sorted({address for address in image.symbols.values() if start <= address < start + size}
                        | {start + size})
    for label, name in selected.items():
        address = image.symbols[name]
        if not start <= address < start + size:
            yield label, name, address, b"", []
            continue
        end = next(boundary for boundary in boundaries if boundary > address)
        machine = image.bytes_at(address, end - address)
        ops = [op for pc, block in code_blocks(label, address, machine) for op in context.translate(block, pc).ops]
        marks = [op.inputs[0] for op in ops if op.opcode.name == "IMARK"]
        if not marks or marks[-1].offset + marks[-1].size != end:
            raise ValueError(f"Incomplete translation of {name}")
        yield label, name, address, machine, ops


def pic_references(instructions, thunks):
    pc = None
    register = None
    for ins in instructions:
        if ins.mnem == "CALL" and ins.body.startswith("0x"):
            base = thunks.get(int(ins.body, 0))
            if base:
                register = base
                pc = ins.addr.offset + ins.length
        match = PIC.search(ins.body)
        if match and match[1] == register:
            yield (pc + int(match[2], 0)) & 0xffffffff


def emit_data(c, data):
    print("static const struct { U4 address; U1 bytes[16]; } image_data[] = {", file=c)
    for address, value in sorted(data.items()):
        print(f"    {{0x{address:x}u, {{{', '.join(hex(b) for b in value)}}}}},", file=c)
    print("};", file=c)
    print('#include "control-data.inc"', file=c)


def log_constants(image, ops, data, guest_names, text_strings):
    # Disk Utility uses absolute addresses for its selectors, classes and literals.
    refs = {arg.offset for op in ops for arg in op.inputs if arg.space.name in ("ram", "const")}
    for ref in sorted(refs):
        if any(in_section(image, b"__OBJC", section, ref) for section in (b"__message_refs", b"__cls_refs")):
            data[ref] = data_at(image, ref, 16)
            value, = struct.unpack_from("<I", data[ref])
            guest_names[value] = cstring(image, value)
        elif in_section(image, b"__DATA", b"__cfstring", ref):
            _, _, chars, count = struct.unpack("<4I", data_at(image, ref, 16))
            text_strings[ref] = data_at(image, chars, count).decode("ascii")
        elif any(in_section(image, b"__TEXT", section, ref) for section in (b"__literal4", b"__literal8")):
            data[ref] = data_at(image, ref, 16)


def emit_appkit(app, foundation, utility, output, scroller=False):
    if (app.sha256, foundation.sha256) != (APPKIT_SHA256, FOUNDATION_SHA256):
        raise ValueError("Expected the 8H1619 i386 AppKit and Foundation slices")

    context = pypcode.Context("x86:LE:32:default")
    foundation_names = SCROLLER_FOUNDATION if scroller else FOUNDATION
    bound_geometry = {foundation.symbols[symbol] for symbol in foundation_names}
    compiled, imports, data, guest_names, strings, text_strings, jumps = {}, {}, {}, {}, {}, {}, {}
    app_constants = ("_NSAccessibilityValueChangedNotification",)
    if not scroller:
        app_constants += ("_NSDragCancelLimitDefault",)
    foundation_constants = ("_NSZeroPoint", "_NSZeroRect", "_NSZeroSize",
                            "_NSObjectMapValueCallBacks", "_NSIntMapKeyCallBacks") if scroller else (
        "_NSZeroPoint", "_NSZeroRect")
    for image, constants in ((foundation, foundation_constants), (app, app_constants)):
        for name in constants:
            address = image.symbols[name]
            data[address] = data_at(image, address, 16)
    roots = {}
    app_roots = SCROLLER if scroller else dict(
        APPKIT, NSAPP="_NSApp", TRACKING_MODE="_NSEventTrackingRunLoopMode",
        FOCUS_ALLOCATOR="_kCFAllocatorMallocZone", FIND_PASTEBOARD_NAME="_NSFindPboard",
        FIND_PASTEBOARD_TYPE="_NSStringPboardType")
    for image, selected in ((app, app_roots),
                            (foundation, {symbol[1:].upper(): symbol for symbol in foundation_names})):
        symbols = {address: name for name, address in image.symbols.items()}
        thunks = {address: "E" + name[-2:].upper() for address, name in symbols.items() if "get_pc_thunk." in name}
        for label, name, address, machine, ops in lift_routines(image, selected, context):
            roots[label] = address
            if not machine:
                continue
            compiled[address] = name, ops
            if label in APPKIT_JUMP_TABLES:
                offset, length, pic = APPKIT_JUMP_TABLES[label]
                table = machine[offset:offset + length]
                targets = {address + pic + entry[0] for entry in struct.iter_unpack("<i", table)}
                marks = {op.inputs[0].offset for op in ops if op.opcode.name == "IMARK"}
                if not targets <= marks:
                    raise ValueError(f"Invalid {name} jump table")
                jumps[address] = sorted(targets)
                for at in range(offset, offset + length, 16):
                    data[address + at] = data_at(image, address + at, 16)
            instructions = [ins for pc, block in code_blocks(label, address, machine)
                            for ins in context.disassemble(block, pc).instructions]
            for ref in pic_references(instructions, thunks):
                data[ref] = data_at(image, ref, 16)
                value = struct.unpack_from("<I", data[ref])[0]
                if any(in_section(image, b"__OBJC", section, ref)
                       for section in (b"__message_refs", b"__cls_refs")):
                    guest_names[value] = cstring(image, value)
                if image is app and in_section(image, b"__DATA", b"__cfstring", ref):
                    _, _, chars, count = struct.unpack("<4I", data[ref])
                    if count == 1:
                        strings[ref] = data_at(image, chars, 1)[0]
                    if label.startswith("FIND_") or label == "MATRIX_KEY":
                        text_strings[ref] = data_at(image, chars, count).decode("ascii")
            for op in ops:
                if op.opcode.name not in ("CALL", "BRANCH", "CBRANCH") or op.inputs[0].space.name != "ram":
                    continue
                target = op.inputs[0].offset
                if address <= target < address + len(machine):
                    continue
                stub = image.bytes_at(target, 5)
                if stub[:4] in THUNKS:
                    compiled[target] = "i386 PIC thunk", context.translate(stub[:4], target).ops
                elif stub[0] == 0xe9:
                    # Prebound jump-table entries can point into Foundation.
                    destination = (target + 5 + struct.unpack_from("<i", stub, 1)[0]) & 0xffffffff
                    if destination in bound_geometry:
                        compiled[target] = "bound Foundation stub", context.translate(stub, target).ops
                    else:
                        imports[target] = symbols.get(destination, f"{destination:#x}")
                else:
                    imports[target] = symbols.get(target, f"{target:#x}")

    if scroller:
        data[foundation.symbols["_NSObjectMapValueCallBacks"] + 16] = data_at(
            foundation, foundation.symbols["_NSObjectMapValueCallBacks"] + 16, 16)
        # These arrays are read with indexed PIC operands, so the individual
        # elements do not appear among the translator's fixed PIC references.
        for name in ("___NSThemeArrowsInset", "___NSThemeArrowsLengths", "_gThemeResourceTable"):
            table = app.symbols[name]
            end = min(value for value in app.symbols.values() if value > table)
            for address in range(table, end, 16):
                data[address] = data_at(app, address, 16)
        # These CFStrings belong to the translated preference branch.
        for ref in data:
            if in_section(app, b"__DATA", b"__cfstring", ref):
                _, _, chars, count = struct.unpack("<4I", data[ref])
                value = data_at(app, chars, count).decode("ascii")
                if value in ("Single", "DoubleMin", "DoubleBoth", "AppleScrollBarVariant"):
                    roots[f"SC_PREF_{value.upper()}"] = ref
    else:
        if utility.sha256 != DISK_UTILITY_SHA256:
            raise ValueError("Expected the 8H1619 i386 Disk Utility slice")
        for label, (address, end, name) in LOG_METHODS.items():
            ops = context.translate(utility.bytes_at(address, end - address), address).ops
            last = next(op.inputs[0] for op in reversed(ops) if op.opcode.name == "IMARK")
            if last.offset + last.size != end:
                raise ValueError(f"Incomplete translation of {name}")
            roots[label] = address
            compiled[address] = name, ops
            log_constants(utility, ops, data, guest_names, text_strings)
        imports.update(LOG_IMPORTS)
        roots.update(LOG_NSAPP_PTR=0x4902c, LOG_FILE_SIZE_PTR=0x49100)

    with output.open("w") as c:
        print("#define _GNU_SOURCE", file=c)
        if scroller:
            print("#define TIGER_SCROLLER_RUNTIME", file=c)
        emit_native(c, compiled, jumps)
        for label, address in roots.items():
            print(f"#define {label} 0x{address:x}u", file=c)
        if not scroller:
            cadence, = struct.unpack("<d", app.bytes_at(app.symbols["__NSUIHeartBeatCycle"], 8))
            print(f"static const double heartbeat_interval = {cadence!r};", file=c)
        for tag, values in (("imports", imports), ("guest_names", guest_names)):
            print(f"static const struct {{ U4 address; const char *name; }} {tag}[] = {{", file=c)
            for address, name in sorted(values.items()):
                print(f"    {{0x{address:x}u, {json.dumps(name)}}},", file=c)
            print("};", file=c)
        print("static const struct { U4 address; const char *json; } text_strings[] = {", file=c)
        for address, value in sorted(text_strings.items()):
            print(f"    {{0x{address:x}u, {json.dumps(json.dumps([value]))}}},", file=c)
        print("};", file=c)
        print("static const struct { U4 address; U1 value; } strings[] = {", file=c)
        for address, value in sorted(strings.items()):
            print(f"    {{0x{address:x}u, {value}}},", file=c)
        print("};", file=c)
        emit_data(c, data)
        print('#include "scroller_host.inc"' if scroller else '#include "appkit_host.inc"', file=c)
    print(f"Compiled {len(compiled)} i386 entry points to C")


def emit_carbon(image, output, quickdraw=None):
    if image.sha256 != HITOOLBOX_SHA256:
        raise ValueError("Expected the 8H1619 i386 HIToolbox slice")
    context = pypcode.Context("x86:LE:32:default")
    compiled, roots, data = {}, {}, {}
    selected, services = (MENU, MENU_SERVICES) if quickdraw else (CARBON, CARBON_SERVICES)
    stubs = {image.symbols[services[label]]: label for label in ("GET_PORT", "SET_PORT") if label in services}
    imports = {label: image.symbols[name] for label, name in services.items() if image.symbols[name] not in stubs}
    routines = list(lift_routines(image, selected, context))
    if quickdraw:
        if quickdraw.sha256 != QD_SHA256:
            raise ValueError("Expected the 8H1619 i386 QuickDraw slice")
        rect_calls = {name: name for name in ("_InsetRect", "_PtInRect")}
        for _, name, address, _, ops in lift_routines(quickdraw, rect_calls, context):
            compiled[address] = name, ops
        # The mode-zero mouse-up branch of IsUserStillTracking. The caller
        # supplies the event and consumes either exit back to its own loop.
        tracking = image.symbols["__Z19IsUserStillTrackingP14MenuSelectDataPh"]
        start, stop = tracking + 0xe9a, tracking + 0xfc9
        machine = image.bytes_at(start, stop - start)
        routines.append(("MENU_OPEN_RELEASE", "IsUserStillTracking mouse-up branch", start, machine,
                         context.translate(machine, start).ops))
        roots.update(MENU_TRACKING_PIC=tracking + 0x11, MENU_RELEASE=tracking + 0x13b1,
                     MENU_CONTINUE=tracking + 0x13b8)
        sign_mask = roots["MENU_TRACKING_PIC"] + 0x23233d
        data[sign_mask] = data_at(image, sign_mask, 16)
    for label, name, address, machine, ops in routines:
        if not machine:
            raise ValueError(f"HIToolbox entry point is outside the text section: {name}")
        compiled[address] = name, ops
        roots[label] = address
        instructions = context.disassemble(machine, address).instructions
        thunks = {}
        for ins in instructions:
            if ins.mnem != "CALL" or not ins.body.startswith("0x"):
                continue
            target = int(ins.body, 0)
            stub = image.bytes_at(target, 5)
            if stub[:4] in THUNKS:
                compiled[target] = "i386 PIC thunk", context.translate(stub[:4], target).ops
                thunks[target] = THUNKS[stub[:4]]
            elif stub[0] == 0xe9:
                destination = (target + 5 + struct.unpack_from("<i", stub, 1)[0]) & 0xffffffff
                if destination in stubs:
                    imports[stubs[destination]] = target
                elif quickdraw and destination in compiled:
                    compiled[target] = "bound QuickDraw stub", context.translate(stub, target).ops
        for ref in pic_references(instructions, thunks):
            data[ref] = data_at(image, ref, 16)
    roots.update(imports)
    if not quickdraw:
        roots["BUTTON_VTABLE"] = image.symbols["__ZTV12HIPushButton"] + 8
        vtable_methods = roots["BUTTON_VTABLE"] + 0x80
        data[vtable_methods] = data_at(image, vtable_methods, 16)
    with output.open("w") as c:
        print("#define _GNU_SOURCE", file=c)
        emit_native(c, compiled)
        for label, address in roots.items():
            print(f"#define {label} 0x{address:x}u", file=c)
        emit_data(c, data)
        host = "menu_host.inc" if quickdraw else "carbon_host.inc"
        print(f'#include "{host}"', file=c)
    print(f"Compiled {len(compiled)} HIToolbox entry points to C")


def generate(iso, output, carbon=False, menu=False, scroller=False):
    with iso.open("rb") as disk, tempfile.TemporaryDirectory(dir=output.parent) as directory:
        dvd = TigerDVD(disk)
        version = plistlib.loads(dvd.file("CoreServices/SystemVersion.plist"))
        if version.get("ProductBuildVersion") != "8H1619":
            raise ValueError("Expected Intel Tiger build 8H1619")
        generated = Path(directory) / "control.c"
        if carbon or menu:
            file = Path(directory) / "HIToolbox"
            file.write_bytes(dvd.file(HITOOLBOX))
            qd = None
            if menu:
                qd_file = Path(directory) / "QD"
                qd_file.write_bytes(dvd.file(QD))
                qd = MachO(qd_file)
            emit_carbon(MachO(file), generated, qd)
        else:
            images = []
            for name in ("AppKit", "Foundation"):
                file = Path(directory) / name
                file.write_bytes(dvd.file(f"Frameworks/{name}.framework/Versions/C/{name}"))
                images.append(MachO(file))
            utility = None
            if not scroller:
                file = Path(directory) / "DiskUtility"
                file.write_bytes(dvd.fork(dvd.entries[DISK_UTILITY]))
                utility = MachO(file)
            emit_appkit(*images, utility, generated, scroller)
        generated.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--carbon", action="store_true", help="compile the direct Carbon button check")
    mode.add_argument("--menu", action="store_true", help="compile the Carbon popup input library")
    mode.add_argument("--scroller", action="store_true", help="compile the AppKit scroller provider")
    args = parser.parse_args()
    try:
        generate(args.iso, args.output, args.carbon, args.menu, args.scroller)
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, f"Tiger control translation failed: {exc}\n")
