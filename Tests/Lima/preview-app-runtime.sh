#!/bin/sh
# Runs inside the preview's private mount namespace before starting the user session.
set -eu

bind_runtime() {
    source=$1
    target=$2
    /usr/bin/mount --bind "$source" "$target"
    /usr/bin/mount -o remount,bind,ro,nosuid,nodev "$target"
}

# Preserve the distribution entry points. Every process in this session sees
# the same audited runtimes, including D-Bus services and absolute commands.
bind_runtime /var/tmp/nextspace-firefox-prototype/root/usr/lib/firefox-esr /usr/lib/firefox-esr
bind_runtime /var/tmp/nextspace-chromium-prototype/root/usr/lib/chromium /usr/lib/chromium

exec /usr/bin/setpriv --reuid=501 --regid=44 --init-groups --reset-env -- \
    env NEXTSPACE_PREVIEW_PRIVATE_RUNTIME=1 "$@"
