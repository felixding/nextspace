"""Original reference adapter for the rounded-button geometry model."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import numpy as np


def prepare_reference(case,task):
    task.verify_pin(".aqua-tab-input/ordinary-push-button-intel/render_1x.py")
    evidence=task.EVIDENCE/"ordinary-push-button-intel"
    sys.path.insert(0,str(evidence))
    from render_1x import Image,MARGIN,Replay,ROLES
    settings=case["reference"]
    record=json.loads((evidence/"receipt.json").read_text())["pixels"][settings["capture"]]
    image=Image.open(evidence/"captures"/record["crop"]).convert("RGB")
    raster=np.asarray(image,dtype=np.uint8)
    if sha256(raster.tobytes()).hexdigest()!=record["crop_rgb_sha256"]:
        raise RuntimeError("Original native reference image hash mismatch")
    _,_,width,height,_=ROLES[settings["role"]]
    if [width,height]!=case["cell_size"]:raise RuntimeError("Original control geometry differs from the recipe")
    x,y=record["cell_origin"];bx,by,_,_=record["box"]
    left,top=x-bx,y-by
    crop=raster[top-MARGIN:top+height+MARGIN,left-MARGIN:left+width+MARGIN]
    if crop.shape!=(height+2*MARGIN,width+2*MARGIN,3):
        raise RuntimeError("Original reference crop is incomplete")
    return capture(case,crop,record,Replay,MARGIN)


def capture(case, crop, record, Replay, margin):
    """Prepare any registered rounded-button state and its private fit evidence."""
    import numpy as np

    settings = case["reference"]
    if record["role"] != settings["role"] or record["state"] != settings["state"]:
        raise ValueError("The recipe requires the registered original button state")
    phase = record["comparison"].get("phase")
    if phase != settings.get("phase"):
        raise ValueError("The recorded pulse phase changed")
    width, height = case["cell_size"]
    with tempfile.TemporaryDirectory() as directory:
        replay = Replay(Path(directory))
        captured_masks = []
        original_masks = replay.strike.masks

        def capture_masks(*args):
            masks = list(original_masks(*args))
            captured_masks.append(masks)
            yield from masks

        replay.strike.masks = capture_masks
        state="low" if phase is not None else settings["state"]
        low, ink, *_ = replay.parts(settings["role"],settings["tint"],state,settings["focused"])
        face_bytes=low
        if phase is not None:
            high, high_ink, *_ = replay.parts(settings["role"], settings["tint"], "high",settings["focused"])
            if ink != high_ink or len(captured_masks) != 2 or captured_masks[0] != captured_masks[1]:
                raise ValueError("The default pulse changes caption coverage")
            face_bytes=bytes(round(a+(b-a)*phase) for a,b in zip(low,high))
        face = np.zeros((*crop.shape[:2], 4), dtype=np.uint8)
        face[margin:margin+height, margin:margin+width] = np.frombuffer(
            face_bytes, np.uint8).reshape(height,width,4)
        coverage = np.zeros(crop.shape[:2], dtype=np.uint8)
        for (x,y), value in ink.items():
            if 0 <= x < width and 0 <= y < height:
                coverage[y+margin,x+margin] = value
        # Retain the replay's per-glyph evaluation coverage. Adjacent glyphs
        # can share columns, so a global text crop is insufficient for
        # fitting an individual independent outline without saturation.
        glyphs = np.zeros((len(captured_masks[0]), *coverage.shape), np.uint8)
        for index, (px, py, w, h, pixels) in enumerate(captured_masks[0]):
            if len(pixels) != w*h:
                raise ValueError("Incomplete original glyph evaluation coverage")
            for offset, value in enumerate(pixels):
                x, y = px + offset % w, py + offset // w
                if 0 <= x < width and 0 <= y < height:
                    glyphs[index,y+margin,x+margin] = value
        if len(glyphs) != len(case["caption"]) or not np.array_equal(glyphs.sum(0), coverage):
            raise ValueError("Original glyphs do not reproduce the registered caption")
        expected_glyphs = settings.get("glyph_ink_sha256")
        if expected_glyphs and sha256(glyphs.tobytes()).hexdigest() != expected_glyphs:
            raise ValueError("Original glyph evaluation coverage has changed")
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
    return dict(reference=crop,face=face,ink=coverage,glyph_ink=glyphs,backdrop=backdrop)
