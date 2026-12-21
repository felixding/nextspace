"""Run the original, fitted, and installed control qualification stages.

Only observed evidence can pass a route. Replaying Tiger proves the original
contract; it does not prove the corresponding Linux implementation.
"""
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from hashlib import sha256

from .common import load_json, write_json


def run_logged(command, log, cwd):
    result=subprocess.run([str(x) for x in command],cwd=cwd,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    log.write_text(result.stdout)
    return result.returncode,result.stdout


def check_contract(observed, expected, keys=()):
    if not isinstance(expected, dict):
        return [] if observed==expected else [{"key":".".join(keys),"expected":expected,"observed":observed}]
    if not isinstance(observed, dict):
        return [{"key":".".join(keys),"expected":expected,"observed":observed}]
    errors=[]
    for key,value in expected.items():
        errors.extend(check_contract(observed.get(key),value,keys+(key,)))
    return errors


def original_checks(root, recipe, output):
    logs=output/"original"
    logs.mkdir(parents=True,exist_ok=True)
    results=[]
    runner=root/"Tests/Tiger/tiger-task.py"
    for task in recipe["original_replays"]:
        path=logs/(task+".log")
        code,stdout=run_logged([sys.executable,"-IB",runner,task],path,root)
        passed=code==0 and stdout.splitlines()[-1:]==["Tiger trace verified"]
        record={"task":task,"status":"passed" if passed else "failed",
                "exit_code":code,"log":str(path.relative_to(output))}
        if passed and task in recipe.get("original_contracts",{}):
            try:
                observed=json.loads(stdout.rsplit("Tiger trace verified",1)[0])
                expected=recipe["original_contracts"][task]
                errors=check_contract(observed,expected)
                record["contract_assertions"]=expected
                record["contract_errors"]=errors
                record["status"]="failed" if errors else "passed"
                write_json(logs/(task+".json"),observed)
            except (ValueError,TypeError) as error:
                record.update(status="failed",error=str(error))
        results.append(record)
        print(f"Original {task}: {record['status']}",flush=True)
    return results


def host_checks(root, recipe, output):
    logs=output/"host"
    logs.mkdir(parents=True,exist_ok=True)
    results=[]
    for item in recipe.get("host_probes",[]):
        name=item["name"]
        program=logs/name
        code,text=run_logged(["clang","-O2",*(root/source for source in item["sources"]),"-lm","-o",program],
                             logs/(name+"-build.log"),root)
        if code:
            status="failed"
            result={"name":name,"status":status,"stage":"compile","exit_code":code}
        else:
            code,text=run_logged([program],logs/(name+".log"),root)
            status="passed" if code==0 else "failed"
            result={"name":name,"status":status,"exit_code":code,"log":"host/"+name+".log",
                    "source_sha256":{source:sha256((root/source).read_bytes()).hexdigest() for source in item["sources"]}}
        results.append(result)
        print(f"Host {name}: {status}",flush=True)
    return results


def result_matrix(recipe, installed):
    """Expand required toolkit/operation routes; missing evidence stays open."""
    lookup={(row["toolkit"],row["operation"],row.get("scale_case")):row
            for row in installed.get("checks",[])}
    rows=[]
    for toolkit in recipe["toolkits"]:
        for operation in recipe["operations"]:
            if toolkit not in operation.get("toolkits",recipe["toolkits"]):
                continue
            cases=recipe["scale_cases"] if operation.get("all_scales") else [None]
            for scale_case in cases:
                key=(toolkit,operation["name"],scale_case)
                row=lookup.get(key)
                if row is None:
                    row={"toolkit":toolkit,"operation":operation["name"],"scale_case":scale_case,
                         "status":"open","reason":"No matching installed normal-path evidence"}
                rows.append(row)
    return rows


def summarize(case, result):
    recipe=case["qualification"]
    if (result["control"]!=case["name"] or
        [r["task"] for r in result["original"]]!=recipe["original_replays"]):
        raise ValueError("Qualification evidence differs from the current control recipe")
    if result["fitting"].get("status")=="passed" and result["fitting"]["input_sha256"]!=case["input_sha256"]:
        raise ValueError("Qualification fit was built from different inputs")
    result["coverage"]=result_matrix(recipe,result["installed"])
    original_passed=all(r["status"]=="passed" for r in result["original"])
    result["evidenced_absences"]=recipe.get("evidenced_absences",[]) if original_passed else []
    checks=result["original"]+result["host"]+result["coverage"]+result["installed"].get("checks",[])
    failed=any(r["status"]=="failed" for r in checks)
    incomplete=any(r["status"] not in ("passed","absent") for r in result["coverage"])
    result["automated_status"]=("failed" if failed or result["fitting"]["status"]=="failed" or
        result["installed"]["status"]=="failed" else "open" if incomplete or
        result["fitting"]["status"]!="passed" else "passed")
    result["status"]="failed" if result["automated_status"]=="failed" else "open"
    return result


def self_test(case):
    """Prove that a missing or failed behavior route cannot pass on pixels alone."""
    import copy
    from .measurements import self_test as backing_self_test
    backing_self_test()
    recipe=case["qualification"]
    missing=result_matrix(recipe,{"checks":[]})
    if not missing or any(row["status"]!="open" for row in missing):
        raise AssertionError("Missing normal widget evidence was accepted")
    passed=[dict(row,status="passed") for row in missing]
    synthetic={"control":case["name"],"original":[{"task":t,"status":"passed"} for t in recipe["original_replays"]],
               "host":[{"status":"passed"}],"fitting":{"status":"passed","input_sha256":case["input_sha256"]},
               "installed":{"status":"passed","checks":passed}}
    result=summarize(case,copy.deepcopy(synthetic))
    if result["automated_status"]!="passed" or result["status"]!="open":
        raise AssertionError("Automated completion must preserve the exploratory review gate")
    candidate=copy.deepcopy(synthetic)
    candidate["installed"]["checks"].pop()
    if summarize(case,candidate)["automated_status"]!="open":
        raise AssertionError("An omitted service route was accepted")
    candidate=copy.deepcopy(synthetic)
    candidate["installed"]["checks"][0]["status"]="failed"
    if summarize(case,candidate)["automated_status"]!="failed":
        raise AssertionError("A failed service route was ignored")
    if not check_contract({"enabled":False},{"enabled":True}):
        raise AssertionError("Incorrect original service state was accepted")
    print(f"Qualification self-test passed: {len(missing)} required routes; missing, failed, and review cases rejected.")


def resume_original(root, recipe, output, prior):
    """Reuse a previously passed original run only while its pins and logs match."""
    result=prior.get("original",[])
    if [r["task"] for r in result]!=recipe["original_replays"] or not all(r["status"]=="passed" for r in result):
        raise ValueError("No complete prior original replay receipt to resume")
    import importlib.util
    spec=importlib.util.spec_from_file_location("original_tiger_gate",root/"Tests/Tiger/tiger-task.py")
    task=importlib.util.module_from_spec(spec);spec.loader.exec_module(task)
    for row in result:
        name=row["task"]
        task.verify_pin(".aqua-tab-input/"+task.TASKS[name])
        stdout=(output/row["log"]).read_text()
        if stdout.splitlines()[-1:]!=[task.VERDICT]:raise RuntimeError(f"Original replay receipt changed: {name}")
        if name in recipe.get("original_contracts",{}):
            observed=json.loads(stdout.rsplit(task.VERDICT,1)[0])
            errors=check_contract(observed,recipe["original_contracts"][name])
            if errors:raise RuntimeError(f"Original service contract differs: {errors}")
            row["contract_assertions"]=recipe["original_contracts"][name]
            row["contract_errors"]=[]
        row["reused_verified_receipt"]=True
    return result


def merge_installed_review(case,current,previous,current_package,previous_package):
    """Reuse observed routes after a source-only package refresh."""
    from .installed import file_hash

    def manifests(package):
        with tarfile.open(package,"r:gz") as archive:
            prefix="nextspace-browser-controls-update/"
            member=archive.getmember(prefix+"project/.build/native-ui/runtime-update/manifest.json")
            runtime=sha256(archive.extractfile(member).read()).hexdigest()
            listing=archive.extractfile(prefix+"MANIFEST.sha256").read().decode().splitlines()
            return runtime,{name:checksum for checksum,name in (line.split("  ",1) for line in listing)}

    current_manifest,current_files=manifests(current_package)
    previous_manifest,previous_files=manifests(previous_package)
    if (file_hash(previous_package)!=previous.get("package_sha256") or
            current_manifest!=previous_manifest or
            current["runtime"]["manifest_sha256"]!=current_manifest or
            previous["runtime"]["manifest_sha256"]!=previous_manifest):
        raise ValueError("Previous installed observations have a different runtime manifest")
    changed={name for name in current_files.keys()|previous_files.keys() if current_files.get(name)!=previous_files.get(name)}
    if any(name!="REVIEW-WORKTREE.json" and name!="project/Tests/Tiger/fit-control.py" and
           not name.startswith(("project/Tests/Tiger/Fitting/","project/docs/")) for name in changed):
        raise ValueError("Previous installed observations contain changing execution inputs")
    if not (previous.get("desktop_opened") and previous.get("storage_check")=="passed" and
            previous.get("cleanup_verified") and previous.get("state_restored")):
        raise ValueError("Previous installed observations have no complete cleanup evidence")
    matrix=result_matrix(case["qualification"],current)
    rerun={toolkit for toolkit in case["qualification"]["toolkits"] if all(
        row["status"] in ("passed","absent") for row in matrix if row["toolkit"]==toolkit)}
    keys={(row["toolkit"],row["operation"],row.get("scale_case")) for row in current["checks"]}
    checks=[row for row in previous["checks"] if row["toolkit"] not in rerun and
            (row["toolkit"],row["operation"],row.get("scale_case")) not in keys]
    checks.extend(current["checks"])
    return dict(current,checks=checks,status="failed" if any(row["status"]=="failed" for row in checks) else "passed",
                runtime_equivalence={"previous_package_sha256":previous["package_sha256"],
                                     "previous_artifact_dir":previous["artifact_dir"],
                                     "manifest_sha256":current_manifest,"changed_qualification_sources":sorted(changed),
                                     "rerun_toolkits":sorted(rerun)})


def verified_review_evidence(root,case,installed_path,review_path,
                             previous_installed=None,previous_package=None):
    """Validate the package, installed session and actual exploratory evidence."""
    from .installed import file_hash

    installed=load_json(installed_path)
    review=load_json(review_path)
    package=root/".build/native-ui/nextspace-browser-controls-update.tar.gz"
    digest=file_hash(package)
    if package.with_suffix(".gz.sha256").read_text().split()[0]!=digest:
        raise ValueError("Published package checksum differs from its sidecar")
    if installed.get("package_sha256")!=digest or review.get("package_sha256")!=digest:
        raise ValueError("Installed and exploratory evidence must match the published package")
    if not (installed.get("desktop_opened") and installed.get("storage_check")=="passed" and
            installed.get("cleanup_verified") and installed.get("state_restored")):
        raise ValueError("The installed review did not finish with its original desktop state")
    if (previous_installed is None)!=(previous_package is None):
        raise ValueError("Previous installed evidence requires its exact package archive")
    if previous_installed is not None:
        installed=merge_installed_review(case,installed,load_json(previous_installed),package,previous_package)
    if review.get("status")!="passed" or not review.get("observations"):
        raise ValueError("Exploratory review observations are required")

    def evidence_file(record):
        path=(root/record["path"]).resolve()
        if not path.is_relative_to(root) or not path.is_file() or file_hash(path)!=record["sha256"]:
            raise ValueError(f"Review evidence changed: {record['path']}")
        return path

    cleanup=load_json(evidence_file(review["cleanup"]))
    if (cleanup.get("session_exit")!=0 or cleanup.get("errors") or cleanup.get("live") or
            cleanup.get("detached_processes",{}).get("remaining") or not cleanup.get("socket_directory_removed")):
        raise ValueError("Exploratory desktop cleanup is incomplete")
    if not review.get("screenshots"):
        raise ValueError("Native review screenshots are required")
    for record in review["screenshots"]:
        with evidence_file(record).open("rb") as stream:
            if stream.read(8)!=b"\x89PNG\r\n\x1a\n":raise ValueError("Review capture is not a PNG")
    if any(row.get("status")!="passed" for row in review["observations"]):
        raise ValueError("Exploratory review contains unresolved observations")

    return installed,review


def finalize_review(root,case,prior_path,installed_path,state_path,review_path,output,
                    previous_installed=None,previous_package=None):
    """Close the exploratory gate with the exact installed build and evidence."""
    from .installed import file_hash

    prior=load_json(prior_path)
    fit=prior["fitting"]
    if (fit.get("status")!="passed" or fit.get("reference_sha256")!=case["reference"]["sha256"] or
            fit.get("input_sha256")!=case["input_sha256"]):
        raise ValueError("The original fit receipt does not match the current reference")
    for name,expected in fit["parameters_sha256"].items():
        if file_hash(prior_path.parent/"fitted"/name)!=expected:raise ValueError(f"Idle parameters changed: {name}")
    installed,review=verified_review_evidence(root,case,installed_path,review_path,
                                              previous_installed,previous_package)

    state=load_json(state_path)
    if state.get("status")!="passed":raise ValueError("State fitting did not pass")
    for name,reference in (("held", "held"),("disabled", "disabled"),("focused", "focused_state")):
        key="reference_sha256" if name=="held" else name+"_reference_sha256"
        if state[key]!=case["reference"][reference]:raise ValueError(f"{name} reference changed")
        groups=state["scales" if name=="held" else name+"_scales"]
        if set(groups)!={"168","170"}:raise ValueError(f"{name} backings are incomplete")
        for rows in groups.values():
            if [row["scale"] for row in rows]!=[1,1.25,1.5,1.75,2] or any(
                    row["original_diff"]["differing"] or not row["repeat_byte_identical"] or
                    not row["integrated_native_byte_identical"] for row in rows):
                raise ValueError(f"{name} native fit is incomplete")
    for name,expected in state["parameters_sha256"].items():
        if file_hash(state_path.parent/"runtime"/name)!=expected:raise ValueError(f"State parameters changed: {name}")

    output.mkdir(parents=True,exist_ok=True)
    original=resume_original(root,case["qualification"],prior_path.parent,prior)
    result={"control":case["name"],"original":original,"original_artifact_dir":str(prior_path.parent),
            "host":host_checks(root,case["qualification"],output),"fitting":fit,
            "state_fitting":str(state_path),"installed":installed,"review":review}
    summarize(case,result)
    if result["automated_status"]=="passed":result["status"]="passed"
    write_json(output/"qualification-receipt.json",result)
    return result


def qualify(root, case, recipe, output, run_fit, run_installed=None, resume=False):
    output.mkdir(parents=True,exist_ok=True)
    receipt=output/"qualification-receipt.json"
    previous=load_json(receipt) if resume else None
    original=resume_original(root,recipe,output,previous) if resume else None
    result={"status":"running","control":case["name"]}
    write_json(receipt,result)
    result["original"]=original if resume else original_checks(root,recipe,output)
    result["host"]=host_checks(root,recipe,output)
    if all(r["status"]=="passed" for r in result["original"]):
        try:
            result["fitting"]=run_fit()
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            result["fitting"]={"status":"failed","error":str(error)}
    else:
        result["fitting"]={"status":"open","reason":"Original reference gate failed"}
    write_json(receipt,result)

    if run_installed is None:
        result["installed"]={"status":"open","reason":"Installed review was not requested","checks":[]}
    elif result["fitting"]["status"]=="passed":
        try:
            result["installed"]=run_installed()
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as error:
            result["installed"]={"status":"failed","error":str(error),"checks":[]}
    else:
        result["installed"]={"status":"open","reason":"The offline visual qualification did not pass","checks":[]}
    result["review"]={"status":"open","reason":"Requires actual exploratory screen and workflow observation"}
    summarize(case,result)
    write_json(receipt,result)
    print("Qualification receipt:",receipt,flush=True)
    return result
