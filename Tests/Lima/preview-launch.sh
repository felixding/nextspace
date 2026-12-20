#!/bin/sh
# Launch the existing preview after its guest storage preflight.
set -eu
vm_lima=${1:?Pass the bundled limactl path}
vm_instance=${2:?Pass the existing Lima instance directory}

sharing_interface=''
if [ -f "$(dirname "$0")/preview-sharing.sh" ]; then
  sharing_interface=$(/bin/sh "$(dirname "$0")/preview-sharing-network.sh" "$vm_lima" "$vm_instance") || sharing_interface=''
  if ! "$vm_lima" shell --workdir / nextspace-gui sudo -n /bin/sh /workspace/Tests/Lima/preview-sharing.sh "$sharing_interface"; then
    sharing_interface=''
    echo 'Some Sharing services are unavailable in this preview.' >&2
  fi
fi

preview_password_status() {
  "$vm_lima" shell --workdir / nextspace-gui /bin/sh -c '
    [ -x /workspace/.build/native-ui/runtime-update/Login.app/Login ] && [ -r /etc/pam.d/swaylock ] &&
      [ -x /workspace/OS/Linux/usr/NextSpace/bin/nextspace-wayland-locker ] || exit 0
    user=$(id -nu 501) || exit 1
    status=$(sudo -n /usr/bin/passwd -S "$user") || exit 1
    printf "%s\n" "$status" | awk "{print \$1, \$2}"
  '
}

password_status=$(preview_password_status) || password_status=''
if [ "${NEXTSPACE_REVIEW_SET_PASSWORD:-false}" = true ]; then
  if [ -z "$password_status" ]; then
    echo 'Lock Screen password setup is unavailable in this preview.' >&2
    exit 1
  fi
  echo 'Set the NEXTSPACE preview password in this Terminal window.'
  preview_user=${password_status%% *}
  "$vm_lima" --tty=true shell --workdir / nextspace-gui sudo -n /usr/bin/passwd "$preview_user"
  password_status=$(preview_password_status)
fi

# A locked preview account must not stop an ordinary desktop launch.
preview_locker=''
if [ "${password_status#* }" = P ]; then
  preview_locker=/workspace/OS/Linux/usr/NextSpace/bin/nextspace-wayland-locker
fi

set -o pipefail
mode_file="$vm_instance/preview-display-mode"
mode_stage=$(mktemp "$vm_instance/.preview-display-mode.XXXXXX")
trap 'rm -f -- "$mode_stage"' EXIT
carriage_return=$(printf '\r')

# Keep an interactive SSH terminal while reading its display-mode updates.
set -- "$vm_lima"
if [ -t 0 ] && [ -t 1 ]; then
  set -- /usr/bin/script -q /dev/null "$@"
fi
"$@" shell --workdir / nextspace-gui \
  sudo -n /usr/bin/unshare --mount --propagation private -- /bin/sh /workspace/Tests/Lima/preview-app-runtime.sh \
  NEXTSPACE_PREVIEW_LOCKER="$preview_locker" NEXTSPACE_PREVIEW_APP=toolkit \
  NEXTSPACE_PREVIEW_REPORT_DISPLAY=1 \
  NEXTSPACE_PREVIEW_SCALE="${NEXTSPACE_REVIEW_SCALE:-}" \
  NEXTSPACE_PREVIEW_SHARING_INTERFACE="$sharing_interface" \
  XKB_DEFAULT_OPTIONS=altwin:swap_alt_win python3 /workspace/Tests/Lima/preview-display.py \
  /workspace/.build/native-ui/macbook-preview.py |
while IFS= read -r line || [ -n "$line" ]; do
  line=${line%"$carriage_return"}
  case "$line" in
    'NEXTSPACE_PREVIEW_MODE '*)
      printf '%s\n' "${line#NEXTSPACE_PREVIEW_MODE }" > "$mode_stage"
      mv -f "$mode_stage" "$mode_file"
      ;;
    *) printf '%s\n' "$line" ;;
  esac
done
