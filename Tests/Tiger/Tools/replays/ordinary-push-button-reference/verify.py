#!/usr/bin/env python3
"""Verify the 8H1619 Cancel trace with the DVD and retained host evidence."""

import argparse
import ast
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from original import DVD, HERE, ROOT, SCRATCH, alert_cells, archives, digest, dvd_inputs, lists_cells, textedit_inputs
from appkit import HASHES
from caption import Caption
from check_native import (REGULAR_SIZE, button_events, carbon, cell_properties, default_frames, expected_parts,
                          frame_matrix, geometry, original_focus, title_op)
from inputs import Lucida
from modal import Alert, TextEdit, font_metrics
from pixels import LISTS_QA, Image, capture, close_image, compare, compose_face, draw_crops, load_rgb
from push_replay import PushButton
import toolkits

sys.path.insert(0, str(SCRATCH / "tiger-title-text"))
from title_raster import TitleRaster


def sheet_cell_origin(top_left, sheet_height, cell_frame):
    x, y, w, h = map(int, cell_frame)
    return (top_left[0] + x, top_left[1] + sheet_height - y - h), (w, h)


def pixels(inputs, regular, small, sheet, lists, work):
    strike = TitleRaster("Cancel", work)
    regular_position = sheet_cell_origin((102, 70), 130, sheet["frames"][2]["frame"])
    small_position = sheet_cell_origin((218, 69), 119, lists["Cancel"]["frame"])
    assert regular_position == ((350, 155), REGULAR_SIZE) and small_position == ((289, 147), (68, 28))
    still = load_rgb(capture(LISTS_QA, "list-idle-calibration", "list-dialog-settled"))
    shots = ((13, regular, regular_position, alert_cells()["Cancel"]["fields"]["NSSupport"],
              (close_image("discard-prompt"), close_image("discard-prompt-returned"))),
             (11, small, small_position, lists["Cancel"]["font"], (still,)))
    pairs, output = [], {}
    for size, drawing, (origin, cell), font, native in shots:
        face = compose_face(inputs["Extras2.rsrc"], drawing)
        title = title_op(drawing)
        caption, = Caption(font).render(title[1], title[2], title[3])["position"]
        assert caption["glyphs"] == (38, 68, 81, 70, 72, 79) and caption["color"] == "controlTextColor"
        x, y = caption["baseline"]
        assert (x, y) == ((27.048828125, 20.) if size == 13 else (16.2734375, 17.))
        strike.phases = strike.engine.set_size(size)
        strike.face = Lucida(size)
        strike.cache.clear()
        masks = list(strike.masks("Cancel", x, int(y)))
        left, top = origin
        scores = []
        for index, native_frame in enumerate(native):
            paper_x = left - (6 if size == 13 else 11)
            score, replay = compare(native_frame, origin, cell, face, masks, paper_x=paper_x)
            assert score["ink_pixels"] == (212 if size == 13 else 173)
            assert score["opaque_bezel_pixels"] == (1224 if size == 13 else 695)
            assert score["opaque_bezel_max_error"] == score["ink_max_error"] == 0
            assert score["painted_max_error"] <= 2, score
            scores.append(score)
            if index == 0:
                pairs.append((native_frame.crop((left, top, left + cell[0], top + cell[1])),
                              Image.frombytes("RGB", cell, bytes(replay))))
        output[str(size)] = {"caption": caption, "title_rect": title[2], "captures": scores}

    # The gate has already checked these framebuffer identities and the trace's
    # coordinates for the adjacent default button.
    idle = json.loads((LISTS_QA / "bursts/list-idle.json").read_text())["samples"]
    ok_paint, cancel_paint = set(), set()
    for relative in dict.fromkeys(s["frame"] for s in idle):
        frame = load_rgb(LISTS_QA / relative)
        cancel_paint.add(digest(frame.crop((289, 147, 357, 175)).tobytes()))
        ok_paint.add(digest(frame.crop((357, 148, 421, 172)).tobytes()))
    assert len(cancel_paint) == 1 and len(ok_paint) > 3, (cancel_paint, len(ok_paint))
    output["adjacent_ok_pulse"] = {"samples": len(idle), "cancel_crops": len(cancel_paint), "ok_crops": len(ok_paint)}
    return output, draw_crops(pairs)


def existing_ok_checks(work):
    assert runpy.run_path(str(LISTS_QA / "gate.py"))["verify"]()
    source, worker = work / "appkit-input.c", work / "appkit-input"
    env = os.environ.copy()
    compiler_modules = str(SCRATCH / "scroller-implementation/.build")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (compiler_modules, env.get("PYTHONPATH"))))
    env["TMPDIR"] = str(work)
    subprocess.run([sys.executable, "-B", str(ROOT / "preview/appkit_translation.py"), str(DVD), str(source)],
                   check=True, timeout=45, env=env)
    subprocess.run(["cc", "-std=gnu11", "-O2", "-ffp-contract=off", "-I", str(ROOT / "preview"),
                    str(source), "-o", str(worker)], check=True, timeout=45, env=env)
    # Keep stdin open through completion, as the provider does. Reuse the
    # existing Darwin-compatible default/Space/guard check.
    check = toolkits.RECIPE["check_worker"]
    check.__globals__["WORKER"] = worker
    check()
    # Run the stock translated pulse assertion against the regenerated worker.
    tests = ROOT / "tests/appkit-input-check.py"
    pulse, = [node for node in ast.parse(tests.read_text()).body if isinstance(node, ast.With)]
    args = SimpleNamespace(argv=[str(tests), str(worker)])
    exec(compile(ast.Module(body=[pulse], type_ignores=[]), str(tests), "exec"),
         {"subprocess": subprocess, "sys": args, "time": time})


def verify(work):
    inputs = dvd_inputs()
    regular, lists = alert_cells(), lists_cells()
    button = PushButton(inputs)
    assert digest(button.app.data) == HASHES["AppKit"]
    modal = Alert(inputs)
    sheet = modal.run_alert(TextEdit(inputs).open_confirmation(), (451, 130))
    assert sheet["sizes_to_fit"] == [(57., 32.), (96., 32.), (70., 32.)]
    assert [b["frame"] for b in sheet["frames"]] == [
        (346., 11., 91., 34.), (98., 11., 120., 34.), (248., 11., 96., 34.)]
    assert lists["Cancel"]["frame"] == (71., 13., 68., 28.) and lists["OK"]["frame"] == (137., 13., 68., 28.)
    caller_links = modal.caller_links()
    list_returns = modal.lists_actions(lists)
    draws, data = frame_matrix(button, regular["Cancel"], inputs["Extras2.rsrc"])
    sizes = geometry(button, regular["Cancel"])
    focus = original_focus(button, inputs, regular["Cancel"])
    events = button_events(inputs, regular, lists)
    defaults = default_frames(button, regular, lists)
    carbon_data = carbon(inputs)
    sources = toolkits.verify()
    button.prepare(lists["Cancel"], title_metrics=font_metrics(11, "Cancel"))
    assert cell_properties(button) == (7, 1, 1, 2)
    small = button.draw()
    expected_parts(small, (2980, 2990), 0)
    existing_ok_checks(work)
    captures, image = pixels(inputs, draws["active"], small, sheet, lists, work)
    return {"reference": {"build": "8H1619", "architecture": "i386", "appkit_i386": digest(button.app.data),
                          "tiger_dvd_inputs": {**{k: digest(v) for k, v in archives().items()},
                                               "Extras2.rsrc": digest(inputs["Extras2.rsrc"]),
                                               "TextEdit": digest(textedit_inputs()[0])}},
            "sheet": sheet, "lists_return_codes": list_returns, "caller_links": caller_links,
            "appkit_faces": data, "sizes": sizes, "focus": focus, "events": events,
            "defaults": defaults, "carbon": carbon_data, "captures": captures, "source": sources}, image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="Write the receipt after all assertions pass")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ordinary-push-button-") as temporary:
        result, image = verify(Path(temporary))
    receipt = HERE / "expected.json"
    crops = HERE / "reference-crops.png"
    actual = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if args.record:
        receipt.write_text(actual)
        image.save(crops)
    assert receipt.read_text() == actual, "The replay or a pinned source differs from expected.json"
    with Image.open(crops) as saved:
        assert image.size == saved.size and image.tobytes() == saved.tobytes()
    print("Verified TextEdit callers, Aqua and Graphite, hit tracking, keyboard roles, Quartz halo, Carbon and toolkit sources.")
    print("Verified three 1× Cancel crops, stock OK pulse and 386 retained Intel timing frames.")


if __name__ == "__main__":
    main()
