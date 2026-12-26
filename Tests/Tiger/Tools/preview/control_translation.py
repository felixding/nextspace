"""Recover the control rules and theme resource selections for the Intel DVD fixture."""
import re
import struct

import pypcode
from tiger_iso import MachO


def value(image, addr, fmt):
    return struct.unpack("<" + fmt, image.bytes_at(addr, struct.calcsize("<" + fmt)))[0]


def instructions(context, image, start, end):
    return context.disassemble(image.bytes_at(start, end - start), start).instructions


def immediate(context, image, addr):
    ins = context.disassemble(image.bytes_at(addr, 15), addr, max_instructions=1).instructions[0]
    if ins.mnem != "MOV":
        raise ValueError(f"Expected immediate move at {addr:#x}")
    return int(ins.body.split(",")[1], 0)


def real(bits):
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def pic_address(pic, operand):
    displacement = re.search(r"\[EBX \+ (0x[0-9a-f]+)\]", operand)
    if not displacement:
        raise ValueError(f"Missing i386 constant reference in {operand}")
    return (pic + int(displacement[1], 16)) & 0xffffffff


def pic_constant(context, image, pic, addr, fmt):
    ins = context.disassemble(image.bytes_at(addr, 15), addr, max_instructions=1).instructions[0]
    return value(image, pic_address(pic, ins.body), fmt)


def pulse_expression(context, app, pic):
    # Input XMM1 is the elapsed time after AppKit's stall correction. Lift the
    # arithmetic through the last binary32 store, including its imported cosine.
    values = {"XMM1": "seconds"}
    for ins in instructions(context, app, 0x922053b9, 0x92205409):
        op = ins.mnem
        args = [a.strip() for a in ins.body.split(",")]
        if op == "CALL":
            stub = int(args[0], 16)
            if app.bytes_at(stub, 1) != b"\xe9" or stub + 5 + value(app, stub + 1, "i") != app.symbols["_cos"]:
                raise ValueError("Unexpected call in the Tiger heartbeat")
            values["ST0"] = "std::cos(" + values["qword ptr [ESP]"] + ")"
            continue
        if op == "FSTP":
            values[args[0].replace("double ptr", "qword ptr")] = values["ST0"]
            continue
        dst, src = args
        if "[EBX +" in dst:
            if op != "MOVSS":
                raise ValueError("Unexpected heartbeat output")
            return values[src]
        source = (repr(value(app, pic_address(pic, src), "f" if "dword" in src else "d"))
                  if "[EBX +" in src else values[src])
        if op in ("MULSD", "DIVSD", "SUBSD"):
            operator = {"MULSD": "*", "DIVSD": "/", "SUBSD": "-"}[op]
            values[dst] = f"({values[dst]} {operator} {source})"
        elif op in ("MOVSD", "CVTSS2SD"):
            values[dst] = source
        elif op == "CVTSD2SS":
            values[dst] = f"static_cast<float>({source})"
        else:
            raise ValueError(f"Unsupported heartbeat instruction {op}")
    raise ValueError("Incomplete Tiger heartbeat")


def theme_images(app, hit):
    # _GetThemeImage keys encode the bezel part, tint and control state.
    start = app.symbols["_gThemeResourceTable"]
    stop = min(v for v in app.symbols.values() if v > start)
    rows = struct.iter_unpack("<IHH", app.bytes_at(start, stop - start))
    table = {key: (resource, frame) for key, resource, frame in rows if resource}
    hit_table = hit.symbols["__ZZ22_ThemeImageMapToActualE8mapTable"]
    return {
        "button": [(table[0x180000 | s], table[0x182000 | s]) for s in (0, 2, 4, 1)],
        # Regular NSSwitchButton: released and held in Aqua/Graphite, plus disabled in Clear.
        "checkbox": [table[0x80000 + ((tint - 1) << 16) + state + phase]
                     for tint in (1, 6, 7) for phase in ((0, 2, 4) if tint == 7 else (0, 2))
                     for state in (0, 0x10, 0x20)],
        "popup": [(table[0x500000 | s], table[0x502000 | s], table[tint | s])
                  for s, tint in ((0, 0x501000), (2, 0x501000), (4, 0x501000), (0, 0x561000))],
        "popup-inactive-pressed": table[0x561002],
        "slider": [[table[0x380000 | s] for s in (0, 2, 4)]] +
                  [[table[part | s] for s in (0, 4)] for part in (0x400000, 0x402000, 0x400100, 0x402100)],
        "window-title": [(table[0xa00000 | s], table[0xa02000 | s]) for s in (0, 3, 1)],
        # NSWindow._gradientImage and _texturePattern request parts 122 and 123.
        "window-metal": (table[0x3d01000], table[0x3d82000]),
        # NSGrayFrame has separate bevels and alpha masks for its four corners.
        "window-metal-frame": [table[(part << 19) | (mode << 12)]
                               for part, modes in ((125, (1, 7, 3, 5, 2, 6, 8, 4)),
                                                   (126, (1, 7, 3, 5))) for mode in modes],
        # +[NSWindow standardWindowButton:forStyleMask:] selects 127–129
        # for standard windows. Parts 25–27 contain the legacy 19×19 artwork.
        "window-controls": [[table[(part << 19) | s] for s in states] for part, states in (
            (127, (0, 2, 3, 1, 4, 9, 5, 7, 8)),
            (128, (0, 2, 3, 1, 4, 9)), (129, (0, 2, 3, 1, 4, 9)))],
        # NSTabView uses parts 139 (unselected and pressed) and 138 (selected).
        # Its inactive selection combines tint 7 with image state 3.
        "tabs": [[table[key + offset] for offset in (0, 0x2000, 0x1000, 0x6000)]
                 for key in (139 << 19, 138 << 19, (138 << 19) + 0x60003, (139 << 19) + 2)],
        "arrows": table[0x600000][0], "menu-mark": table[0x4d00000][0],
        "menu-fill": table[0x1600000][0],
        # HIThemeDrawMenuBarBackground and HIThemeDrawAppleMenuTitle.
        "menu-bar": tuple(value(hit, hit_table + i * 56, "H") for i in (78, 79, 80, 86)),
        # HIThemeDrawMenuItemInternal's selection image, normal appearance column.
        "menu-selection": value(hit, hit_table + 82 * 56, "H"),
        # Submenu and scrolling arrows, then HIThemeDrawMenuSeparator's divider.
        "menu-arrow": value(hit, hit_table + 83 * 56, "H"),
        "menu-scroll-down": value(hit, hit_table + 84 * 56, "H"),
        "menu-scroll-up": value(hit, hit_table + 84 * 56 + 2, "H"),
        "menu-divider": value(hit, hit_table + 85 * 56, "H"),
    }


def translate_controls(directory, destination):
    app, hit, hi = [MachO(directory / name) for name in ("AppKit", "HIToolbox", "HIServices")]
    expected = ("163799728e45c77c58f376812b4c8d8ff0e187e70d4ee7a3215b7184f2f5c7a8",
                "6d70d901126783a519d789b0e3f070d9dccbb6adb1946d25c150ce5fe6de7222",
                "bbe616011b98fa1d428f9af6c5b12756d905b6d6f9c46a9ee9aaa20286d57c4a")
    if tuple(m.sha256 for m in (app, hit, hi)) != expected:
        raise ValueError("Unexpected Intel Tiger control framework")
    ctx = pypcode.Context("x86:LE:32:default")
    pulse_pic, click_pic, bezel_pic, tracking_pic = 0x92205290, 0x92168b41, 0x9211bfa6, 0x9219925e
    font_table = hi.symbols["_sFont"]
    roman = {fid: int(size) for script, fid, size, _, _, _ in
             struct.iter_unpack("<iifiii", hi.bytes_at(font_table, 24 * 30)) if script == 0}
    for arg, sel, expected_flag in ((0x9221c8c6, 0x9221c8ce, 1), (0x9221d21d, 0x9221d225, 0)):
        selector = pic_constant(ctx, app, 0x9221c3fa, sel, "I")
        method = b"_blockHeartBeat:\0"
        if app.bytes_at(selector, len(method)) != method or immediate(ctx, app, arg) != expected_flag:
            raise ValueError("Unrecognized popup heartbeat control")
    metric_table = hit.symbols["__ZZ14GetThemeMetricE13kThemeMetrics"]
    metrics = struct.unpack("<139i", hit.bytes_at(metric_table, 139 * 4))
    constants = {
        "buttonFont": int(real(immediate(ctx, app, 0x920960a0))),
        "popupFont": roman[0], "menuFont": roman[101],
        "heartbeatMs": round(1000 * value(app, app.symbols["__NSUIHeartBeatCycle"], "d")),
        "maxPulseStep": pic_constant(ctx, app, pulse_pic, 0x92205373, "d"),
        "pulsePeriod": pic_constant(ctx, app, pulse_pic, 0x922053c9, "f"),
        "keyFlashMs": round(1000 * pic_constant(ctx, app, click_pic, 0x92168e0d, "d")),
        "lightCutoff": pic_constant(ctx, app, bezel_pic, 0x9211c554, "d"),
        "darkCutoff": pic_constant(ctx, app, bezel_pic, 0x9211c5c2, "d"),
        "hitInsetX": int(real(immediate(ctx, app, 0x92199377))),
        "hitBaseHeight": pic_constant(ctx, app, tracking_pic, 0x9219932f, "f"),
        "hitHeightFactor": pic_constant(ctx, app, tracking_pic, 0x9219933c, "f"),
        "hitShiftY": int(real(immediate(ctx, app, 0x9219940c))),
        # Mark column width plus text leading margin, then the mark indent.
        "menuTextLeft": metrics[63] + metrics[66], "menuMarkLeft": metrics[65],
        "menuTextRight": metrics[67],
        "shadowOffset": immediate(ctx, hit, 0x91baa0b2),
        "shadowDensity": real(immediate(ctx, hit, 0x91baa0c2)),
    }
    with (destination / "control-rules.h").open("w") as out:
        print("// Generated from the 8H1619 i386 control frameworks.\n#pragma once\n#include <cmath>", file=out)
        print("namespace TigerRules {", file=out)
        for name, val in constants.items():
            print(f"inline constexpr auto {name} = {val!r};", file=out)
        print("inline float pulseWeight(double seconds) { return " +
              pulse_expression(ctx, app, pulse_pic) + "; }", file=out)
        print("}", file=out)
    return theme_images(app, hit)
