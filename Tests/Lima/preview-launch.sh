#!/bin/sh
# Launch the existing preview after its guest storage preflight.
set -eu
vm_lima=${1:?Pass the bundled limactl path}
vm_instance=${2:?Pass the existing Lima instance directory}

sharing_address=''
if [ -f "$(dirname "$0")/preview-sharing.sh" ]; then
  sharing_interface=$(/bin/sh "$(dirname "$0")/preview-sharing-network.sh" "$vm_lima" "$vm_instance") || sharing_interface=''
  if ! "$vm_lima" shell --workdir / nextspace-gui sudo -n /bin/sh /workspace/Tests/Lima/preview-sharing.sh "$sharing_interface"; then
    echo 'Some Sharing services are unavailable in this preview.' >&2
  elif [ -n "$sharing_interface" ]; then
    sharing_address=$("$vm_lima" shell --workdir / nextspace-gui /bin/sh -s -- "$sharing_interface" <<'SHARE_ADDRESS'
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  address=$(ip -4 -o address show dev "$1" scope global 2>/dev/null | awk '{split($4, bits, "/"); print bits[1]; exit}')
  if [ -n "$address" ]; then
    printf '%s\n' "$address"
    exit 0
  fi
  sleep 1
done
exit 1
SHARE_ADDRESS
    ) || echo 'The preview Sharing network did not get an address.' >&2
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
if [ -n "$password_status" ] && [ "${password_status#* }" != P ] && [ -t 0 ] && [ -t 1 ]; then
  printf 'Set a password for Lock Screen in the NEXTSPACE preview VM? [y/N] '
  read -r reply || reply=''
  case "$reply" in
    y|Y|yes|YES)
      preview_user=${password_status%% *}
      if "$vm_lima" --tty=true shell --workdir / nextspace-gui sudo -n /usr/bin/passwd "$preview_user"; then
        password_status=$(preview_password_status) || password_status=''
      fi
      ;;
  esac
fi

preview_locker=''
if [ "${password_status#* }" = P ]; then
  preview_locker=/workspace/OS/Linux/usr/NextSpace/bin/nextspace-wayland-locker
fi

exec "$vm_lima" shell --workdir / nextspace-gui \
  sudo -n /usr/bin/unshare --mount --propagation private -- /bin/sh /workspace/Tests/Lima/preview-app-runtime.sh \
  NEXTSPACE_PREVIEW_LOCKER="$preview_locker" NEXTSPACE_PREVIEW_APP=toolkit \
  NEXTSPACE_PREVIEW_SHARING_ADDRESS="$sharing_address" \
  XKB_DEFAULT_OPTIONS=altwin:swap_alt_win python3 /workspace/.build/native-ui/macbook-preview.py
