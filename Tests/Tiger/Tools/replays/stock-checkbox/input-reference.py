"""Exercise original stock checkbox tracking and action dispatch."""
from itertools import product
from pathlib import Path
from struct import pack, unpack
import sys

EVIDENCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(EVIDENCE / path) for path in
                ("checkbox-draw-trace", "ordinary-push-button-reference")]
from appkit import dvd_inputs, switch_cells
from events import Events

CALLBACK = "checkboxChanged:"
BOUNDS = (0., 0., 97., 18.)
INDICATOR = (0., 0., 18., 18.)
INSIDE, OUTSIDE = (27., 9.), (97., 9.)
POINTER = {
    "click": [(2, INSIDE)],
    "cancel": [(6, OUTSIDE), (2, OUTSIDE)],
    "reenter": [(6, OUTSIDE), (6, INSIDE), (2, INSIDE)],
}
RELEASE = ("draw", False, INDICATOR)
PRESS = ("draw", True, INDICATOR)
FLUSH = ("flush",)
ACTION = ("action", CALLBACK, True)
HELD_PAINT = ("draw", True, None)
ACCEPT = [HELD_PAINT, FLUSH, ACTION, RELEASE, FLUSH]
DELIVERIES = {
    "click": [PRESS, *ACCEPT],
    "cancel": [PRESS, RELEASE],
    "reenter": [PRESS, RELEASE, PRESS, *ACCEPT],
    "space": [HELD_PAINT, HELD_PAINT, FLUSH, ACTION, ("wait", .1), ("draw", False, None)],
    "unfocused-space": [],
}
VALUES = ((False, 0), (False, 1), (True, 0), (True, 1), (True, -1))


def verify():
    inputs = dvd_inputs()
    _, _, fields = switch_cells(inputs["find"])[1]
    assert fields["NSContents"] == "Ignore Case"
    cell = Events(inputs)
    cell.versions = None
    # Keep the native NSControl and NSCell tracking and state instructions.
    # Recording the draw boundary here gives independent action ordering.
    for selector in ("_updateCellImage:", "updateCell:"):
        cell.on("NSButton", selector, 1, lambda _, target: cell.draw_observation(target))
    cell.bounds = BOUNDS
    cell.write(cell.view + 0x18, "4f", *cell.bounds)

    count = 0
    for mode, (mixed, state), enabled, active in product(DELIVERIES, VALUES, (False, True), (False, True)):
        focus = mode == "space"
        cell.main = cell.paused = False
        cell.focus = focus
        cell.reset_recording()
        cell.configure(fields, state=state, enabled=enabled, focus=focus, active=active)
        cell.call("-[NSCell(NSCellMixedState) setAllowsMixedState:]", cell.cell, 0, int(mixed))
        cell.event_setup(CALLBACK)
        if mode in POINTER:
            moves = POINTER[mode]
            result = cell.pointer(INSIDE, moves)
            tracking_passes = 2 if mode == "reenter" else 1
            assert result["track_rects"] == ([(BOUNDS, 0)] * tracking_passes if enabled else [])
            assert result["unconsumed_events"] == (0 if enabled else len(moves))
        else:
            result = cell.press(" ")
            assert result["handled"] is focus

        expected = DELIVERIES[mode] if enabled else []
        assert result["delivery"] == expected, (mode, mixed, state, enabled, active, result)
        assert not cell.held()
        raw, _ = cell.call("-[NSCell state]", cell.cell, 0)
        value, = unpack("<i", pack("<I", raw))
        if ACTION in expected:
            next_state = {0: -1, -1: 1, 1: 0}[state] if mixed else 1 - state
        else:
            next_state = state
        assert value == next_state, (mode, mixed, state, value, next_state)
        count += 1
    assert count == 100
    print(f"Intel Tiger 8H1619 checkbox: {count} original pointer and Space action cases.")


if __name__ == "__main__":
    verify()
