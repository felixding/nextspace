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
    if settings.get('focused'):
        task.verify_pin(".aqua-tab-input/checkbox-focus-exact/quartz_probe.py")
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
        state="low" if phase is not None else settings.get("replay_state",settings["state"])
        low, ink, _, rings = replay.parts(settings["role"],settings["tint"],state,settings["focused"])
        face_bytes=low
        if phase is not None:
            high, high_ink, *_ = replay.parts(settings["role"], settings["tint"], "high",settings["focused"])
            if ink != high_ink or len(captured_masks) != 2 or captured_masks[0] != captured_masks[1]:
                raise ValueError("The default pulse changes caption coverage")
            face_bytes=bytes(round(a+(b-a)*phase) for a,b in zip(low,high))
        face = np.zeros((*crop.shape[:2], 4), dtype=np.uint8)
        face[margin:margin+height, margin:margin+width] = np.frombuffer(
            face_bytes, np.uint8).reshape(height,width,4)
        endpoints=None
        if phase is not None and (case.get('replay_backing') is not None or case.get('include_endpoints')):
            endpoints=np.zeros((2,*face.shape),np.uint8)
            for i,endpoint in enumerate((low,high)):
                endpoints[i,margin:margin+height,margin:margin+width]=np.frombuffer(endpoint,np.uint8).reshape(height,width,4)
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
        halo_mask=halo_rgba=None
        if rings:
            if case.get('replay_backing') is None:
                raise ValueError('Focused binary replay requires an explicit measured backing')
            from render_1x import quartz_probe
            quartz_probe.IMAGE_BOUNDS=(20,20,width,height)
            quartz_probe.RING_BOUNDS=(20-margin,20-margin,width+2*margin,height+2*margin)
            probe=quartz_probe.WindowFocus(replay.inputs,0x1004)
            pixel_count=(width+2*margin)*(height+2*margin)
            target=probe.reserve(pixel_count*4)
            def overlay(shade):
                encoded=bytes((shade,shade,shade,255)[c] for _ in range(pixel_count) for c in probe.byte_order)
                probe.write(probe.target+0x28,'2I',(width+2*margin)*4,target)
                probe.cpu.mem_write(target,encoded);probe.blit_calls.clear()
                mask=probe.source_ring(face_bytes[3::4],quartz_probe.IMAGE_BOUNDS,
                    quartz_probe.IMAGE_BOUNDS,*rings[0])
                if probe.draws[-1]!=('halo',False,quartz_probe.RING_BOUNDS,2,rings[0][0][3]) or probe.blit_calls!=probe.expected_blit_calls:
                    raise ValueError('The original control focus draw sequence changed')
                raw=probe.cpu.mem_read(target,len(encoded))
                rgb=np.array([tuple(raw[i+c] for c in probe.channel_indices) for i in range(0,len(raw),4)],np.uint8)
                return rgb.reshape(*crop.shape[:2],3),np.frombuffer(mask,np.uint8).reshape(crop.shape[:2])
            black,halo_mask=overlay(0);white,other=overlay(255)
            delta=white.astype(int)-black.astype(int)
            if not np.array_equal(halo_mask,other) or np.any(delta!=delta[:,:,:1]):
                raise ValueError('Original halo is not a stable premultiplied overlay')
            halo_rgba=np.concatenate([black,(255-delta[:,:,:1]).astype(np.uint8)],axis=2)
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
    if settings.get('occlusion_rects'):
        if sha256(np.ascontiguousarray(crop).tobytes()).hexdigest()!=settings.get('source_sha256'):
            raise ValueError('The original occluded screenshot changed')
        crop=crop.copy()
        for x0,y0,x1,y1 in settings['occlusion_rects']:
            if not (0<=x0<x1<=crop.shape[1] and 0<=y0<y1<=crop.shape[0]) or np.any(face[y0:y1,x0:x1,3]) or np.any(coverage[y0:y1,x0:x1]):
                raise ValueError('A reference occlusion must lie entirely outside the original control layers')
            crop[y0:y1,x0:x1]=backdrop[y0:y1,x0:x1,None]
    if case.get('replay_backing') is not None:
        # Evaluate the same original native control on the actual neutral
        # installation substrate. The screenshot capture remains independently
        # pinned above, as does the private binary replay supplying these bytes.
        shade=int(case['replay_backing'])
        if not 0<=shade<=255:raise ValueError('Invalid original replay backing')
        backdrop=np.full(crop.shape[:2],shade,np.uint8)
        raw=face.astype(np.uint16)
        composed=raw[:,:,:3]+shade*(255-raw[:,:,3:])//255
        if halo_rgba is not None:
            halo=halo_rgba.astype(np.uint16)
            composed=halo[:,:,:3]+composed*(255-halo[:,:,3:])//255
        gray=case.get('caption_gray',0)
        if gray:
            crop=(composed+(gray-composed)*coverage[:,:,None]/255).astype(np.uint8)
        else:
            crop=(composed*(255-coverage.astype(np.uint16)[:,:,None])//255).astype(np.uint8)
    result=dict(reference=crop,face=face,ink=coverage,glyph_ink=glyphs,backdrop=backdrop)
    if endpoints is not None:result['endpoints']=endpoints
    if halo_mask is not None:result.update(halo_mask=halo_mask,halo_rgba=halo_rgba)
    return result
