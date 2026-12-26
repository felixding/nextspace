"""One reference, fitting and native verification pipeline for AppKit controls."""
from hashlib import sha256
from fractions import Fraction
import json
import math
import subprocess
import time

import numpy as np
import torch

from . import recipe, residual
from .common import SCALES, box_average, compare_pixels, digest, metrics, reconstruct, scale_matrices, write_json, write_png


def source_path(root,case,name):
    path=root/name
    if path.exists():return path
    for previous,current in case.get("source_relocations",{}).items():
        if name==previous or name.startswith(previous+"/"):
            return root/(current+name[len(previous):])
    return path


def evaluate(render,backdrop,reference,output=None,render_ratio=None,device_space=False):
    """Measure actual deterministic device rasters independently of geometry."""
    anchor=render(backdrop,1.)
    layout=np.zeros(reference.shape[:2],np.uint8)
    records=[]
    for scale in SCALES:
        pixels=render(backdrop,scale);prior=render(backdrop,scale)
        expected_shape=reference.shape if device_space else (*[math.ceil(d*scale) for d in layout.shape],3)
        if pixels.shape!=expected_shape or pixels.dtype!=np.uint8:
            raise ValueError(f"Renderer returned invalid {scale:g}x device allocation")
        box=pixels if device_space else np.stack([box_average(pixels[:,:,c],layout,scale) for c in range(3)],axis=2)
        restored=box if device_space or scale in (1.,2.) else np.stack([reconstruct(pixels[:,:,c],prior[:,:,c],anchor[:,:,c],layout,scale) for c in range(3)],axis=2)
        tag=int(scale*100)
        comparison=compare_pixels(restored,reference,output/f"diff-{tag}.png" if output is not None else None)
        if output is not None:
            for name,image in (("native",pixels),("reconstructed",restored)):
                write_png(output/f"{name}-{tag}.png",image)
        ratio=Fraction(scale)
        equivalent=np.array_equal(pixels,render_ratio(backdrop,4*ratio.numerator,4*ratio.denominator)) if render_ratio else False
        record={"scale":scale,"shape":list(pixels.shape),**comparison,
                "box_average_diff":metrics(box,reference),"repeat_byte_identical":np.array_equal(prior,pixels),"native_sha256":digest(pixels)}
        record["equivalent_scale_byte_identical"]=bool(equivalent)
        records.append(record)
        if output is not None:
            print(f"{tag}%: {record['differing_pixels']} differing logical pixels, maximum {record['pixel_diff']['maximum']}",flush=True)
    if output is not None:write_png(output/"reference.png",reference)
    return records


def evaluate_animation(render,reference,backdrop,steps):
    """Verify every registered animation step through the same native scale contract."""
    records=[]
    substrate=backdrop[:,:,0] if backdrop.ndim==3 else backdrop
    for scale in SCALES:
        ratio=Fraction(scale);p,q=ratio.numerator,ratio.denominator
        weights,area,_=scale_matrices(substrate,scale);footprints=np.asarray(weights.sum(1)).ravel()
        different=maximum=0;repeat=equivalent=True;hashes=sha256()
        for phase in range(steps+1):
            logical=reference(backdrop,phase,steps)
            native=render(backdrop,p,q,phase,steps)
            prior=render(backdrop,p,q,phase,steps)
            repeat &= np.array_equal(native,prior)
            equivalent &= np.array_equal(native,render(backdrop,p*4,q*4,phase,steps))
            anchor=render(backdrop,1,1,phase,steps)
            errors=np.abs(anchor.astype(np.int16)-logical.astype(np.int16))
            changed=np.any(errors,axis=2);maximum=max(maximum,int(errors.max()))
            for channel in range(3):
                plane=native[:,:,channel].ravel().astype(np.int64)
                if q==1:
                    restored=((2*(weights@plane)+area)//(2*area)).reshape(substrate.shape)
                else:
                    # The deterministic repeat is the registered device
                    # prior. Its zero residual reconstructs the exact anchor,
                    # subject to the same saturated-footprint check.
                    restored=anchor[:,:,channel].copy().ravel()
                    restored[(weights@(plane==0).astype(np.int64))==footprints]=0
                    restored[(weights@(plane==255).astype(np.int64))==footprints]=255
                    restored=restored.reshape(substrate.shape)
                error=abs(restored.astype(np.int16)-logical[:,:,channel].astype(np.int16))
                changed|=error!=0;maximum=max(maximum,int(error.max()))
            different+=int(changed.sum())
            hashes.update(native.tobytes())
        records.append({'scale':scale,'phases':steps+1,'differing_pixels':different,'maximum_channel_error':maximum,
                        'repeat_byte_identical':bool(repeat),'equivalent_scale_byte_identical':bool(equivalent),'native_sha256':hashes.hexdigest()})
        print(f'{int(scale*100)}%: {steps+1} animation steps, {different} differences',flush=True)
    return records


def case_arrays(archive,name):
    prefix=f"{name}::" if name is not None else ""
    return {key[len(prefix):]:np.ascontiguousarray(archive[key]) for key in archive.files if key.startswith(prefix)}


def validate_inputs(case,source_root,arrays):
    recipe.validate_reference(case,arrays)
    def resolve(name):
        path=source_path(source_root,case,name).resolve()
        if not path.is_relative_to(source_root.resolve()):raise ValueError(f"Model input escapes source root: {name}")
        return path
    for name,expected in case["input_sha256"].items():
        if sha256(resolve(name).read_bytes()).hexdigest()!=expected:raise ValueError(f"Changed renderer input {name}")
    if case.get("font"):
        font=case["font"]
        if sha256(resolve(font["path"]).read_bytes()).hexdigest()!=font["sha256"]:raise ValueError("Independent font changed")
    return resolve


def fit_case(case,root,arrays,fixture_hash,output,*,full_fit=False,seed_overrides=None,source_root=None,verify_accepted=False,correction=None):
    started=time.monotonic();output.mkdir(parents=True,exist_ok=True)
    write_json(output/"fit-receipt.json",{"status":"running","name":case["name"]})
    source_root=source_root or root
    resolve=validate_inputs(case,source_root,arrays)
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
    reference=arrays["reference"];backdrop=arrays["backdrop"]
    fit_mode="full-optimization" if full_fit else "seeded"
    if correction is not None:
        residual.apply(correction,fitted,arrays,output)
        if not full_fit:fit_mode="frozen-residual"
        if verify_accepted and not correction.get("identical",True):
            fitted["valid"]=False
    render=fitted["render"]
    render_ratio=fitted.get("render_ratio")
    if not callable(render_ratio):raise ValueError("The model adapter must expose its native rational scale entry point")
    rows=evaluate(render,backdrop,reference,output,render_ratio,case.get("device_space",False))
    y,x=np.indices(reference.shape[:2]);alternate=np.ascontiguousarray(232+((y//3+x//3)%2)*14,dtype=np.uint8)
    if backdrop.ndim==3:alternate=np.repeat(alternate[:,:,None],backdrop.shape[2],axis=2)
    anchor=render(alternate,1.)
    generated=evaluate(render,alternate,anchor,render_ratio=render_ratio,device_space=case.get("device_space",False))
    allocations=[]
    for allocation in case.get('allocation_checks',[]):
        x,y,w,h=allocation['reference_rect']
        if not (0<=x<x+w<=reference.shape[1] and 0<=y<y+h<=reference.shape[0]):
            raise ValueError('Alternate allocation exceeds the registered original reference')
        name=allocation['name']
        if not name.isidentifier():
            raise ValueError('Alternate allocation requires an identifier')
        folder=output/('allocation-'+name);folder.mkdir(exist_ok=True)
        substrate=np.ascontiguousarray(backdrop[y:y+h,x:x+w])
        target=np.ascontiguousarray(reference[y:y+h,x:x+w])
        if 'allocation_size' in allocation:
            new_w,new_h=allocation['allocation_size']
            if new_h!=h or new_w<=0 or substrate.ndim!=2 or np.any(substrate!=substrate[:,:1]):
                raise ValueError('A horizontal reflow check requires a row-uniform backing and a fixed height')
            substrate=np.ascontiguousarray(np.repeat(substrate[:,:1],new_w,axis=1))
            original=target
            target=render(substrate,1.).copy()
            for region in allocation['matches']:
                sx,sy,rw,rh=region['source'];dx,dy=region['destination']
                if not (0<=sx<sx+rw<=w and 0<=sy<sy+rh<=h and
                        0<=dx<dx+rw<=new_w and 0<=dy<dy+rh<=new_h):
                    raise ValueError('Reflow comparison exceeds its registered allocation')
                target[dy:dy+rh,dx:dx+rw]=original[sy:sy+rh,sx:sx+rw]
        records=evaluate(render,substrate,target,folder,render_ratio)
        allocations.append({'specification':allocation,'scales':records})
    expected=case.get("expected_native_sha256") if verify_accepted or case.get("expected_native_sha256") and not full_fit else None
    if verify_accepted and expected is None:raise ValueError("The recipe has no accepted native raster hashes")
    if expected is not None:
        for row in rows:row["accepted_native_byte_identical"]=row["native_sha256"]==expected[str(int(row["scale"]*100))]
    accepted=expected is not None and all(row["accepted_native_byte_identical"] for row in rows)
    passed=fitted["valid"] and all(r["differing_pixels"]==0 and r["repeat_byte_identical"] and r["equivalent_scale_byte_identical"] for r in rows+generated)
    passed=passed and allocations_passed(case,{'allocations':allocations})
    animation=[]
    if case.get('phase_steps'):
        if not callable(fitted.get('render_phase')) or not callable(fitted.get('phase_reference')):
            raise ValueError('An animation case must expose native phases and original phase measurements')
        animation=evaluate_animation(fitted['render_phase'],fitted['phase_reference'],backdrop,case['phase_steps'])
        accepted_animation=case.get('expected_animation_sha256')
        passed=passed and all(not r['differing_pixels'] and r['repeat_byte_identical'] and r['equivalent_scale_byte_identical'] and
            (accepted_animation is None or accepted_animation[str(int(r['scale']*100))]==r['native_sha256']) for r in animation)
    result=dict(fitted["diagnostics"],status="passed" if passed and (expected is None or accepted) else "failed",
        name=case["name"],model=case["model"],fit_mode=fit_mode,
        reference_sha256=digest(reference),elapsed_seconds=time.monotonic()-started,
        fixture_sha256=fixture_hash,input_sha256=case["input_sha256"],parameter_seed_sha256=seed_hashes,
        parameters_sha256={str(path.relative_to(output)):sha256(path.read_bytes()).hexdigest() for path in fitted["parameter_files"]},
        scales=rows,generated_backdrop=generated,accepted_native_byte_identical=accepted)
    if animation:result['animation']=animation
    if allocations:result['allocations']=allocations
    write_json(output/"fit-receipt.json",result)
    return result


def export_models(recipe_data,output,results):
    """Dispatch each registered component through its shared model exporter."""
    registered=dict(recipe.cases(recipe_data))
    groups={}
    for result in results:
        case=registered[result.get('id')]
        exporter=case.get('export_adapter')
        if exporter:groups.setdefault(exporter,[]).append(result)
    artifacts={}
    for name,group in groups.items():
        exporter=recipe.adapter({'export_adapter':name},'export_adapter','export_model')
        for path in exporter(recipe_data,output,group):
            relative=str(path.relative_to(output))
            if relative in artifacts:raise ValueError(f'Duplicate fitted export: {relative}')
            artifacts[relative]=sha256(path.read_bytes()).hexdigest()
    return artifacts


def shared_corrections(cases,root,archive,output,full_fit):
    """Resolve training by pinned reference, independent of case order."""
    groups={}
    for name,case in cases:
        if residual.registered(case):
            groups.setdefault(case["optical_parameters"]["residual"],[]).append((name,case))
    layers={}
    for group in groups.values():
        name,first=group[0]
        for identifier,case in group:
            if any(case[key]!=first[key] for key in ("optical_parameters","installed_layer","cell_size")):
                raise ValueError("A shared optical profile must describe one static layer")
            validate_inputs(case,root,case_arrays(archive,identifier))
        training=None
        if full_fit:
            profile,_=residual.registration(first,root)
            matches=[key for key,c in group if c["reference"]["sha256"]==profile["training_reference_sha256"]]
            if len(matches)!=1:raise ValueError("Expected one pinned training case per optical profile")
            name=matches[0]
            training=case_arrays(archive,name)
        layer=residual.fit_layer(first,root,output/name if name else output,training)
        layers.update((key,layer) for key,_ in group)
    return layers


def fit_control(recipe_data,root,fixture,output,**options):
    """Run the same stages for each registered control/state/size case."""
    started=time.monotonic();fixture_hash=sha256(fixture.read_bytes()).hexdigest()
    output.mkdir(parents=True,exist_ok=True)
    write_json(output/"fit-receipt.json",{"status":"running","name":recipe_data["name"]})
    results=[]
    with np.load(fixture,allow_pickle=False) as archive:
        cases=recipe.cases(recipe_data)
        layers=shared_corrections(cases,options.get("source_root") or root,archive,output,options.get("full_fit",False))
        for name,case in cases:
            arrays=case_arrays(archive,name)
            result=fit_case(case,root,arrays,fixture_hash,output/name if name is not None else output,
                            correction=layers.get(name),**options)
            if name is None:
                if result["status"]=="passed" and recipe_data.get("export_adapter"):
                    result["export_sha256"]=export_models(recipe_data,output,[result])
                    write_json(output/"fit-receipt.json",result)
                return result
            results.append({"id":name,**result})
    result={"status":"passed" if all(r["status"]=="passed" for r in results) else "failed",
            "name":recipe_data["name"],"elapsed_seconds":time.monotonic()-started,"cases":results}
    if result["status"]=="passed":
        result["export_sha256"]=export_models(recipe_data,output,results)
        result["elapsed_seconds"]=time.monotonic()-started
    write_json(output/"fit-receipt.json",result)
    return result


def resume_fit(recipe_data,root,fixture,output):
    """Reuse only the same verified reference, fitted source and output files."""
    result=json.loads((output/"fit-receipt.json").read_text())
    if result.get("status")!="passed":raise ValueError("No passed fitting receipt to resume")
    fixture_hash=sha256(fixture.read_bytes()).hexdigest()
    rows={row["id"]:row for row in result.get("cases",[])}
    for identifier,case in recipe.cases(recipe_data):
        row=rows.get(identifier) if identifier is not None else result
        if not row or not row.get("accepted_native_byte_identical") or row["fixture_sha256"]!=fixture_hash or row["input_sha256"]!=case["input_sha256"] or row["reference_sha256"]!=case["reference"]["sha256"]:
            raise ValueError("Saved fitting evidence differs from the registered reference or model")
        for name,expected in case["input_sha256"].items():
            if sha256(source_path(root,case,name).read_bytes()).hexdigest()!=expected:
                raise ValueError(f"Fitted source changed: {name}")
        if case.get("font") and sha256(source_path(root,case,case["font"]["path"]).read_bytes()).hexdigest()!=case["font"]["sha256"]:
            raise ValueError("Independent font changed")
        expected_native=case["expected_native_sha256"]
        if any(value["differing_pixels"] or not value["repeat_byte_identical"] or not value.get("equivalent_scale_byte_identical") or value["native_sha256"]!=expected_native[str(int(value["scale"]*100))] for value in row["scales"]):
            raise ValueError("Saved native fitting evidence differs from the accepted scales")
        if any(value["differing_pixels"] or not value["repeat_byte_identical"] or not value.get("equivalent_scale_byte_identical") for value in row["generated_backdrop"]):
            raise ValueError("Saved alternate-backing fitting evidence is incomplete")
        if case.get('phase_steps') and not animation_passed(case,row):
            raise ValueError('Saved animation evidence differs from the accepted phase matrix')
        if not allocations_passed(case,row):
            raise ValueError('Saved alternate-allocation evidence is incomplete')
        directory=output/identifier if identifier is not None else output
        residual.verify_saved(case,root,directory,row)
        for name,expected in row["parameters_sha256"].items():
            path=(directory/name).resolve()
            if not path.is_relative_to(directory.resolve()) or sha256(path.read_bytes()).hexdigest()!=expected:
                raise ValueError(f"Saved parameters changed: {name}")
    for name,expected in result.get("export_sha256",{}).items():
        path=(output/name).resolve()
        if not path.is_relative_to(output.resolve()) or sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Saved model export changed: {name}")
    return result


def animation_passed(case,row):
    records=row.get('animation',[]);expected=case.get('expected_animation_sha256',{})
    return len(records)==len(SCALES) and all(r['phases']==case['phase_steps']+1 and not r['differing_pixels'] and
        not r['maximum_channel_error'] and r['repeat_byte_identical'] and r.get('equivalent_scale_byte_identical') and
        r['native_sha256']==expected.get(str(int(r['scale']*100))) for r in records)

def allocations_passed(case,row):
    expected=case.get('allocation_checks',[]);actual=row.get('allocations',[])
    return len(actual)==len(expected) and all(
        measured['specification']==registered and
        len(measured['scales'])==len(SCALES) and all(
            not sample['differing_pixels'] and sample['repeat_byte_identical'] and
            sample['equivalent_scale_byte_identical'] for sample in measured['scales'])
        for measured,registered in zip(actual,expected))


def renderable_failed_fit(recipe_data,fit):
    """Allow an installed diagnostic only for fully generated native models."""
    if fit.get("status")!="failed":return False
    registered=dict(recipe.cases(recipe_data))
    rows={entry["id"]:entry for entry in fit["cases"]} if "cases" in fit else {None:fit}
    return set(rows)==set(registered) and all(
        not registered[name].get("export_adapter") and len(entry.get("scales",[]))==len(SCALES) and
        all(scale["repeat_byte_identical"] and scale["equivalent_scale_byte_identical"]
            for scale in entry["scales"]) for name,entry in rows.items())


def qualify_control(recipe_data,root,fixture,output,*,installed=False,wait_seconds=0,reuse_fit=False,resume=False,
                    diagnose_installed=False,**options):
    """Execute the same visual, original, host, installed and review gates.

    A recipe registers the original tasks and required operation matrix. A
    model fitting pass alone cannot close the installed or exploratory gates.
    """
    from . import qualification

    output.mkdir(parents=True,exist_ok=True)
    # A batch may register independent role contracts as well as several
    # visual states of one role. Each role uses this same qualification gate.
    if not recipe_data.get("qualification") and any(c.get("qualification") for c in recipe_data.get("cases",[])):
        results=[]
        with np.load(fixture,allow_pickle=False) as archive:
            for identifier,case in recipe.cases(recipe_data):
                directory=output/identifier;directory.mkdir(exist_ok=True)
                prefix=f"{identifier}::"
                reference=directory/"reference.npz"
                np.savez_compressed(reference,**{key[len(prefix):]:archive[key] for key in archive.files if key.startswith(prefix)})
                result=qualify_control(case,root,reference,directory,installed=installed,wait_seconds=wait_seconds,reuse_fit=reuse_fit,resume=resume,diagnose_installed=diagnose_installed,**options)
                results.append({"id":identifier,**result})
        status="failed" if any(row["status"]=="failed" for row in results) else "open"
        result={"status":status,"control":recipe_data["name"],"cases":results,
                "installed":{"status":status,"reason":"Each registered role retains its own installed evidence"}}
        write_json(output/"qualification-receipt.json",result)
        return result
    contract=recipe_data.get("qualification",{})
    result={"status":"running","control":recipe_data["name"]}
    path=output/"qualification-receipt.json"
    original=qualification.resume_original(root,contract,output,json.loads(path.read_text())) if resume else None
    write_json(path,result)
    result["original"]=original if resume else (qualification.original_checks(root,contract,output) if contract.get("original_replays") else [])
    result["host"]=qualification.host_checks(root,contract,output)
    if any(row["status"]=="failed" for row in result["original"]+result["host"]):
        result["fitting"]={"status":"open","reason":"Original or host qualification failed"}
    else:
        try:
            result["fitting"]=resume_fit(recipe_data,root,fixture,output/"fitted") if reuse_fit else fit_control(recipe_data,root,fixture,output/"fitted",**options)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            result["fitting"]={"status":"failed","reason":str(error)}
    operations=bool(contract.get("toolkits") and contract.get("operations"))
    diagnostic=diagnose_installed and renderable_failed_fit(recipe_data,result["fitting"])
    if installed and operations and recipe_data.get("installed_adapter") and (result["fitting"]["status"]=="passed" or diagnostic):
        try:
            driver=recipe.adapter(recipe_data,"installed_adapter","verify_installed")
            installed_recipe=dict(recipe_data,_resume_installed=resume,_diagnose_failed_fit=diagnostic)
            result["installed"]=driver(root,installed_recipe,output/"installed",wait_seconds)
            evidence=result["installed"]
            if diagnostic:evidence["visual_fit_diagnostic"]=True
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
    for name,expected in fit.get("export_sha256",{}).items():
        path=(fit_dir/name).resolve()
        if not path.is_relative_to(fit_dir.resolve()) or sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError(f"Exported control model changed: {name}")
    for identifier,case in recipe.cases(recipe_data):
        result=rows.get(identifier) if identifier is not None else fit
        if (not result or result["status"]!="passed" or result["model"]!=case["model"] or
            result["reference_sha256"]!=case["reference"]["sha256"] or result["input_sha256"]!=case["input_sha256"]):
            raise ValueError(f"Fitting evidence differs from control case {identifier or case['name']}")
        if not result.get("accepted_native_byte_identical") or any(
            row["differing_pixels"] or not row["repeat_byte_identical"] or not row.get("equivalent_scale_byte_identical") for row in result["scales"]+result["generated_backdrop"]):
            raise ValueError(f"Native fitting checks are incomplete for {identifier or case['name']}")
        if case.get('phase_steps') and not animation_passed(case,result):
            raise ValueError('Native animation fitting checks are incomplete')
        if not allocations_passed(case,result):
            raise ValueError('Native alternate-allocation fitting checks are incomplete')
        directory=fit_dir/identifier if identifier is not None else fit_dir
        residual.verify_saved(case,root,directory,result)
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
