#!/bin/sh
# Use the normal AccountsService and privileged helper in the existing preview.
set -eu
for path in /usr/NextSpace/libexec/nextspace-accounts /usr/share/polkit-1/actions/org.nextspace.accounts.policy; do
  if ! cmp -s "/workspace/OS/Linux$path" "$path"; then
    mode=0755
    case "$path" in *.policy) mode=0644;; esac
    install -D -m "$mode" "/workspace/OS/Linux$path" "$path.nextspace-new"
    mv -f "$path.nextspace-new" "$path"
  fi
done
if ! dpkg-query -W -f='${Status}' accountsservice 2>/dev/null | grep -q 'install ok installed'; then
  apt-get -qq install -y --no-install-recommends accountsservice openssl
fi
user=$(id -nu 501)
case "$user" in ''|*[!a-zA-Z0-9_.-]*) exit 1;; esac
# The preview session runs without a local logind seat. Match the policy of
# the installed desktop for its sole preview account.
rule=/etc/polkit-1/rules.d/49-nextspace-preview-accounts.rules
content="polkit.addRule(function(action, subject) {
    if (subject.user == \"$user\" && (action.id == \"org.nextspace.accounts.change\" ||
        action.id == \"org.freedesktop.accounts.change-own-user-data\"))
        return polkit.Result.YES;
});"
if [ ! -f "$rule" ] || [ "$(cat "$rule")" != "$content" ]; then
  printf '%s\n' "$content" > "$rule"
  chmod 0644 "$rule"
fi
