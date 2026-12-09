#!/bin/bash
set -euo pipefail

update_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
support_dir=${1:-"$HOME/Downloads/nextspace-preview-support"}
vm_app="$support_dir/NEXTSPACE Preview.app"
vm_lima="$vm_app/Contents/MacOS/limactl"
archive_root=nextspace-browser-controls-update
archive_name="$archive_root.tar.gz"
checkout_dir=/Users/felixding/projects/nextspace
runtime_path=.build/native-ui/runtime-update

if [[ ! -f "$support_dir/Start.command" || ! -x "$vm_lima" || ! -d "$support_dir/project" ]]; then
  echo 'Pass the existing nextspace-preview-support folder as the first argument.' >&2
  exit 1
fi

active_checkout() {
  if [[ "$(hostname -s)" == home ]]; then
    git -C "$checkout_dir" rev-parse --verify HEAD && git -C "$checkout_dir" rev-parse --abbrev-ref HEAD
    return
  fi
  ssh home "git -C $checkout_dir rev-parse --verify HEAD && git -C $checkout_dir rev-parse --abbrev-ref HEAD"
}

staging_dir=$(mktemp -d "${TMPDIR:-/tmp}/nextspace-update.XXXXXX")
runtime_dir="$support_dir/project/$runtime_path"
runtime_stage=''
install_lock=''
lima_stage=''
cleanup() {
  if [[ -n "$lima_stage" ]]; then
    if [[ ( -e "$lima_stage/previous" || -L "$lima_stage/previous" ) && ! -e "$vm_app" ]]; then
      mv -h "$lima_stage/previous" "$vm_app" || return
    fi
    rm -rf -- "$lima_stage"
  fi
  if [[ -n "$runtime_stage" ]]; then
    if [[ -d "$runtime_stage/previous" && ! -e "$runtime_dir" ]]; then
      mv "$runtime_stage/previous" "$runtime_dir" || return
    fi
    rm -rf -- "$runtime_stage"
  fi
  if [[ -n "$install_lock" ]]; then
    rmdir -- "$install_lock"
  fi
  rm -rf -- "$staging_dir"
}
trap cleanup EXIT

while :; do
  checkout=$(active_checkout)
  revision=${checkout%%$'\n'*}
  branch=${checkout#*$'\n'}
  if [[ ! "$revision" =~ ^[0-9a-f]{40}$ || -z "$branch" || "$branch" == "$checkout" ]]; then
    echo 'Could not identify the active NEXTSPACE checkout on the Mac mini.' >&2
    exit 1
  fi
  attempt=$(mktemp -d "$staging_dir/checkout.XXXXXX")
  archive="$update_dir/../$archive_name"
  if [[ "$(tar -xOf "$archive" "$archive_root/REVIEW-COMMIT" 2>/dev/null || true)" != "$revision" ]]; then
    source_dir="$checkout_dir/.build/native-ui/review-packages/$revision"
    if [[ "$(hostname -s)" == home ]]; then
      /usr/bin/python3 -B "$checkout_dir/Tests/Lima/publish-preview.py" --repo "$checkout_dir" --build --revision "$revision"
      cp "$source_dir/$archive_name" "$source_dir/$archive_name.sha256" "$attempt/"
    else
      ssh home "/usr/bin/python3 -B $checkout_dir/.build/native-ui/review-builder/publish-preview.py --repo $checkout_dir --build --revision $revision"
      scp "home:$source_dir/$archive_name" "home:$source_dir/$archive_name.sha256" "$attempt/"
    fi
    (cd "$attempt" && shasum -a 256 -c "$archive_name.sha256")
    archive="$attempt/$archive_name"
  fi

  # Extract into an empty directory so files removed from the package cannot
  # be picked up from an earlier Downloads extraction.
  tar -xzf "$archive" -C "$attempt"
  package="$attempt/$archive_root"
  if [[ "$(cat "$package/REVIEW-COMMIT")" != "$revision" ]]; then
    echo 'The packaged preview does not match the active checkout.' >&2
    exit 1
  fi
  (cd "$package" && shasum -a 256 -c MANIFEST.sha256 >/dev/null)
  if [[ "$(active_checkout)" == "$checkout" ]]; then
    break
  fi
  echo 'The active checkout changed. Checking its preview…'
  rm -rf -- "$attempt"
done
if ! mkdir "$support_dir/.review-update"; then
  echo 'Another preview update is using this support folder.' >&2
  exit 1
fi
install_lock="$support_dir/.review-update"

export LIMA_HOME=${LIMA_HOME:-"$HOME/Downloads/nextspace-lima"}
vm_state=$("$vm_lima" list --format '{{.Status}}' nextspace-gui)
case "$vm_state" in
  Running)
    "$vm_lima" shell --workdir / nextspace-gui python3 - <<'PY'
from pathlib import Path
import sys
for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():
        continue
    try:
        arguments = (proc / 'cmdline').read_bytes().split(b'\0')
    except OSError:
        continue
    if any(argument.endswith(b'/.build/native-ui/macbook-preview.py') for argument in arguments):
        sys.exit('End the preview with Ctrl+C in its Terminal, then run Update.command again.')
PY
    ;;
  Stopped) ;;
  *) echo "VM is not ready for an update: $vm_state" >&2; exit 1 ;;
esac

# The runtime is wholly owned by the verified package. Keep the existing
# project mount and install the runtime as a complete directory.
if [[ ! -f "$package/project/$runtime_path/manifest.json" || -L "$runtime_dir" ]]; then
  echo 'Cannot install the preview runtime. Check the package and the support folder.' >&2
  exit 1
fi
mkdir -p "${runtime_dir%/*}"
runtime_stage=$(mktemp -d "${runtime_dir%/*}/.review-runtime.XXXXXX")
mv "$package/project/$runtime_path" "$runtime_stage/next"
ditto "$package/project" "$support_dir/project"
sh "$package/repair-preview-launcher.sh" "$support_dir/Start.command"
if [[ -f "$package/limactl" ]] && ! cmp -s "$package/limactl" "$vm_lima"; then
  lima_stage=$(mktemp -d "$support_dir/.review-app.XXXXXX")
  ditto "$vm_app/" "$lima_stage/next"
  next_lima="$lima_stage/next/Contents/MacOS/limactl"
  if [[ -L "$lima_stage/next/Contents" || -L "${next_lima%/*}" || -L "$next_lima" ]]; then
    echo 'The preview app contains a linked executable or directory.' >&2
    exit 1
  fi
  install -m 755 "$package/limactl" "$next_lima"
  /usr/bin/codesign --verify --strict "$next_lima"
  if [[ "$vm_state" == Running ]]; then
    echo 'Restarting the preview VM to update its window…'
    "$vm_lima" --tty=false stop nextspace-gui
  fi
  mv -h "$vm_app" "$lima_stage/previous"
  mv "$lima_stage/next" "$vm_app"
fi
if [[ -e "$runtime_dir" ]]; then
  mv "$runtime_dir" "$runtime_stage/previous"
fi
mv "$runtime_stage/next" "$runtime_dir"
printf 'Preview updated for %s (%s).\n' "$branch" "${revision:0:8}"
