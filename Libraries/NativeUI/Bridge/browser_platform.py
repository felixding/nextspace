"""Configure the platform bridge for a stopped, caller-owned browser profile."""

import os
from pathlib import Path

from browser_frames import prepare_native_frame
from firefox_webui import prepare_native_webui


FEATURES = {
    'chromium': ('POPUPS', 'MENUS', 'MENU_KEYS', 'EDIT_KEYS'),
    'firefox': ('INPUT', 'BROWSER_FORMS', 'POPUPS', 'COLORS',
                'SCROLLERS', 'MENU_LIFECYCLE', 'MENU_KEYS', 'EDIT_KEYS'),
}

ADAPTERS = {
    'chromium': 'chromium-density-06.so',
    'firefox': 'firefox-root-04.so',
}


def configure_features(family, environment):
    for feature in FEATURES[family]:
        if feature in ('MENU_KEYS', 'EDIT_KEYS') and environment.get('NEXTSPACE_SHORTCUTS', 'native') != 'native':
            environment.pop(f'NEXTSPACE_{family.upper()}_{feature}', None)
        else:
            environment[f'NEXTSPACE_{family.upper()}_{feature}'] = '1'


def configure_session_adapters(runtime, environment):
    """Make the audited engine adapters available to every session process."""
    preloads = environment.get('LD_PRELOAD', '').replace(':', ' ').split()
    for family, name in ADAPTERS.items():
        adapter = runtime / name
        if adapter.is_file():
            configure_features(family, environment)
            if str(adapter) not in preloads:
                preloads.append(str(adapter))
    if preloads:
        environment['LD_PRELOAD'] = os.pathsep.join(preloads)


def prepare_profile(family, profile, environment):
    prepare_native_frame(family, profile, environment)
    if family == 'firefox':
        environment['MOZ_ENABLE_WAYLAND'] = '1'
        with (Path(profile) / 'user.js').open('a') as preferences:
            preferences.write(
                '\nuser_pref("widget.gtk.global-menu.enabled", true);\n'
                'user_pref("widget.gtk.global-menu.wayland.enabled", true);\n'
                'user_pref("widget.gtk.native-context-menus", true);\n'
                'user_pref("widget.use-xdg-desktop-portal.file-picker", 1);\n'
            )


def prepare_browser_platform(family, executable, profile, lifetime, environment):
    prepare_profile(family, profile, environment)
    configure_features(family, environment)
    if family == 'firefox':
        return prepare_native_webui(executable, profile, lifetime, environment,
                                    replace_controls=False)
    return executable
