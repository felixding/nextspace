"""Verify stock rounded NSButton hit geometry against Intel Tiger AppKit."""

from math import ceil
from pathlib import Path
from struct import unpack
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from original import alert_cells, digest, dvd_inputs, lists_cells
from appkit import HASHES
from events import Events


def contains(rect, point):
    x, y, width, height = rect
    return x <= point[0] < x + width and y <= point[1] < y + height


def native_call(events, address):
    opcode, displacement = unpack("<Bi", events.app.bytes_at(address, 5))
    assert opcode == 0xe8
    return events.imports[address + 5 + displacement]


def coordinates(events):
    app = events.app
    assert digest(app.data) == HASHES["AppKit"]
    assert app.symbols["-[NSButtonCell trackMouse:inRect:ofView:untilMouseUp:]"] == 0x9219924d
    assert [native_call(events, address) for address in (0x92199349, 0x921993ae, 0x92199446, 0x921994ab)] == [
        "_floorf", "_NSInsetRect", "_NSOffsetRect", "_NSMouseInRect"]
    assert unpack("<f", app.bytes_at(0x9219925e + 0x582352, 4))[0] == 24
    assert unpack("<f", app.bytes_at(0x9219925e + 0x58235a, 4))[0] == 0.5
    assert unpack("<f", app.bytes_at(0x9219937b, 4))[0] == 5
    assert unpack("<f", app.bytes_at(0x9219940d, 4))[0] == -2


def observe(events, cell, bounds, down, release, *, drag=False):
    events.prepare(cell, width=bounds[2], height=bounds[3])
    events.bounds = bounds
    events.write(events.view + 0x18, "4f", *bounds)
    events.event_setup(cell["action"])
    moves = [(6, release)] if drag else []
    moves.append((2, release))
    return events.pointer(down, moves)


def compare(events, cell, bounds):
    x, y, width, height = bounds
    vertical = max(0, ceil((height - 24) / 2))
    hit = (x + 5, y + vertical - (2 if vertical else 0), width - 10, height - 2 * vertical)
    left, top, inner_width, inner_height = hit
    center = (x + width / 2, y + height / 2)
    right, bottom = left + inner_width, top + inner_height
    points = {center, *((xx, center[1]) for xx in (left - .25, left, right - .25, right, right + .25)),
              *((center[0], yy) for yy in (top - .25, top, bottom - .25, bottom, bottom + .25))}
    count = 0
    for point in sorted(points):
        if not contains(bounds, point):
            continue
        result = observe(events, cell, bounds, point, center)
        admitted = contains(hit, point)
        assert events.initial_hit_rect == (hit, 1), (cell["action"], bounds, hit, events.initial_hit_rect)
        assert result["track_rects"] == ([(bounds, 0)] if admitted else []), (bounds, point, result)
        assert sum(event[0] == "action" for event in result["delivery"]) == int(admitted), (bounds, point, result)
        count += 1

    if contains(hit, center):
        for release in ((x, y), (x + width - .25, y + height - .25), (x + width, center[1]),
                        (center[0], y + height)):
            result = observe(events, cell, bounds, center, release, drag=True)
            assert result["track_rects"] == [(bounds, 0)], (bounds, release, result)
            assert sum(event[0] == "action" for event in result["delivery"]) == int(contains(bounds, release)), (
                bounds, release, result)
            count += 1
    return count


def verify():
    events = Events(dvd_inputs())
    coordinates(events)
    alert, lists = alert_cells(), lists_cells()
    cells = (alert["Cancel"], alert["Yes"], lists["Cancel"], lists["OK"])
    sizes = ((96, 34), (91, 34), (70, 32), (68, 28), (68, 29), (68.5, 30.5), (68, 33), (68, 25),
             (68, 27), (68, 24), (40, 23.5), (39, 32), (32, 32), (11, 16), (10, 32), (9, 28))
    count = sum(compare(events, cell, (x, y, width, height))
                for cell in cells for x, y in ((0., 0.), (7.25, 11.5)) for width, height in sizes)
    print(f"Verified {count} Intel mouse-down and tracking boundaries across 128 regular and small button allocations.")


if __name__ == "__main__":
    verify()
