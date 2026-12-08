#!/bin/sh
# Launch the existing preview after its guest storage preflight.
set -eu
vm_lima=${1:?Pass the bundled limactl path}
vm_instance=${2:?Pass the existing Lima instance directory}

if [ -f "$(dirname "$0")/preview-sharing.sh" ]; then
  if ! "$vm_lima" shell --workdir / nextspace-gui sudo -n /bin/sh /workspace/Tests/Lima/preview-sharing.sh; then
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

# Lima's guest address is private. Offer loopback ports on the Mac running the
# preview using a separate connection that closes with this launch.
sharing_control="$vm_instance/sharing-ports-$$"
sharing_ports=''
for offset in 0 1 2 3; do
  screen_port=$((15900 + offset))
  file_port=$((15445 + offset))
  login_port=$((15222 + offset))
  if /usr/bin/ssh -F "$vm_instance/ssh.config" -S "$sharing_control" -M -fNT \
    -o ControlPersist=no -o ExitOnForwardFailure=yes -o BatchMode=yes -q \
    -L "127.0.0.1:$screen_port:127.0.0.1:5900" \
    -L "127.0.0.1:$file_port:127.0.0.1:445" \
    -L "127.0.0.1:$login_port:127.0.0.1:2222" lima-nextspace-gui; then
    sharing_ports="$screen_port,$file_port,$login_port"
    break
  fi
done
if [ -n "$sharing_ports" ]; then
  close_sharing_ports() {
    /usr/bin/ssh -F "$vm_instance/ssh.config" -S "$sharing_control" -O exit -q lima-nextspace-gui || true
  }
  trap close_sharing_ports EXIT
else
  echo 'Could not forward the Sharing ports to this Mac.' >&2
fi

"$vm_lima" shell --workdir / nextspace-gui \
  sudo -n /usr/bin/setpriv --reuid=501 --regid=44 --init-groups --reset-env -- \
  env NEXTSPACE_PREVIEW_LOCKER="$preview_locker" NEXTSPACE_PREVIEW_APP=toolkit \
  NEXTSPACE_PREVIEW_SHARING_PORTS="$sharing_ports" \
  XKB_DEFAULT_OPTIONS=altwin:swap_alt_win python3 /workspace/.build/native-ui/macbook-preview.py
