#!/usr/bin/env python3
"""Exercise the existing review/update/launch chain with a strict Lima stand-in.

Only a temporary project checkout and its ignored build directory are used; HOME is never overridden.
The stand-in rejects edits of running instances exactly as the real CLI does.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pty
import select
import signal
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--original-launcher',required=True,type=Path)
p.add_argument('--previous-launcher',type=Path)
p.add_argument('--output',required=True,type=Path)
a=p.parse_args()
repo=Path(__file__).resolve().parents[2]
legacy=a.original_launcher.read_text()
rows=[]
def check(case,passed):
    rows.append(dict(case=case,passed=bool(passed)))
    assert passed,case

def executable(path,source):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(source);path.chmod(0o755)

with tempfile.TemporaryDirectory(prefix='nextspace-review-regression-') as temporary:
    root=Path(temporary);package=root/'package/nextspace-browser-controls-update'
    package.mkdir(parents=True)
    shutil.copy2(repo/'Tests/Lima/Update.command',package/'Update.command')
    shutil.copy2(repo/'Tests/Lima/repair-preview-launcher.sh',package/'repair-preview-launcher.sh')
    (package/'project').mkdir()
    runtime_path=Path('.build/native-ui/runtime-update')
    runtime=package/'project'/runtime_path
    runtime.mkdir(parents=True)
    (runtime/'manifest.json').write_text('[]\n')
    capacity=package/'project/Tests/Lima/preview-capacity.sh';capacity.parent.mkdir(parents=True)
    for name in ('preview-capacity.sh','preview-launch.sh','preview-app-runtime.sh'):
        shutil.copy2(repo/'Tests/Lima'/name,capacity.parent/name)
    remote=root/'remote';remote.mkdir();archive=remote/'nextspace-browser-controls-update.tar.gz'
    primary_revision='1'*40
    feature_revision='2'*40

    def pack(target, revision, content):
        (package/'REVIEW-COMMIT').write_text(revision+'\n')
        (package/'project/review-payload.txt').write_text(content+'\n')
        (package/'MANIFEST.sha256').write_text(''.join(
            hashlib.sha256(path.read_bytes()).hexdigest()+'  '+str(path.relative_to(package))+'\n'
            for path in sorted(package.rglob('*')) if path.is_file() and path.name!='MANIFEST.sha256'))
        target.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(target,'w:gz') as t:t.add(package,arcname=package.name)
        target.with_suffix('.gz.sha256').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n')

    pack(archive,primary_revision,'qualified fixture payload')
    pending=root/'built-fixtures'
    pack(pending/feature_revision/archive.name,feature_revision,'qualified feature payload')
    fake=root/'bin';fake.mkdir()
    executable(fake/'uname','#!/bin/sh\nif [ "$1" = -m ]; then echo arm64; else exec /usr/bin/uname "$@"; fi\n')
    executable(fake/'stat','#!'+sys.executable+'''\nimport os,sys
from pathlib import Path
if sys.argv[1:3]==['-f','%z'] and Path(sys.argv[3]).name=='disk':
 print(Path(os.environ['NXS_REVIEW_ACTUAL_DISK']).read_text().strip())
else:os.execv('/usr/bin/stat',['stat',*sys.argv[1:]])
''')
    executable(fake/'df','#!/bin/sh\nprintf "Filesystem 1024-blocks Used Available Capacity Mounted\\n/dev/fixture 16777216 0 8388608 0%% /fixture\\n"\n')
    executable(fake/'hostname', '#!/bin/sh\necho macbook\n')
    executable(fake/'osascript', '#!/bin/sh\nprintf "%s\\n" "$NXS_REVIEW_MAC_DISPLAY"\n')
    executable(fake/'git','#!'+sys.executable+'''\nimport os,sys
from pathlib import Path
args=sys.argv[1:]
assert args[:1]==['-C'] and args[2]=='rev-parse',args
changed=Path(os.environ['NXS_REVIEW_STATE']).with_name('checkout-changed')
if '--abbrev-ref' in args:
    print(os.environ['NXS_REVIEW_BRANCH'])
else:
    print(os.environ['NXS_REVIEW_NEXT_REVISION'] if changed.exists() else os.environ['NXS_REVIEW_REVISION'])
''')
    publisher='''import os,shutil,sys
from pathlib import Path
revision=sys.argv[-1]
checkout=Path(os.environ['NEXTSPACE_CHECKOUT'])
cache=checkout/'.build/native-ui/review-packages'/revision
if not cache.exists():
    fixture=Path(os.environ['NXS_REVIEW_BUILD_FIXTURE'])/revision
    if not fixture.is_dir():
        sys.exit('Preview build failed')
    shutil.copytree(fixture,cache)
    with Path(os.environ['NXS_REVIEW_BUILD_LOG']).open('a') as log:
        log.write(revision+'\\n')
if 'NXS_REVIEW_NEXT_REVISION' in os.environ:
    Path(os.environ['NXS_REVIEW_STATE']).with_name('checkout-changed').touch()
'''
    lima='#!'+sys.executable+'''\nimport json,os,sys
from pathlib import Path
args=sys.argv[1:]
if args[:1]==['--tty=false']:args=args[1:]
state=Path(os.environ['NXS_REVIEW_STATE']);current=state.read_text().strip()
with Path(os.environ['NXS_REVIEW_LOG']).open('a') as f:f.write(json.dumps(dict(arguments=args,state=current))+'\\n')
if args[0]=='list':
 assert args[1]=='--format' and args[3:]==['nextspace-gui'],args
 values={'{{.Status}}':current,'{{.VMType}}':'vz','{{.Dir}}':str(Path(os.environ['LIMA_HOME'])/'nextspace-gui'),
         '{{.Disk}}':Path(os.environ['NXS_REVIEW_CONFIGURED_DISK']).read_text().strip()}
 print(values[args[2]])
elif args[0]=='edit':
 if current=='Running':sys.exit('FATA[0000] cannot edit a running instance')
 assert current=='Stopped',args
 if args[1:3]==['nextspace-gui','--disk']:
  assert args[3] in ('28','32','34'),args
  Path(os.environ['NXS_REVIEW_CONFIGURED_DISK']).write_text(str(int(args[3])*1024**3))
 else:
  assert args[1:3]==['nextspace-gui','--set'],args
  assert '"mountPoint": "/workspace"' in args[3] and '"/home/felixding.guest"' in args[3]
elif args[0]=='start':
 assert current=='Stopped' and args[1:]==['nextspace-gui'];state.write_text('Running')
 if 'NEXTSPACE_REVIEW_DISPLAY_MODE' in os.environ:
  screen,width,height,scale=os.environ['NXS_REVIEW_MAC_DISPLAY'].split()
  assert os.environ['NEXTSPACE_REVIEW_DISPLAY_MODE']==f'{width}x{height}'
  assert os.environ['NEXTSPACE_REVIEW_SCREEN']==screen
 Path(os.environ['NXS_REVIEW_ACTUAL_DISK']).write_text(Path(os.environ['NXS_REVIEW_CONFIGURED_DISK']).read_text())
elif args[0]=='stop':
 assert current=='Running' and args[1:]==['nextspace-gui'];state.write_text('Stopped')
elif args[0]=='shell':
 assert current=='Running' and args[1:4]==['--workdir','/','nextspace-gui'],args
 if args[4:]==['python3','-']:
  script=sys.stdin.read();assert 'preview_identity' in script or 'End the preview' in script
 elif args[4:6]==['sh','-c'] and 'dpkg-query' in args[6]:
  assert all(name in args[6] for name in ('fcitx5-rime','fcitx5-mozc','librime-plugin-lua'))
 elif args[4:6]==['/bin/sh','-c']:
  assert '/usr/bin/passwd -S' in args[6],args
  print('preview-user '+os.environ.get('NXS_REVIEW_PASSWORD_STATUS','P'))
 else:
  locker='/workspace/OS/Linux/usr/NextSpace/bin/nextspace-wayland-locker' if os.environ.get('NXS_REVIEW_PASSWORD_STATUS','P')=='P' else ''
  assert args[4:]==['sudo','-n','/usr/bin/unshare','--mount','--propagation','private','--','/bin/sh',
                    '/workspace/Tests/Lima/preview-app-runtime.sh',
                    'NEXTSPACE_PREVIEW_LOCKER='+locker,
                    'NEXTSPACE_PREVIEW_APP=toolkit','NEXTSPACE_PREVIEW_REPORT_DISPLAY=1',
                    'NEXTSPACE_PREVIEW_SCALE='+os.environ.get('NXS_REVIEW_EXPECT_SCALE','240'),
                    'NEXTSPACE_PREVIEW_SHARING_INTERFACE=','XKB_DEFAULT_OPTIONS=altwin:swap_alt_win',
                    'python3','/workspace/Tests/Lima/preview-display.py','/workspace/.build/native-ui/macbook-preview.py'],args
  required_disk=int(os.environ.get('NXS_REVIEW_RECOVER_SPACE','0'))*1024**3
  if int(Path(os.environ['NXS_REVIEW_ACTUAL_DISK']).read_text())<required_disk:
   sys.exit(75)
  print('NEXTSPACE_PREVIEW_MODE 1600 900')
  sys.exit(int(os.environ.get('NXS_REVIEW_GUEST_EXIT','0')))
else:raise AssertionError(args)
'''
    def fixture(name,state,source=legacy):
        folder=root/name;checkout=folder/'checkout';downloads=checkout/'.build';support=downloads/'preview-support'
        instance=downloads/'lima-home/nextspace-gui';keys=downloads/'lima-home/_config'
        instance.mkdir(parents=True);keys.mkdir();support.mkdir(parents=True)
        (support/'project').mkdir();(support/'project/unrelated.txt').write_text('preserve existing state\n')
        disk=b'preserve this existing VM disk\n';(instance/'disk').write_bytes(disk)
        expected=hashlib.sha256(disk).hexdigest()+'  disk\n';(support/'VM-DISK.sha256').write_text(expected)
        (instance/'.preview-disk-verified').write_text(expected)
        for part in ['lima.yaml','vz-efi','vz-identifier','cidata.iso','lima-version']:(instance/part).write_text('existing '+part+'\n')
        for part in ['user','user.pub']:
            destination=support/'vm-state/_config'/part;destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_text('fixture identity '+part+'\n');shutil.copy2(destination,keys/part)
        launcher=support/'Start.command'
        launcher.write_text(source.replace('vm_home="$HOME/Downloads/nextspace-lima"','vm_home='+json.dumps(str(downloads/'lima-home')))+'\n# Preserve this local customization.\n')
        launcher.chmod(0o751)
        executable(support/'NEXTSPACE Preview.app/Contents/MacOS/limactl',lima)
        review=checkout/'Tests/Lima/Review.command'
        review.parent.mkdir(parents=True)
        shutil.copy2(repo/'Tests/Lima/Review.command',review)
        shutil.copy2(repo/'Tests/Lima/Update.command',review.with_name('Update.command'))
        review.with_name('publish-preview.py').write_text(publisher)
        source_dir=downloads/'native-ui';source_dir.mkdir()
        shutil.copy2(archive,source_dir/archive.name)
        shutil.copy2(archive.with_suffix('.gz.sha256'),source_dir/archive.with_suffix('.gz.sha256').name)
        status=folder/'state';status.write_text(state);log=folder/'calls.jsonl'
        (instance/'review-host-display').write_text('1 2880 1800 240\n')
        actual=folder/'actual-disk';actual.write_text(str(24*1024**3))
        configured=folder/'configured-disk';configured.write_text(str(24*1024**3))
        env=dict(os.environ,PATH=str(fake)+':'+os.environ['PATH'],NXS_REVIEW_STATE=str(status),
                 NXS_REVIEW_LOG=str(log),NEXTSPACE_CHECKOUT=str(checkout),
                 NXS_REVIEW_ACTUAL_DISK=str(actual),NXS_REVIEW_CONFIGURED_DISK=str(configured),
                 NXS_REVIEW_MAC_DISPLAY='1 2880 1800 240',
                 NXS_REVIEW_REVISION=primary_revision,NXS_REVIEW_BRANCH='master',
                 NXS_REVIEW_BUILD_FIXTURE=str(pending),NXS_REVIEW_BUILD_LOG=str(folder/'builds.log'))
        saved={str(path.relative_to(downloads)):path.read_bytes() for path in [instance/'disk',keys/'user',keys/'user.pub',instance/'vz-identifier']}
        return downloads,support,launcher,review,status,log,env,saved
    d,s,l,r,status,log,env,saved=fixture('old-running','Running')
    failed=subprocess.run(['/bin/bash',str(l)],env=env,capture_output=True,text=True)
    check('original-launcher-reproduces-running-instance-error',failed.returncode!=0 and 'cannot edit a running instance' in failed.stderr)
    for initial in ['Running','Stopped']:
        d,s,l,r,status,log,env,saved=fixture(initial.lower(),initial)
        if initial=='Stopped':(d/'lima-home/nextspace-gui/.preview-disk-verified').unlink()
        result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
        (root/(initial+'.stdout')).write_text(result.stdout);(root/(initial+'.stderr')).write_text(result.stderr)
        check(initial+'-existing-review-command-completes',result.returncode==0)
        calls=[json.loads(line) for line in log.read_text().splitlines()]
        operations=[c['arguments'][0] for c in calls]
        check(initial+'-only-stopped-vm-is-edited',operations.count('edit')==2 and all(c['state']=='Stopped' for c in calls if c['arguments'][0]=='edit'))
        check(initial+'-capacity-growth-restarts-only-the-project-vm',operations.count('start')==1 and operations.count('stop')==int(initial=='Running'))
        check(initial+'-approved-capacity-is-applied-before-launch',Path(env['NXS_REVIEW_ACTUAL_DISK']).read_text()==str(28*1024**3))
        check(initial+'-existing-preview-entry-is-launched',calls[-1]['arguments'][-1]=='/workspace/.build/native-ui/macbook-preview.py')
        check(initial+'-guest-mode-reaches-the-preview-window',
              (d/'lima-home/nextspace-gui/preview-display-mode').read_text()=='1600 900\n')
        check(initial+'-launcher-announces-desktop', 'Starting the NEXTSPACE desktop.' in result.stdout)
        check(initial+'-disk-and-identity-are-preserved',all((d/rel).read_bytes()==value for rel,value in saved.items()))
        check(initial+'-unrelated-launcher-and-project-state-preserved','# Preserve this local customization.' in l.read_text() and (s/'project/unrelated.txt').read_text()=='preserve existing state\n' and stat.S_IMODE(l.stat().st_mode)==0o751)
        check(initial+'-verified-project-update-installed',(s/'project/review-payload.txt').read_text()=='qualified fixture payload\n')
        prior=l.read_bytes();repeat=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
        check(initial+'-repeat-review-is-idempotent',repeat.returncode==0 and l.read_bytes()==prior)
        repeated=[json.loads(line) for line in log.read_text().splitlines()][len(calls):]
        check(initial+'-repeat-review-does-not-resize-or-restart-again',all(c['arguments'][0] not in ('edit','stop','start') for c in repeated))
    d,s,l,r,status,log,env,saved=fixture('changed-mac-display','Running')
    for field in ('NXS_REVIEW_ACTUAL_DISK','NXS_REVIEW_CONFIGURED_DISK'):
        Path(env[field]).write_text(str(28*1024**3))
    env.update(NXS_REVIEW_MAC_DISPLAY='2 2560 1600 240',NXS_REVIEW_EXPECT_SCALE='180')
    result=subprocess.run(['/bin/bash',str(r),'--scale=1.5'],env=env,capture_output=True,text=True,timeout=30)
    calls=[json.loads(line) for line in log.read_text().splitlines()]
    check('changed-host-display-restarts-existing-vm-and-applies-scale-override',
          result.returncode==0 and [c['arguments'][0] for c in calls].count('stop')==1 and
          [c['arguments'][0] for c in calls].count('start')==1 and
          (d/'lima-home/nextspace-gui/review-host-display').read_text()=='2 2560 1600 240\n')
    d,s,l,r,status,log,env,saved=fixture('locked-preview-account-terminal','Stopped')
    env['NXS_REVIEW_PASSWORD_STATUS']='L'
    pid,master=pty.fork()
    if pid==0:
        os.execve('/bin/bash',['/bin/bash',str(r)],env)
    terminal_output=bytearray()
    deadline=time.monotonic()+30
    try:
        # A real interactive terminal with no input must reach the desktop.
        while True:
            if select.select([master],[],[],.1)[0]:
                try:
                    data=os.read(master,4096)
                    terminal_output.extend(data)
                except OSError:
                    pass  # PTY closes when its foreground process exits.
            finished,exit_status=os.waitpid(pid,os.WNOHANG)
            if finished:
                break
            if time.monotonic()>=deadline:
                os.killpg(pid,signal.SIGKILL)
                os.waitpid(pid,0)
                raise AssertionError('Terminal launch timed out: '+terminal_output.decode(errors='replace'))
    finally:
        os.close(master)
    calls=[json.loads(line) for line in log.read_text().splitlines()]
    check('locked-preview-account-launches-without-terminal-input',os.waitstatus_to_exitcode(exit_status)==0 and
          calls[-1]['arguments'][-1]=='/workspace/.build/native-ui/macbook-preview.py' and
          'NEXTSPACE_PREVIEW_LOCKER=' in calls[-1]['arguments'])
    d,s,l,r,status,log,env,saved=fixture('active-branch','Running')
    stale_download=d/package.name/'project'/runtime_path/'removed-resource'
    stale_install=s/'project'/runtime_path/'removed-resource'
    for stale in (stale_download,stale_install):
        stale.parent.mkdir(parents=True)
        stale.write_text('resource from another revision\n')
    env.update(NXS_REVIEW_REVISION=feature_revision,NXS_REVIEW_BRANCH='feature/preferences')
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    builds=Path(env['NXS_REVIEW_BUILD_LOG'])
    check('cache-miss-builds-and-installs-active-feature',result.returncode==0 and
          (s/'project/review-payload.txt').read_text()=='qualified feature payload\n' and
          builds.read_text().splitlines()==[feature_revision])
    check('obsolete-runtime-assets-removed',(s/'project'/runtime_path/'manifest.json').is_file() and not stale_install.exists())
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    check('cache-hit-reuses-active-feature',result.returncode==0 and builds.read_text().splitlines()==[feature_revision])
    calls_before=len(log.read_text().splitlines())
    env['NXS_REVIEW_REVISION']='3'*40
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    check('failed-build-does-not-launch-a-stale-package',result.returncode!=0 and
          'Preview build failed' in result.stderr and
          (s/'project/review-payload.txt').read_text()=='qualified feature payload\n' and
          all(json.loads(line)['arguments'][-1]!='/workspace/.build/native-ui/macbook-preview.py'
              for line in log.read_text().splitlines()[calls_before:]))
    d,s,l,r,status,log,env,saved=fixture('moving-checkout','Running')
    env.update(NXS_REVIEW_REVISION=feature_revision,NXS_REVIEW_NEXT_REVISION=primary_revision)
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    check('checkout-change-during-build-selects-new-head',result.returncode==0 and
          'The active checkout changed.' in result.stdout and
          (s/'project/review-payload.txt').read_text()=='qualified fixture payload\n')
    if a.previous_launcher:
        d,s,l,r,status,log,env,saved=fixture('previous-launcher','Running',a.previous_launcher.read_text())
        result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
        check('previously-patched-launcher-upgrades-through-the-same-command',result.returncode==0 and
              '# Apply the approved one-time NEXTSPACE disk expansion.' in l.read_text())
        check('previously-patched-launcher-retains-customization-and-vm-data',
              '# Preserve this local customization.' in l.read_text() and all((d/rel).read_bytes()==value for rel,value in saved.items()))
        prior=l.read_bytes();calls_before=len(log.read_text().splitlines())
        result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
        repeated=[json.loads(line) for line in log.read_text().splitlines()[calls_before:]]
        check('previously-patched-launcher-remains-idempotent',result.returncode==0 and l.read_bytes()==prior and
              all(c['arguments'][0] not in ('edit','stop','start') for c in repeated))
    for label,initial_disk,guest_exit,disk_needed,expected in (
        ('cleanup-recovers-space',34,0,34,0),
        ('cleanup-cannot-recover-space',28,0,32,75),
        ('already-at-limit',34,75,0,75),
        ('unrelated-error',28,3,0,3),
    ):
        d,s,l,r,status,log,env,saved=fixture(label,'Running')
        size=str(initial_disk*1024**3)
        for field in ('NXS_REVIEW_ACTUAL_DISK','NXS_REVIEW_CONFIGURED_DISK'):
            Path(env[field]).write_text(size)
        env['NXS_REVIEW_GUEST_EXIT']=str(guest_exit)
        if disk_needed:
            env['NXS_REVIEW_RECOVER_SPACE']=str(disk_needed)
        result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
        calls=[json.loads(line) for line in log.read_text().splitlines()]
        launches=[c for c in calls if c['arguments'][-1]=='/workspace/.build/native-ui/macbook-preview.py']
        check(label+'-launch-does-not-resize',result.returncode==expected and len(launches)==1 and
              all(c['arguments'][0] not in ('edit','stop','start') for c in calls) and
              all((d/rel).read_bytes()==value for rel,value in saved.items()))
    d,s,l,r,status,log,env,saved=fixture('local-worktree','Running')
    checkout=Path(env['NEXTSPACE_CHECKOUT']); source=checkout/'source.c'
    source.write_text('built source\n')
    (package/'REVIEW-WORKTREE.json').write_text(json.dumps({'source.c': hashlib.sha256(source.read_bytes()).hexdigest()}))
    pack(d/'native-ui'/archive.name,primary_revision,'qualified local worktree')
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    check('matching-local-worktree-launches',result.returncode==0)
    source.write_text('different source\n');calls_before=len(log.read_text().splitlines())
    result=subprocess.run(['/bin/bash',str(r)],env=env,capture_output=True,text=True,timeout=30)
    check('verified-local-preview-reopens-while-source-is-being-edited',result.returncode==0 and
          (s/'project/review-payload.txt').read_text()=='qualified local worktree\n' and
          any(json.loads(line)['arguments'][-1]=='/workspace/.build/native-ui/macbook-preview.py'
              for line in log.read_text().splitlines()[calls_before:]))
    (package/'REVIEW-WORKTREE.json').unlink()
    d,s,l,r,status,log,env,saved=fixture('Finder launch with spaces','Stopped')
    checkout=Path(env.pop('NEXTSPACE_CHECKOUT'))
    launcher=checkout/'Review.command'
    shutil.copy2(repo/'Review.command',launcher)
    result=subprocess.run([str(launcher)],cwd=root,env=env,capture_output=True,text=True,timeout=30)
    check('double-click-command-finds-checkout-from-unrelated-directory',
          result.returncode==0 and os.access(launcher,os.X_OK) and
          (s/'project/review-payload.txt').read_text()=='qualified fixture payload\n')
    unknown=root/'unknown.command';unknown.write_text('#!/bin/sh\necho custom launcher\n');before=unknown.read_bytes()
    result=subprocess.run(['/bin/sh',str(repo/'Tests/Lima/repair-preview-launcher.sh'),str(unknown)],capture_output=True,text=True)
    check('unrecognized-launcher-is-preserved',result.returncode!=0 and unknown.read_bytes()==before)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(dict(complete=True,checks=rows),indent=2)+'\n')
print(json.dumps(dict(passed=len(rows))))
