#!/usr/bin/python3
"""Read/change the running Fcitx controller. Fcitx owns the user profile."""
import plistlib
import sys

import dbus

SOURCES = ('keyboard-us', 'rime', 'mozc')
GLOBAL = 'fcitx://config/global'


def controller():
    bus = dbus.SessionBus()
    # A missing service must not activate a separate, unauthorized daemon.
    if not bus.name_has_owner('org.fcitx.Fcitx5'):
        raise RuntimeError('The input method service is unavailable.')
    return dbus.Interface(bus.get_object('org.fcitx.Fcitx5', '/controller',
                                         introspect=False), 'org.fcitx.Fcitx.Controller1')


def state(control):
    group = control.CurrentInputMethodGroup(timeout=8)
    _, entries = control.InputMethodGroupInfo(group, timeout=8)
    config, _ = control.GetConfig(GLOBAL, timeout=8)
    available = {str(item[0]) for item in control.AvailableInputMethods(timeout=8)}
    enabled = {str(item[0]) for item in entries}
    behavior = config.get('Behavior', {})
    hotkeys = config.get('Hotkey', {})
    current = str(control.CurrentInputMethod(timeout=8))
    return dict(enabled=[item for item in SOURCES if item in enabled or
                         (item == 'keyboard-us' and any(name.startswith('keyboard-') for name in enabled))],
                available=[item for item in SOURCES if item in available],
                current='keyboard-us' if current.startswith('keyboard-') else current,
                globalSource=behavior.get('ShareInputState') == 'All',
                indicator=behavior.get('ShowInputMethodInformation') == 'True',
                toggle=str(hotkeys.get('TriggerKeys', {}).get('0', '')),
                next=str(hotkeys.get('EnumerateForwardKeys', {}).get('0', '')))


def configure(control, section, values):
    control.SetConfig(GLOBAL, dbus.Dictionary({section: dbus.Dictionary(values, signature='sv')},
                                              signature='sv', variant_level=1), timeout=8)


def update(control, arguments):
    action, *values = arguments
    if action == 'sources':
        if any(value not in SOURCES for value in values):
            raise ValueError('Unknown input source.')
        group = control.CurrentInputMethodGroup(timeout=8)
        layout, entries = control.InputMethodGroupInfo(group, timeout=8)
        old = dict(entries)
        # Keep a Latin keyboard as Fcitx's first (inactive) source. Preserve
        # the physical layout already assigned by the Keyboard pane.
        requested = [name for name in SOURCES[1:] if name in values]
        available = state(control)['available']
        if any(name not in available for name in requested):
            raise RuntimeError('The selected input method is unavailable.')
        keyboards = [(name, item_layout) for name, item_layout in entries if name.startswith('keyboard-')]
        if not keyboards:
            keyboards = [('keyboard-us', '')]
        control.SetInputMethodGroupInfo(group, layout, keyboards + [(name, old.get(name, '')) for name in requested], timeout=8)
    elif action in ('global', 'indicator') and values in (['yes'], ['no']):
        key, value = (('ShareInputState', 'All' if values[0] == 'yes' else 'No') if action == 'global'
                      else ('ShowInputMethodInformation', 'True' if values[0] == 'yes' else 'False'))
        configure(control, 'Behavior', {key: value})
    elif action == 'select' and len(values) == 1 and values[0] in state(control)['enabled']:
        if values[0] == 'keyboard-us':
            control.Deactivate(timeout=8)
        else:
            control.SetCurrentIM(values[0], timeout=30)
            control.Activate(timeout=30)
    elif action == 'shortcuts' and len(values) == 2:
        if values[0] == values[1] or any(not value for value in values):
            raise ValueError('Choose two different input shortcuts.')
        configure(control, 'Hotkey', {
            'TriggerKeys': dbus.Dictionary({'0': values[0]}, signature='sv'),
            'EnumerateForwardKeys': dbus.Dictionary({'0': values[1]}, signature='sv')})
    else:
        raise ValueError('Unknown input source action.')


if __name__ == '__main__':
    try:
        service = controller()
        if len(sys.argv) > 1:
            update(service, sys.argv[1:])
        result = state(service)
    except (dbus.DBusException, RuntimeError, ValueError) as error:
        result = {'error': str(error)}
    plistlib.dump(result, sys.stdout.buffer)
