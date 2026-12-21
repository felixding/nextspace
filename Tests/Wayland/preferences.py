"""Drive the real Preferences display controls and confirmation panel."""
import json
import os
import subprocess
import re
import time
import shutil
import hashlib
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageStat
from integration import until


def check_wallpaper_layout(controls, head):
    def frame(name, key="pane"):
        return tuple(map(float, re.findall(r"-?\d+(?:\.\d+)?", controls[name][key])))

    title, placement, rotate, interval, random = (frame(name) for name in ("pictureName", "placement", "rotate", "interval", "random"))
    gallery, apply, remove = (frame(name) for name in ("gallery", "applyAll", "remove"))
    assert title[0] == placement[0] == rotate[0] == random[0] == gallery[0] == apply[0]
    assert title[2] == gallery[2]
    can_set_color = not controls["placement"]["hidden"] and controls["placement"]["title"] in ("Fit to Screen", "Center")
    assert controls["colorWell"]["hidden"] == (not can_set_color)
    if can_set_color:
        swatch = frame("colorWell")
        assert swatch[0] - (placement[0] + placement[2]) == 8
        assert swatch[1] == placement[1] and swatch[3] == placement[3]
    assert title[1] - (placement[1] + placement[3]) == 8
    if controls["placement"]["hidden"]:
        assert rotate[1] == placement[1]
    else:
        assert placement[1] - (rotate[1] + rotate[3]) == 8
    assert rotate[1] == interval[1] and rotate[3] == interval[3]
    assert interval[0] - (rotate[0] + rotate[2]) == 12
    assert interval[2] == placement[2]
    assert rotate[1] - (random[1] + random[3]) == 8
    sidebar, enclosure = frame("gallery", "sidebar"), frame("gallery", "enclosure")
    assert controls["gallery"]["sharedBorder"] and gallery[0] - (sidebar[0] + sidebar[2]) == 1
    assert sidebar[1] == gallery[1] and sidebar[3] == gallery[3]
    assert random[1] >= enclosure[1] + enclosure[3] + 12
    assert remove[1] == apply[1] and remove[3] == apply[3]
    assert enclosure[1] - (apply[1] + apply[3]) == 4
    width, height = head["width"], head["height"]
    if head["transform"] & 1:
        width, height = height, width
    _, preview_y, w, h = frame("preview")
    assert preview_y + h == title[1] + title[3]
    # The native bezel and point rounding add a few points to the image's size.
    assert abs(w - h * width / height) < 5


def check_pane_transitions(scale, command, query, window, captures, artifacts):
    pane_title = "Mouse"
    controls = query("--preferences-icon", pane_title)
    overview = until(lambda: panel if (panel := window("System Preferences")) and
                     panel["height"] == controls["target_height"] and panel["preferred_scale"] == scale else None,
                     "Preferences overview at its fitted size")
    capture = captures / f"window-{controls['window']}-{scale}.png"
    edge = lambda points: (points * scale + 60) // 120
    width = overview["width"]
    left, top, right, bottom = (overview["frame_" + side] for side in ("left", "top", "right", "bottom"))
    overview_size = (edge(width), edge(overview["height"]))
    assert all(abs(logical - actual) <= 1 for logical, actual in zip(controls["logical"], controls["base"][2:])), (
        scale, "pane icon was scaled to fit the screen", controls)

    if controls["scrollable"]:
        vx, vy, vw, vh = controls["viewport"]
        assert command(f"pointer {round(overview['x'] + vx + vw / 2)} {round(overview['y'] + overview['height'] - vy - vh / 2)}")["ok"]
        assert command("scroll -1000")["ok"]
        initial = query("--preferences-icon-position", "Updates")["slot_center"][1]
        assert command("scroll 1000")["ok"]
        scrolled = until(lambda: pos if (pos := query("--preferences-icon-position", "Updates")["slot_center"][1]) > initial else None,
                         "overview scrolls at natural icon size")
        assert vy <= scrolled <= vy + vh, (scale, scrolled, controls["viewport"])
        assert command("scroll -1000")["ok"]
        controls = query("--preferences-icon", pane_title)

    def read_pixels():
        with Image.open(capture) as image:
            return image.convert("RGB")

    until(lambda: capture.exists() and read_pixels().size == overview_size, "overview pixels at target scale")
    pixels = read_pixels()
    # The category background spans the document, including when the overview scrolls.
    vx, vy, vw, vh = controls["viewport"]
    if vw >= 659:
        # Snow Leopard's full Show All grid has eight columns in a 647-point span.
        expected_x = vx + 6 + (controls["column"] + .5) * (647 / 8)
        assert abs(controls["slot_center"][0] - expected_x) <= 1, controls
    band_y = edge(overview["height"] - vy - 3)
    assert pixels.getpixel((edge(vx + 2), band_y)) == pixels.getpixel((edge(vx + vw - 2), band_y)), (
        scale, "overview has side gutters")
    short_height = None
    for target, button in ((pane_title, "slot_center"), ("System Preferences", "show_all_center")):
        x, y = controls[button]
        x, y = round(overview["x"] + x), round(overview["y"] + overview["height"] - y)
        assert command(f"hit {x} {y}")["id"] == overview["id"]
        assert command(f"pointer {x} {y}")["ok"] and command("button 272")["ok"]
        heights, samples = [], {}
        last_change = time.monotonic()
        deadline = last_change + 5
        while time.monotonic() < deadline:
            panel = next(w for w in command("windows") if w["id"] == overview["id"])
            height = panel["height"]
            assert (panel["x"], panel["y"], panel["width"]) == (overview["x"], overview["y"], width), panel
            assert (panel["buffer_width"], panel["buffer_height"]) == (edge(width), edge(height)), panel
            assert panel["viewport_source"] == [edge(left), edge(top), edge(width - right) - edge(left),
                                                edge(height - bottom) - edge(top)], panel
            if not heights or height != heights[-1]:
                heights.append(height)
                last_change = time.monotonic()
            if height not in samples:
                data = capture.read_bytes()
                with Image.open(BytesIO(data)) as image:
                    if image.size == (edge(width), edge(height)):
                        samples[height] = data
            if panel["title"] == target and len(heights) > 1 and time.monotonic() - last_change > .4:
                break
            time.sleep(.004)
        else:
            raise AssertionError((target, scale, heights))

        final = read_pixels()
        label = f"preferences-{target.replace(' ', '-')}-{scale}"
        final.save(artifacts / f"{label}-final.png")
        assert heights == sorted(heights, reverse=target == pane_title), (target, heights)
        assert final.height == edge(heights[-1]) and (final.height < pixels.height) == (target == pane_title)
        if target == pane_title:
            short_height = heights[-1]
        # Compare the live search field and separator, then the shared upper pane
        # at fixed pixel coordinates. A stretched snapshot fails the latter comparison.
        toolbar = (edge(width // 2), edge(top), edge(width - right - 4), edge(top + 36))
        pane = (edge(left + 4), edge(top + 37), edge(width - right - 4),
                min(pixels.height, final.height) - edge(bottom + 4))
        start, end = pixels.crop(pane), final.crop(pane)
        def difference(a, b):
            return max(ImageStat.Stat(ImageChops.difference(a, b)).mean)
        assert difference(start, end) > 8
        intermediate = 0
        for height, data in samples.items():
            p = (edge(height) - pixels.height) / (final.height - pixels.height)
            if not .1 < p < .9:
                continue
            with Image.open(BytesIO(data)) as image:
                image = image.convert("RGB")
            (artifacts / f"{label}-{height}.png").write_bytes(data)
            assert difference(image.crop(toolbar), pixels.crop(toolbar)) < 2, (target, scale, height, "toolbar")
            actual, expected = image.crop(pane), Image.blend(start, end, p)
            # Fractional backing offsets resample one-pixel textures in the
            # snapshots. Average adjacent pixels when comparing the crossfade.
            if scale % 120:
                actual = actual.filter(ImageFilter.BoxBlur(1))
                expected = expected.filter(ImageFilter.BoxBlur(1))
            assert difference(actual, expected) < 5, (target, scale, height, "pane")
            intermediate += 1
        assert intermediate, (target, scale, "no intermediate frame", heights)
        pixels = final

    if not controls["scrollable"]:
        # A short pane at the bottom must move up to show the whole overview.
        head = next(h for h in command("outputs")
                    if h["x"] <= overview["x"] + width / 2 < h["x"] + h["width"]
                    and h["y"] <= overview["y"] + overview["height"] / 2 < h["y"] + h["height"])
        bottom = head["work_y"] + head["work_height"]
        x, y = controls["slot_center"]
        assert command(f"pointer {round(overview['x'] + x)} {round(overview['y'] + overview['height'] - y)}")["ok"]
        assert command("button 272")["ok"]
        until(lambda: (panel := window(pane_title)) and panel["height"] == short_height, "short pane opens")
        assert command(f"move {overview['id']} {overview['x']} {bottom - short_height}")["ok"]
        until(lambda: (panel := window(pane_title)) and panel["y"] == bottom - short_height, "short pane at bottom")
        x, y = controls["show_all_center"]
        assert command(f"pointer {round(overview['x'] + x)} {round(bottom - short_height + overview['height'] - y)}")["ok"]
        assert command("button 272")["ok"]
        fitted = until(lambda: panel if (panel := window("System Preferences"))
                       and panel["height"] == overview["height"] else None, "full overview fits after moving up")
        assert fitted["y"] == bottom - fitted["height"], (scale, fitted, head)
        assert not query("--preferences-icon-position", pane_title)["scrollable"]
        assert command(f"move {overview['id']} {overview['x']} {overview['y']}")["ok"]


def run(executable, probe, env, command, query, processes, artifacts):
    log_path = artifacts / "preferences.log"
    captures = artifacts / "preferences-captures"; captures.mkdir(exist_ok=True)
    app_env = dict(env, NEXTSPACE_WAYLAND_CAPTURE_DIR=str(captures.resolve()))
    with log_path.open("w") as log:
        process = subprocess.Popen([executable, "-GSBackend", "libgnustep-wayland", "-GSTheme", "NextSpace",
            "-NSUseRunningCopy", "NO"], env=app_env, stdout=log, stderr=log)
    processes.append(process)

    def window(title):
        assert process.poll() is None, log_path.read_text()[-8000:]
        return next((w for w in command("windows") if w["pid"] == process.pid and w["title"] == title and w["visible"]), None)

    pane_titles = {"Screen": "Desktop", "Arrangement": "Displays", "Display": "Displays", "Keyboard": "Keyboard", "Mouse": "Mouse"}
    until(lambda: window("System Preferences"), "native Preferences opens the index")
    font = query("--preferences-metadata", "Font")["controls"]
    def module_runtime(name):
        mappings = Path(f"/proc/{process.pid}/maps").read_text().splitlines()
        modules = sorted({line.split()[-1] for line in mappings if f"/{name}.preferences/" in line})
        assert len(modules) == 1, (name, modules)
        module = Path(modules[0])
        executable = Path(f"/proc/{process.pid}/exe").resolve()
        candidate = executable.parent / 'Resources' / (name + '.preferences') / name
        checksum = hashlib.sha256(module.read_bytes()).hexdigest()
        assert candidate.is_file() and checksum == hashlib.sha256(candidate.read_bytes()).hexdigest(), (
            f"Preferences loaded a different {name} module than its requested application", str(module), str(candidate))
        (artifacts / f"preferences-{name.lower()}-runtime.json").write_text(json.dumps(dict(module=str(module),
            sha256=checksum, candidate=str(candidate), executable=str(executable), libraries=sorted({line.split()[-1]
                for line in mappings if any(token in line for token in ("libgnustep-base.so.", "libgnustep-gui.so.",
                    "libgnustep-wayland-", "SystemKit.framework", "DesktopKit.framework"))})), indent=2) + "\n")
    module_runtime('Font')
    shell_request = artifacts / "shell-mode-request.json"

    def request_shell(**changes):
        shell_request.write_text(json.dumps(dict(action="shell-mode", **changes)))
        return query("--display-request", str(shell_request))

    initial_shell = request_shell()
    assert initial_shell["mode"] == "nextstep" and "theme" not in initial_shell
    if "aqua" in initial_shell["available"]:
        try:
            assert request_shell(mode="aqua", theme="unknown")["error"]
            for _ in range(2):
                changed = query("--preferences-action", "Font", "shellSelector", "1")["controls"]["shell_mode"]
                assert changed["shell_selection"] == changed["theme_selection"] == 1 and changed["theme_enabled"]
                assert request_shell(mode="aqua", theme="tiger")["mode"] == "aqua"
                assert request_shell(mode="nextstep", theme="tiger")["mode"] == "aqua"
                changed = query("--preferences-action", "Font", "shellSelector", "0")["controls"]["shell_mode"]
                assert changed["shell_selection"] == changed["theme_selection"] == 0 and not changed["theme_enabled"]
                assert request_shell()["mode"] == "nextstep"
        finally:
            request_shell(mode="nextstep")
    else:
        assert not font["shell_mode"]["aqua_available"] and not font["shell_mode"]["theme_enabled"]
    original_font_aa = font["antialiased"]
    font_path = Path(font["wm_defaults_path"])
    assert font_path.is_relative_to(Path(env["XDG_RUNTIME_DIR"])), "Font test requires isolated defaults"
    original_font_file = font_path.read_bytes() if font_path.exists() else None
    original_frame_font = command("decoration-settings")["title_appearance"]
    font_results = []
    try:
        for enabled in (1, 0, original_font_aa):
            query("--preferences-action", "Font", "enableAntiAliasingButton", str(enabled))
            saved = query("--preferences-metadata", "Font")["controls"]["wm_preferences"]
            assert font_path.is_file() and f"antialias={'true' if enabled else 'false'}" in saved["WindowTitleFont"], saved
            until(lambda: command("decoration-settings")["title_appearance"]["antialiased"] == bool(enabled),
                  "real Font-panel notification repaints compositor titles")
            frame = command("decoration-settings")["title_appearance"]
            font_results.append(dict(enabled=enabled, saved=saved, frame=frame, original=original_frame_font))
            (artifacts / "preferences-font.json").write_text(json.dumps(font_results, indent=2) + "\n")
            if original_font_file is None:
                assert frame["font"] == original_frame_font["font"], \
                    "Antialias toggle changed the default title face or size"
    finally:
        query("--preferences-action", "Font", "enableAntiAliasingButton", str(original_font_aa))
        if original_font_file is None: font_path.unlink(missing_ok=True)
        else: font_path.write_bytes(original_font_file)
        query("--post-appearance")
        until(lambda: all(command("decoration-settings")["title_appearance"][key] == original_frame_font[key]
                          for key in ("font", "antialiased", "justification")), "restore original title preferences")
    (artifacts / "preferences-font.json").write_text(json.dumps(font_results, indent=2) + "\n")
    def input_request(action, **values):
        request = artifacts / "preferences-input-request.json"
        request.write_text(json.dumps(dict(action=action, **values)))
        return query("--display-request", str(request))

    mouse_metadata = query("--preferences-metadata", "Mouse")
    mouse = mouse_metadata["controls"]
    mouse_height = mouse_metadata["target_height"]
    until(lambda: (w := window("Mouse")) and w["height"] == mouse_height, "Mouse pane opens at its settled size")
    original_interval = mouse["double_click_time"]
    intervals = mouse["double_click_choices"]
    mouse_results = []
    try:
        for interval in dict.fromkeys((intervals[0], intervals[len(intervals) // 2], intervals[-1])):
            query("--preferences-action", "Mouse", "doubleClickSlider", str(interval))
            until(lambda: command("decoration-settings")["double_click_time"] == interval,
                  "Mouse Preferences timing reaches compositor-owned frames")
            assert query("--preferences-metadata", "Mouse")["controls"]["double_click_time"] == interval
            mouse_results.append(dict(interval=interval, frame_settings=command("decoration-settings")))
    finally:
        query("--preferences-action", "Mouse", "doubleClickTime", str(original_interval))
        until(lambda: command("decoration-settings")["double_click_time"] == original_interval,
              "original mouse timing restored")
    assert intervals == [5000, 3000, 2000, 1800, 1700, 1400, 1100, 800, 500, 200, 150]
    original_options = command("mouse-options")
    original_speed = input_request("input-state")["speed"]

    def mouse_frame(name):
        return tuple(map(float, re.findall(r"-?\d+(?:\.\d+)?", mouse[name])))

    # RegularMouse.nib aligns both left sliders and spaces the columns 240 points apart.
    tracking = mouse_frame("trackingSlider")
    double_click = mouse_frame("doubleClickSlider")
    scrolling = mouse_frame("scrollingSlider")
    assert tracking[2] == double_click[2] == scrolling[2] == 153
    assert double_click[:2] == (tracking[0] + 240, tracking[1])
    assert scrolling[:2] == (tracking[0], tracking[1] - 82)

    def click_mouse_control(name, relative_x, relative_y):
        panel = window("Mouse")
        x, y, width, height = mouse_frame(name)
        px = round(panel["x"] + x + width * relative_x)
        py = round(panel["y"] + panel["height"] - y - height * relative_y)
        assert command(f"hit {px} {py}")["id"] == panel["id"]
        assert command(f"pointer {px} {py}")["ok"]
        button = 273 if command("mouse-options")["primary_right"] else 272
        assert command(f"button {button}")["ok"]

    try:
        for right in (True, False, True, False):
            click_mouse_control("primaryButtonMatrix", 0.15, 0.25 if right else 0.75)
            until(lambda: command("mouse-options")["primary_right"] == right,
                  "the selected physical button activates the primary-button radio group")
        for choice in (0, 7, 3):
            query("--preferences-action", "Mouse", "scrollingSlider", str(choice))
            until(lambda: command("mouse-options")["wheel_speed"] == choice + 1, "wheel speed reaches compositor")
        for choice, expected in ((0, -1), (9, 1)):
            query("--preferences-action", "Mouse", "trackingSlider", str(choice))
            until(lambda: input_request("input-state")["speed"] == expected, "tracking speed reaches compositor")
    finally:
        query("--preferences-action", "Mouse", "primaryButtonMatrix", str(int(original_options["primary_right"])))
        query("--preferences-action", "Mouse", "wheelScrollLines", str(original_options["wheel_speed"]))
        query("--preferences-action", "Mouse", "trackingSpeed", str(original_speed))
        until(lambda: command("mouse-options") == original_options, "original mouse options restored")
    (artifacts / "mouse-timing.json").write_text(json.dumps(mouse_results, indent=2) + "\n")

    initial_input = input_request("input-state")
    initial_repeat = query("--preferences-metadata", "Keyboard")["controls"]
    try:
        query("--preferences-action", "Keyboard", "delaySlider", "6")
        query("--preferences-action", "Keyboard", "rateSlider", "6")
        repeat = input_request("input-state")
        assert repeat["delay"] == 250 and repeat["rate"] == 30
        query("--preferences-action", "Keyboard", "delaySlider", "0")
        assert input_request("input-state")["rate"] == 0
        query("--preferences-action", "Keyboard", "rateSlider", "4")
        assert input_request("input-state")["rate"] == 0
        query("--preferences-action", "Keyboard", "delaySlider", "4")
        repeat = input_request("input-state")
        assert repeat["delay"] == 583 and repeat["rate"] == 5
    finally:
        original_rate = initial_input["rate"]
        original_interval = round(1000 / original_rate) if original_rate else (
            2000, 1500, 1000, 500, 200, 100, 33)[initial_repeat["rateSlider"]]
        query("--preferences-action", "Keyboard", "restoreRepeat",
              str(initial_input["delay"] if original_rate else 0), str(original_interval))
        assert input_request("keyboard", settings=initial_input)["success"]
    initial_modifiers = query("--preferences-action", "Keyboard", "sectionsBtn", "5")["controls"]
    for control, value, expected_options in (
            ("swapCAMtrx", "1", {"ctrl:swap_lalt_lctl", "ctrl:rctrl_ralt"}),
            ("swapCAMtrx", "2", {"altwin:swap_lalt_lwin", "altwin:alt_win"}),
            ("capsLockBtn", "Control", {"caps:ctrl_modifier"}),
            ("composeKeyBtn", "Menu", {"compose:menu"})):
        query("--preferences-action", "Keyboard", control, value)
        assert expected_options.issubset(input_request("input-state")["options"].split(","))
        # Reopening must look up the saved selection in a live configuration
        # dictionary, including when compose and Caps Lock options already exist.
        query("--preferences-action", "Keyboard", "sectionsBtn", "5")
    modifier_settings = input_request("input-state")
    # Restore the controls too: their saved defaults are reapplied when the
    # session restores settings, independently of the current compositor state.
    for control, value in (("swapCAMtrx", initial_modifiers["swap"]),
                           ("capsLockBtn", initial_modifiers["capsLockBtn"]),
                           ("composeKeyBtn", initial_modifiers["composeKeyBtn"])):
        query("--preferences-action", "Keyboard", control, str(value))
    assert input_request("keyboard", settings=initial_input)["success"]
    initial = query("--display-state")
    metadata = query("--preferences-metadata", "Display")
    module_runtime('Display')
    assert "scaleBtn" in metadata["controls"] and "effectiveSize" in metadata["controls"]
    display_height = metadata["target_height"]
    until(lambda: (w := window("Displays")) and w["height"] == display_height, "Displays pane opens at its settled size")
    output_names = [h["name"] for h in initial["heads"] if h["enabled"]]
    assert input_request("dock-displays") == dict.fromkeys(output_names, True)
    for output in output_names:
        panel = query("--preferences-metadata", "Display", output)["controls"]
        assert panel["output"] == output and panel["dockBtn"]["state"] == 1
        assert panel["dockBtn"]["title"] == "Show Dock on this display"
        assert "resolutionsList" in panel, "Each display has a resolution list"
        dropdowns = [list(map(float, re.findall(r"-?\d+(?:\.\d+)?", panel[key]["frame"])))
                     for key in ("colorsBtn", "rateBtn", "scaleBtn", "rotationBtn")]
        assert all(a[1] > b[1] for a, b in zip(dropdowns, dropdowns[1:])), "Fractional scaling is the third dropdown"
        display_window = until(lambda: next((w for w in command("windows") if w["pid"] == process.pid and
            w["client_id"] == panel["windowNumber"] and w["visible"]), None), "its Displays pane is visible")
        x, y, width, height = map(float, re.findall(r"-?\d+(?:\.\d+)?", panel["dockBtn"]["base"]))
        point = (round(display_window["x"] + x + 10), round(display_window["y"] + display_window["height"] - y - height / 2))
        for visible in (False, True):
            assert command(f"pointer {point[0]} {point[1]}")["ok"]
            assert command("button 272")["ok"]
            until(lambda: input_request("dock-displays") == {
                name: visible if name == output else True for name in output_names}, "Dock checkbox changes only its display")
    measurements = []

    def choose(control, tag, keep, module="Display"):
        before = query("--display-state")
        before_ids = {w["id"] for w in command("windows") if w["pid"] == process.pid and w["visible"]}
        errors = (artifacts / f"preferences-{control}-{tag}.stderr").open("w")
        action = subprocess.Popen([probe, "--preferences-action", module, control, str(tag),
            "-GSWorkspaceApplication", "Workspace"], env=env, stdout=subprocess.PIPE, stderr=errors, text=True)
        try:
            dialog = until(lambda: next((w for w in command("windows") if w["pid"] == process.pid and
                w["id"] not in before_ids and w["visible"] and not w["title"] and w["width"] > 100), None),
                "compositor-managed display confirmation")
            if keep:
                # NXTAlert places keyboard focus on its alternate button.
                # Exercise that real modal focus path without a synchronous
                # distributed-object request into an active modal callback.
                assert command(f"focus {dialog['id']}")["ok"]
                assert command("key 57 1")["ok"] and command("key 57 0")["ok"]
            stdout, _ = action.communicate(timeout=12)
            assert action.returncode == 0, (stdout, (artifacts / f"preferences-{control}-{tag}.stderr").read_text())
            after = query("--display-state")
            assert not after["pending"]
            if not keep:
                assert after["heads"] == before["heads"], "Timeout changed the previous layout"
            measurements.append(dict(module=module, control=control, tag=tag, kept=keep, heads=after["heads"]))
            until(lambda: not any(w["id"] == dialog["id"] and w["visible"] for w in command("windows")), "confirmation panel closes")
        finally:
            errors.close()
            if action.poll() is None: action.kill(); action.wait(timeout=5)
            if action.stdout: action.stdout.close()

    choose("scaleBtn", 180, True)
    assert any(h["scale"] == 180 for h in query("--display-state")["heads"])
    choose("scaleBtn", 240, False)
    choose("rotationBtn", 1, True)
    assert any(h["transform"] == 1 for h in query("--display-state")["heads"])
    choose("rotationBtn", 0, True)
    choose("scaleBtn", 120, True)
    restored = query("--display-state")
    assert restored["heads"] == initial["heads"]
    wallpaper = query("--preferences-metadata", "Screen")["controls"]
    assert {"preview", "sources", "grid", "rotate", "random", "interval", "applyAll"} <= wallpaper.keys()
    check_wallpaper_layout(wallpaper, next(h for h in restored["heads"] if h["name"] == wallpaper["output"]))
    assert "canvas" not in wallpaper
    module_runtime("Screen")
    screen = query("--preferences-metadata", "Arrangement")
    assert len(screen["controls"]["displays"]) == 2
    names = [d["name"] for d in screen["controls"]["displays"]]
    primary = next(i for i, name in enumerate(names) if next(h for h in initial["heads"] if h["name"] == name)["primary"])
    secondary = 1 - primary

    def wallpaper_settings(output, **changes):
        return input_request("wallpaper", output=output, **({"changes": changes} if changes else {}))

    def desktop(name):
        controls = query("--preferences-metadata", "Screen", name)["controls"]
        assert controls["output"] == name and not controls["applyAll"]["hidden"]
        return controls

    original = [wallpaper_settings(name) for name in names]
    try:
        for name, color in zip(names, ("1e4061", "659576")):
            wallpaper_settings(name, source="Solid Colors", file="", color=color, rotate=False)
        windows = []
        for name, color in zip(names, ("1E4061", "659576")):
            panel = desktop(name)
            windows.append(panel["windowNumber"])
            assert panel["pictureName"]["text"] == f"Custom Color (#{color})"
            assert panel["placement"]["hidden"] and panel["rotate"]["enabled"]
            assert not panel["interval"]["enabled"] and not panel["random"]["enabled"]
            check_wallpaper_layout(panel, next(h for h in restored["heads"] if h["name"] == name))
            rendered = next(w for w in command("windows") if w["pid"] == process.pid and
                            w["client_id"] == panel["windowNumber"] and w["visible"])
            output = next(o for o in command("outputs") if o["name"] == name)
            assert output["x"] <= rendered["x"] + rendered["width"] / 2 < output["x"] + output["width"]
            assert output["y"] <= rendered["y"] + rendered["height"] / 2 < output["y"] + output["height"]
        assert len(set(windows)) == 2
        name = names[secondary]
        wallpaper_settings(name, color="000000", rotate=True, random=False, interval=5)
        until(lambda: wallpaper_settings(name)["color"] == "535374", "ordered swatches wrap from black to slate")
        panel = desktop(name)
        assert panel["pictureName"]["text"] == "Solid Slate" and panel["interval"]["enabled"] and panel["random"]["enabled"]
        wallpaper_settings(name, random=True)
        until(lambda: wallpaper_settings(name)["color"] != "535374", "random swatches advance")
        wallpaper_settings(name, color="336699", interval=3600)
        query("--preferences-action", "Screen", "applyAll", names[secondary])
        assert all(wallpaper_settings(name) == wallpaper_settings(names[secondary]) for name in names)
        wallpaper_settings(names[primary], source="Desktop Pictures", file="Earthrise.jpg",
                           placement="Fit to Screen", rotate=True, random=True, interval=3600)
        assert not desktop(names[primary])["placement"]["hidden"]
        assert desktop(names[secondary])["pictureName"]["text"] == "Solid Aqua Blue"
        head = next(h for h in restored["heads"] if h["name"] == names[primary])
        for mode in ("Center", "Fill Screen", "Stretch to Fill Screen", "Tile", "Fit to Screen"):
            wallpaper_settings(names[primary], placement=mode)
            panel = desktop(names[primary])
            assert panel["placement"]["title"] == mode
            check_wallpaper_layout(panel, head)
        query("--preferences-action", "Screen", "applyAll", names[primary])
        copied = wallpaper_settings(names[secondary])
        assert copied == wallpaper_settings(names[primary])
        assert desktop(names[secondary])["pictureName"]["text"] == "Earthrise"
        wallpaper_settings(names[primary], file="Saturn.jpg", placement="Center", interval=5, random=False)
        until(lambda: wallpaper_settings(names[primary])["file"] != "Saturn.jpg", "independent wallpaper rotation")
        assert wallpaper_settings(names[secondary]) == copied
        folder = artifacts / "wallpaper-names"
        folder.mkdir()
        picture = folder / "A wallpaper with a filename that extends beyond the full width of the picture gallery.png"
        first, second = (17, 94, 177), (198, 73, 29)
        Image.new("RGB", (8, 8), first).save(picture)
        linked = folder / "Linked picture.PNG"
        linked.symlink_to(picture.name)
        (folder / ".hidden.png").symlink_to(picture.name)
        broken = folder / "missing.jpg"
        broken.symlink_to("missing")
        (folder / "directory.jpg").mkdir()
        pipe = folder / "pipe.png"
        os.mkfifo(pipe)
        try:
            wallpaper_settings(names[primary], source=str(picture.parent), file=picture.name, rotate=False,
                               placement="Fill Screen")
            panel = desktop(names[primary])
        finally:
            pipe.unlink()
            broken.unlink()
        assert panel["grid"]["itemCount"] == 2 and panel["grid"]["selection"] == picture.name
        label = panel["pictureName"]["text"]
        assert label.endswith("...") and picture.stem.startswith(label[:-3])
        scale = next(h["scale"] for h in restored["heads"] if h["name"] == names[primary])
        capture = captures / f"window-{panel['windowNumber']}-{scale}.png"
        x, y, w, h = map(float, re.findall(r"-?\d+(?:\.\d+)?", panel["preview"]["base"]))

        def preview_pixel():
            with Image.open(capture) as image:
                return image.convert("RGB").getpixel((round((x + w/2) * scale/120),
                                                      image.height - round((y + h/2) * scale/120)))

        until(lambda: capture.exists() and preview_pixel() == first, "preview shows the selected file")
        Image.new("RGB", (8, 8), second).save(picture)
        wallpaper_settings(names[primary], file=picture.name)
        until(lambda: preview_pixel() == second, "preview refreshes an edited file at the same path")
        wallpaper_settings(names[primary], file=linked.name)
        assert desktop(names[primary])["grid"]["selection"] == linked.name
    finally:
        for name, config in zip(names, original):
            wallpaper_settings(name, **config)

    def select(index):
        return query("--preferences-action", "Arrangement", "select", str(index))

    select(secondary)
    assert not any(w["pid"] == process.pid and w["visible"] and w["title"].startswith("Desktop")
                   for w in command("windows"))
    choose("setMainBtn", 0, True, "Arrangement")
    assert next(h for h in query("--display-state")["heads"] if h["name"] == names[secondary])["primary"]
    select(secondary)
    choose("setStateBtn", 0, False, "Arrangement")
    select(secondary)
    choose("setStateBtn", 0, True, "Arrangement")
    assert not next(h for h in query("--display-state")["heads"] if h["name"] == names[secondary])["enabled"]
    assert not select(primary)["controls"]["setStateBtn"]["enabled"], "UI may disable the last usable output"
    select(secondary)
    choose("setStateBtn", 0, True, "Arrangement")
    if select(primary)["controls"]["setMainBtn"]["enabled"]:
        choose("setMainBtn", 0, True, "Arrangement")

    # Like the reference pane, releasing a display commits its arrangement.
    def drag_monitor():
        screen = query("--preferences-metadata", "Arrangement")
        box = screen["controls"]["displays"][secondary]
        x, y, width, height = map(float, re.findall(r"-?\d+(?:\.\d+)?", box["base"]))
        panel = window("Displays")
        x, y = round(panel["x"] + x + width / 2), round(panel["y"] + panel["height"] - y - height / 2)
        assert command(f"focus {panel['id']}")["ok"]
        assert command(f"pointer {x} {y}")["ok"]
        assert command("button 272 1")["ok"]
        time.sleep(.06)
        assert command(f"pointer {x} {y - 30}")["ok"]
        time.sleep(.10)
        assert command("button 272 0")["ok"]
        until(lambda: query("--display-state")["heads"] != before_arrangement,
              "monitor arrangement drag commits on release")

    before_arrangement = query("--display-state")["heads"]
    drag_monitor()
    arranged = query("--display-state")["heads"]
    arranged_boxes = query("--preferences-metadata", "Arrangement")["controls"]["displays"]
    secondary_name = names[secondary]
    assert not input_request("dock-displays", output=secondary_name, visible=False)[secondary_name]
    until(lambda: any(h["name"] == secondary_name and h["work_width"] == h["logical_width"]
                      for h in query("--display-state")["heads"]), "the Dock's work area changes")
    time.sleep(.15)
    assert query("--preferences-metadata", "Arrangement")["controls"]["displays"] == arranged_boxes, "Dock visibility preserves the arrangement"
    assert input_request("dock-displays", output=secondary_name, visible=True)[secondary_name]
    until(lambda: query("--display-state")["heads"] == arranged, "restore the arranged Dock work area")
    old = next(h for h in before_arrangement if h["name"] == names[secondary])
    moved = next(h for h in arranged if h["name"] == names[secondary])
    assert moved["y"] < old["y"], "Dragging upward must lower the logical top-left output Y"
    for head in arranged:
        if head["name"] != names[secondary]:
            assert head == next(h for h in before_arrangement if h["name"] == head["name"]), "Dragging moved another output"
    # Restore through the existing settings service so subsequent shell tests
    # begin with their original desktop extent.
    request = artifacts / "preferences-restore.json"
    state = query("--display-state")
    request.write_text(json.dumps(dict(action="apply", layout=initial["heads"], revision=state["revision"], timeout=5000)))
    transaction = query("--display-request", str(request))
    assert transaction["status"] == 1
    request.write_text(json.dumps(dict(action="confirm", token=transaction["token"])))
    assert query("--display-request", str(request))["status"] == 2
    # Switching modules restores the original panel extent and returns to the
    # added scale row without growing the window on each visit.
    query("--preferences-metadata", "Mouse")
    until(lambda: (w := window("Mouse")) and w["height"] == mouse_height, "Mouse pane restores its extent")
    query("--preferences-metadata", "Display")
    until(lambda: (w := window("Displays")) and w["height"] == display_height, "Displays pane restores its extent")
    densities = []
    short = folder / "Short.png"
    Image.new("RGB", (8, 8), first).save(short)

    def check_wallpaper_repaint(scale, capture, window):
        panel = query("--preferences-metadata", "Screen")["controls"]
        output = panel["output"]
        saved = wallpaper_settings(output)

        def bounds(key):
            return tuple(map(float, re.findall(r"-?\d+(?:\.\d+)?", panel[key]["base"])))

        def frame(key, height):
            x, y, w, h = bounds(key)
            return (round(x * scale/120), height - round((y+h) * scale/120),
                    round((x+w) * scale/120), height - round(y * scale/120))

        def pixels(color):
            if not capture.exists(): return None
            with Image.open(capture) as image:
                image = image.convert("RGB")
                l, t, r, b = frame("preview", image.height)
                if image.getpixel(((l+r)//2, (t+b)//2)) == color:
                    return image.crop(frame("view", image.height)).tobytes()

        try:
            wallpaper_settings(output, source=str(folder), file=picture.name, rotate=False, placement="Fill Screen")
            until(lambda: pixels(second), f"long wallpaper name renders at {scale}/120")
            panel = desktop(output)
            x, y, w, h = bounds("grid")
            px, py = round(window["x"] + x + w * 5/6), round(window["y"] + window["height"] - y - h/2)
            assert command(f"hit {px} {py}")["id"] == window["id"]
            assert command(f"pointer {px} {py}")["ok"]
            assert command("button 272 1")["ok"] and command("button 272 0")["ok"]
            live = until(lambda: pixels(first), f"clicked wallpaper renders at {scale}/120")
            capture.unlink()
            query("--preferences-action", "Screen", "redraw", output)
            fresh = until(lambda: pixels(first), f"full wallpaper pane redraw at {scale}/120")
            assert live == fresh, f"changing wallpaper left stale pixels at {scale}/120"
        finally:
            wallpaper_settings(output, **saved)

    for scale in (120, 150, 180, 210, 240):
        for output in command("outputs"):
            assert command(f"test-scale {output['name']} {scale} 10000")["ok"]
            assert command("confirm")["ok"]
        check_pane_transitions(scale, command, query, window, captures, artifacts)
        for module, title in pane_titles.items():
            for capture in captures.glob(f"window-*-{scale}.png"): capture.unlink()
            query("--preferences-metadata", module)
            def rendered():
                panel = window(title)
                if not panel: return None
                expected = tuple((panel[key] * scale + 60) // 120 for key in ("width", "height"))
                capture = captures / f"window-{panel['client_id']}-{scale}.png"
                if (panel["buffer_width"], panel["buffer_height"]) != expected or not capture.exists(): return None
                with Image.open(capture) as pixels:
                    if pixels.size != expected or pixels.convert("RGB").getextrema() == ((0, 0),) * 3: return None
                return panel, capture
            panel, capture = until(rendered, f"{module} Preferences submitted pixels at {scale}/120")
            shutil.copyfile(capture, artifacts / f"preferences-{module.lower()}-{scale}.png")
            if module == "Screen": check_wallpaper_repaint(scale, capture, panel)
            densities.append(dict(module=module, scale=scale, width=panel["width"], height=panel["height"]))
    for output in command("outputs"):
        assert command(f"test-scale {output['name']} 120 10000")["ok"]
        assert command("confirm")["ok"]
    active = query("--application-state", "Preferences")
    assert active["active"]
    workspace_window = next(w for w in command("windows") if w["app_id"] == "org.nextspace.Workspace" and w["accepts_focus"])
    panel = window("Mouse")
    assert panel and panel["frame_top"] > 0
    x, y = panel["x"] + panel["width"] // 2, panel["y"] + panel["frame_top"] // 2
    # Raising Workspace must leave the Preferences title bar exposed for the return click.
    other_output = next(output for output in command("outputs") if not (
        output["x"] <= x < output["x"] + output["width"] and
        output["y"] <= y < output["y"] + output["height"]))
    assert command(f"move {workspace_window['id']} {other_output['x'] + 10} {other_output['y'] + 10}")["ok"]
    assert command(f"focus {workspace_window['id']}")["ok"]
    inactive = until(lambda: (state if not (state := query("--application-state", "Preferences"))["active"] else None),
                     "Preferences resigns application activation")
    assert not inactive["menu_visible"], "Inactive application menu remains visible"
    # Return through the seat. A background metadata call does not carry
    # the user input needed to activate a different Wayland client.
    panel = window("Mouse")
    assert panel
    x, y = panel["x"] + panel["width"] // 2, panel["y"] + panel["frame_top"] // 2
    hit = command(f"hit {x} {y}")
    assert hit["id"] == panel["id"], (panel, hit)
    assert command(f"pointer {x} {y}")["ok"]
    assert command("button 272")["ok"]
    reactivated = until(lambda: (state if (state := query("--application-state", "Preferences"))["active"] else None),
                       "Preferences regains application activation")
    assert command(f"move {workspace_window['id']} {workspace_window['x']} {workspace_window['y']}")["ok"]
    query("--preferences-metadata", "Display")
    (artifacts / "preferences-results.json").write_text(json.dumps(dict(initial=initial, measurements=measurements,
        metadata=metadata, restored=restored, densities=densities,
        application_activation=dict(active=active, inactive=inactive, reactivated=reactivated),
        modifier_settings=modifier_settings), indent=2) + "\n")
    process.terminate(); process.wait(timeout=5)
    until(lambda: not any(w["pid"] == process.pid for w in command("windows")), "Preferences surfaces close")
    processes.remove(process)
