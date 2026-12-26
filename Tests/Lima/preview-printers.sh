#!/bin/sh
# Install the same printing service and policy used by the Debian packages.
set -eu
for package in cups cups-pk-helper python3-cups avahi-daemon smbclient; do
  if ! dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q 'install ok installed'; then
    DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends cups cups-pk-helper python3-cups avahi-daemon smbclient
    break
  fi
done
systemctl start avahi-daemon.service cups.socket cups.service
user=$(id -nu 501)
case "$user" in ''|*[!a-zA-Z0-9_.-]*) exit 1;; esac
rule=/etc/polkit-1/rules.d/49-nextspace-preview-printers.rules
# The preview account is the administrator of this isolated desktop.
content="polkit.addRule(function(action, subject) {
    if (action.id.indexOf(\"org.opensuse.cupspkhelper.mechanism.\") == 0 && subject.user == \"$user\")
        return polkit.Result.YES;
});"
if [ ! -f "$rule" ] || [ "$(cat "$rule")" != "$content" ]; then
  printf '%s\n' "$content" > "$rule"
  chmod 0644 "$rule"
fi
