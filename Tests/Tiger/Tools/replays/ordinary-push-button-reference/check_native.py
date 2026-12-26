"""Expected outputs of the original drawing, input and Carbon routines."""

import runpy

from original import SCRATCH, digest
from appkit import art, floats
from events import Events
from modal import font_metrics
from pixels import compose_face
from push_carbon import CarbonButton


REGULAR_SIZE = (96, 34)
REGULAR_OPTIONS = {"width": 96, "height": 34, "cell_tint": 7, "key_equivalent": "\x1b",
                   "title_metrics": font_metrics(13, "Cancel")}
CLEAR = (2083, 2088)
BLUE = (2009, 2010)
GRAPHITE = (2233, 2234)


def surface_ops(output):
    return [op for op in output["operations"] if op[0] in ("image", "tile")]


def expected_parts(output, family, frame):
    parts = surface_ops(output)
    assert [op[1] for op in parts] == [(family[0], frame)] * 2 + [(family[1], frame)], parts
    assert all(op[-2:] == (2, 1.) for op in parts)
    return parts


def title_op(output):
    title, = [operation for operation in output["operations"] if operation[0] == "title"]
    return title


def cell_properties(button):
    return (button.entry("NSButtonCell", "_buttonType")[0], button.entry("NSButtonCell", "bezelStyle")[0],
            button.call("-[NSCell controlSize]", button.cell, 0)[0],
            button.call("-[NSCell alignment]", button.cell, 0)[0])


def frame_matrix(button, row, extras):
    cases = {
        "active": ({}, CLEAR, 0),
        "ordinary_heartbeat_peak": ({"pulse": 1.}, CLEAR, 0),
        "main_only": ({"key": False, "main": True}, CLEAR, 0),
        "inactive": ({"key": False}, CLEAR, 0),
        "shared_key_appearance": ({"key": False, "active_appearance": True}, CLEAR, 0),
        "parent_during_sheet": ({"key": False, "main": True, "active_appearance": True, "modal": True}, CLEAR, 0),
        "graphite_idle": ({"tint": 6}, CLEAR, 0),
        "disabled_blue": ({"enabled": False}, CLEAR, 2),
        "disabled_graphite": ({"enabled": False, "tint": 6}, CLEAR, 2),
        "held_blue": ({"held": True}, BLUE, 1),
        "held_graphite": ({"held": True, "tint": 6}, GRAPHITE, 1),
        "held_main_only": ({"held": True, "key": False, "main": True}, BLUE, 1),
        "keyboard_focus": ({"focus": True}, CLEAR, 0),
        "focus_in_main_only": ({"focus": True, "main": True, "key": False}, CLEAR, 0),
    }
    output, observed = {}, {}
    for name, (settings, family, frame) in cases.items():
        button.prepare(row, **(REGULAR_OPTIONS | settings))
        assert cell_properties(button) == (7, 1, 0, 2)
        result = button.draw()
        parts = expected_parts(result, family, frame)
        assert [op[3] for op in parts] == [(0., 33.), (76., 33.), (20., 1., 56., 32.)]
        assert [op[4] for op in parts] == [(0., 0., 20., 32.), (20., 0., 20., 32.), (0., 0.)]
        assert title_op(result)[2:4] == ((14., 6., 68., 17.), 1)
        assert title_op(result)[4] == ("disabledControlTextColor" if frame == 2 else "normal archive attributes")
        assert any(op[0] == "focus" for op in result["operations"]) == (name == "keyboard_focus")
        observed[name] = {"caller": result["caller"], "parts": [op[1] for op in parts],
                          "rgba": digest(compose_face(extras, result))}
        output[name] = result

    for caps, fill in (CLEAR, BLUE, GRAPHITE):
        assert art(extras, caps, 0)[:2] == (40, 32) and art(extras, fill, 0)[:2] == (8, 32)
    # The existing Blue-only atlas has identical resting and disabled pixels.
    for clear, blue in zip(CLEAR, BLUE):
        assert all(art(extras, clear, k) == art(extras, blue, k) for k in (0, 2))
        assert all(art(extras, clear, k) != art(extras, blue, k) for k in (1, 3))
    assert observed["held_blue"]["rgba"] != observed["held_graphite"]["rgba"]
    return output, observed


def geometry(button, row):
    sizes = {}
    for w, h, cap_sizes, right_x, center in (
        (32, 24, (16, 16), 16, (20., -4., -8., 32.)),
        (39, 32, (20, 19), 20, (20., 0., -1., 32.)),
        (40, 32, (20, 20), 20, (20., 0., 0., 32.)),
        (94, 24, (20, 20), 74, (20., -4., 54., 32.)),
        (128, 40, (20, 20), 108, (20., 4., 88., 32.)),
    ):
        button.prepare(row, **(REGULAR_OPTIONS | {"width": w, "height": h}))
        left, right, tile = expected_parts(button.draw(), CLEAR, 0)
        assert (left[4][2], right[4][2], right[3][0], tile[3]) == (*cap_sizes, right_x, center)
        assert right[4][0] == 40 - cap_sizes[1]
        sizes[f"{w}x{h}"] = {"caps": cap_sizes, "right_x": right_x, "tile": center}
    assert floats(button.entry("NSButtonCell", "cellSizeForBounds:", 0., 0., 34., 21.)) == (34., 32.)
    assert floats(button.entry("NSButtonCell", "cellSizeForBounds:", 0., 0., 999., 999.)) == (70., 32.)
    button.prepare(row, **REGULAR_OPTIONS)
    button.entry("NSButtonCell", "mouseEntered:", 0)
    button.entry("NSButtonCell", "mouseExited:", 0)
    assert not button.ops
    expected_parts(button.draw(), CLEAR, 0)
    return sizes


def original_focus(button, inputs, row):
    ring_type = runpy.run_path(str(SCRATCH / "checkbox-focus-transition/verify.py"))["Ring"]
    ring = ring_type(inputs)
    out = {}
    for name, tint, held, enabled, clip, color, support in (
        ("blue", 1, False, True, None, (.49, .68, .85), (3, 2, 93, 29)),
        ("graphite_held", 6, True, True, None, (.61, .67, .74), (3, 2, 93, 29)),
        ("forced_disabled_focus", 1, False, False, None, (.49, .68, .85), (4, 3, 92, 28)),
        ("ancestor_clip", 1, False, True, (25., 16., 72., 28.), (.49, .68, .85), (3, 2, 93, 29)),
    ):
        options = {"focus": True, "tint": tint, "held": held, "enabled": enabled, "focus_clip": clip}
        button.prepare(row, **(REGULAR_OPTIONS | options))
        result = button.draw()
        ops = result["operations"]
        assert [v[0] for v in ops] == ["save", "focus", "begin-layer", "image", "image", "tile",
                                      "end-layer", "restore", "title"]
        _, params, rgba = ops[1]
        assert tuple(round(v, 2) for v in rgba) == (*color, 1.)
        assert tuple(round(v, 2) for v in params[:6]) == (0, int(tint == 6), 2, .8, 2., .5)
        assert params[6:10] == (clip or (0., 0., 0., 0.))
        mask = compose_face(inputs["Extras2.rsrc"], result)[3::4]
        # The original RIP filter sees the assembled bezel as one layer.
        full = (20, 20, *REGULAR_SIZE)
        halo = ring.source_ring(mask, full, full, params, rgba)
        assert ring.allocated == [(19, 19, 98, 36), (17, 17, 102, 40)]
        assert ring.draws[-1][2] == ((25, 17, 72, 27) if clip else ring.allocated[-1])
        x, y, w, _height = ring.allocated[-1]
        xs, ys = zip(*((x + i % w - full[0], y + i // w - full[1])
                       for i, a in enumerate(halo) if int(a * ring.opacity)))
        assert (min(xs), min(ys), max(xs) + 1, max(ys) + 1) == support
        out[name] = {"color": color, "alpha_before_clip": support, "blit_rect": ring.draws[-1][2],
                     "a8_sha256": digest(halo)}
    return {"allocations": ring.allocated, "cases": out}


def button_events(inputs, alert, lists):
    events = Events(inputs)

    def pointer(x, y, moves, **settings):
        events.prepare(alert["Cancel"], **(REGULAR_OPTIONS | settings))
        events.event_setup("buttonPressed:")
        return events.pointer((x, y), moves)

    center, outside, inside = (48, 15), (110, 15), (1, 1)
    rect = (0., 0., *map(float, REGULAR_SIZE))
    hit_rect = (5., 3., 86., 24.)
    draw, clear = ("draw", True, rect), ("draw", False, rect)
    action, flush = ("action", "buttonPressed:", True), ("flush",)
    observations = {}
    for name, moves, delivery, tracks, pending in (
        ("inside_release", [(2, center)], [draw, flush, action, clear, flush], 1, 0),
        ("leave_release", [(6, outside), (2, outside)], [draw, clear], 1, 0),
        ("leave_reenter_release", [(6, outside), (6, center), (2, center)],
         [draw, clear, draw, flush, action, clear, flush], 2, 0),
        ("release_in_full_bounds", [(6, inside), (2, inside)], [draw, flush, action, clear, flush], 1, 0),
        ("disabled", [(2, center)], [], 0, 1),
    ):
        actual = pointer(*center, moves, enabled=name != "disabled")
        assert actual == {"track_rects": [(rect, 0)] * tracks, "delivery": delivery,
                          "unconsumed_events": pending}, (name, actual)
        assert events.initial_hit_rect == ((hit_rect, 1) if tracks else None)
        observations[name] = actual
    for x, y, expected in ((4, 15, False), (5, 15, True), (90, 15, True), (91, 15, False),
                           (48, 2, False), (48, 3, True), (48, 26, True), (48, 27, False)):
        actual = pointer(x, y, [(2, (x, y))])
        assert bool(actual["track_rects"]) == expected, (x, y, actual)

    keyboard = {}
    for name, row, key, equivalent, focused, enabled, handled, fires in (
        ("focused_space", alert["Cancel"], " ", None, True, True, True, True),
        ("unfocused_space", alert["Cancel"], " ", None, False, True, False, False),
        ("forced_disabled_focus_space", alert["Cancel"], " ", None, True, False, True, False),
        ("alert_escape", alert["Cancel"], "\x1b", "\x1b", False, True, True, True),
        ("alert_cancel_return", alert["Cancel"], "\r", "\x1b", True, True, False, False),
        ("alert_save_return", alert["Yes"], "\r", "\r", False, True, True, True),
        ("alert_save_enter", alert["Yes"], "\3", "\r", False, True, True, True),
        ("lists_cancel_escape", lists["Cancel"], "\x1b", "", True, True, False, False),
        ("lists_cancel_return", lists["Cancel"], "\r", "", True, True, False, False),
        ("lists_ok_return", lists["OK"], "\r", "\r", False, True, True, True),
        ("lists_ok_enter", lists["OK"], "\3", "\r", False, True, True, True),
    ):
        runtime = {"cell_tint": 7, "key_equivalent": "\x1b"} if row is alert["Cancel"] else {}
        events.prepare(row, focus=focused, enabled=enabled, default=equivalent == "\r", **runtime)
        events.event_setup(row["action"])
        actual = events.press(key, equivalent=equivalent is not None)
        expected = ([("draw", True, None), flush, ("action", row["action"], True), ("wait", .1),
                     ("draw", False, None)] if fires else [])
        assert actual == {"handled": handled, "delivery": expected}, (name, actual)
        keyboard[name] = actual
    return {"initial_hit_rect": hit_rect, "pointer": observations, "keyboard": keyboard}


def default_frames(button, alert, lists):
    output = {}
    for name, row, title, size, width, height, family, options in (
        ("alert_save", alert["Yes"], "Save", 13, 91, 34, BLUE, {}),
        ("lists_ok", lists["OK"], "OK", 11, 68, 28, (2980, 2990), {}),
        ("alert_save_graphite", alert["Yes"], "Save", 13, 91, 34, GRAPHITE, {"tint": 6}),
    ):
        results = {}
        for state, pulse, held in (("low", 0., False), ("mix", .4, False),
                                   ("high", 1., False), ("held", 0., True)):
            button.prepare(row, width=width, height=height, title=title, title_metrics=font_metrics(size, title),
                           default=True, pulse=pulse, held=held, **options)
            replay = button.draw()
            if state == "mix":
                parts = surface_ops(replay)
                assert [p[1] for p in parts] == [(family[0], 1)] * 2 + [(family[1], 1)] + [
                    (family[0], 3)] * 2 + [(family[1], 3)]
                assert [(p[-2], round(p[-1], 2)) for p in parts] == [(1, .6)] * 3 + [(13, .4)] * 3
            else:
                parts = expected_parts(replay, family, 1 if state == "low" else 3)
            results[state] = [p[1] for p in parts]
        output[name] = results
    return output


def carbon(inputs):
    theme = CarbonButton(inputs)
    output = {}
    for name, opts, state, family, frame in (
        ("active", {}, 0x80000000, BLUE, 0),
        ("held_blue", {"held": True}, 0xc0000000, BLUE, 1),
        ("held_graphite", {"held": True, "tint": 6}, 0xc0000000, GRAPHITE, 1),
        ("disabled", {"enabled": False}, 0x80000001, BLUE, 2),
        ("nonkey_active", {"key": False}, 0x80000020, BLUE, 0),
        ("inactive", {"active": False, "key": False}, 0x80000022, BLUE, 2),
        ("focused", {"focused": True}, 0x80000000, BLUE, 0),
    ):
        actual = theme.regular(**opts)
        assert actual["draw_info"] == (0, state, 25, 0, 4 if opts.get("focused") else 0)
        assert actual["background"] == (14., 26., 108., 32.)
        assert actual["label_bounds"] == (32., 30., 72., 20.)
        resources = [r[2:] for r in actual["resources"] if len(r) == 4]
        assert resources == [(family[0], frame)] * 2 + [(family[1], frame)]
        focus_flag, desc = actual["descriptors"][0]
        assert focus_flag == int(name == "focused") and [d[0] for d in desc] == [309, 310, 311]
        assert [x[1] for x in actual["graphics"] if x[0] == "_CGContextClipToRect"] == [
            (14., 22., 20., 32.), (102., 22., 20., 32.)]
        assert ("fill", (34., 22., 68., 32.)) in actual["graphics"]
        output[name] = {"draw_info": actual["draw_info"], "resources": resources, "focus_flag": focus_flag}
    return {"cases": output, "background": (14, 26, 108, 32), "label_bounds": (32, 30, 72, 20)}
