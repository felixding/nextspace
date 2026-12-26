"""Bluetooth Preferences session. BlueZ owns adapters, links and pairings."""
import json
import os
import secrets
from pathlib import Path
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

BLUEZ = 'org.bluez'
ADAPTER = BLUEZ + '.Adapter1'
DEVICE = BLUEZ + '.Device1'
AGENT = BLUEZ + '.Agent1'
OBJECT_MANAGER = 'org.freedesktop.DBus.ObjectManager'
AGENT_PATH = '/org/nextspace/Preferences/Bluetooth'


def emit(**message):
    print(json.dumps(message), flush=True)


def error_message(error):
    if isinstance(error, dbus.DBusException):
        return error.get_dbus_message() or str(error)
    return str(error) if error else ''


class Rejected(dbus.DBusException):
    _dbus_error_name = BLUEZ + '.Error.Rejected'


def has_local_input(kind):
    """Check non-Bluetooth Linux input devices before disabling the radio."""
    for event in Path('/sys/class/input').glob('event*'):
        try:
            if (event / 'device/id/bustype').read_text().strip() == '0005':
                continue
            number = (event / 'dev').read_text().strip()
            if f'E:ID_INPUT_{kind}=1' in (Path('/run/udev/data') / ('c' + number)).read_text().splitlines():
                return True
        except OSError:
            continue
    return False


class Agent(dbus.service.Object):
    def __init__(self, session):
        super().__init__(session.bus, AGENT_PATH)
        self.session = session
        self.pending = None

    def prompt(self, kind, reply, reject, **values):
        if self.pending:
            self.pending[1](Rejected('Another authentication request is pending.'))
        self.pending = (reply, reject, kind)
        emit(prompt=kind, **values)

    def answer(self, request):
        if not self.pending:
            return
        reply, reject, kind = self.pending
        self.pending = None
        if not request.get('accept'):
            reject(Rejected('Pairing canceled.'))
        elif kind == 'pin':
            reply(str(request['value']))
        elif kind == 'passkey':
            reply(dbus.UInt32(int(request['value'])))
        else:
            reply()

    def clear(self):
        if self.pending:
            self.answer({'accept': False})

    @dbus.service.method(AGENT, in_signature='', out_signature='')
    def Release(self):
        self.clear()

    @dbus.service.method(AGENT, in_signature='o', out_signature='s',
                         async_callbacks=('reply', 'reject'))
    def RequestPinCode(self, device, reply, reject):
        remote = self.session.objects.get(device, {}).get(DEVICE, {})
        if remote.get('Icon') == 'input-keyboard':
            code = f'{secrets.randbelow(1000000):06d}'
            emit(prompt='display', code=code)
            reply(code)
        else:
            self.prompt('pin', reply, reject)

    @dbus.service.method(AGENT, in_signature='o', out_signature='u',
                         async_callbacks=('reply', 'reject'))
    def RequestPasskey(self, device, reply, reject):
        self.prompt('passkey', reply, reject)

    @dbus.service.method(AGENT, in_signature='os', out_signature='')
    def DisplayPinCode(self, device, code):
        emit(prompt='display', code=str(code))

    @dbus.service.method(AGENT, in_signature='ouq', out_signature='')
    def DisplayPasskey(self, device, code, entered):
        emit(prompt='display', code=f'{code:06d}', entered=int(entered))

    @dbus.service.method(AGENT, in_signature='ou', out_signature='',
                         async_callbacks=('reply', 'reject'))
    def RequestConfirmation(self, device, code, reply, reject):
        self.prompt('confirm', reply, reject, code=f'{code:06d}')

    @dbus.service.method(AGENT, in_signature='o', out_signature='',
                         async_callbacks=('reply', 'reject'))
    def RequestAuthorization(self, device, reply, reject):
        self.prompt('authorize', reply, reject)

    @dbus.service.method(AGENT, in_signature='os', out_signature='',
                         async_callbacks=('reply', 'reject'))
    def AuthorizeService(self, device, uuid, reply, reject):
        self.prompt('authorize', reply, reject)

    @dbus.service.method(AGENT, in_signature='', out_signature='')
    def Cancel(self):
        self.clear()
        emit(prompt='waiting')


class Session:
    def __init__(self):
        DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SystemBus()
        self.loop = GLib.MainLoop()
        self.agent = Agent(self)
        self.adapter = None
        self.discovery = None
        self.pairing = None
        self.last = None
        self.objects = {}
        self.buffer = b''
        GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT,
                          GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.read)
        self.refresh_id = 0
        for signal in ('InterfacesAdded', 'InterfacesRemoved'):
            self.bus.add_signal_receiver(self.changed, signal_name=signal,
                                         dbus_interface=OBJECT_MANAGER, bus_name=BLUEZ)
        self.bus.add_signal_receiver(self.properties_changed, signal_name='PropertiesChanged',
                                     dbus_interface=dbus.PROPERTIES_IFACE, bus_name=BLUEZ)
        self.bus.add_signal_receiver(self.changed, signal_name='NameOwnerChanged',
                                     dbus_interface=dbus.BUS_DAEMON_IFACE, arg0=BLUEZ)

    def changed(self, *unused):
        if not self.refresh_id:
            self.refresh_id = GLib.timeout_add(100, self.refresh_changed)

    def properties_changed(self, interface, changed, invalidated):
        if interface in (ADAPTER, DEVICE):
            self.changed()

    def refresh_changed(self):
        self.refresh_id = 0
        self.refresh()
        return False

    def interface(self, path, interface):
        return dbus.Interface(self.bus.get_object(BLUEZ, path), interface)

    def set(self, path, interface, key, value):
        self.interface(path, dbus.PROPERTIES_IFACE).Set(interface, key, value, timeout=10)

    def read_objects(self):
        self.objects = dbus.Interface(self.bus.get_object(BLUEZ, '/', introspect=False),
                                      OBJECT_MANAGER).GetManagedObjects(timeout=5)
        adapters = sorted(p for p, interfaces in self.objects.items() if ADAPTER in interfaces)
        if self.adapter not in adapters:
            self.adapter = adapters[0] if adapters else None

    def adapter_devices(self):
        return sorted((str(path), props[DEVICE]) for path, props in self.objects.items()
                      if DEVICE in props and props[DEVICE]['Adapter'] == self.adapter)

    def describe(self, path, device):
        return dict(path=path, address=str(device['Address']), name=str(device.get('Alias') or device['Address']),
                    type=str(device.get('Icon', 'bluetooth')), paired=bool(device.get('Paired')),
                    visible='RSSI' in device or bool(device.get('Connected')),
                    connected=bool(device.get('Connected')), trusted=bool(device.get('Trusted')),
                    uuids=[str(uuid) for uuid in device.get('UUIDs', [])],
                    wake=bool(device['WakeAllowed']) if 'WakeAllowed' in device else None)

    def refresh(self):
        try:
            self.read_objects()
            adapter = self.objects.get(self.adapter, {}).get(ADAPTER)
            if adapter is None:
                self.discovery = None
                state = dict(available=False, devices=[])
            else:
                if not adapter['Powered'] or self.discovery != self.adapter:
                    self.discovery = None
                scanning = self.discovery == self.adapter and bool(adapter['Discovering'])
                state = dict(available=True, adapter=str(self.adapter), name=str(adapter['Alias']),
                             address=str(adapter['Address']), power=bool(adapter['Powered']),
                             discoverable=bool(adapter['Discoverable']), scanning=scanning,
                             devices=[self.describe(p, d) for p, d in self.adapter_devices()])
        except dbus.DBusException as error:
            self.adapter = self.discovery = None
            self.objects = {}
            unavailable = error.get_dbus_name() in ('org.freedesktop.DBus.Error.ServiceUnknown',
                                                     'org.freedesktop.DBus.Error.NameHasNoOwner')
            state = dict(available=False, devices=[])
            if not unavailable:
                state['error'] = error_message(error)
        if state != self.last:
            self.last = state
            emit(state=state)

    def stop_discovery(self):
        if self.discovery:
            path, self.discovery = self.discovery, None
            try:
                self.interface(path, ADAPTER).StopDiscovery(timeout=5)
            except dbus.DBusException:
                pass

    def cancel_pairing(self):
        if self.pairing:
            try:
                self.interface(self.pairing, DEVICE).CancelPairing(timeout=5)
            except dbus.DBusException:
                pass
            self.agent.clear()

    def finish_pair(self, error=None):
        path, self.pairing = self.pairing, None
        self.agent.clear()
        if error is None and path:
            try:
                self.set(path, DEVICE, 'Trusted', dbus.Boolean(True))
            except dbus.DBusException as failure:
                error = failure
        try:
            self.interface('/org/bluez', BLUEZ + '.AgentManager1').UnregisterAgent(AGENT_PATH, timeout=5)
        except dbus.DBusException:
            pass
        self.refresh()
        emit(result='pair', error=error_message(error))

    def finish(self, action, error=None):
        self.refresh()
        emit(result=action, error=error_message(error))

    def change(self, request):
        action = request['action']
        if action == 'answer':
            self.agent.answer(request)
            return
        if action == 'cancel':
            self.cancel_pairing()
            self.stop_discovery()
            self.refresh()
            return
        self.read_objects()
        if request.get('adapter') != self.adapter or not self.adapter:
            raise ValueError('The Bluetooth controller is no longer available.')
        path = request.get('device')
        device = self.objects.get(path, {}).get(DEVICE, {})
        if path and device.get('Adapter') != self.adapter:
            raise ValueError('The selected Bluetooth device is no longer available.')
        if action == 'power':
            enabled = bool(request['enabled'])
            if not enabled:
                for _, remote in self.adapter_devices():
                    if not remote.get('Connected'):
                        continue
                    kind = {'input-keyboard': 'KEYBOARD', 'input-mouse': 'MOUSE',
                            'input-tablet': 'MOUSE'}.get(str(remote.get('Icon')))
                    if kind and not has_local_input(kind):
                        raise ValueError('Turning Bluetooth off would disconnect your only input device.')
                self.stop_discovery()
            self.set(self.adapter, ADAPTER, 'Powered', dbus.Boolean(enabled))
        elif action == 'discoverable':
            enabled = bool(request['enabled'])
            if enabled:
                self.set(self.adapter, ADAPTER, 'DiscoverableTimeout', dbus.UInt32(0))
            self.set(self.adapter, ADAPTER, 'Discoverable', dbus.Boolean(enabled))
        elif action == 'scan':
            if not self.discovery:
                self.interface(self.adapter, ADAPTER).StartDiscovery(timeout=10)
                self.discovery = self.adapter
        elif action == 'stop':
            self.stop_discovery()
        elif action == 'pair':
            if self.pairing:
                raise ValueError('Pairing is already in progress.')
            self.stop_discovery()
            manager = self.interface('/org/bluez', BLUEZ + '.AgentManager1')
            manager.RegisterAgent(AGENT_PATH, 'KeyboardDisplay', timeout=5)
            self.pairing = path
            try:
                self.interface(path, DEVICE).Pair(timeout=90, reply_handler=self.finish_pair,
                                                  error_handler=self.finish_pair)
            except dbus.DBusException as error:
                self.finish_pair(error)
            return
        elif action in ('connect', 'disconnect'):
            remote = self.interface(path, DEVICE)
            method = remote.Connect if action == 'connect' else remote.Disconnect
            method(timeout=45, reply_handler=lambda: self.finish(action),
                   error_handler=lambda error: self.finish(action, error))
            return
        elif action == 'remove':
            self.interface(self.adapter, ADAPTER).RemoveDevice(path, timeout=15)
        elif action == 'rename':
            self.set(path, DEVICE, 'Alias', str(request['name']))
        elif action == 'wake':
            for path, remote in self.adapter_devices():
                if 'WakeAllowed' in remote and remote.get('Paired'):
                    self.set(path, DEVICE, 'WakeAllowed', dbus.Boolean(request['enabled']))
        else:
            raise ValueError('Unknown Bluetooth action.')
        self.finish(action)

    def read(self, fd, condition):
        data = os.read(fd, 65536)
        if not data:
            self.cancel_pairing()
            self.stop_discovery()
            self.loop.quit()
            return False
        self.buffer += data
        while b'\n' in self.buffer:
            line, self.buffer = self.buffer.split(b'\n', 1)
            request = json.loads(line)
            try:
                self.change(request)
            except (dbus.DBusException, ValueError) as error:
                self.finish(request['action'], error)
        return True

    def run(self):
        self.refresh()
        self.loop.run()


if __name__ == '__main__':
    Session().run()
