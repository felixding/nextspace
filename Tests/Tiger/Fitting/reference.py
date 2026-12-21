"""Extract the pinned evaluation fixture using the read-only Tiger replay."""
import argparse
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tests/Tiger"))
import importlib.util
spec = importlib.util.spec_from_file_location("tiger_task", ROOT / "Tests/Tiger/tiger-task.py")
task = importlib.util.module_from_spec(spec)
spec.loader.exec_module(task)


def extract(case):
    import numpy as np

    task.probe_read_only()
    task.verify_pin(".aqua-tab-input/ordinary-push-button-intel/render_1x.py")
    evidence = task.EVIDENCE / "ordinary-push-button-intel"
    sys.path.insert(0, str(evidence))
    from render_1x import Image, MARGIN, Replay, ROLES

    settings = case["reference"]
    record = json.loads((evidence / "receipt.json").read_text())["pixels"][settings["capture"]]
    image = Image.open(evidence / "captures" / record["crop"]).convert("RGB")
    capture = np.array(list(image.getdata()), dtype=np.uint8).reshape(image.height, image.width, 3)
    if sha256(capture.tobytes()).hexdigest() != record["crop_rgb_sha256"]:
        raise RuntimeError("Native reference image hash mismatch")
    _, _, width, height, _ = ROLES[settings["role"]]
    if [width, height] != case["cell_size"]:
        raise RuntimeError("Reference cell geometry differs from the fitting recipe")
    x, y = record["cell_origin"]
    bx, by, _, _ = record["box"]
    left, top = x - bx, y - by
    crop = capture[top-MARGIN:top+height+MARGIN, left-MARGIN:left+width+MARGIN]
    if crop.shape != (height + 2*MARGIN, width + 2*MARGIN, 3):
        raise RuntimeError("Reference crop is incomplete")
    if sha256(crop.tobytes()).hexdigest() != settings["sha256"]:
        raise RuntimeError("Reference crop has changed")
    if settings.get("format") == "rgb":
        return extract_color(case, crop, record, Replay, MARGIN)
    if not np.all(crop == crop[:, :, :1]):
        raise ValueError("The current grayscale fitting model requires a monochrome reference")
    reference = crop[:, :, 0].copy()
    paper = capture[top-MARGIN:top+height+MARGIN, 0, 0]
    neutral = {}
    with tempfile.TemporaryDirectory() as directory:
        replay=Replay(Path(directory))
        face, ink, *_ = replay.parts(settings["role"], settings["tint"],
                                                        settings["state"], settings["focused"])
        source = np.frombuffer(face, np.uint8).reshape(height, width, 4)
        premul = np.zeros(reference.shape, np.int32)
        alpha = premul.copy()
        premul[MARGIN:MARGIN+height, MARGIN:MARGIN+width] = source[:, :, 0]
        alpha[MARGIN:MARGIN+height, MARGIN:MARGIN+width] = source[:, :, 3]
        mask = np.ones(reference.shape, bool)
        for x, y in ink:
            if 0 <= x < width and 0 <= y < height:
                mask[y+MARGIN, x+MARGIN] = False
        for shade,expected in settings.get("neutral_backings",{}).items():
            value=int(shade)
            if not 0<=value<=255:raise ValueError("Invalid neutral evaluation backing")
            rendered,*_=replay.render(settings["role"],settings["tint"],settings["state"],
                settings["focused"],[(value,value,value)]*reference.shape[0])
            pixels=np.frombuffer(rendered.tobytes(),np.uint8).reshape(*reference.shape,3)
            if sha256(pixels.tobytes()).hexdigest()!=expected or not np.all(pixels==pixels[:,:,:1]):
                raise RuntimeError(f"Neutral reference backing {shade} has changed")
            neutral[f"neutral_{shade}"]=pixels[:,:,0].copy()
        for state in ("held","disabled","focused"):
            state_settings=settings.get("focused_state" if state=="focused" else state)
            if not state_settings:continue
            focused=state=="focused"
            draw_state="idle" if focused else state
            state_face,state_ink,*_=replay.parts(settings["role"],settings["tint"],draw_state,focused)
            face_array=np.zeros((*reference.shape,4),np.uint8)
            face_array[MARGIN:MARGIN+height,MARGIN:MARGIN+width]=np.frombuffer(state_face,np.uint8).reshape(height,width,4)
            ink_array=np.zeros(reference.shape,np.uint8)
            for (x,y),coverage in state_ink.items():
                if 0<=x<width and 0<=y<height:ink_array[y+MARGIN,x+MARGIN]=coverage
            state_arrays={"face":face_array,"ink":ink_array}
            for shade in settings["neutral_backings"]:
                value=int(shade)
                rendered,*_=replay.render(settings["role"],settings["tint"],draw_state,focused,
                    [(value,value,value)]*reference.shape[0],
                    disabled_ink=(.500023,.500023,.500023,1.) if state=="disabled" else None)
                state_arrays[shade]=np.frombuffer(rendered.tobytes(),np.uint8).reshape(*reference.shape,3).copy()
            for name,array in state_arrays.items():
                if sha256(array.tobytes()).hexdigest()!=state_settings[name]:
                    raise RuntimeError(f"{state} reference {name} has changed")
                neutral[state+"_"+name]=array
    # Infer the source backdrop on the evaluation side using the same
    # repeating desktop quantization phases as the original comparison.
    Y, X = np.indices(reference.shape)
    backdrop = np.tile(paper[:, None], (1, reference.shape[1])).astype(np.int32)
    for ix in range(16):
        for iy in range(16):
            phase = (X % 16 == ix) & (Y % 16 == iy)
            observed = reference[phase & (alpha == 0)]
            if len(observed):
                value = int(np.argmax(np.bincount(observed)))
            else:
                row = np.flatnonzero(phase.any(axis=1))[0]
                nominal = int(paper[row])
                value = min([nominal-1, nominal, nominal+1],
                            key=lambda v: int(abs((premul+(v*(255-alpha)+127)//255-reference)[phase & mask]).sum()))
            backdrop[phase] = value
    stream = io.BytesIO()
    np.savez_compressed(stream, reference=reference, mask=mask, backdrop=backdrop.astype(np.uint8),**neutral)
    print("FIT_REFERENCE " + base64.b64encode(stream.getvalue()).decode("ascii"), flush=True)
    print(task.VERDICT, flush=True)


def extract_color(case, crop, record, Replay, margin):
    """Prepare the recorded default-button pulse phase and its private fit evidence."""
    import numpy as np

    settings = case["reference"]
    if record["role"] != settings["role"] or record["state"] != "pulse":
        raise ValueError("The color recipe requires a recorded default-button pulse frame")
    phase = record["comparison"]["phase"]
    if phase != settings["phase"]:
        raise ValueError("The recorded pulse phase changed")
    width, height = case["cell_size"]
    with tempfile.TemporaryDirectory() as directory:
        replay = Replay(Path(directory))
        low, ink, *_ = replay.parts(settings["role"], settings["tint"], "low", False)
        high, high_ink, *_ = replay.parts(settings["role"], settings["tint"], "high", False)
        if ink != high_ink:
            raise ValueError("The default pulse changes caption coverage")
        face = np.zeros((*crop.shape[:2], 4), dtype=np.uint8)
        face[margin:margin+height, margin:margin+width] = np.frombuffer(
            bytes(round(a + (b-a)*phase) for a,b in zip(low,high)), np.uint8).reshape(height,width,4)
        coverage = np.zeros(crop.shape[:2], dtype=np.uint8)
        for (x,y), value in ink.items():
            if 0 <= x < width and 0 <= y < height:
                coverage[y+margin,x+margin] = value
    # Observe the neutral backing in uncovered pixels. Within the covered
    # region the nearest row of the same repeating screen phase supplies it.
    yy,xx = np.indices(coverage.shape)
    backdrop = np.tile(crop[:, :1, 0], (1,crop.shape[1]))
    for ix in range(16):
        for iy in range(16):
            phase_mask = (xx % 16 == ix) & (yy % 16 == iy)
            samples = crop[phase_mask & (face[:,:,3] == 0),0]
            if len(samples):
                backdrop[phase_mask] = int(np.argmax(np.bincount(samples)))
    stream=io.BytesIO()
    np.savez_compressed(stream, reference=crop, face=face, ink=coverage, backdrop=backdrop)
    print("FIT_REFERENCE " + base64.b64encode(stream.getvalue()).decode("ascii"), flush=True)
    print(task.VERDICT, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--sandboxed", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.sandboxed:
        extract(json.loads(args.case.read_text()))
        return 0
    return task.run_sandbox([sys.executable, "-B", str(Path(__file__).resolve()),
                             "--case", str(args.case.resolve()), "--sandboxed"])


if __name__ == "__main__":
    sys.exit(main())
