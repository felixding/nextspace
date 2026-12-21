#!/usr/bin/env python3
"""Verify native Intel Tiger 1× captures offline against the original draw path."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from render_1x import Image, MARGIN, Replay, ROLES

WORK = HERE / ".work"
EVIDENCE = HERE / "captures"
STATIC = HERE.parent / "ordinary-push-button-reference/expected.json"
DISABLED_INK = (0.500023, 0.500023, 0.500023, 1.0)
HOVER_CURSOR = (46, 15, 55, 31)
SCENES = {
    "baseline-aqua": ("aqua-sheet", (86, 45, 570, 220)),
    "baseline-graphite": ("graphite-stock-sheet", (86, 45, 570, 220)),
    "baseline-lists": ("lists-sheet", (108, 69, 589, 220)),
    "baseline-fixture-aqua": ("fixture-aqua-idle", (296, 244, 605, 442)),
    "baseline-fixture-graphite": ("fixture-graphite-idle", (296, 244, 605, 442)),
    "aqua-focused": ("aqua-cancel-focus", (198, 146, 542, 196)),
    "graphite-focused": ("graphite-tab-1", (198, 146, 542, 196)),
    "aqua-inactive": ("aqua-inactive-original", (108, 68, 588, 224)),
    "graphite-inactive": ("graphite-inactive-original", (86, 45, 570, 220)),
    "aqua-edited": ("aqua-edited", (94, 124, 198, 138)),
    "aqua-unfocused-space": ("aqua-unfocused-space", (208, 84, 529, 145)),
    "aqua-after-space": ("aqua-after-space", (94, 124, 198, 138)),
    "aqua-after-pointer": ("aqua-after-pointer", (94, 124, 198, 138)),
    "aqua-after-escape": ("aqua-after-escape", (94, 124, 198, 138)),
    "aqua-edge-result": ("aqua-edge-result", (208, 84, 529, 145)),
    "aqua-save-panel": ("aqua-save-panel", (110, 66, 545, 254)),
    "aqua-save-proof": ("aqua-save-proof", (10, 54, 510, 155)),
    "aqua-direct-launch-error": ("aqua-after-discard", (290, 158, 734, 337)),
    "graphite-direct-launch-error": ("graphite-edited", (10, 160, 509, 263)),
    "graphite-edited": ("graphite-stock-edited", (94, 124, 176, 138)),
    "graphite-after-space": ("graphite-after-space", (94, 124, 176, 138)),
    "graphite-after-escape": ("graphite-after-escape", (94, 124, 176, 138)),
    "graphite-after-save-escape": ("graphite-after-save-escape", (94, 124, 176, 138)),
    "graphite-save-panel": ("graphite-save-panel", (110, 66, 545, 254)),
    "lists-before": ("lists-edited", (115, 147, 171, 163)),
    "lists-escaped": ("lists-after-escape", (115, 147, 170, 163)),
    "lists-canceled": ("lists-choice-discarded", (115, 147, 171, 163)),
    "lists-accepted": ("lists-choice-applied", (115, 147, 171, 163)),
    "lists-choice": ("lists-chosen-accept", (239, 92, 460, 213)),
    "original-runtime": ("fixture-graphite-idle", (10, 55, 510, 128)),
    "appearance-graphite": ("appearance-graphite", (356, 106, 586, 187)),
    "appearance-restored": ("appearance-restored", (356, 106, 586, 187)),
    "settings-restored": ("settings-exact-restored", (10, 53, 511, 134)),
    "scratch-removed": ("guest-scratch-cleaned", (10, 54, 511, 103)),
    "finder-entry": ("entry", (157, 105, 943, 548)),
    "finder-release": ("finder-release", (157, 105, 943, 548)),
    "finder-menu-entry": ("entry", (0, 0, 395, 22)),
    "finder-menu-release": ("finder-release", (0, 0, 395, 22)),
    "finder-dock-entry": ("entry", (108, 694, 916, 768)),
    "finder-dock-release": ("finder-release", (108, 694, 916, 768)),
}


@dataclass(frozen=True)
class Case:
    name: str
    frame: str
    app: str
    role: str
    tint: int
    state: str
    origin: tuple
    paper_x: int
    focus: bool = False

    @property
    def region(self):
        _, _, width, height, _ = ROLES[self.role]
        x, y = self.origin
        return (x - MARGIN, y - MARGIN, x + width + MARGIN, y + height + MARGIN)

    @property
    def crop(self):
        x1, y1, x2, y2 = self.region
        return (min(x1, self.paper_x), y1, max(x2, self.paper_x + 1), y2)


def textedit_cases():
    states = {
        1: {"sheet": "aqua-sheet", "focus": "aqua-cancel-focus", "space": "aqua-cancel-space-03",
            "inactive": (371, 178)},
        6: {"sheet": "graphite-stock-sheet", "focus": "graphite-tab-1", "space": "graphite-cancel-space-03",
            "inactive": (350, 155)},
    }
    for appearance, tint in (("aqua", 1), ("graphite", 6)):
        prefix = appearance + "-"
        info = states[tint]
        for name, frame, state, focus in (
            ("released", info["sheet"], "idle", False),
            ("held", prefix + "held", "held", False),
            ("dragged-out", prefix + "out", "idle", False),
            ("re-entry", prefix + "reentry", "held", False),
            ("outside-release", prefix + "outside-release", "idle", False),
            ("focus", info["focus"], "idle", True),
            ("focused-space", info["space"], "held", True),
        ):
            yield Case(prefix + name, frame, "TextEdit close confirmation", "regular-cancel",
                       tint, state, (350, 155), 344, focus)
        x, y = info["inactive"]
        yield Case(prefix + "inactive", prefix + "inactive-original", "TextEdit close confirmation",
                   "regular-cancel", tint, "inactive", (x, y), x - 6)
        for suffix, frame in (("pulse-1", info["sheet"]), ("pulse-2", prefix + "idle-2")):
            yield Case(prefix + "save-" + suffix, frame, "TextEdit close confirmation", "regular-save",
                       tint, "pulse", (448, 155), 446)
    yield Case("aqua-hover", "aqua-hover", "TextEdit close confirmation", "regular-cancel",
               1, "idle", (350, 155), 344)
    yield Case("aqua-save-held", "aqua-save-held", "TextEdit close confirmation", "regular-save",
               1, "held-paused", (448, 155), 446)
    yield Case("aqua-save-paused", "aqua-held", "TextEdit close confirmation", "regular-save",
               1, "paused", (448, 155), 446)
    yield Case("graphite-save-enter", "graphite-default-enter-00", "TextEdit close confirmation", "regular-save",
               6, "held-paused", (448, 155), 446)
    for name, frame, state in (("released", "lists-sheet", "idle"), ("held", "lists-cancel-held", "held"),
                               ("outside-release", "lists-outside-release", "idle")):
        yield Case("lists-cancel-" + name, frame, "TextEdit Lists", "small-cancel", 1, state, (310, 170), 299)
    yield Case("lists-ok-idle", "lists-sheet", "TextEdit Lists", "small-ok", 1, "pulse", (376, 170), 450)
    yield Case("lists-ok-return", "lists-return-03", "TextEdit Lists", "small-ok", 1, "held-paused", (376, 170), 450)


def cases():
    yield from textedit_cases()
    for appearance, tint in (("aqua", 1), ("graphite", 6)):
        for phase, suffix in (("idle", "idle"), ("held", "disabled-held"), ("released", "disabled-released")):
            yield Case(f"fixture-{appearance}-disabled-{phase}", f"fixture-{appearance}-{suffix}",
                       "Push Check stock NSButton", "regular-cancel", tint, "disabled", (340, 357), 333)


def read(path):
    return json.loads(path.read_text())


def write(path, values):
    path.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")


def sha(data):
    return sha256(data).hexdigest()


def image(path):
    with Image.open(path) as source:
        assert source.mode == "RGB", path
        return source.copy()


def subregion(frame, outer, inner):
    x, y, _, _ = outer
    l, t, r, b = inner
    return frame.crop((l - x, t - y, r - x, b - y))


def pulse_amount(replay, case, paper, native):
    low, mask, ink, *_ = replay.render(case.role, case.tint, "low", False, paper)
    high, *_ = replay.render(case.role, case.tint, "high", False, paper)
    # A single opaque fill channel identifies the sample's pulse position.
    # Keep all the other pixels independent of the fitted value.
    _, _, width, _, _ = ROLES[case.role]
    x = width // 2
    _, y, channel, a, b = max(
        (abs(b - a), y, channel, a, b)
        for (col, y), opacity in mask.items() if col == x and opacity == 255 and (col, y) not in ink
        for channel, (a, b) in enumerate(zip(low.getpixel((x + MARGIN, y + MARGIN)),
                                             high.getpixel((x + MARGIN, y + MARGIN))))
    )
    value = native.getpixel((x + MARGIN, y + MARGIN))[channel]
    amount = (value - a) / (b - a)
    assert -.03 <= amount <= 1.03, (case.name, amount)
    return min(1., max(0., amount)), [x, y, channel]


def compare(replay, case, capture):
    native = subregion(capture, case.crop, case.region)
    paper = [capture.getpixel((case.paper_x - case.crop[0], i)) for i in range(capture.height)]
    phase, witness = pulse_amount(replay, case, paper, native) if case.state == "pulse" else (None, None)
    expected, alpha, ink, halo, ring, parts = replay.render(
        case.role, case.tint, case.state, case.focus, paper, phase=phase,
        disabled_ink=DISABLED_INK if case.state == "disabled" else None)
    groups = {zone: [] for zone in ("opaque_bezel", "blended_edge", "caption", "focus_ring")}
    for i, (actual, target) in enumerate(zip(native.getdata(), expected.getdata())):
        xy = (i % native.width - MARGIN, i // native.width - MARGIN)
        if case.name == "aqua-hover":
            x, y = xy
            l, t, r, b = HOVER_CURSOR
            if l <= x < r and t <= y < b:
                continue
        if xy in ink:
            zone = "caption"
        elif xy in halo:
            zone = "focus_ring"
        elif alpha.get(xy):
            zone = "opaque_bezel" if alpha[xy] == 255 else "blended_edge"
        else:
            continue
        delta = max(abs(a - b) for a, b in zip(actual, target))
        groups[zone].append(delta)
    scores = {name: {"pixels": len(values), "exact": values.count(0), "max_rgb_delta": max(values)}
              for name, values in groups.items() if values}
    score = {"art": [list(pair) for pair in parts], "ring_a8_sha256": ring,
             "phase": phase, "pulse_witness_xyc": witness, "scores": scores}
    return score, native, expected


def check_scores(case, score):
    limits = {"opaque_bezel": 0, "caption": 0, "blended_edge": 1, "focus_ring": 2}
    if case.state == "pulse":
        limits.update(opaque_bezel=2, caption=1, blended_edge=2)
    if case.state == "disabled":
        limits["caption"] = 1
    assert all(values["max_rgb_delta"] <= limits[name] for name, values in score["scores"].items()), (case.name, score)
    assert bool(score["ring_a8_sha256"]) == case.focus


def crop_capture(frame, rect, file, frame_index):
    source = WORK / "raw" / f"{frame}.png"
    img = image(source)
    assert img.size == (1024, 768), frame
    capture = frame_index[frame]
    png_hash = sha(source.read_bytes())
    if "png_sha256" in capture:
        assert png_hash == capture["png_sha256"], frame
    region = img.crop(rect)
    region.save(EVIDENCE / file, optimize=True)
    return {"frame": frame, "frame_png_sha256": png_hash, "source_qmp": capture, "crop": file,
            "box": list(rect), "crop_rgb_sha256": sha(region.tobytes())}


def checked_crop(row):
    capture = image(EVIDENCE / row["crop"])
    x, y, right, bottom = row["box"]
    assert capture.size == (right - x, bottom - y)
    assert sha(capture.tobytes()) == row["crop_rgb_sha256"], row["crop"]
    return capture


def write_pairs(pairs):
    width = max(native.width for native, _ in pairs)
    height = sum(native.height + 4 for native, _ in pairs) - 4
    arranged = Image.new("RGB", (width * 2 + 8, height), (218, 224, 233))
    y = 0
    for native, replay in pairs:
        arranged.paste(native, (0, y))
        arranged.paste(replay, (width + 8, y))
        y += native.height + 4
    arranged.save(HERE / "pixel-comparison.png", optimize=True)


def index_actions(actions):
    frames = {}
    for label, event in actions.items():
        for action in event.get("actions", ()):
            if action["action"] == "capture":
                item = action["result"]
                frames[Path(item["frame"]).stem] = {"batch": label, **item}
        for item in event.get("samples", ()):
            frames[Path(item["frame"]).stem] = {"batch": label, **item}
    return frames


def fixture_actions(logs):
    log_receipt = {}
    for tint, path in logs.items():
        lines = path.read_text().splitlines()
        assert lines[:2] == [f"appearance={tint} keyboard=2", "disabled ink 0.500023 0.500023 0.500023 1.000000"]
        assert lines[2:4] == ["Cancel enabled=1 size=0 tint=7 bezel=1 frame=42,105,96,34",
                              "Cancel enabled=0 size=0 tint=7 bezel=1 frame=42,49,96,34"]
        assert [line for line in lines if "-action count=" in line] == [
            "enabled-action count=1 first=0 key=1 main=1 active=1"]
        assert lines[-1] == "quit count=1 first=0 key=1 main=1 active=1"
        log_receipt[str(tint)] = {"log": path.name, "sha256": sha(path.read_bytes()),
                                  "enabled_actions": 1, "disabled_actions": 0}
    return log_receipt


def verify_outcomes(scenes):
    for names in (
        ("aqua-edited", "aqua-after-space", "aqua-after-pointer", "aqua-after-escape"),
        ("graphite-edited", "graphite-after-space", "graphite-after-save-escape", "graphite-after-escape"),
        ("aqua-unfocused-space", "aqua-edge-result"),
        ("finder-entry", "finder-release"),
    ):
        assert len({scenes[n]["crop_rgb_sha256"] for n in names}) == 1, names
    before = checked_crop(scenes["lists-before"])
    assert before.tobytes() == checked_crop(scenes["lists-canceled"]).tobytes()
    assert before.crop((0, 0, 55, before.height)).tobytes() == checked_crop(scenes["lists-escaped"]).tobytes()
    assert before.tobytes() != checked_crop(scenes["lists-accepted"]).tobytes()


def desktop_pixels(scenes):
    differences = {}
    for section in ("finder", "finder-menu", "finder-dock"):
        before, after = (checked_crop(scenes[f"{section}-{stage}"]) for stage in ("entry", "release"))
        peaks = [max(abs(a - b) for a, b in zip(old, new)) for old, new in zip(before.getdata(), after.getdata())]
        differences[section] = {"pixels": len(peaks), "exact": peaks.count(0), "max_rgb_delta": max(peaks)}
        if section == "finder-menu":
            assert max(peaks) <= 1
        elif section == "finder-dock":
            assert all(i // before.width >= 68 for i, peak in enumerate(peaks) if peak > 1)
    return differences


def keyboard_paints(actions, index):
    report = {}
    for name in ("aqua-cancel-space-03", "graphite-cancel-space-03", "lists-return-03", "graphite-default-enter-00"):
        sample = index[name]
        burst = actions[sample["batch"]]
        down, up = (burst[key] for key in ("down_ns", "up_ns"))
        assert down[-1] <= sample["qmp_ns"][0] < sample["qmp_ns"][1] < up[0], name
        report[name] = {"code": burst["code"], "capture_after_key_down_ms":
                        [round((stamp - down[-1]) / 1e6, 2) for stamp in sample["qmp_ns"]],
                        "physical_key_up_ms": round((up[-1] - down[-1]) / 1e6, 2)}
    return report


def verify_handoff(entry, release, monitor):
    prior = read(HERE.parent / "regular-checkbox-intel-mixed/receipt.json")["monitor"]
    assert monitor["owners_before"] == monitor["owners_after"] == prior["owners_after"]
    assert monitor["usb_before"]["inventory"] == monitor["usb_after"]["inventory"]
    assert monitor["status_after"] == {"status": "running", "running": True}
    assert monitor["transfer_nodes_after"] == []
    assert [cpu["props"]["core-id"] for cpu in monitor["cpus"]] == [0, 1]
    assert {k: v for k, v in entry.items() if k != "time"} == {k: v for k, v in release.items() if k != "time"}
    assert entry["version"] == "8H1619" and entry["textedit"] == ["1.4", "220"]


def seal(replay):
    EVIDENCE.mkdir(exist_ok=True)
    actions = {path.stem: read(path) for path in sorted((WORK / "events").glob("*.json"))}
    index = index_actions(actions)
    entry, release = (read(WORK / f"state-{label}.json") for label in ("arrival", "release"))
    monitor = read(WORK / "monitor.json")
    verify_handoff(entry, release, monitor)
    report = {"static_receipt_sha256": sha(STATIC.read_bytes()), "pixels": {}, "screens": {},
              "guest": {"entry": entry, "release": release, "monitor": monitor,
                        "saved_rtf": read(WORK / "save-proof.json"),
                        "cleanup": read(WORK / "cleanup.json")}}
    logs = {}
    for tint in (1, 6):
        filename = f"push-{tint}.log"
        shutil.copyfile(WORK / filename, HERE / filename)
        logs[tint] = HERE / filename
    report["guest"]["fixture_actions"] = fixture_actions(logs)
    pairs = {}
    for case in cases():
        row = crop_capture(case.frame, case.crop, case.name + ".png", index)
        score, native, expected = compare(replay, case, checked_crop(row))
        check_scores(case, score)
        row.update(app=case.app, role=case.role, tint=case.tint, state=case.state, focus=case.focus,
                   cell_origin=list(case.origin), matte_column=case.paper_x, comparison=score)
        report["pixels"][case.name] = row
        pairs[case.name] = (native, expected)
    write_pairs([pairs[name] for name in ("aqua-released", "aqua-held", "graphite-held", "aqua-focus",
                                         "graphite-focused-space", "fixture-aqua-disabled-idle", "lists-cancel-released")])
    for name, (frame, box) in SCENES.items():
        report["screens"][name] = crop_capture(frame, box, "screen-" + name + ".png", index)
    verify_outcomes(report["screens"])
    report["keyboard_paints"] = keyboard_paints(actions, index)
    report["guest"]["desktop_comparison"] = desktop_pixels(report["screens"])
    write(HERE / "actions.json", actions)
    write(HERE / "receipt.json", report)


def verify(replay):
    receipt = read(HERE / "receipt.json")
    assert sha(STATIC.read_bytes()) == receipt["static_receipt_sha256"]
    static = read(STATIC)
    assert static["sheet"]["return_codes"] == [1, 0, -1]
    assert static["lists_return_codes"] == {"Cancel": 0, "OK": 1}
    assert sha(replay.button.app.data) == static["reference"]["appkit_i386"]
    assert sha(replay.inputs["Extras2.rsrc"]) == static["reference"]["tiger_dvd_inputs"]["Extras2.rsrc"]
    actions = read(HERE / "actions.json")
    index = index_actions(actions)
    assert receipt["keyboard_paints"] == keyboard_paints(actions, index)
    measured = receipt["pixels"]
    for case in cases():
        row = measured[case.name]
        assert row["box"] == list(case.crop) and row["frame"] == case.frame
        assert index[case.frame] == row["source_qmp"]
        score, *_ = compare(replay, case, checked_crop(row))
        check_scores(case, score)
        assert score == row["comparison"], case.name
        if case.focus:
            source = "blue" if case.tint == 1 else "graphite_held"
            assert score["ring_a8_sha256"] == static["focus"]["cases"][source]["a8_sha256"]
        if case.role == "regular-cancel":
            source = {"idle": "active", "inactive": "inactive", "held": "held_blue" if case.tint == 1 else
                      "held_graphite", "disabled": "disabled_blue"}[case.state]
            assert score["art"] == static["appkit_faces"][source]["parts"], case.name
    assert len(measured) == sum(1 for _ in cases())
    for tint in ("aqua", "graphite"):
        phases = [measured[f"{tint}-save-pulse-{i}"]["comparison"]["phase"] for i in (1, 2)]
        assert abs(phases[0] - phases[1]) > .3
    for row in receipt["screens"].values():
        assert index[row["frame"]] == row["source_qmp"]
        checked_crop(row)
    verify_outcomes(receipt["screens"])
    guest = receipt["guest"]
    verify_handoff(guest["entry"], guest["release"], guest["monitor"])
    assert guest["desktop_comparison"] == desktop_pixels(receipt["screens"])
    assert guest["fixture_actions"] == fixture_actions({i: HERE / f"push-{i}.log" for i in (1, 6)})
    assert guest["saved_rtf"]["marker"] == "Ordinary button QA" and guest["saved_rtf"]["bytes"] > 0
    assert guest["cleanup"]["guest_scratch_absent"]
    assert guest["cleanup"]["carrier_final_sha256"] == guest["cleanup"]["carrier_final_attached_sha256"]
    assert guest["cleanup"]["global_preference_sha256_recovered"] == guest["entry"]["preferences"][".GlobalPreferences.plist"]
    print(f"{len(measured)} native 1× comparisons passed, including original TextEdit and the stock disabled fixture")
    print(f"Finder and {len(guest['entry']['preferences'])} preference data forks match entry. Both QMP clients are closed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="Print scores for the native captures in .work")
    mode.add_argument("--seal", action="store_true", help="Create compact offline evidence from .work")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="aquaos-button-replay-") as scratch:
        replay = Replay(Path(scratch))
        if args.report:
            for case in cases():
                crop = image(WORK / "raw" / (case.frame + ".png")).crop(case.crop)
                score, *_ = compare(replay, case, crop)
                print(case.name, score)
            return
        if args.seal:
            seal(replay)
        verify(replay)


if __name__ == "__main__":
    main()
