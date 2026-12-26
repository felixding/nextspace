"""Host side of a single, normal NEXTSPACE installed qualification workload."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import uuid

from .common import (compare_pixels, digest, compile_library, held_native, held_reconstruction, load_json, logical_prior, metrics, native,
                     reconstruct, write_json, write_png)
import numpy as np
from .measurements import check_recorded_backing


def review_archive(root):
    directory=Path(os.environ.get("NEXTSPACE_REVIEW_CANDIDATE_DIR") or root/".build/native-ui")
    return directory/"nextspace-browser-controls-update.tar.gz"


def file_hash(path):
    digest=sha256()
    with path.open("rb") as f:
        for data in iter(lambda:f.read(1024*1024),b""):digest.update(data)
    return digest.hexdigest()


def load_native_layer(directory,stem):
    metadata=load_json(directory/(stem+'-rect.json'))
    width,height=metadata['pixel_size']
    actual=np.frombuffer((directory/(stem+'-crop.rgb')).read_bytes(),np.uint8).reshape(height,width,3)
    logical_width=round(metadata['rect'][2])
    if metadata.get('backdrop_device'):
        background=np.frombuffer((directory/(stem+'-backdrop.rgb')).read_bytes(),np.uint8).reshape(height,width,3)
    elif 'backing_rgb' in metadata:
        background=np.ascontiguousarray(metadata['backing_rgb'],dtype=np.uint8)
    else:
        background=np.ascontiguousarray(np.repeat(np.asarray(metadata['backing'],np.uint8)[:,None],logical_width,axis=1))
    return metadata,actual,background


def native_layer_record(directory,stem,operation,tag,actual,expected,metadata,reference=None,
                        background=None,reference_background=None,toolkit='GNUstep',capture=None,reference_extent=None):
    comparison=compare_pixels(actual,expected,directory/(stem+'-diff.png'))
    write_png(directory/(stem+'-expected.png'),expected)
    record=dict(toolkit=toolkit,operation=operation,scale_case=tag,
        status='passed' if not comparison['differing_pixels'] else 'failed',**comparison,
        capture=(capture or stem)+'-screen.png',crop=stem+'-crop.png',diff=stem+'-diff.png',device_size=metadata['pixel_size'])
    if metadata['scale']==120 and reference is not None:
        if background is None or digest(background)!=reference_background:
            record.update(status='failed',original_comparison={'status':'open','reason':'Installed backing differs from original'})
        else:
            target,observed=reference,actual
            if reference_extent is not None:
                x,y,w,h=reference_extent
                target,observed=reference[y:y+h,x:x+w],actual[y:y+h,x:x+w]
            record['original_comparison']=compare_pixels(observed,target,directory/(stem+'-original-diff.png'))
            if reference_extent is not None:record['original_comparison']['extent']=reference_extent
            if record['original_comparison']['differing_pixels']:record['status']='failed'
    return record


def verify_installed(root,case,output,wait_seconds=0,toolkits=None,native_application_only=False,operations=None,
                     pkg_config_path=None,guest_adapter="guest_cancel.py",compare=None,compare_default=False,review_timeout=1200):
    output.mkdir(parents=True,exist_ok=True)
    output=output/("attempt-"+time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])
    output.mkdir()
    env=os.environ.copy()
    launcher_path=(root/"Review.command").resolve(strict=True)
    checkout=launcher_path.parent
    env["LIMA_HOME"]=str(checkout/".build/lima-home")
    lima=checkout/".build/preview-support/NEXTSPACE Preview.app/Contents/MacOS/limactl"
    background=env.get("NEXTSPACE_REVIEW_BACKGROUND")=="1"
    coordination=checkout/".build/tiger-control-queue-coordination.json"
    if background and coordination.exists():
        policy=json.loads(coordination.read_text())["host_desktop_policy"]
        lima=checkout/policy["native_driver"]
        if file_hash(lima)!=policy["native_driver_sha256"]:
            raise RuntimeError("The leased background driver changed")
    if not lima.is_file():raise RuntimeError("The established preview support launcher is unavailable")

    def guest(args,input=None,timeout=30,check=True):
        result=subprocess.run([str(lima),"shell","--workdir","/","nextspace-gui",*map(str,args)],
                              env=env,input=input,capture_output=True,timeout=timeout)
        if check and result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace")+"\n"+result.stdout.decode(errors="replace"))
        return result

    def vm_running():
        state=subprocess.run([str(lima),"list","--format","{{.Status}}","nextspace-gui"],env=env,capture_output=True,text=True,timeout=30)
        if state.returncode:raise RuntimeError(state.stderr)
        return state.stdout.strip()=="Running"

    def active():
        if not vm_running():return ""
        probe=("from pathlib import Path\n"
               "for p in Path('/proc').iterdir():\n"
               " if not p.name.isdigit():continue\n"
               " try:\n"
               "  a=(p/'cmdline').read_bytes().split(b'\\0')\n"
               " except OSError:continue\n"
               " if any(x.endswith(b'/.build/native-ui/macbook-preview.py') for x in a):print(p.name)\n")
        return guest(["python3","-c",probe]).stdout.decode().strip()

    def active_session_roots():
        probe=("from pathlib import Path\nimport json\n"
               "for p in Path('/var/tmp/nextspace-native-ui').glob('macbook-preview-*'):\n"
               " try:\n  owner=json.loads((p/'owner.json').read_text())\n"
               "  argv=(Path('/proc')/str(owner['pid'])/'cmdline').read_bytes()\n"
               "  if b'macbook-preview.py' in argv:print(p)\n"
               " except (OSError,KeyError,ValueError):pass\n")
        return guest(["python3","-c",probe]).stdout.decode().splitlines()

    deadline=time.monotonic()+wait_seconds
    observed=set()
    verified=set()
    def wait_available():
        while active():
            observed.update(active_session_roots())
            if time.monotonic()>=deadline:
                raise RuntimeError("A review session already owns the shared nextspace-gui VM")
            time.sleep(5)
        for previous in sorted(observed-verified):
            cleanup=guest(["cat",previous+"/cleanup.json"],check=False)
            if cleanup.returncode:
                raise RuntimeError(f"Previous shared preview has no cleanup receipt: {previous}")
            report=json.loads(cleanup.stdout)
            if report.get("live") or report.get("errors") or report.get("detached_processes",{}).get("remaining") or not report.get("socket_directory_removed"):
                raise RuntimeError(f"Previous shared preview cleanup is incomplete: {previous}")
            verified.add(previous)
    wait_available()
    archive=review_archive(root)
    work=None

    def prepare_guest():
        nonlocal work
        work=guest(["mktemp","-d","/var/tmp/nextspace-tiger-qualification.XXXXXX"]).stdout.decode().strip()
        if not re.fullmatch(r"/var/tmp/nextspace-tiger-qualification\.[A-Za-z0-9]+",work):
            raise RuntimeError("Unexpected guest qualification workspace")
        fixture=Path(__file__).resolve().parent
        payload=io.BytesIO()
        with tarfile.open(fileobj=payload,mode="w:gz") as stream:
            registration=json.dumps(case,sort_keys=True).encode()
            member=tarfile.TarInfo("recipe.json");member.size=len(registration)
            stream.addfile(member,io.BytesIO(registration))
            for adapter in sorted(fixture.glob("guest_*.py")):
                stream.add(adapter,arcname=adapter.name)
            stream.add(fixture/"measurements.py",arcname="measurements.py")
            for path in sorted((fixture/"probes").iterdir()):
                if path.is_file():stream.add(path,arcname="probes/"+path.name)
            private=[];destinations=set();reference=(root/".build/tiger/reference").resolve()
            for entry in case.get("private_fixture_inputs",[]):
                source=(root/entry["path"]).resolve();destination=Path(entry["destination"])
                if (not source.is_relative_to(reference) or not source.is_file() or destination.is_absolute() or
                    not destination.parts or destination.parts[0]!="private-reference" or ".." in destination.parts or
                    destination in destinations):
                    raise ValueError("Invalid private installed qualification input")
                data=source.read_bytes()
                if sha256(data).hexdigest()!=entry["sha256"]:raise ValueError("Private installed input changed")
                destinations.add(destination);member=tarfile.TarInfo(str(destination));member.size=len(data)
                stream.addfile(member,io.BytesIO(data));private.append(entry)
        if private:write_json(output/"private-inputs.json",private)
        guest(["tar","-xzf","-","-C",work],input=payload.getvalue())
        application=root/".build/tiger/fixture-apps/mousepad.tar.gz"
        if application.is_file() and (operations is None or "real_application" in operations) and (toolkits is None or any(t!="GNUstep" for t in toolkits)):
            # The stock distro application can be qualified from a private
            # package extraction when the optional GUI app is absent.
            with tarfile.open(application,"r:gz") as app_archive:
                records=json.load(app_archive.extractfile("manifest.json"))
                allowed={"manifest.json",*(Path(r["filename"]).name for r in records)}
                if any(not m.isfile() or m.name not in allowed for m in app_archive.getmembers()):
                    raise RuntimeError("Unexpected private application package archive")
                for row in records:
                    if sha256(app_archive.extractfile(Path(row["filename"]).name).read()).hexdigest()!=row["sha256"]:
                        raise RuntimeError("Private application package hash mismatch")
            guest(["mkdir","-p",work+"/mousepad-debs",work+"/mousepad-root"])
            guest(["tar","-xzf","-","-C",work+"/mousepad-debs"],input=application.read_bytes())
            extract=guest(["python3","-c",f"from pathlib import Path\nimport subprocess\nw=Path({work!r})\nfor p in sorted((w/'mousepad-debs').glob('*.deb')):subprocess.run(['dpkg-deb','-x',str(p),str(w/'mousepad-root')],check=True)\ns=w/'mousepad-root/usr/share/glib-2.0/schemas'\nif s.is_dir():subprocess.run(['glib-compile-schemas',str(s)],check=True)"],timeout=120)
            write_json(output/"mousepad-packages.json",records)
        compiler_environment=["env","PKG_CONFIG_PATH="+pkg_config_path] if pkg_config_path else []
        compiler=guest([*compiler_environment,"python3","-B",work+"/"+guest_adapter,"compile","--work",work],timeout=180,check=False)
        (output/"compile.log").write_bytes(compiler.stdout+compiler.stderr)
        if compiler.returncode:
            raise RuntimeError("Guest compiler driver failed; see compile.log")

    package=file_hash(archive)
    expected=archive.with_suffix(".gz.sha256").read_text().split()[0]
    if package!=expected:
        raise RuntimeError("The preview archive digest does not match its sidecar")
    with tarfile.open(archive,"r:gz") as stream:
        member=next((m for m in stream.getmembers() if m.name.endswith("/native-ui/Tiger.theme/Tiger")),None)
        if member is None:raise RuntimeError("Preview package has no Tiger theme binary")
        theme_hash=sha256(stream.extractfile(member).read()).hexdigest()
        # Build comparison code from the exact delivered source snapshot,
        # even if another development iteration changes the live checkout.
        fitted=output/"renderer-source/Fitted"
        source_prefix="/project/Libraries/NativeUI/Tiger/"
        for entry in stream.getmembers():
            if not entry.isfile() or source_prefix not in entry.name:continue
            relative=Path(entry.name.split(source_prefix,1)[1])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe fitted renderer source path")
            if relative.name=="TigerPushButton.h" or (
                    relative.parts[0]=="Fitted" and relative.suffix in (".c",".h",".inc")):
                path=fitted.parent/relative
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(stream.extractfile(entry).read())
    write_json(output/"package.json",{"archive_sha256":package,"tiger_binary_sha256":theme_hash,"member":member.name,
                                      "previous_preview_cleanup_verified":sorted(verified)})

    def collect():
        if work is None:return
        script=("import sys,tarfile\nfrom pathlib import Path\n"
                f"root=Path({work!r})\n"
                "with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as t:\n"
                " for p in sorted(root.iterdir()):\n"
                "  if p.is_file() and p.suffix in ('.png','.json','.jsonl','.log','.txt','.rgb'):t.add(p,arcname=p.name)\n")
        contents=guest(["python3","-c",script],timeout=120,check=False)
        if contents.returncode:raise RuntimeError("Could not collect installed qualification artifacts")
        with tarfile.open(fileobj=io.BytesIO(contents.stdout),mode="r:gz") as stream:
            for m in stream.getmembers():
                if not m.isfile() or Path(m.name).name!=m.name:raise RuntimeError("Invalid guest artifact path")
                (output/m.name).write_bytes(stream.extractfile(m).read())

    launcher=None;session=None;review_owner=None;result={"status":"failed","checks":[],"package_sha256":package,
                                                       "tiger_binary_expected_sha256":theme_hash,
                                                       "artifact_dir":str(output.relative_to(root))}
    log_path=output/"review.log"
    try:
        with log_path.open("w") as log:
            launcher=subprocess.Popen([str(launcher_path)]+(["--background"] if background else []),cwd=checkout,env=env,
                                      stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                text=log_path.read_text(errors="replace")
                match=re.search(r'"event"\s*:\s*"manual-preview-starting"\s*,\s*"root"\s*:\s*"([^"]+)"',text)
                if match:
                    session=match.group(1)
                    if not re.fullmatch(r"/var/tmp/nextspace-native-ui/macbook-preview-[A-Za-z0-9_\-]+",session):
                        raise RuntimeError("Unexpected preview session path")
                    if guest(["test","-S",session+"/control.sock"],check=False).returncode==0:
                        owner=guest(["cat",session+"/owner.json"])
                        review_owner=json.loads(owner.stdout)["pid"]
                        ready=guest(["test","-f",session+"/desktop.png"],check=False).returncode==0
                        if ready and "Preview storage:" in text:break
                if launcher.poll() is not None:raise RuntimeError(f"Review.command exited {launcher.returncode}")
                time.sleep(1)
            else:raise RuntimeError("The ordinary preview did not become ready")
            result.update(session=session,storage_check="passed",desktop_opened=True)
            desktop=guest(["cat",session+"/desktop.png"],timeout=30)
            (output/"desktop-start.png").write_bytes(desktop.stdout)
            prepare_guest()
            selection=[argument for toolkit in (toolkits or ()) for argument in ("--toolkit",toolkit)]
            if native_application_only:selection.append("--native-application-only")
            selection.extend(argument for operation in (operations or ()) for argument in ("--operation",operation))
            review=guest(["python3","-B",work+"/"+guest_adapter,"review","--work",work,"--session",session,*selection],
                         timeout=review_timeout,check=False)
            (output/"guest-review.log").write_bytes(review.stdout+review.stderr)
            collect()
            if (output/"installed.json").is_file():result.update(load_json(output/"installed.json"))
            if review.returncode:
                result["error"]="Guest installed-probe driver exited unsuccessfully"
            elif result.get("runtime",{}).get("tiger_binary_sha256")!=theme_hash:
                result["error"]="Installed Tiger binary does not match the reviewed archive"
            else:
                result["status"]="passed"
            if compare is not None:
                compare(output,result)
            if compare is None or compare_default:
                renderer=compile_library(output,"installed-renderer.dylib",[
                    fitted/name for name in ("FittedButton.c","ProceduralButton.c","ProceduralCaption.c",
                    "hidpi/LogicalReconstruction.c","hidpi/SmoothConservation.c","hidpi/HidpiButton.c",
                    "hidpi/sharpness/SharpCaption.c")]) if (fitted/"FittedButton.c").is_file() else None
                for toolkit,label in (("GNUstep","native"),("GTK 2","gtk-2"),("GTK 3","gtk-3"),
                                      ("GTK 4","gtk-4"),("Qt Widgets","qt-widgets")):
                    rect_path=output/(label+"-reference-rect.json")
                    image_path=output/(label+"-reference-screen.png")
                    if not rect_path.is_file() or not image_path.is_file():continue
                    coords=load_json(rect_path)
                    x,y,w,h=coords["rect"]
                    if coords["scale"]==120 and (w,h)==(96,34) and x==int(x) and y==int(y):
                        compare=subprocess.run([sys.executable,"-IB",str(root/"Tests/Tiger/compare-push-button.py"),
                               str(image_path),"regular-cancel",str(int(x)),str(int(y)),
                               "--package",package],cwd=root,capture_output=True,text=True)
                        log_name=f"installed-{label}-reference.log"
                        (output/log_name).write_text(compare.stdout+compare.stderr)
                        result["checks"].append({"toolkit":toolkit,"operation":"exact_installed_pixels","scale_case":None,
                            "status":"passed" if compare.returncode==0 else "failed",
                            "log":log_name,"rect":coords["rect"]})
                    else:
                        result["checks"].append({"toolkit":toolkit,"operation":"exact_installed_pixels","scale_case":None,
                                                 "status":"open","reason":"No matching original-scale allocated cell","rect":coords})
                    if renderer is None:continue
                    anchor_file=output/(label+"-reference-crop.rgb")
                    if not anchor_file.is_file() or anchor_file.stat().st_size!=40*102*3:continue
                    anchor_pixels=np.frombuffer(anchor_file.read_bytes(),np.uint8).reshape(40,102,3)
                    shade=int(anchor_pixels[0,0,0])
                    if not np.all(anchor_pixels[:,0,:]==shade) or not np.all(anchor_pixels[:,-1,:]==shade):
                        continue
                    logical=np.full((40,102),shade,np.uint8)
                    ok,anchor=native(renderer,(96,34),logical,1.)
                    base=logical_prior(renderer,(96,34),logical)
                    if not ok:raise RuntimeError("Integrated renderer rejected the logical reference geometry")
                    for scale_case in ("100","125","150","175","200","100-return"):
                        stem=label+"-reference"+("" if scale_case=="100" else "-"+scale_case)
                        metadata=output/(stem+"-rect.json");pixels=output/(stem+"-crop.rgb")
                        if not metadata.is_file() or not pixels.is_file():continue
                        sample=load_json(metadata);scale=sample["scale"]/120
                        width,height=sample["pixel_size"]
                        observed=np.frombuffer(pixels.read_bytes(),np.uint8).reshape(height,width,3)
                        valid,expected=native(renderer,(96,34),logical,scale)
                        row=dict(toolkit=toolkit,operation="installed_density_pixels",scale_case=scale_case,
                                 capture=stem+"-screen.png",device_size=[width,height],scale=scale,backdrop=shade)
                        if not valid or expected.shape!=observed.shape[:2] or sample["rect"][2:]!=[96,34]:
                            row.update(status="open",reason="No matching allocated cell or native device dimensions")
                        else:
                            differences=np.abs(observed.astype(np.int16)-expected[:,:,None])
                            differing=int(np.count_nonzero(np.any(differences,axis=2)))
                            prior_ok,prior=native(renderer,(96,34),logical,scale,prior=True)
                            recovered=reconstruct(observed[:,:,0],prior,base,logical,scale) if prior_ok else None
                            recovery=metrics(recovered,anchor) if recovered is not None else None
                            heat=np.zeros_like(observed);heat[:,:,0]=np.minimum(255,differences.max(axis=2)*12)
                            write_png(output/(stem+"-density-diff.png"),heat)
                            row.update(status="passed" if not differing and recovery and not recovery["differing"] and
                                       not sample.get("focused") and not sample.get("default") else "failed",
                                       differing_pixels=differing,total_pixels=width*height,
                                       maximum_channel_error=int(differences.max()),logical_reconstruction=recovery,
                                       focused=sample.get("focused"),default=sample.get("default"))
                        result["checks"].append(row)
                    for state in ("held","disabled","focused"):
                        state_rect=output/(label+"-"+state+"-reference-rect.json")
                        state_screen=output/(label+"-"+state+"-reference-screen.png")
                        if not state_rect.is_file() or not state_screen.is_file():continue
                        coords=load_json(state_rect)
                        x,y,w,h=coords["rect"]
                        if coords["scale"]==120 and (w,h)==(96,34) and x==int(x) and y==int(y):
                            extra=["--focused"] if state=="focused" else ["--state",state]
                            compare=subprocess.run([sys.executable,"-IB",str(root/"Tests/Tiger/compare-push-button.py"),
                                str(state_screen),"regular-cancel",str(int(x)),str(int(y)),"--package",package,
                                *extra],cwd=root,capture_output=True,text=True)
                            log_name=f"installed-{label}-{state}-reference.log"
                            (output/log_name).write_text(compare.stdout+compare.stderr)
                            result["checks"].append({"toolkit":toolkit,"operation":"exact_installed_"+state+"_pixels",
                                "scale_case":None,"status":"passed" if compare.returncode==0 else "failed","log":log_name})
                        ok,state_anchor=held_native(renderer,(96,34),logical,1.,state)
                        if not ok:continue
                        for scale_case in ("100","125","150","175","200","100-return"):
                            stem=label+"-"+state+"-reference"+("" if scale_case=="100" else "-"+scale_case)
                            metadata=output/(stem+"-rect.json");pixels=output/(stem+"-crop.rgb")
                            if not metadata.is_file() or not pixels.is_file():continue
                            sample=load_json(metadata);scale=sample["scale"]/120
                            width,height=sample["pixel_size"]
                            observed=np.frombuffer(pixels.read_bytes(),np.uint8).reshape(height,width,3)
                            valid,expected=held_native(renderer,(96,34),logical,scale,state)
                            row=dict(toolkit=toolkit,operation="installed_"+state+"_density_pixels",scale_case=scale_case,
                                     capture=stem+"-screen.png",device_size=[width,height],scale=scale,backdrop=shade)
                            if not valid or expected.shape!=observed.shape or sample["rect"][2:]!=[96,34]:
                                row.update(status="open",reason="No matching allocated state cell or native device dimensions")
                            else:
                                differences=np.abs(observed.astype(np.int16)-expected.astype(np.int16))
                                differing=int(np.count_nonzero(np.any(differences,axis=2)))
                                recovery=metrics(held_reconstruction(renderer,(96,34),logical,observed,state_anchor,scale,state),state_anchor)
                                heat=np.zeros_like(observed);heat[:,:,0]=np.minimum(255,differences.max(axis=2)*12)
                                write_png(output/(stem+"-density-diff.png"),heat)
                                row.update(status="passed" if not differing and not recovery["differing"] and
                                           sample.get("focused")== (state=="focused") and not sample.get("default") else "failed",
                                           differing_pixels=differing,total_pixels=width*height,
                                           maximum_channel_error=int(differences.max()),logical_reconstruction=recovery,
                                           focused=sample.get("focused"),default=sample.get("default"))
                            result["checks"].append(row)
    except (RuntimeError,OSError,subprocess.SubprocessError,ValueError) as exc:
        result.update(status="failed",error=str(exc))
        try:collect()
        except (RuntimeError,OSError,subprocess.SubprocessError):pass
    finally:
        if review_owner:
            # Use the exact owner declared by the session we launched.
            ownership=guest(["python3","-c",f"from pathlib import Path\np=Path('/proc/{review_owner}/cmdline')\nprint(p.exists() and b'macbook-preview.py' in p.read_bytes())"],check=False)
            if ownership.stdout.strip()==b"True":
                guest(["kill","-TERM",str(review_owner)],check=False)
        elif launcher and launcher.poll() is None:
            os.killpg(launcher.pid,signal.SIGINT)
        if launcher:
            try:launcher.wait(timeout=60)
            except subprocess.TimeoutExpired:
                result["status"]="failed";result["cleanup_error"]="Review launcher did not finish within 60 seconds"
        if session:
            cleanup=guest(["cat",session+"/cleanup.json"],check=False)
            if cleanup.returncode==0:
                (output/"cleanup.json").write_bytes(cleanup.stdout)
                report=json.loads(cleanup.stdout)
                result["cleanup_verified"]=not report.get("errors") and not report.get("live") and not report.get("detached_processes",{}).get("remaining") and report.get("socket_directory_removed")
                if result["cleanup_verified"]:
                    # Session servers may retain a native runtime after the launcher exits.
                    # Recheck the exact session environment, including daemons that exit when the socket closes.
                    verify_processes=r"""
import json
import os
import sys
import time
from pathlib import Path

root=Path(sys.argv[1])
runtime=(root/'xdg-runtime-path').read_text().strip()
startup=json.loads((root/'gpbs-startup.json').read_text())
uid=int(json.loads((root/'owner.json').read_text())['uid'])
markers={os.fsencode('XDG_RUNTIME_DIR='+runtime),
         os.fsencode('NEXTSPACE_SESSION_ID='+startup['session_id'])}

def remaining():
    hits=[]
    for process in Path('/proc').iterdir():
        if not process.name.isdigit() or int(process.name)==os.getpid():
            continue
        try:
            if process.stat().st_uid==uid:
                environment=(process/'environ').read_bytes().split(b'\0')
                if markers.intersection(environment):
                    hits.append(int(process.name))
        except OSError:
            pass
    return sorted(hits)

deadline=time.monotonic()+4
while remaining() and time.monotonic()<deadline:
    time.sleep(.1)
print(json.dumps({'remaining':remaining(), 'socket_directory_removed':not Path(runtime).exists()}))
"""
                    extra=guest(["python3","-c",verify_processes,session],check=False)
                    if extra.returncode==0:
                        processes=json.loads(extra.stdout);write_json(output/"cleanup-processes.json",processes)
                        result["cleanup_verified"]=not processes["remaining"] and processes["socket_directory_removed"]
                    else:result["cleanup_verified"]=False
            else:result["cleanup_verified"]=False
            if not result["cleanup_verified"]:result["status"]="failed"
        if active():result.update(status="failed",cleanup_error="A preview process remains active")
        if file_hash(archive)!=package:result.update(status="failed",error="Preview archive changed during review")
        if (output/"installed.json").exists():
            evidence=load_json(output/"installed.json")
            if not result.get("checks"):result["checks"]=evidence["checks"]
        check_recorded_backing(result["checks"])
        if (output/"initial.json").exists():
            initial=load_json(output/"initial.json")
            restored=load_json(output/"restored.json") if (output/"restored.json").exists() else {}
            result["state_restored"]=(initial.get("scale")==restored.get("scale") and
                initial["appearance"].get("theme")==restored.get("appearance",{}).get("theme") and
                ("screen_reader" not in initial or initial["screen_reader"]==restored.get("screen_reader")))
            if not result["state_restored"]:result.update(status="failed",restore_error="Initial theme, density or accessibility settings were not restored")
        if any(row["status"]=="failed" for row in result["checks"]):result["status"]="failed"
        # Preserve the host evidence and only remove the private probe workspace.
        if work is not None and vm_running() and not active():
            guest(["rm","-rf","--",work],check=False)
        write_json(output/"installed-receipt.json",result)
    return result
