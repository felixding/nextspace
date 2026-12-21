#!/usr/bin/env python3
"""Recompute the visible Intel Tiger timing receipt without opening QMP."""

from collections import Counter
from functools import cache
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gtk4/pane-allocation/.build/pillow"))
from PIL import Image

FIND_HALF_BOXES = ((478, 653, 524, 678), (524, 653, 560, 678))
LIST_HALF_BOXES = ((357, 148, 390, 172), (390, 148, 421, 172))
FIND_BODY = (83, 544, 123, 554)
LIST_BODY = (226, 172, 233, 181)
LIST_TOP = (221, 70, 340, 91)
LIST_RULER = (224, 96, 429, 116)
ROW_Y = (130, 144, 158, 172)
SELECTION_COLORS = ((212, 212, 212), (181, 213, 255))
FINDER_WINDOW = (117, 70, 906, 518)
FIND_RESTORE_BOXES = ((174, 557, 552, 571), (172, 590, 552, 601), (166, 616, 560, 641))
STAY = tuple(f"stay-{key}-{kind}-{run}" for key in ("return", "enter")
             for kind in ("tap", "hold") for run in (1, 2))
AUTO_CLOSE = tuple(f"auto-close-{key}-{kind}" for key in ("return", "enter")
                   for kind in ("tap", "hold"))
LIST_CLOSE = ("close-return-tap-1", "close-return-tap-2", "close-return-hold-1",
              "close-enter-tap-1", "close-enter-hold-1")


def read(path):
    return json.loads((HERE / path).read_text())


def ui_stills():
    stills = {}
    for path in sorted((HERE / "ui").glob("*.json")):
        result = read(path)
        assert "error" not in result, path
        for command in result["commands"]:
            if command["action"] == "still":
                name, = command["args"]
                assert name not in stills, name
                stills[name] = command["result"]
    return stills


@cache
def crop(frame, box):
    with Image.open(HERE / frame) as image:
        return image.crop(box).tobytes()


@cache
def matches(frame):
    with Image.open(HERE / frame) as image:
        selected = []
        for number, y in enumerate(ROW_Y, start=1):
            histogram = Counter(image.crop((95, y - 5, 131, y + 6)).getdata())
            if sum(histogram[color] for color in SELECTION_COLORS) > 100:
                selected.append(number)
        return tuple(selected)


@cache
def distance(a, b):
    assert len(a) == len(b)
    return max(abs(x - y) for x, y in zip(a, b))


def bezel(frame, boxes):
    return b"".join(crop(frame, box) for box in boxes)


def pulse_metrics(trial, boxes, pressed):
    samples = trial["samples"]
    deltas = [distance(bezel(sample["frame"], boxes), pressed) for sample in samples]
    return {"samples": len(samples), "closest_max_channel_delta": min(deltas),
            "appearance_entries_from_max_channel_delta": [left for left, right in zip(deltas, deltas[1:])
                                                           if left > 0 and right == 0]}


def relative(span, origin):
    return [round((span[0] - origin[1]) / 1e6, 2), round((span[1] - origin[0]) / 1e6, 2)]


def first_index(values, predicate, start=1):
    return next((index for index in range(start, len(values)) if predicate(values[index])), None)


def summarize(trial, mode, boxes, pressed, body, closed, idle_limits, final):
    origin = trial["events"]["down"]
    samples = list(trial["samples"])
    if final:
        samples.append(final)
    durations = [(shot["qmp_ns"][1] - shot["qmp_ns"][0]) / 1e6 for shot in trial["samples"]]
    first_body = crop(samples[0]["frame"], body)
    # The sheet briefly changes by one RGB level while the same controls and
    # geometry remain visible. Its disappearance exposes the ruler and body.
    compositor_delta = 1 if mode == "list" else 0
    states, deltas, selection = [], [], []
    for shot in samples:
        frame = shot["frame"]
        is_open = distance(crop(frame, body), first_body) <= compositor_delta
        states.append("open" if is_open else "closed" if closed(frame) else "withdrawing")
        deltas.append(distance(bezel(frame, boxes), pressed) if is_open else None)
        selection.append(matches(frame) if mode != "list" else ())

    def observation(index):
        if index is None:
            return None
        shot = samples[index]
        return {"previous_frame": samples[index - 1]["frame"], "frame": shot["frame"],
                "sample_qmp_ns": shot["qmp_ns"],
                "transition_ms": relative([samples[index - 1]["qmp_ns"][0], shot["qmp_ns"][1]], origin)}

    upper_idle = max(idle_limits, default=0)
    press = next((i for i in range(1, len(deltas))
                  if deltas[i] == 0 and deltas[i-1] is not None and deltas[i-1] > upper_idle), None)
    clear = None
    runs = []
    if press is not None:
        end = first_index(deltas, lambda value: value is None or value > compositor_delta, start=press + 1)
        if end is not None and states[end] == "open":
            clear = end
        for same, group in groupby(range(press, len(samples)), key=lambda i: deltas[i] == 0):
            if same:
                indices = list(group)
                first, last = (samples[i]["qmp_ns"] for i in (indices[0], indices[-1]))
                runs.append({"first_sample_ms": relative(first, origin),
                             "last_sample_ms": relative(last, origin), "samples": len(indices),
                             "minimum_observed_span_ms": round(max(0, last[0] - first[1]) / 1e6, 2)})
    action = first_index(selection, lambda value: value and value != selection[0])
    action_event = observation(action)
    release = trial["events"]["up"]
    if action_event:
        action_event.update({"selected_rows": selection[action], "previous_rows": selection[0],
                             "sample_definitely_before_key_up": samples[action]["qmp_ns"][1] < release[0]})
    close = first_index(states, lambda state: state == "closed")
    withdrawal = first_index(states, lambda state: state == "withdrawing")
    return {"key": trial["key"], "mode": mode, "raw_trace": f"bursts/{trial['trial']}.json",
            "down_qmp_ns": origin, "up_qmp_ns": release, "key_up_ms": relative(release, origin),
            "sample_count": len(trial["samples"]), "dump_call_median_ms": round(median(durations), 2),
            "dump_call_max_ms": round(max(durations), 2),
            "first_press": observation(press), "pre_press_max_channel_jump": deltas[press-1] if press else None,
            "matching_runs": runs, "first_nonmatching_open": observation(clear),
            "match_selection": action_event, "sheet_withdrawal": observation(withdrawal),
            "closed": observation(close), "closed_in_burst": close is not None and close < len(trial["samples"]),
            "last_sample_ms": relative(samples[-1]["qmp_ns"], origin), "final_state": states[-1]}


def verify_frame_hashes(shots):
    seen = {}
    for shot in shots:
        frame = shot["frame"]
        identity = (shot["ppm_sha256"], shot["png_sha256"])
        if frame in seen:
            assert seen[frame] == identity, frame
            continue
        path = HERE / frame
        assert sha256(path.read_bytes()).hexdigest() == identity[1], frame
        with Image.open(path) as image:
            assert (image.mode, image.size) == ("RGB", (1024, 768)), frame
            pixels = b"P6\n1024 768\n255\n" + image.tobytes()
            assert sha256(pixels).hexdigest() == identity[0] == path.stem, frame
        seen[frame] = identity
    return len(seen)


def main():
    stills = ui_stills()
    trials = {path.stem: read(path) for path in sorted((HERE / "bursts").glob("*.json"))}
    assert all("error" not in trial for trial in trials.values())
    shots = list(stills.values()) + [shot for trial in trials.values() for shot in trial["samples"]]
    others = {}
    results = {}

    for mode, boxes, body, controls, names in (
        ("find", FIND_HALF_BOXES, FIND_BODY, ("find-idle", "find-idle-recheck"), (*STAY, *AUTO_CLOSE)),
        ("list", LIST_HALF_BOXES, LIST_BODY, ("list-idle",), LIST_CLOSE),
    ):
        left, right = (stills[f"{mode}-press-at-{side}"]["frame"] for side in ("left", "right"))
        pressed = crop(right, boxes[0]) + crop(left, boxes[1])
        canceled_name = "list-press-canceled" if mode == "list" else "find-press-still-open"
        assert bezel(stills[canceled_name]["frame"], boxes) != pressed
        idle = {name: pulse_metrics(trials[name], boxes, pressed) for name in controls}
        limits = [delta for idle_trial in idle.values()
                  for delta in idle_trial["appearance_entries_from_max_channel_delta"]]
        assert limits, mode
        others[mode] = {"mouse_control_frames": [left, right], "bezel_boxes": boxes, "idle": idle}

        for name in names:
            final = stills[f"{name}-settled"]
            closed_boxes = (LIST_TOP, LIST_RULER, LIST_BODY) if mode == "list" else (FIND_BODY,)
            backdrop = (final if mode == "list" else stills["auto-close-return-hold-settled"])["frame"]
            closed_pixels = bezel(backdrop, closed_boxes)
            result = summarize(trials[name], mode, boxes, pressed, body,
                               lambda frame: bezel(frame, closed_boxes) == closed_pixels, limits, final)
            assert result["first_press"] and result["pre_press_max_channel_jump"] > max(limits), name
            assert result["final_state"] == ("open" if name in STAY else "closed"), name
            if name in STAY:
                assert result["first_nonmatching_open"] and result["match_selection"], name
                if "-hold-" in name:
                    assert result["match_selection"]["sample_definitely_before_key_up"], name
            else:
                assert result["closed"]["transition_ms"][0] > result["first_press"]["transition_ms"][1], name
            results[name] = result

    arrival, ready = (stills[name]["frame"] for name in ("finder-arrival", "finder-ready"))
    prior = read("../checkbox-intel-qa/release-status.json")
    with Image.open(HERE.parent / "checkbox-intel-qa" / prior["finder_frame"]["frame"]) as im:
        prior_finder = im.crop(FINDER_WINDOW).tobytes()
    assert crop(arrival, FINDER_WINDOW) == crop(ready, FINDER_WINDOW) == prior_finder
    entry, final = (stills[name]["frame"] for name in ("entry-find", "textedit-restored-find"))
    assert all(crop(entry, box) == crop(final, box) for box in FIND_RESTORE_BOXES)
    blank = (94, 124, 164, 185)
    assert crop(entry, blank) == crop(final, blank)
    release = read("qmp-close.json")
    assert release["both_pipes_closed"] and release["last_status"]["value"] == {"status": "running", "running": True}

    evidence = {"build": "Intel Tiger 10.4.5 8H1619", "viewport": [1024, 768],
                "timing": "Host QMP send/reply bounds relative to key-down; transition spans run from the prior sample request to the first changed sample reply",
                "verified_frame_files": verify_frame_hashes(shots), "controls": others, "trials": results,
                "restoration": {"finder_arrival": arrival, "finder_ready": ready,
                                "finder_window_exact_pixels": (FINDER_WINDOW[2]-FINDER_WINDOW[0]) * (FINDER_WINDOW[3]-FINDER_WINDOW[1]),
                                "find_entry": entry, "find_after_fresh_relaunch": final,
                                "find_pasteboard_readback": stills["find-pasteboard-readback-settled"]["frame"],
                                "discard_confirmation": stills["discard-fixture-confirmation"]["frame"],
                                "qmp_release": release}}
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
