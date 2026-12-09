#!/bin/sh
# Install the verified Sharing support files in the existing preview guest.
set -eu
tree=/workspace/OS/Linux
sharing_interface=${1-}
case "$sharing_interface" in
  *[!a-zA-Z0-9_.-]*) exit 1 ;;
esac

# Samba's stock services must stay off on a fresh preview installation.
# If Samba was installed previously, preserve its service settings.
if [ ! -x /usr/sbin/smbd ]; then
  for name in smbd.service nmbd.service; do
    if [ "$(systemctl show -p LoadState --value "$name")" != not-found ]; then
      echo "Existing Samba unit requires administrator review: $name" >&2
      exit 1
    fi
  done
  restore_masks() { systemctl unmask --runtime smbd.service nmbd.service; }
  trap restore_masks EXIT
  systemctl mask --runtime smbd.service nmbd.service
  DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends samba
  systemctl disable smbd.service nmbd.service
  restore_masks
  trap - EXIT
fi
if [ ! -x /usr/bin/wayvnc ] || [ ! -x /usr/bin/pkexec ]; then
  DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends wayvnc pkexec
fi

install_changed() {
  mode=$1
  destination=$2
  source=${3:-$tree$destination}
  if ! cmp -s "$source" "$destination"; then
    install -D -m "$mode" "$source" "$destination.nextspace-new"
    mv -f "$destination.nextspace-new" "$destination"
    reload=yes
  fi
}

reload=no
install_changed 0755 /usr/NextSpace/libexec/nextspace-sharing
install_changed 0644 /usr/NextSpace/share/nextspace-sharing/smb.conf
# The stock VM sshd owns 22 on the Lima management network. Only traffic to
# port 22 on the host-facing preview interface goes to the Sharing sshd.
ssh_config=$(mktemp)
trap 'rm -f "$ssh_config"' EXIT
sed 's/^Port 22$/Port 2222/' "$tree/usr/NextSpace/share/nextspace-sharing/sshd_config" > "$ssh_config"
install_changed 0644 /usr/NextSpace/share/nextspace-sharing/sshd_config "$ssh_config"
install_changed 0644 /usr/lib/systemd/system/nextspace-file-sharing.service
install_changed 0644 /usr/lib/systemd/system/nextspace-remote-login.service
install_changed 0644 /usr/lib/tmpfiles.d/nextspace-sharing.conf
install_changed 0644 /usr/share/polkit-1/actions/org.nextspace.sharing.policy
systemd-tmpfiles --create nextspace-sharing.conf

# The preview runs under Lima's existing administrative user outside a seat
# login. Grant that user the Sharing action in this guest only.
preview_rule=/etc/polkit-1/rules.d/49-nextspace-preview-sharing.rules
preview_user=$(id -nu 501)
case "$preview_user" in
  ''|*[!a-zA-Z0-9_.-]*) exit 1 ;;
esac
rule="polkit.addRule(function(action, subject) {
    if (action.id == \"org.nextspace.sharing.change\" && subject.user == \"$preview_user\")
        return polkit.Result.YES;
});"
if [ ! -f "$preview_rule" ] || [ "$(cat "$preview_rule")" != "$rule" ]; then
  printf '%s\n' "$rule" > "$preview_rule"
  chmod 0644 "$preview_rule"
fi
if [ "$reload" = yes ]; then
  systemctl daemon-reload
fi

if [ -n "$sharing_interface" ]; then
  for firewall in /usr/sbin/iptables /usr/sbin/ip6tables; do
    set -- -i "$sharing_interface" -p tcp --dport 2222 -m conntrack ! --ctorigdstport 22 -j REJECT
    "$firewall" -w -C INPUT "$@" 2>/dev/null || "$firewall" -w -I INPUT "$@"
    set -- -i "$sharing_interface" -p tcp --dport 22 -m addrtype --dst-type LOCAL -j REDIRECT --to-ports 2222
    "$firewall" -w -t nat -C PREROUTING "$@" 2>/dev/null || "$firewall" -w -t nat -I PREROUTING "$@"
  done
fi
