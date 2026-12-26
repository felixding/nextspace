#!/usr/bin/env python3
"""Prepare, fit and qualify AppKit controls against private Tiger references."""
import argparse
import base64
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import numpy as np
import scipy
import torch

from Fitting import bezel, caption, geometry, held, hints, neutral, pipeline, qualification
from Fitting.common import (UINT8, SCALES, box_average, compile_library, composite, held_native, held_reconstruction,
                            digest, layer, load_json, logical_prior, metrics, native,
                            reconstruct, rgb, write_bezel_header, write_geometry_header,
                            write_json, write_png)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = (ROOT / ".build/tiger").resolve()


def project_output(path):
    result=path.resolve()
    if not result.is_relative_to(PRIVATE):
        raise ValueError("Fitting outputs belong under .build/tiger/")
    return result


def prepare(case_path, output):
    output=project_output(output)
    env=os.environ.copy()
    if env.get("PYTHONPATH"):
        env["PYTHONPATH"]=os.pathsep.join(str(Path(p).resolve()) for p in env["PYTHONPATH"].split(os.pathsep))
    result=subprocess.run([sys.executable,"-B",str(HERE/"Fitting/reference.py"),
                           "--case",str(case_path.resolve())],capture_output=True,text=True,env=env)
    if result.returncode:
        raise RuntimeError(result.stderr + "\n" + result.stdout)
    lines=result.stdout.splitlines()
    if lines[-1]!="Tiger trace verified":
        raise RuntimeError("Original Tiger verification did not complete")
    payload=next(line.split(" ",1)[1] for line in lines if line.startswith("FIT_REFERENCE "))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(base64.b64decode(payload))
    print(f"Pinned Tiger reference fixture: {output.relative_to(ROOT)}")


def verify_inputs(case, source, output):
    names=set(case["renderer_sources"])|set(case["seeds"].values())
    if not names.issubset(case["input_sha256"]):
        raise RuntimeError("Every renderer and seed input must have a pinned hash")
    for name, expected in case["input_sha256"].items():
        p=(source/name).resolve()
        if not p.is_relative_to(source) or not p.is_relative_to(ROOT) or sha256(p.read_bytes()).hexdigest()!=expected:
            raise RuntimeError(f"Missing or changed fitting input: {name}")
    for name in case["renderer_sources"]:
        target=(output/name).resolve()
        if not target.is_relative_to(output):
            raise ValueError(f"Renderer source escapes its output directory: {name}")
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source/name,target)


def edge_profile(image, scale, probe):
    """Sample the configured cap and lower rim in native device pixels."""
    x0,x1=(round(x*scale) for x in probe["outline_x"])
    y0,y1=(round(y*scale) for y in probe["outline_y"])
    column=image[:,x0:x1].mean(1)
    y=round(probe["cap_y"]*scale)
    x0,x1=(round(x*scale) for x in probe["cap_x"])
    cap=image[y-1:y+2,x0:x1].mean(0)
    return {"cap_contrast":float(cap.max()-cap.min()),
            "lower_outline_contrast":float(255-column[y0:y1].min())}


def draw_scale_label(canvas, text, x, y):
    # Small independent labels outside the native button's actual crop.
    glyphs={"0":["111","101","101","101","111"],"1":["010","110","010","010","111"],
            "2":["111","001","111","100","111"],"5":["111","100","111","001","111"],
            "7":["111","001","010","010","010"],"%":["101","001","010","100","101"]}
    for char in text:
        bits=np.array([[v=="1" for v in row] for row in glyphs[char]])
        bits=np.repeat(np.repeat(bits,2,axis=0),2,axis=1)
        canvas[y:y+10,x:x+6][bits]=55
        x+=9


def evaluate(library, size, reference, backdrop, probe, output=None, repeat=False, expected=None):
    base=logical_prior(library,size,backdrop)
    rows,native_rows,comparison=[],[],[]
    for scale in SCALES:
        start=time.monotonic()
        ok,image=native(library,size,backdrop,scale)
        same=True
        if repeat:
            again_ok,again=native(library,size,backdrop,scale)
            same=ok and again_ok and np.array_equal(image,again)
        elapsed=(time.monotonic()-start)*1000/(2 if repeat else 1)
        prior_ok,prior=native(library,size,backdrop,scale,prior=True)
        restored=reconstruct(image,prior,base,backdrop,scale)
        score=metrics(restored,reference)
        box=metrics(box_average(image,backdrop,scale),reference)
        tag=str(int(scale*100))
        hash_=digest(rgb(image))
        record={"scale":scale,"device_size":[image.shape[1],image.shape[0]],
                "status":bool(ok and prior_ok),"repeat_byte_identical":bool(same),
                "reconstruction_diff":score,"box_average_diff":box,"native_sha256":hash_,
                "native_prior_change":metrics(image,prior),"render_ms":elapsed,
                "contrast":edge_profile(image,scale,probe)}
        if expected is not None:
            record["accepted_native_byte_identical"]=hash_==expected[tag]
        rows.append(record)
        if output is not None:
            write_png(output/f"native-{tag}.png",rgb(image))
            write_png(output/f"reconstructed-{tag}.png",rgb(restored))
            delta=np.abs(restored.astype(np.int16)-reference.astype(np.int16))
            heat=np.zeros((*delta.shape,3),np.uint8)
            heat[:,:,0]=np.where(delta,np.minimum(255,30+8*delta),0)
            write_png(output/f"diff-{tag}.png",heat)
            height,width=image.shape
            row=np.full((height+10,int(reference.shape[1]*max(SCALES))+54,3),245,np.uint8)
            draw_scale_label(row,tag+"%",5,6)
            row[5:5+height,47:47+width]=rgb(image)
            native_rows.append(row)
            gap=np.full((reference.shape[0],5,3),245,np.uint8)
            comparison.append(np.concatenate([rgb(reference),gap,rgb(restored),gap,heat],axis=1))
            comparison.append(np.full((6,reference.shape[1]*3+10,3),245,np.uint8))
    if output is not None:
        write_png(output/"native-sheet-2x.png",np.repeat(np.repeat(np.concatenate(native_rows),2,0),2,1))
        write_png(output/"reconstruction-comparison.png",np.repeat(np.repeat(np.concatenate(comparison[:-1]),3,0),3,1))
    return rows


def qualified(records):
    return all(r["status"] and r["repeat_byte_identical"] and r["reconstruction_diff"]["differing"]==0
               and (r["scale"] not in (1.,2.) or r["box_average_diff"]["differing"]==0) for r in records)


def load_qualified_fit(case,source):
    if not case.get("expected_native_sha256"):
        raise ValueError("A qualified warm fit requires accepted native raster hashes")
    result={}
    for name,entry in case["qualified_fit"].items():
        path=(source/entry["path"]).resolve()
        if not path.is_relative_to(source) or sha256(path.read_bytes()).hexdigest()!=entry["sha256"]:
            raise ValueError(f"Changed qualified fitting parameters: {name}")
        result[name]=load_json(path)
    if set(result)!={"bezel","caption","visual_caption","optical_hints","geometry"}:
        raise ValueError("The qualified fitting parameters are incomplete")
    return result


def fit_installed_renderer(case, source, fixture, output, compare_expected, full_fit=False):
    """Reproduce the earlier, already qualified installed renderer for audit."""
    output=project_output(output)
    output.mkdir(parents=True,exist_ok=True)
    write_json(output/"fit-receipt.json",{"status":"running","name":case["name"]})
    source=source.resolve()
    verify_inputs(case,source,output)

    with np.load(fixture,allow_pickle=False) as f:
        reference=np.ascontiguousarray(f["reference"],dtype=np.uint8)
        backdrop=np.ascontiguousarray(f["backdrop"],dtype=np.uint8)
        mask=f["mask"].astype(bool)
    if reference.ndim!=2 or backdrop.shape!=reference.shape or mask.shape!=reference.shape:
        raise ValueError("Invalid monochrome reference fixture dimensions")
    if digest(rgb(reference))!=case["reference"]["sha256"]:
        raise ValueError("Reference fixture pixel hash differs from the pinned screenshot")
    for name,array in (("mask",mask),("backdrop",backdrop)):
        expected=case["reference"].get(name+"_sha256")
        if expected and digest(array)!=expected:
            raise ValueError(f"Original evaluation fixture {name} has changed")
    size=tuple(case["cell_size"])
    if tuple(reference.shape)!=(size[1]+6,size[0]+6):
        raise ValueError("The reference and renderer dimensions differ")
    seeds={key:load_json(source/name) for key,name in case["seeds"].items()}
    warm=not full_fit and bool(case.get("qualified_fit"))
    qualified_seeds=load_qualified_fit(case,source) if warm else {}
    font=ROOT/case["font"]["path"]
    if sha256(font.read_bytes()).hexdigest()!=case["font"]["sha256"]:
        raise RuntimeError("Independent input font has changed")
    torch.set_num_threads(1)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    started=time.monotonic()
    sharp=output/"hidpi/sharpness"
    refined=output/"hidpi/refinement"

    # Bootstrap the basis renderer from pre-fit analytic seeds. Its 1x
    # component does not read the visual-only geometry or caption.
    bezel_seed=qualified_seeds["bezel"] if warm else seeds["bezel_seed"]
    write_bezel_header(output/"parameters.h",seeds["base_geometry"],bezel_seed)
    geometry_seed=qualified_seeds["geometry"] if warm else dict(seeds["visual_geometry_seed"],contrast=geometry.contrast_seed())
    write_geometry_header(sharp/"sharp_geometry_parameters.h",geometry_seed)
    lib=compile_library(output,"bezel-seed.dylib",["ProceduralButton.c"])
    fitted_bezel=bezel.fit_bezel(lib,reference,backdrop,mask,bezel_seed,case["bezel"])
    write_json(output/"bezel-fit.json",fitted_bezel)
    write_bezel_header(output/"parameters.h",seeds["base_geometry"],fitted_bezel)
    print(f"Bezel rounding: {fitted_bezel['initial_score'][0]} -> {fitted_bezel['bezel_score']['differing']} differing pixels",flush=True)
    lib=compile_library(output,"bezel-fitted.dylib",["ProceduralButton.c"])
    rgba=layer(lib,size,reference.shape)
    background=composite(rgba,backdrop)

    # Exact caption outline fit from the independent pre-fit contours.
    caption_seed=qualified_seeds["caption"] if warm else seeds["caption_seed"]
    caption_settings=dict(case["caption_fit"],outline_adjustments=[]) if warm else case["caption_fit"]
    fitted_caption=caption.fit_exact_caption(reference,background,caption_seed,caption_settings)
    write_json(output/"caption-fit.json",fitted_caption)
    caption.write_caption_header(output/"caption_parameters.h",fitted_caption,exact=True)
    one=compile_library(output,"one-x.dylib",["ProceduralButton.c","ProceduralCaption.c"])
    actual=composite(layer(one,size,reference.shape),backdrop)
    fn=one.render_caption_gray
    fn.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,ctypes.c_double,ctypes.c_double,ctypes.c_double)
    fn.restype=ctypes.c_bool
    if not fn(actual.ctypes.data_as(UINT8),actual.shape[1],actual.shape[0],1.,0.,0.):
        raise RuntimeError("Compiled 1x caption could not be rendered")
    one_score=metrics(actual,reference)
    if one_score["differing"]:
        raise RuntimeError(f"Compiled original-scale fit failed: {one_score}")
    print("Compiled 100%: exact original reference match",flush=True)

    runtime=["ProceduralButton.c","ProceduralCaption.c","hidpi/sharpness/SharpCaption.c",
             "hidpi/LogicalReconstruction.c","hidpi/SmoothConservation.c","hidpi/HidpiButton.c"]
    if warm:
        # Rebuild the previously qualified continuous geometry and vector
        # parameters. The final native checks below are mandatory in this mode.
        visual_caption=qualified_seeds["visual_caption"]
        optical=qualified_seeds["optical_hints"]
        selected=qualified_seeds["geometry"]
        write_json(output/"visual-caption-fit.json",visual_caption)
        write_json(output/"optical-hint-fit.json",optical)
        caption.write_caption_header(refined/"refined_caption_parameters.h",visual_caption)
        caption.write_type_metrics(refined/"type_metrics.h",visual_caption)
        hints.write_hint_header(sharp/"sharp_hint_profile.h",visual_caption["gamma"],optical)
    else:
        # Compute the optical phase candidates on the prior visual contours.
        visual_seed=seeds["visual_caption_seed"]
        caption.write_caption_header(refined/"refined_caption_parameters.h",visual_seed)
        caption.write_type_metrics(refined/"type_metrics.h",visual_seed)
        hints.write_hint_header(refined/"hint_profile.h",visual_seed["gamma"],seeds["hint_seed"])
        hintlib=compile_library(output,"hint-seed.dylib",["hidpi/refinement/RefinedCaption.c"])
        initial_hints=hints.initial_hints(hintlib,reference.shape,visual_seed)
        write_json(output/"initial-hints.json",initial_hints)
        if [x["hints"] for x in initial_hints]!=[x["hints"] for x in seeds["hint_seed"]]:
            print("Optical-phase search selected new starting phases",flush=True)

        outlines=caption.font_outlines(font,case["caption"])
        visual_caption=caption.fit_visual_caption(reference,background,visual_seed,
                                                  seeds["visual_caption_extent_seed"],outlines,
                                                  case["visual_caption_fit"])
        write_json(output/"visual-caption-fit.json",visual_caption)
        print(f"Visual caption fit RMSE {visual_caption['logical_rmse']:.6f}",flush=True)
        caption.write_caption_header(refined/"refined_caption_parameters.h",visual_caption)
        caption.write_type_metrics(refined/"type_metrics.h",visual_caption)
        write_geometry_header(refined/"geometry_parameters.h",seeds["visual_geometry_seed"])
        hintlib=compile_library(output,"hint-fitted.dylib",
                                ["hidpi/refinement/ProceduralButton-refined.c","hidpi/refinement/RefinedCaption.c"],
                                [output])
        optical=hints.conserved_hints(hintlib,size,reference,backdrop,visual_caption,initial_hints,case["hint_fit"])
        write_json(output/"optical-hint-fit.json",optical)
        hints.write_hint_header(sharp/"sharp_hint_profile.h",visual_caption["gamma"],optical)

        # Re-create the previous independent visual layer used as the contrast
        # target. No saved native comparison screenshot is used as geometry input.
        old=compile_library(output,"visual-contrast-seed.dylib",["hidpi/visual/ProceduralButton-clean.c"],[output])
        shape=(2*reference.shape[0],2*reference.shape[1])
        earlier=layer(old,size,shape,2.,visual=True)
        fitted_geometry=geometry.fit_geometry(rgba,earlier,backdrop,size,seeds["visual_geometry_seed"])
        write_json(output/"geometry-fit.json",fitted_geometry)

        # Evaluate the recorded review candidates through the same native runtime.
        candidates=[]
        selected=None
        for recipe in case["contrast_variants"]:
            candidate=geometry.variant(fitted_geometry,recipe)
            write_geometry_header(sharp/"sharp_geometry_parameters.h",candidate)
            candidate_lib=compile_library(output,f"candidate-{recipe['name']}.dylib",runtime)
            records=evaluate(candidate_lib,size,reference,backdrop,case["contrast_probe"])
            valid=qualified(records)
            candidates.append({"name":recipe["name"],"qualified":valid,"scales":records})
            print(f"Contrast candidate {recipe['name']}: {[r['reconstruction_diff']['differing'] for r in records]}",flush=True)
            if recipe["name"]==case["reviewed_variant"]:
                if not valid:
                    raise RuntimeError("The recorded contrast candidate no longer qualifies")
                selected=candidate
        write_json(output/"contrast-candidates.json",candidates)
        if selected is None:
            raise RuntimeError("The fitting recipe must identify its visually reviewed candidate")
    write_json(output/"selected-geometry.json",selected)
    write_geometry_header(sharp/"sharp_geometry_parameters.h",selected)
    final=compile_library(output,"HidpiButton.dylib",runtime)
    expected=case.get("expected_native_sha256") if compare_expected or warm else None
    records=evaluate(final,size,reference,backdrop,case["contrast_probe"],output=output,repeat=True,expected=expected)
    accepted_match=expected is not None and all(r["accepted_native_byte_identical"] for r in records)

    # An independent generated backdrop exercises the C anchor and the
    # fractional inverse without the original reference capture.
    Y,X=np.indices(reference.shape)
    other=np.ascontiguousarray(232+((Y//3+X//3)%2)*14,dtype=np.uint8)
    ok,anchor=native(final,size,other,1.)
    generic=evaluate(final,size,anchor,other,case["contrast_probe"],repeat=True)
    if not ok:
        raise RuntimeError("Generated backing anchor failed")
    warnings=[]
    if not qualified(records):
        warnings.append("A native-scale logical reconstruction or integer box average failed")
    if not qualified(generic):
        warnings.append("A generated-backdrop check failed")
    if expected is not None and not accepted_match:
        warnings.append("Regenerated native pixels differ from the accepted pilot")
    result={"status":"failed" if warnings else "passed","name":case["name"],"reference_sha256":digest(rgb(reference)),
            "fixture_sha256":sha256(fixture.read_bytes()).hexdigest(),
            "input_sha256":case["input_sha256"],"selected_variant":case["reviewed_variant"],
            "fit_mode":"qualified-warm" if warm else "full-optimization",
            "qualified_fit_sha256":{name:entry["sha256"] for name,entry in case.get("qualified_fit",{}).items()} if warm else {},
            "toolchain":{"python":sys.version.split()[0],"torch":torch.__version__,"numpy":np.__version__,
                         "scipy":scipy.__version__,"clang":subprocess.check_output(["clang","--version"],text=True).splitlines()[0]},
            "one_x_compiled":one_score,"parameters_sha256":{str(p.relative_to(output)):sha256(p.read_bytes()).hexdigest()
             for p in (output/"parameters.h",output/"caption_parameters.h",refined/"refined_caption_parameters.h",
                       refined/"type_metrics.h",sharp/"sharp_hint_profile.h",sharp/"sharp_geometry_parameters.h")},
            "scales":records,"generated_backdrop":generic,"accepted_native_byte_identical":accepted_match,
            "warnings":warnings,"seconds":time.monotonic()-started}
    if not warnings and "neutral_backings" in case["reference"]:
        # The historical installed recipe derives every state from this same fit.
        fit_backings(case,fixture,output/"bezel-fit.json",output/"backings")
        fit_held(case,fixture,output/"caption-fit.json",output/"backings/neutral-fit-receipt.json",output/"states")
        for receipt in ("backings/neutral-fit-receipt.json","states/held-fit-receipt.json"):
            result["parameters_sha256"][receipt]=sha256((output/receipt).read_bytes()).hexdigest()
    write_json(output/"fit-receipt.json",result)
    for r in records:
        message=f"{int(r['scale']*100)}%: {r['reconstruction_diff']['differing']} logical differences"
        if expected is not None:
            message+=f", {'matches' if r.get('accepted_native_byte_identical') else 'differs from'} accepted native raster"
        print(message,flush=True)
    print(f"Receipt: {output/'fit-receipt.json'}",flush=True)
    if warnings:
        raise RuntimeError("; ".join(warnings))


def installed_case(case,case_path):
    """Retain the recipe and evidence of an existing delivered renderer."""
    if case.get("installed_recipe"):
        case_path=ROOT/case["installed_recipe"]
        case=load_json(case_path)
    return case,case_path


def fit_control_case(case,fixture,output,*,full_fit=False,seed_overrides=None,
                     renderer_root=None,verify_accepted=False):
    result=pipeline.fit_control(case,ROOT,fixture.resolve(),project_output(output),
        full_fit=full_fit,seed_overrides=seed_overrides,
        source_root=renderer_root.resolve() if renderer_root else ROOT,verify_accepted=verify_accepted)
    print(f"Control fitting {result['status']}: {output/'fit-receipt.json'}")
    return result


def fit_backings(case, fixture, seed_path, output):
    output=project_output(output)
    output.mkdir(parents=True,exist_ok=True)
    size=tuple(case["cell_size"])
    if size!=(96,34):
        raise ValueError("The integrated neutral basis requires the regular 96×34 cell")
    production=ROOT/"Libraries/NativeUI/Tiger/Fitted"
    runtime=output/"runtime"
    shutil.copytree(production,runtime,dirs_exist_ok=True)
    shutil.copy2(production.parent/"TigerPushButton.h",output/"TigerPushButton.h")
    sources=["FittedButton.c","ProceduralButton.c","ProceduralCaption.c",
             "hidpi/sharpness/SharpCaption.c","hidpi/LogicalReconstruction.c",
             "hidpi/SmoothConservation.c","hidpi/HidpiButton.c"]
    baseline=compile_library(runtime,"baseline.dylib",sources)
    with np.load(fixture,allow_pickle=False) as data:
        reference=np.ascontiguousarray(data["reference"],np.uint8)
        backdrop=np.ascontiguousarray(data["backdrop"],np.uint8)
        if reference.shape!=(40,102) or backdrop.shape!=reference.shape:
            raise ValueError("The original reference dimensions differ from the neutral basis")
        if digest(rgb(reference))!=case["reference"]["sha256"] or digest(backdrop)!=case["reference"]["backdrop_sha256"]:
            raise ValueError("The reference or original backdrop hash differs from the pinned fixture")
        targets={}
        for shade in ("170","168"):
            target=np.ascontiguousarray(data["neutral_"+shade],np.uint8)
            if target.shape!=reference.shape or digest(rgb(target))!=case["reference"]["neutral_backings"][shade]:
                raise ValueError(f"Neutral reference {shade} has changed")
            targets[shade]=target
    seed=load_json(seed_path)
    results={}
    for shade,target in targets.items():
        seed=neutral.refine(baseline,reference,backdrop,target,int(shade),seed)
        results[shade]=seed
        print(f"Neutral backing {shade}: {seed['score'][1]} differences",flush=True)
    neutral.write_header(runtime/"flat_parameters.h",results)
    rebuilt=compile_library(runtime,"refitted.dylib",sources)
    rows={}
    for shade,target in targets.items():
        backing=np.full(reference.shape,int(shade),np.uint8)
        expected={}
        for scale in SCALES:
            ok,pixels=native(baseline,size,backing,scale)
            if not ok:raise RuntimeError("The installed renderer cannot evaluate the neutral profile")
            expected[str(int(scale*100))]=digest(rgb(pixels))
        directory=output/shade
        directory.mkdir(exist_ok=True)
        rows[shade]=evaluate(rebuilt,size,target,backing,case["contrast_probe"],directory,True,expected)
    accepted=all(qualified(records) and all(row["accepted_native_byte_identical"] for row in records)
                 for records in rows.values())
    write_json(output/"neutral-fit-receipt.json",{"status":"passed" if accepted else "failed",
        "seed_sha256":sha256(seed_path.read_bytes()).hexdigest(),"reference_sha256":case["reference"]["neutral_backings"],
        "parameters_sha256":sha256((runtime/"flat_parameters.h").read_bytes()).hexdigest(),
        "profiles":results,"scales":rows,"integrated_native_byte_identical":accepted})
    if not accepted:
        raise RuntimeError("Refitted neutral profiles differ from the integrated runtime")


def fit_held(case, fixture, caption_seed, neutral_receipt, output):
    output=project_output(output)
    output.mkdir(parents=True,exist_ok=True)
    production=ROOT/"Libraries/NativeUI/Tiger/Fitted"
    runtime=output/"runtime"
    shutil.copytree(production,runtime,dirs_exist_ok=True)
    shutil.copy2(production.parent/"TigerPushButton.h",output/"TigerPushButton.h")
    sources=["FittedButton.c","ProceduralButton.c","ProceduralCaption.c",
             "hidpi/sharpness/SharpCaption.c","hidpi/LogicalReconstruction.c",
             "hidpi/SmoothConservation.c","hidpi/HidpiButton.c"]
    baseline=compile_library(runtime,"baseline.dylib",sources)
    with np.load(fixture,allow_pickle=False) as data:
        held_data={name:np.ascontiguousarray(data["held_"+name]) for name in case["reference"]["held"]}
        disabled_data={name:np.ascontiguousarray(data["disabled_"+name]) for name in case["reference"]["disabled"]}
        focus_data={name:np.ascontiguousarray(data["focused_"+name]) for name in case["reference"]["focused_state"]}
    for name,array in held_data.items():
        if digest(array)!=case["reference"]["held"][name]:
            raise ValueError(f"Held-state reference {name} has changed")
    for name,array in disabled_data.items():
        if digest(array)!=case["reference"]["disabled"][name]:
            raise ValueError(f"Disabled-state reference {name} has changed")
    if not np.array_equal(disabled_data["ink"],held_data["ink"]):
        raise ValueError("The disabled state requires its own caption coverage fit")
    for name,array in focus_data.items():
        if digest(array)!=case["reference"]["focused_state"][name]:
            raise ValueError(f"Focused-state reference {name} has changed")
    if not np.array_equal(focus_data["ink"],held_data["ink"]):
        raise ValueError("The focused state requires its own caption coverage fit")
    if tuple(case["cell_size"])!=(96,34) or held_data["face"].shape!=(40,102,4):
        raise ValueError("The held-state basis requires the regular 96×34 cell")
    neutral_fit=load_json(neutral_receipt)
    if neutral_fit["status"]!="passed" or neutral_fit["reference_sha256"]!=case["reference"]["neutral_backings"]:
        raise ValueError("The neutral palette must pass its current reference gate before the held fit")
    torch.set_num_threads(1)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    options=dict(case["caption_fit"],outline_adjustments=[])
    caption_fit=caption.fit_exact_caption(255-held_data["ink"],
        np.full_like(held_data["ink"],255),load_json(caption_seed),options)
    caption.write_caption_header(runtime/"held_caption_parameters.h",caption_fit,exact=True)
    header=runtime/"held_caption_parameters.h"
    header.write_text(header.read_text().replace("caption_gamma","held_caption_gamma")
                      .replace("Segment segments","Segment held_segments")
                      .replace("glyph_ends","held_glyph_ends"))
    profiles={shade:held.fit_palette(baseline,held_data["face"],int(shade),neutral_fit["profiles"][shade])
              for shade in ("170","168")}
    held.write_palette(runtime/"held_parameters.h",profiles)
    visual=held.fit_visual_palette(baseline,held_data["face"])
    held.write_visual_palette(runtime/"held_visual_parameters.h",visual)
    disabled_profiles={shade:held.fit_palette(baseline,disabled_data["face"],int(shade),neutral_fit["profiles"][shade])
                       for shade in ("170","168")}
    held.write_disabled_palette(runtime/"disabled_parameters.h",disabled_profiles)
    focus_targets={shade:held.focused_face(focus_data["face"],focus_data["ink"],focus_data[shade],int(shade))
                   for shade in ("170","168")}
    # Fit the actual pre-caption ring composite against the same independent
    # geometric basis. The runtime still draws the caption separately.
    focus_profiles={shade:held.fit_palette(baseline,np.concatenate([target,np.full((*target.shape[:2],1),255,np.uint8)],axis=2),
                     int(shade),neutral_fit["profiles"][shade]) for shade,target in focus_targets.items()}
    held.write_focus_palette(runtime/"focus_parameters.h",focus_profiles)
    focus_visual=held.fit_focus_visual(baseline,focus_targets)
    held.write_focus_palette(runtime/"focus_visual_parameters.h",focus_visual,True)
    rebuilt=compile_library(runtime,"refitted.dylib",sources)
    rows={};disabled_rows={};focus_rows={}
    for state,reference_data,record in (("held",held_data,rows),("disabled",disabled_data,disabled_rows),
                                        ("focused",focus_data,focus_rows)):
        for shade in ("170","168"):
            target=reference_data[shade]
            backing=np.full(target.shape[:2],int(shade),np.uint8)
            size=tuple(case["cell_size"])
            ok,anchor=held_native(rebuilt,size,backing,1.,state)
            if not ok:raise RuntimeError("Held-state logical rendering failed")
            record[shade]=[]
            for scale in SCALES:
                valid,pixels=held_native(rebuilt,size,backing,scale,state)
                previous_ok,previous=held_native(baseline,size,backing,scale,state)
                again_ok,again=held_native(rebuilt,size,backing,scale,state)
                if not valid:raise RuntimeError("Held-state native rendering failed")
                recovered=held_reconstruction(rebuilt,size,backing,pixels,anchor,scale,state)
                row={"scale":scale,"original_diff":metrics(recovered,target),
                     "repeat_byte_identical":again_ok and np.array_equal(again,pixels),
                     "integrated_native_byte_identical":previous_ok and np.array_equal(previous,pixels),
                     "native_sha256":digest(pixels)}
                record[shade].append(row)
                write_png(output/f"{state}-{shade}-{int(scale*100)}.png",pixels)
                print(f"{state.capitalize()} backing {shade} at {scale*100:g}%: {row['original_diff']['differing']} logical channel differences",flush=True)
    accepted=all(not row["original_diff"]["differing"] and row["repeat_byte_identical"] and
                 row["integrated_native_byte_identical"] for group in (*rows.values(),*disabled_rows.values(),*focus_rows.values()) for row in group)
    write_json(output/"held-fit-receipt.json",{"status":"passed" if accepted else "failed",
        "reference_sha256":case["reference"]["held"],"caption_seed_sha256":sha256(caption_seed.read_bytes()).hexdigest(),
        "neutral_receipt_sha256":sha256(neutral_receipt.read_bytes()).hexdigest(),"profiles":profiles,
        "visual":visual,"caption":caption_fit,"scales":rows,
        "disabled_reference_sha256":case["reference"]["disabled"],"disabled_profiles":disabled_profiles,
        "disabled_scales":disabled_rows,
        "focused_reference_sha256":case["reference"]["focused_state"],"focused_profiles":focus_profiles,
        "focused_visual":focus_visual,"focused_scales":focus_rows,
        "parameters_sha256":{name:sha256((runtime/name).read_bytes()).hexdigest() for name in
            ("held_parameters.h","held_visual_parameters.h","held_caption_parameters.h","disabled_parameters.h",
             "focus_parameters.h","focus_visual_parameters.h")}})
    if not accepted:raise RuntimeError("The regenerated held state differs from the integrated renderer")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    check=sub.add_parser("self-test",help="Verify that missing or failed routes cannot pass qualification")
    check.add_argument("--case",type=Path,default=HERE/"Fitting/cancel.json")
    finalize=sub.add_parser("finalize-review",help="Verify the installed and exploratory evidence and close the review gate")
    finalize.add_argument("--case",type=Path,default=HERE/"Fitting/cancel.json")
    finalize.add_argument("--prior",type=Path,required=True,help="Prior original replay and fitting receipt")
    finalize.add_argument("--installed",type=Path,required=True,help="Exact installed qualification receipt")
    finalize.add_argument("--previous-installed",type=Path,help="Previous observations of an identical runtime")
    finalize.add_argument("--previous-package",type=Path,help="Exact archive used by those previous observations")
    finalize.add_argument("--states",type=Path,help="Historical installed renderer's separate state fitting receipt")
    finalize.add_argument("--review",type=Path,required=True,help="Exploratory observations and hashed screenshot evidence")
    finalize.add_argument("--output",type=Path,required=True)
    for name,description in (
        ("fit","Replay the reference and fit every layer and state in a control recipe"),
        ("qualify","Run the same fit with the original, host and installed checks"),
        ("prepare","Save just the reference fixture for reuse"),
    ):
        p=sub.add_parser(name,help=description,description=description)
        p.add_argument("--case",type=Path,default=HERE/"Fitting/cancel.json",help="Control recipe (default: cancel.json)")
        p.add_argument("--output",type=Path,required=True)
        if name in ("fit","qualify"):
            p.add_argument("--reference",type=Path,help="Reuse a pinned reference fixture. By default replay the recipe.")
            p.add_argument("--seed-dir",type=Path)
            p.add_argument("--verify-accepted",action="store_true",
                           help="Require the recorded accepted native pixel hashes")
            p.add_argument("--full-fit",action="store_true",
                           help="Recompute all registered fitting stages from their starting inputs")
        if name=="fit":
            p.add_argument("--renderer-root",type=Path,help="Pinned source checkout containing the model renderer")
            p.add_argument("--seed",action="append",default=[],metavar="NAME=PATH",help="Override an independent model parameter seed")
            p.add_argument("--caption-seed",type=Path,help=argparse.SUPPRESS)
            p.add_argument("--cold-caption",action="store_true",help=argparse.SUPPRESS)
        if name=="qualify":
            p.add_argument("--installed",action="store_true",
                           help="Exercise the exact current package through Review.command")
            p.add_argument("--diagnose-installed",action="store_true",
                           help="Exercise a fully rendered candidate with remaining pixel differences; qualification remains failed")
            p.add_argument("--wait-preview-seconds",type=int,default=0,
                           help="Wait for the existing graphical workload and verify its cleanup receipt")
            p.add_argument("--reuse-fit",action="store_true",
                           help="Re-verify the existing fitted binaries and receipts in this output directory")
            p.add_argument("--resume-installed",action="store_true",
                           help="Revalidate the prior original replay receipts and resume the installed phase")
    args=parser.parse_args()
    case=load_json(args.case)
    if args.command=="qualify" and args.diagnose_installed:
        if not args.installed or not (case.get("model_adapter") or case.get("cases")):
            parser.error("--diagnose-installed requires --installed and a registered control recipe")
    if args.command=="self-test" or (args.command=="finalize-review" and args.states):
        case,args.case=installed_case(case,args.case)
    if args.command=="self-test":
        qualification.self_test(case)
        from Fitting import pipeline_self_test
        pipeline_self_test.self_test(ROOT,project_output(PRIVATE/"fitting/pipeline-self-test"))
    elif args.command=="finalize-review":
        output=project_output(args.output)
        previous=args.previous_installed.resolve() if args.previous_installed else None
        previous_package=args.previous_package.resolve() if args.previous_package else None
        if case.get("model_adapter") or case.get("cases"):
            result=pipeline.finalize_control(ROOT,case,args.prior.resolve(),args.installed.resolve(),
                args.review.resolve(),output,previous,previous_package)
        else:
            states=args.states or args.prior.parent/"fitted/states/held-fit-receipt.json"
            result=qualification.finalize_review(ROOT,case,args.prior.resolve(),args.installed.resolve(),
                states.resolve(),args.review.resolve(),output,previous,previous_package)
        print(f"Qualification {result['status']}: {output/'qualification-receipt.json'}")
        if result["status"]!="passed":raise SystemExit(1)
    elif args.command=="prepare":
        prepare(args.case,args.output)
    elif args.command=="fit":
        if args.reference is None:
            args.reference=project_output(args.output)/"reference.npz"
            prepare(args.case,args.reference)
        if case.get("model_adapter") or case.get("cases"):
            seeds={}
            for entry in args.seed:
                name,separator,path=entry.partition("=")
                if not name or not separator or not path:parser.error("A parameter seed must use NAME=PATH")
                seeds[name]=Path(path)
            if args.caption_seed:seeds["caption"]=args.caption_seed
            result=fit_control_case(case,args.reference,args.output,full_fit=args.full_fit or args.cold_caption,
                seed_overrides=seeds,renderer_root=args.renderer_root,verify_accepted=args.verify_accepted)
            if result["status"]!="passed":raise SystemExit(1)
        else:
            fit_installed_renderer(case,args.seed_dir or ROOT/case["seed_directory"],args.reference.resolve(),
                                   args.output,args.verify_accepted,args.full_fit)
    else:
        if case.get("model_adapter") or case.get("cases"):
            # The same reference, visual, service and review gates apply to
            # every registered AppKit control model.
            output=project_output(args.output)
            reference=args.reference or output/"reference.npz"
            if args.reference is None:prepare(args.case,reference)
            if args.full_fit and args.reuse_fit:
                parser.error("Choose full fitting or reuse of the previous fitting receipt")
            if args.resume_installed and not (args.installed and args.reuse_fit):
                parser.error("--resume-installed requires --installed and --reuse-fit")
            result=pipeline.qualify_control(case,ROOT,reference.resolve(),output,full_fit=args.full_fit,
                verify_accepted=args.verify_accepted,installed=args.installed,wait_seconds=args.wait_preview_seconds,
                reuse_fit=args.reuse_fit,resume=args.resume_installed,diagnose_installed=args.diagnose_installed)
            print(f"Complete control qualification: {result['status']}")
            return 0 if result["status"]=="passed" else 1
        if args.full_fit and args.reuse_fit:
            parser.error("Choose full fitting or reuse of the previous fitting receipt")
        output=project_output(args.output)
        def run_fit():
            reference=args.reference.resolve() if args.reference else output/"reference.npz"
            if args.reference is None:
                prepare(args.case,reference)
            if args.reuse_fit:
                fitted=output/"fitted"
                previous=load_json(fitted/"fit-receipt.json")
                if (previous["status"]!="passed" or previous["input_sha256"]!=case["input_sha256"] or
                    previous["reference_sha256"]!=case["reference"]["sha256"]):
                    raise RuntimeError("The previous fit does not match this recipe and reference")
                for name,expected in previous["parameters_sha256"].items():
                    if sha256((fitted/name).read_bytes()).hexdigest()!=expected:
                        raise RuntimeError(f"Fitted parameter input changed: {name}")
                warm=previous.get("fit_mode")=="qualified-warm"
                if warm:
                    if previous.get("qualified_fit_sha256")!={name:entry["sha256"] for name,entry in case.get("qualified_fit",{}).items()}:
                        raise RuntimeError("The previously used qualified parameters have changed")
                    load_qualified_fit(case,(args.seed_dir or ROOT/case["seed_directory"]).resolve())
                with np.load(reference,allow_pickle=False) as f:
                    target=np.ascontiguousarray(f["reference"],dtype=np.uint8)
                    backdrop=np.ascontiguousarray(f["backdrop"],dtype=np.uint8)
                expected=case["expected_native_sha256"] if args.verify_accepted or warm else None
                rebuilt=evaluate(ctypes.CDLL(str(fitted/"HidpiButton.dylib")),tuple(case["cell_size"]),
                                 target,backdrop,case["contrast_probe"],repeat=True,expected=expected)
                if not qualified(rebuilt) or (expected and not all(r["accepted_native_byte_identical"] for r in rebuilt)):
                    raise RuntimeError("The previously fitted runtime no longer reproduces its required native pixels")
                verify_inputs(case,(args.seed_dir or ROOT/case["seed_directory"]).resolve(),output/"input-recheck")
                previous["reuse_verified"]=True
                previous["rechecked_scales"]=rebuilt
                return previous
            fit_installed_renderer(case,args.seed_dir or ROOT/case["seed_directory"],reference,output/"fitted",args.verify_accepted,args.full_fit)
            return load_json(output/"fitted/fit-receipt.json")
        run_installed=None
        if args.installed:
            def run_installed():
                from Fitting.installed import verify_installed
                return verify_installed(ROOT,case,output/"installed",args.wait_preview_seconds)
        if args.resume_installed and not (args.installed and args.reuse_fit):
            parser.error("--resume-installed requires --installed and --reuse-fit")
        result=qualification.qualify(ROOT,case,case["qualification"],output,run_fit,run_installed,
                                     resume=args.resume_installed)
        if result["status"]!="passed":
            print(f"Complete control qualification: {result['status']}",flush=True)
            return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
