"""One reference, fitting and native verification pipeline for AppKit controls."""
from hashlib import sha256
import json
import math
import subprocess
import time

import numpy as np
import torch

from . import recipe
from .common import SCALES, box_average, digest, metrics, reconstruct, write_json, write_png


def source_path(root,case,name):
    path=root/name
    if path.exists():return path
    for previous,current in case.get("source_relocations",{}).items():
        if name==previous or name.startswith(previous+"/"):
            return root/(current+name[len(previous):])
    return path


def evaluate(render,backdrop,reference,output=None):
    """Measure actual deterministic device rasters independently of geometry."""
    anchor=render(backdrop,1.)
    layout=np.zeros(reference.shape[:2],np.uint8)
    records=[]
    for scale in SCALES:
        pixels=render(backdrop,scale);prior=render(backdrop,scale)
        expected_shape=(*[math.ceil(d*scale) for d in layout.shape],3)
        if pixels.shape!=expected_shape or pixels.dtype!=np.uint8:
            raise ValueError(f"Renderer returned invalid {scale:g}x device allocation")
        box=np.stack([box_average(pixels[:,:,c],layout,scale) for c in range(3)],axis=2)
        restored=box if scale in (1.,2.) else np.stack([reconstruct(pixels[:,:,c],prior[:,:,c],anchor[:,:,c],layout,scale) for c in range(3)],axis=2)
        tag=int(scale*100)
        delta=np.abs(restored.astype(int)-reference.astype(int));mask=np.any(delta,axis=2)
        diff=np.zeros_like(restored);diff[mask,0]=np.minimum(255,30+8*delta.max(2)[mask])
        if output is not None:
            for name,image in (("native",pixels),("reconstructed",restored),("diff",diff)):
                write_png(output/f"{name}-{tag}.png",image)
        record={"scale":scale,"shape":list(pixels.shape),"differing_pixels":int(mask.sum()),"pixel_diff":metrics(restored,reference),
                "box_average_diff":metrics(box,reference),"repeat_byte_identical":np.array_equal(prior,pixels),"native_sha256":digest(pixels)}
        records.append(record)
        if output is not None:
            print(f"{tag}%: {record['differing_pixels']} differing logical pixels, maximum {record['pixel_diff']['maximum']}",flush=True)
    if output is not None:write_png(output/"reference.png",reference)
    return records


def fit_case(case,root,arrays,fixture_hash,output,*,full_fit=False,seed_overrides=None,source_root=None,verify_accepted=False):
    started=time.monotonic();output.mkdir(parents=True,exist_ok=True)
    write_json(output/"fit-receipt.json",{"status":"running","name":case["name"]})
    recipe.validate_reference(case,arrays)
    source_root=source_root or root
    def resolve(name):
        path=source_path(source_root,case,name).resolve()
        if not path.is_relative_to(source_root.resolve()):raise ValueError(f"Model input escapes source root: {name}")
        return path
    for name,expected in case["input_sha256"].items():
        if sha256(resolve(name).read_bytes()).hexdigest()!=expected:raise ValueError(f"Changed renderer input {name}")
    if case.get("font"):
        font=case["font"]
        if sha256(resolve(font["path"]).read_bytes()).hexdigest()!=font["sha256"]:raise ValueError("Independent font changed")
    seeds,seed_hashes={},{}
    if not full_fit:
        for name,entry in case.get("parameter_seeds",{}).items():
            path=(root/entry["path"]).resolve()
            if not path.is_relative_to(root.resolve()):raise ValueError("Parameter seed escapes project root")
            data=path.read_bytes();actual=sha256(data).hexdigest()
            if actual!=entry["sha256"]:raise ValueError(f"Changed independent parameter seed: {name}")
            seeds[name]=json.loads(data);seed_hashes[name]=actual
        for name,path in (seed_overrides or {}).items():
            data=path.read_bytes();seeds[name]=json.loads(data);seed_hashes[name]=sha256(data).hexdigest()
    elif seed_overrides:
        raise ValueError("Choose full fitting or explicit parameter seeds")

    torch.set_num_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    model=recipe.adapter(case,"model_adapter","fit_model")
    fitted=model(case,source_root,arrays,output,seeds,resolve)
    render=fitted["render"]
    reference=arrays["reference"];backdrop=arrays["backdrop"]
    rows=evaluate(render,backdrop,reference,output)
    y,x=np.indices(reference.shape[:2]);alternate=np.ascontiguousarray(232+((y//3+x//3)%2)*14,dtype=np.uint8)
    if backdrop.ndim==3:alternate=np.repeat(alternate[:,:,None],backdrop.shape[2],axis=2)
    anchor=render(alternate,1.)
    generated=evaluate(render,alternate,anchor)
    expected=case.get("expected_native_sha256") if verify_accepted or case.get("expected_native_sha256") and not full_fit else None
    if verify_accepted and expected is None:raise ValueError("The recipe has no accepted native raster hashes")
    if expected is not None:
        for row in rows:row["accepted_native_byte_identical"]=row["native_sha256"]==expected[str(int(row["scale"]*100))]
    accepted=expected is not None and all(row["accepted_native_byte_identical"] for row in rows)
    passed=fitted["valid"] and all(r["differing_pixels"]==0 and r["repeat_byte_identical"] for r in rows+generated)
    result=dict(fitted["diagnostics"],status="passed" if passed and (expected is None or accepted) else "failed",
        name=case["name"],model=case["model"],fit_mode="full-optimization" if full_fit else "seeded",
        reference_sha256=digest(reference),elapsed_seconds=time.monotonic()-started,
        fixture_sha256=fixture_hash,input_sha256=case["input_sha256"],parameter_seed_sha256=seed_hashes,
        parameters_sha256={str(path.relative_to(output)):sha256(path.read_bytes()).hexdigest() for path in fitted["parameter_files"]},
        scales=rows,generated_backdrop=generated,accepted_native_byte_identical=accepted)
    write_json(output/"fit-receipt.json",result)
    return result


def fit_control(recipe_data,root,fixture,output,**options):
    """Run the same stages for each registered control/state/size case."""
    started=time.monotonic();fixture_hash=sha256(fixture.read_bytes()).hexdigest()
    results=[]
    with np.load(fixture,allow_pickle=False) as archive:
        for name,case in recipe.cases(recipe_data):
            prefix=f"{name}::" if name is not None else ""
            arrays={key[len(prefix):]:np.ascontiguousarray(archive[key]) for key in archive.files if key.startswith(prefix)}
            result=fit_case(case,root,arrays,fixture_hash,output/name if name is not None else output,**options)
            if name is None:return result
            results.append({"id":name,**result})
    result={"status":"passed" if all(r["status"]=="passed" for r in results) else "failed",
            "name":recipe_data["name"],"elapsed_seconds":time.monotonic()-started,"cases":results}
    write_json(output/"fit-receipt.json",result)
    return result


def qualify_control(recipe_data,root,fixture,output,*,installed=False,wait_seconds=0,**options):
    """Execute the same visual, original, host, installed and review gates.

    A recipe registers the original tasks and required operation matrix. A
    model fitting pass alone cannot close the installed or exploratory gates.
    """
    from . import qualification

    output.mkdir(parents=True,exist_ok=True)
    # A batch may register independent role contracts as well as several
    # visual states of one role. Each role uses this same qualification gate.
    if recipe_data.get("cases") and not recipe_data.get("qualification"):
        results=[]
        with np.load(fixture,allow_pickle=False) as archive:
            for identifier,case in recipe.cases(recipe_data):
                directory=output/identifier;directory.mkdir(exist_ok=True)
                prefix=f"{identifier}::"
                reference=directory/"reference.npz"
                np.savez_compressed(reference,**{key[len(prefix):]:archive[key] for key in archive.files if key.startswith(prefix)})
                result=qualify_control(case,root,reference,directory,installed=installed,wait_seconds=wait_seconds,**options)
                results.append({"id":identifier,**result})
        status="failed" if any(row["status"]=="failed" for row in results) else "open"
        result={"status":status,"control":recipe_data["name"],"cases":results,
                "installed":{"status":status,"reason":"Each registered role retains its own installed evidence"}}
        write_json(output/"qualification-receipt.json",result)
        return result
    contract=recipe_data.get("qualification",{})
    result={"status":"running","control":recipe_data["name"]}
    path=output/"qualification-receipt.json"
    write_json(path,result)
    result["original"]=qualification.original_checks(root,contract,output) if contract.get("original_replays") else []
    result["host"]=qualification.host_checks(root,contract,output)
    if any(row["status"]=="failed" for row in result["original"]+result["host"]):
        result["fitting"]={"status":"open","reason":"Original or host qualification failed"}
    else:
        try:
            result["fitting"]=fit_control(recipe_data,root,fixture,output/"fitted",**options)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            result["fitting"]={"status":"failed","reason":str(error)}
    operations=bool(contract.get("toolkits") and contract.get("operations"))
    if installed and operations and recipe_data.get("installed_adapter") and result["fitting"]["status"]=="passed":
        try:
            driver=recipe.adapter(recipe_data,"installed_adapter","verify_installed")
            result["installed"]=driver(root,recipe_data,output/"installed",wait_seconds)
            evidence=result["installed"]
            if evidence.get("status")=="passed":
                if evidence.get("fitting_receipt_sha256")!=sha256((output/"fitted/fit-receipt.json").read_bytes()).hexdigest():
                    raise ValueError("Installed evidence is not bound to this exact generated control model")
                if not (evidence.get("desktop_opened") and evidence.get("storage_check")=="passed" and
                        evidence.get("cleanup_verified") and evidence.get("state_restored")):
                    raise ValueError("Installed verification did not complete with clean, restored desktop state")
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            result["installed"]={"status":"failed","reason":str(error),"checks":[]}
    else:
        reason="Installed renderer and state/service matrix require qualification" if installed else "Installed review was not requested"
        result["installed"]={"status":"open","reason":reason,"checks":[]}
    result["coverage"]=qualification.result_matrix(contract,result["installed"]) if operations else []
    result["review"]={"status":"open","reason":"Requires actual exploratory screen and workflow observations"}
    observations=result["original"]+result["host"]+result["coverage"]+result["installed"].get("checks",[])
    failed=result["fitting"]["status"]=="failed" or result["installed"]["status"]=="failed" or any(row["status"]=="failed" for row in observations)
    complete=bool(result["original"] and operations and result["fitting"]["status"]=="passed" and
                  result["installed"]["status"]=="passed" and all(row["status"] in ("passed","absent") for row in observations))
    result["automated_status"]="failed" if failed else "passed" if complete else "open"
    result["status"]="failed" if failed else "open"
    write_json(path,result)
    return result


def finalize_control(root,recipe_data,prior_path,installed_path,review_path,output,
                     previous_installed=None,previous_package=None):
    """Close the shared control gate only with exact installed model evidence."""
    from . import qualification

    contract=recipe_data.get("qualification",{})
    if not (contract.get("original_replays") and contract.get("toolkits") and contract.get("operations")):
        raise ValueError("The control recipe lacks its complete original and installed operation contract")
    prior=json.loads(prior_path.read_text())
    fit=prior["fitting"]
    fit_dir=prior_path.parent/"fitted"
    fit_path=fit_dir/"fit-receipt.json"
    if fit.get("status")!="passed" or json.loads(fit_path.read_text())!=fit:
        raise ValueError("Control fitting receipt is missing, changed or failed")
    rows={row["id"]:row for row in fit.get("cases",[])}
    for identifier,case in recipe.cases(recipe_data):
        result=rows.get(identifier) if identifier is not None else fit
        if (not result or result["status"]!="passed" or result["model"]!=case["model"] or
            result["reference_sha256"]!=case["reference"]["sha256"] or result["input_sha256"]!=case["input_sha256"]):
            raise ValueError(f"Fitting evidence differs from control case {identifier or case['name']}")
        if not result.get("accepted_native_byte_identical") or any(
            row["differing_pixels"] or not row["repeat_byte_identical"] for row in result["scales"]+result["generated_backdrop"]):
            raise ValueError(f"Native fitting checks are incomplete for {identifier or case['name']}")
        directory=fit_dir/identifier if identifier is not None else fit_dir
        for name,expected in result["parameters_sha256"].items():
            path=(directory/name).resolve()
            if not path.is_relative_to(directory.resolve()) or sha256(path.read_bytes()).hexdigest()!=expected:
                raise ValueError(f"Generated control parameters changed: {name}")
    installed,review=qualification.verified_review_evidence(root,recipe_data,installed_path,review_path,
                                                            previous_installed,previous_package)
    if installed.get("fitting_receipt_sha256")!=sha256(fit_path.read_bytes()).hexdigest():
        raise ValueError("Installed evidence is not bound to this exact generated control model")
    output.mkdir(parents=True,exist_ok=True)
    original=qualification.resume_original(root,contract,prior_path.parent,prior)
    host=qualification.host_checks(root,contract,output)
    matrix=qualification.result_matrix(contract,installed)
    observations=original+host+matrix+installed.get("checks",[])
    passed=installed.get("status")=="passed" and bool(matrix) and all(row["status"] in ("passed","absent") for row in observations)
    result={"status":"passed" if passed else "failed","control":recipe_data["name"],
            "original":original,"host":host,"fitting":fit,"installed":installed,
            "coverage":matrix,"review":review}
    write_json(output/"qualification-receipt.json",result)
    return result
