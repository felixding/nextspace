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

host_version=$(/usr/bin/sw_vers -productVersion)
preview_fit_window=0
if [ "${host_version%%.*}" -ge 14 ]; then
  preview_fit_window=1
fi

exec "$vm_lima" shell --workdir / nextspace-gui \
  sudo -n /usr/bin/unshare --mount --propagation private -- /bin/sh /workspace/Tests/Lima/preview-app-runtime.sh \
  NEXTSPACE_PREVIEW_LOCKER="$preview_locker" NEXTSPACE_PREVIEW_APP=toolkit \
  NEXTSPACE_PREVIEW_FIT_WINDOW="$preview_fit_window" \
  NEXTSPACE_PREVIEW_SHARING_INTERFACE="$sharing_interface" \
  XKB_DEFAULT_OPTIONS=altwin:swap_alt_win python3 /workspace/.build/native-ui/macbook-preview.py
