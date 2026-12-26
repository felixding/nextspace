#!/bin/bash
# Stable MacBook entry point for reviewing any NEXTSPACE change.
set -euo pipefail

checkout_dir=${NEXTSPACE_CHECKOUT:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P)}
export NEXTSPACE_CHECKOUT="$checkout_dir"
support_dir="$checkout_dir/.build/preview-support"
archive_name="nextspace-browser-controls-update.tar.gz"
source_dir="${NEXTSPACE_REVIEW_CANDIDATE_DIR:-$checkout_dir/.build/native-ui}"
vm_lima="$support_dir/NEXTSPACE Preview.app/Contents/MacOS/limactl"
export LIMA_HOME="$checkout_dir/.build/lima-home"

units=''
set_password=false
background=${NEXTSPACE_REVIEW_BACKGROUND:-0}
if [[ -n "${CODEX_THREAD_ID:-}" || -n "${NEXTSPACE_REVIEW_CANDIDATE_DIR:-}" ||
      ( -z "${NEXTSPACE_REVIEW_BACKGROUND:-}" && ! -t 1 ) ]]; then
  background=1
fi
for arg in "$@"; do
  case "$arg" in
    --background) background=1 ;;
    --scale=1) units=120 ;;
    --scale=1.25) units=150 ;;
    --scale=1.5) units=180 ;;
    --scale=1.75) units=210 ;;
    --scale=2) units=240 ;;
    --set-password) set_password=true ;;
    *) echo 'Usage: Review.command [--background] [--scale=1|1.25|1.5|1.75|2] [--set-password]' >&2; exit 2 ;;
  esac
done
if [[ "$set_password" == true && (! -t 0 || ! -t 1) ]]; then
  echo 'Run Review.command --set-password in Terminal.' >&2
  exit 2
fi
export NEXTSPACE_REVIEW_SET_PASSWORD="$set_password"

if [[ ! -x "$vm_lima" || ! -f "$support_dir/Start.command" ]]; then
  printf 'Existing preview installation not found at: %s\n' "$support_dir" >&2
  exit 1
fi

display_stamp="$LIMA_HOME/nextspace-gui/review-host-display"
if [[ "$background" == 1 ]]; then
  export NEXTSPACE_REVIEW_BACKGROUND=1
  # The running VM already has a scanout. Follow it even if the user moves
  # to another monitor or Space while the suite is running.
  display=$(cat "$display_stamp" 2>/dev/null || echo '0 1920 1200 120')
else
  unset NEXTSPACE_REVIEW_BACKGROUND
  display=$(osascript -l JavaScript "$checkout_dir/Tests/Lima/review-display.js")
fi
if [[ ! "$display" =~ ^[0-9]+\ [0-9]+\ [0-9]+\ (120|240)$ ]]; then
  echo 'Could not determine the Mac display resolution and scaling.' >&2
  exit 1
fi
read -r screen width height host_units <<< "$display"
export NEXTSPACE_REVIEW_SCREEN="$screen"
export NEXTSPACE_REVIEW_DISPLAY_MODE="${width}x${height}"
export NEXTSPACE_REVIEW_SCALE="${units:-$host_units}"
if [[ "$background" == 1 ]]; then
  unset NEXTSPACE_REVIEW_READY_PATH
else
  export NEXTSPACE_REVIEW_READY_PATH="$LIMA_HOME/nextspace-gui/preview-display-mode"
fi

staging_dir=$(mktemp -d "$checkout_dir/.build/nextspace-review.XXXXXX")
cleanup() { rm -rf -- "$staging_dir"; }
trap cleanup EXIT

printf 'Getting the latest preview update…\n'
# Use the published package from this Mac's checkout.
cp -c "$source_dir/$archive_name" "$staging_dir/$archive_name" 2>/dev/null ||
  cp "$source_dir/$archive_name" "$staging_dir/$archive_name"
cp "$source_dir/$archive_name.sha256" "$staging_dir/"
(cd "$staging_dir" && shasum -a 256 -c "$archive_name.sha256")

vm_state=$("$vm_lima" list --format '{{.Status}}' nextspace-gui)
case "$vm_state" in
  Running)
    printf 'Closing the running preview…\n'
    "$vm_lima" shell --workdir / nextspace-gui python3 - <<'PY'
from pathlib import Path
import os
import signal
import time

def preview_identity(process):
    try:
        command = (process / 'cmdline').read_bytes()
        arguments = command.split(b'\0')
        if not any(arg.endswith(b'/.build/native-ui/macbook-preview.py') for arg in arguments):
            return None
        # Include the original start time to avoid acting on a reused PID.
        start = (process / 'stat').read_text().rsplit(')', 1)[1].split()[19]
        return command, start
    except (OSError, IndexError):
        return None

owned = {}
for process in Path('/proc').iterdir():
    if process.name.isdigit():
        identity = preview_identity(process)
        if identity is not None:
            owned[int(process.name)] = identity
for pid, identity in owned.items():
    if preview_identity(Path('/proc') / str(pid)) == identity:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
deadline = time.monotonic() + 60
while any(preview_identity(Path('/proc') / str(pid)) == identity
          for pid, identity in owned.items()):
    if time.monotonic() >= deadline:
        raise SystemExit('The preview is still closing. Wait, then run Review.command again.')
    time.sleep(.1)
PY
    ;;
  Stopped) ;;
  *) printf 'VM is not ready for an update: %s\n' "$vm_state" >&2; exit 1 ;;
esac

printf 'Installing the preview update…\n'
NEXTSPACE_REVIEW_ARCHIVE="$staging_dir/$archive_name" \
  bash "$checkout_dir/Tests/Lima/Update.command" "$support_dir"

# The host agent owns the virtual GPU and its window. A saved display stamp
# can survive a later VM start with a different executable or environment.
running_review_display_matches() {
  local agent_pid agent_command
  [[ -f "$display_stamp" && "$(cat "$display_stamp")" == "$display" ]] || return 1
  agent_pid=$(cat "$LIMA_HOME/nextspace-gui/ha.pid" 2>/dev/null) || return 1
  [[ "$agent_pid" =~ ^[1-9][0-9]*$ ]] || return 1
  agent_command=$(ps -E -ww -p "$agent_pid" -o command= 2>/dev/null) || return 1
  [[ "$agent_command" == "$vm_lima hostagent "* &&
     "$agent_command " == *" NEXTSPACE_REVIEW_SCREEN=$screen "* &&
     "$agent_command " == *" NEXTSPACE_REVIEW_DISPLAY_MODE=$NEXTSPACE_REVIEW_DISPLAY_MODE "* &&
     "$agent_command " == *" NEXTSPACE_REVIEW_READY_PATH=$NEXTSPACE_REVIEW_READY_PATH "* ]]
}

vm_state=$("$vm_lima" list --format '{{.Status}}' nextspace-gui)
unset NEXTSPACE_REVIEW_HOST_LAUNCHER
if [[ "$background" == 1 ]]; then
  # An existing window agent watches this file even across guest sessions.
  # Older archives write density changes to it. Use the checkout's Mac
  # launcher in that case and leave the verified guest mount intact.
  if ! grep -Fq NEXTSPACE_REVIEW_BACKGROUND "$support_dir/project/Tests/Lima/preview-launch.sh"; then
    if ! grep -Fq NEXTSPACE_REVIEW_HOST_LAUNCHER "$support_dir/Start.command"; then
      echo 'The existing preview launcher cannot isolate Mac display updates.' >&2
      exit 1
    fi
    export NEXTSPACE_REVIEW_HOST_LAUNCHER="$checkout_dir/Tests/Lima/preview-launch.sh"
  fi
  printf 'Running the preview in the background.\n'
elif [[ "$vm_state" == Running ]] && ! running_review_display_matches; then
  printf 'Restarting the preview to match your Mac display…\n'
  "$vm_lima" --tty=false stop nextspace-gui
fi
if [[ "$background" != 1 ]]; then
  rm -f -- "$NEXTSPACE_REVIEW_READY_PATH"
  printf '%s\n' "$display" > "$display_stamp"
fi
cleanup
trap - EXIT
printf 'Launching the preview. Press Ctrl+C here to end it.\n'
exec /bin/bash "$support_dir/Start.command"
