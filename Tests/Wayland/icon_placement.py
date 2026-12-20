"""Exercise the Dock's real click and drag targets across output changes."""
import json
import time
from integration import until


def primary_output(command, query):
    name = next(o["name"] for o in query("--display-state")["heads"] if o["primary"])
    return next(o for o in command("outputs") if o["name"] == name)


def dock_tiles(command):
    return sorted((w for w in command("windows") if w["visible"] and w["style"] & 192),
                  key=lambda w: w["y"])


def check_layout(command, output, crowded=False):
    def laid_out():
        tiles = dock_tiles(command)
        if len(tiles) < 2 or tiles[-1]["title"] != "Recycler":
            return None
        size = tiles[-1]["width"]
        count = len(tiles)
        gap = min(16, max(1, output["height"] - count))
        expected = min(64, (output["height"] - gap) // count)
        if size != expected or crowded and size >= 64:
            return None
        x = output["x"] + output["width"] - size
        ys = [output["y"] + index * size for index in range(count - 1)]
        ys.append(output["y"] + output["height"] - size)
        if all((w["x"], w["y"], w["width"], w["height"]) == (x, y, size, size)
               for w, y in zip(tiles, ys)):
            return tiles
        return None

    tiles = until(laid_out, "the Dock is contiguous with a gap above flush Trash")
    assert tiles[-1]["y"] > tiles[-2]["y"] + tiles[-2]["height"]
    styles = [bool(w["style"] & 128) for w in tiles[:-1]]
    assert styles == sorted(styles), "Pinned and running apps precede all previews"
    return tiles


def click_tile(command, tile, count=1):
    identifier = tile["id"]

    def hittable():
        current = next((w for w in command("windows") if w["id"] == identifier and w["visible"]), None)
        if current is None:
            return False
        x, y = current["x"] + current["width"] - 1, current["y"] + current["height"] // 2
        assert command(f"pointer {x} {y}")["ok"]
        return command(f"hit {x} {y}")["id"] == identifier

    # Layout can still move a visible tile after a window is hidden or restored.
    time.sleep(0.35)
    until(hittable, "the current Dock tile receives pointer input")
    assert command("button 272" if count == 1 else f"clicks 272 {count}")["ok"]


def track(command, icon, point, cancel=False, restart=None):
    def at(point):
        current = icon()
        return current and all(abs(current[axis] - coord) <= 1 for axis, coord in zip(("x", "y"), point))

    current = until(icon, "application icon ready for tracking")
    half = current["width"] // 2
    start = current["x"] + half, current["y"] + half
    time.sleep(0.35)
    assert command(f"pointer {start[0]} {start[1]}")["ok"]
    until(lambda: command(f"hit {start[0]} {start[1]}")["id"] == current["id"], "Dock tile receives pointer input")
    assert command("button 272 1")["ok"]
    assert command(f"pointer {start[0] + 1} {start[1] + 1}")["ok"]
    time.sleep(0.05)
    assert command("move-state")["id"] == 0, "A small pointer jitter must not start icon movement"
    assert command(f"pointer {start[0] - 16} {start[1] + 12}")["ok"]
    until(lambda: command("move-state")["id"] == current["id"], "serial-validated icon grab")
    if restart:
        restart()
        assert command("move-state")["id"] == current["id"], "Shell replacement preserves an active icon grab"
    assert command(f"pointer {point[0] + half} {point[1] + half}")["ok"]
    until(lambda: at(point), "compositor moves the icon with the logical pointer")
    if cancel:
        assert command("key 1 1")["ok"]
        assert command("key 1 0")["ok"]
    assert command("button 272 0")["ok"]
    until(lambda: command("move-state")["id"] == 0, "interactive icon grab finishes")


def check(command, query, pid, artifacts, restart=None):
    def icon():
        return next((w for w in dock_tiles(command) if w["pid"] == pid and w["style"] & 64), None)

    def at(point):
        # While finishing a swap the dragged icon can occupy the requested
        # slot before the existing pin has moved away.
        occupants = [w for w in dock_tiles(command) if (w["x"], w["y"]) == point]
        if len(occupants) == 1 and occupants[0]["pid"] == pid and occupants[0]["style"] & 64:
            return occupants[0]

    def unpinned():
        return any(a["Name"] == "WaylandProbe.GNUstep" for a in query("--undocked"))

    records = []
    original = {o["name"]: o["scale"] for o in command("outputs")}
    for scale in (120, 150, 180, 210, 240):
        for name in original:
            assert command(f"test-scale {name} {scale} 10000")["ok"]
            assert command("confirm")["ok"]
        output = primary_output(command, query)
        tiles = check_layout(command, output)
        size = tiles[0]["width"]
        pinned = tiles[1]["x"], tiles[1]["y"]
        until(lambda: at(pinned) and not unpinned(), "pinned icon follows density")
        free = output["x"] + 80, output["y"] + 100
        track(command, icon, free, cancel=True)
        until(lambda: at(pinned) and not unpinned(), "Escape preserves the pin")
        track(command, icon, free, restart=restart if scale == 150 else None)
        until(unpinned, "dragging out of the Dock removes the pin")
        temporary = pinned[0], output["y"] + size * (len(tiles) - 2)
        until(lambda: at(temporary), "the running app moves below the pins")
        if restart and scale == 120:
            restart()
            until(lambda: at(temporary) and unpinned(), "temporary icon returns after Workspace replacement")
        track(command, icon, pinned)
        until(lambda: at(pinned) and not unpinned(), "drag inserts the pin at the selected row")
        second = pinned[0], pinned[1] + size
        track(command, icon, second)
        until(lambda: at(second) and not unpinned(), "drag swaps two unlocked pins")
        track(command, icon, pinned)
        until(lambda: at(pinned) and not unpinned(), "drag restores both swapped pins")
        records.append(dict(scale=scale, pinned=pinned, temporary=temporary, pid=pid))

    for name, scale in original.items():
        assert command(f"test-scale {name} {scale} 10000")["ok"]
        assert command("confirm")["ok"]
    check_layout(command, primary_output(command, query))
    (artifacts / "icon-placement.json").write_text(json.dumps(records, indent=2) + "\n")


def check_locked(command, icon):
    before = until(icon, "locked Dock icon is mapped")
    time.sleep(0.35)
    assert command(f"pointer {before['x'] + before['width'] // 2} {before['y'] + before['height'] // 2}")["ok"]
    assert command("button 272 1")["ok"]
    assert command(f"pointer {before['x'] - 80} {before['y'] + 80}")["ok"]
    time.sleep(0.1)
    until(lambda: command("move-state")["id"] == 0, "locked Dock icon cancels the interactive grab")
    assert command("button 272 0")["ok"]

    def restored():
        current = icon()
        return current and (current["x"], current["y"]) == (before["x"], before["y"])

    until(restored, "locked pin keeps its slot")


def check_mini(command, query, pid, artifacts):
    def document():
        return next((w for w in command("windows") if w["pid"] == pid and w["width"] > 100 and
                     w["title"] == "WaylandProbe"), None)

    def mini():
        return next((w for w in dock_tiles(command) if w["pid"] != pid and w["style"] & 128 and
                     w["title"] == "WaylandProbe"), None)

    original = {o["name"]: o["scale"] for o in command("outputs")}
    records = []
    for scale in (120, 180, 240):
        for name in original:
            assert command(f"test-scale {name} {scale} 10000")["ok"]
            assert command("confirm")["ok"]
        main = document()
        assert command(f"minimize {main['id']} 1")["ok"]
        output = primary_output(command, query)
        current = until(mini, "the minimized native window has a Workspace preview")
        if scale == 240:
            name = output["name"]
            width, height = (int(output[axis] * scale / 120) for axis in ("width", "height"))
            assert command(f"resize-output {name} {width} 360")["ok"]
            output = primary_output(command, query)
            check_layout(command, output, crowded=True)
            current = mini()
        else:
            check_layout(command, output)
        assert not any(w["pid"] == pid and w["style"] & 128 for w in dock_tiles(command))
        pin = until(lambda: next((w for w in dock_tiles(command) if w["pid"] == current["pid"] and
                                  w["style"] & 64 and w["title"] == "WaylandProbe"), None),
                    "the app pin can restore the minimized document")
        records.append(dict(scale=scale, tile=current))
        if scale == 180:
            click_tile(command, pin, count=2)
        else:
            click_tile(command, current)
        until(lambda: not mini() and document() and document()["focused"] and
              not document()["minimized"], "the Dock restores and focuses the native document")
        if scale == 240:
            assert command(f"resize-output {name} {width} {height}")["ok"]
            check_layout(command, primary_output(command, query))

    for name, scale in original.items():
        assert command(f"test-scale {name} {scale} 10000")["ok"]
        assert command("confirm")["ok"]
    (artifacts / "miniwindow-placement.json").write_text(json.dumps(records, indent=2) + "\n")
    return document()


def check_foreign(command, query, icon, pid, artifacts):
    output = primary_output(command, query)
    original = until(icon, "foreign Dock icon")
    track(command, icon, (output["x"] + 240, output["y"] + 300))
    names = ("GtkProbe.GNUstep", "gtk-probe.GNUstep")

    def unpinned():
        return any(a["Name"] in names for a in query("--undocked"))

    until(unpinned, "foreign application unpinned")
    current = check_layout(command, output)[-2]
    assert current["id"] == icon()["id"], "The unpinned application is the last app tile"
    click_tile(command, current, count=2)
    until(lambda: any(w["pid"] == pid and w["focused"] for w in command("windows")),
          "the temporary Dock icon activates the same foreign application")
    pinned = original["x"], original["y"]
    track(command, icon, pinned)
    until(lambda: not unpinned() and icon() and (icon()["x"], icon()["y"]) == pinned,
          "dragging the temporary icon restores the pin without relaunching")
    assert any(w["pid"] == pid for w in command("windows"))
    (artifacts / "foreign-icon-placement.json").write_text(json.dumps(dict(pid=pid, temporary=current,
                                                                          pinned=icon()), indent=2) + "\n")
