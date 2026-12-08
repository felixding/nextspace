#!/bin/sh
# Give the Mac direct access to the preview's standard service ports.
set -eu
vm_lima=${1:?Pass the bundled limactl path}
vm_instance=${2:?Pass the existing Lima instance directory}
instance=nextspace-gui

# Older Lima releases re-run cloud-init on every boot. Follow Lima's current
# default so the preview keeps its existing OpenSSH host keys on restart.
"$vm_lima" shell --workdir / "$instance" sudo -n /bin/sh -s <<'GUEST'
key_policy=/etc/cloud/cloud.cfg.d/99_lima_ssh_keep_host_keys.cfg
if [ -d /etc/cloud/cloud.cfg.d ] && [ ! -e "$key_policy" ]; then
  printf '%s\n' 'ssh_deletekeys: false' | /usr/bin/install -m 0644 /dev/stdin "$key_policy"
fi
GUEST

interface() {
  "$vm_lima" list --format '{{range $i, $net := .Config.Networks}}{{if $net.VZNAT}}{{if $net.Interface}}{{$net.Interface}}{{else}}{{printf "lima%d" $i}}{{end}}{{println}}{{end}}{{end}}' "$instance" | sed -n '1p'
}

network=$(interface)
if [ -n "$network" ]; then
  printf '%s\n' "$network"
  exit 0
fi

# Only the first launch with this network needs a restart. Keep the original
# user-mode network and SSH setup, and restore the configuration if boot fails.
"$vm_lima" shell --workdir / "$instance" /bin/sh -c '
  if pgrep -u "$(id -u)" -f "^(/usr/bin/)?python3 /workspace/[.]build/native-ui/macbook-preview[.]py$" >/dev/null; then
    echo "End the current preview before adding its Sharing network." >&2
    exit 1
  fi
'

backup=$(mktemp "$vm_instance/lima.yaml.sharing.XXXXXX")
cp -p "$vm_instance/lima.yaml" "$backup"
if ! "$vm_lima" --tty=false stop "$instance" >&2; then
  rm -f "$backup"
  exit 1
fi
if "$vm_lima" --tty=false edit "$instance" \
    --set '.networks += [{"vzNAT":true,"interface":"nextshare0"}]' >&2 &&
    "$vm_lima" --tty=false start "$instance" >&2 &&
    "$vm_lima" shell --workdir / "$instance" /bin/true; then
  rm -f "$backup"
  printf '%s\n' nextshare0
  exit 0
fi

if [ "$("$vm_lima" list --format '{{.Status}}' "$instance")" = Running ]; then
  "$vm_lima" --tty=false stop "$instance" >&2 || {
    echo "Could not stop the preview VM. Its previous configuration is saved at $backup." >&2
    exit 1
  }
fi
mv -f "$backup" "$vm_instance/lima.yaml"
"$vm_lima" --tty=false start "$instance" >&2
echo 'Could not add the Sharing network. Restored the previous VM configuration.' >&2
exit 1
