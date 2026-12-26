#!/bin/sh
# Install Date & Time's normal privileged helper in the existing Lima guest.
set -eu
for path in /usr/NextSpace/libexec/nextspace-date-time /usr/share/polkit-1/actions/org.nextspace.date-time.policy; do
  if ! cmp -s "/workspace/OS/Linux$path" "$path"; then
    mode=0755
    case "$path" in *.policy) mode=0644;; esac
    install -D -m "$mode" "/workspace/OS/Linux$path" "$path.nextspace-new"
    mv -f "$path.nextspace-new" "$path"
  fi
done
# The preview user runs the real desktop outside a login seat.
user=$(id -nu 501)
case "$user" in ''|*[!a-zA-Z0-9_.-]*) exit 1;; esac
rule=/etc/polkit-1/rules.d/49-nextspace-preview-date-time.rules
content="polkit.addRule(function(action, subject) {
    if (action.id == \"org.nextspace.date-time.change\" && subject.user == \"$user\")
        return polkit.Result.YES;
});"
if [ ! -f "$rule" ] || [ "$(cat "$rule")" != "$content" ]; then
  printf '%s\n' "$content" > "$rule"
  chmod 0644 "$rule"
fi
