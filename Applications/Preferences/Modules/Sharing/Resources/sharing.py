"""Read current Sharing state and dispatch requests to its owners."""

import json
import os
from pathlib import Path
import pwd
import shlex
import socket
import subprocess
import sys
import time


ADMIN = '/usr/NextSpace/libexec/nextspace-sharing'
PKEXEC = '/usr/bin/pkexec'
SHARES = Path('/var/lib/nextspace-sharing/shares.conf')
SHARE_PREFIX = '# nextspace-share '
FILES = 'nextspace-file-sharing.service'
LOGIN = 'nextspace-remote-login.service'


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=3)


def computer_name(host):
    try:
        for line in Path('/etc/machine-info').read_text().splitlines():
            key, _, value = line.partition('=')
            if key.strip() == 'PRETTY_HOSTNAME':
                return ' '.join(shlex.split(value)) or host
    except (OSError, ValueError):
        pass
    return host


def address(interface):
    try:
        devices = json.loads(output('/usr/bin/ip', '-j', 'address', 'show', 'up', 'scope', 'global'))
        if interface is None:
            routes = json.loads(output('/usr/bin/ip', '-j', 'route', 'show', 'default'))
            preferred = routes[0].get('dev') if routes else None
            devices.sort(key=lambda device: device.get('ifname') != preferred)
        else:
            devices = [device for device in devices if device.get('ifname') == interface]
        addresses = [item for device in devices for item in device.get('addr_info', [])
                     if 'tentative' not in item.get('flags', [])]
        for family in ('inet', 'inet6'):
            for item in addresses:
                if item.get('family') == family:
                    return item['local']
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return ''


def screen(command='status'):
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    display = os.environ.get('WAYLAND_DISPLAY')
    if not runtime or not display or '/' in display:
        return {'state': 'unavailable', 'error': 'Screen Sharing requires a NEXTSPACE Wayland session.'}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as connection:
            connection.settimeout(1.5)
            connection.bind('')
            connection.connect(os.path.join(runtime, display + '-sharing'))
            connection.send(command.encode())
            state, _, error = connection.recv(256).decode().partition('\n')
            return {'state': state, 'error': error}
    except OSError:
        return {'state': 'unavailable', 'error': 'The current desktop cannot be shared.'}


def system_status():
    services = (FILES, LOGIN, 'smbd.service', 'ssh.service', 'ssh.socket')
    try:
        data = output('/usr/bin/systemctl', 'show', '--property=Id,LoadState,ActiveState', *services)
        return {row['Id']: row for section in data.strip().split('\n\n')
                if (row := dict(line.split('=', 1) for line in section.splitlines()))}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def file_shares(user):
    try:
        return [share for line in SHARES.read_text().splitlines() if line.startswith(SHARE_PREFIX)
                and (share := json.loads(line[len(SHARE_PREFIX):]))['user'] == user], ''
    except FileNotFoundError:
        return [], ''
    except PermissionError:
        return [], 'Access denied while reading shared folders.'
    except (OSError, ValueError, KeyError):
        return [], 'Couldn’t read the shared folder list.'


def service_status(unit, executable, name, units):
    service = units.get(unit, {})
    state = service.get('ActiveState')
    available = os.access(executable, os.X_OK) and service.get('LoadState') == 'loaded'
    can_change = available and all(os.access(path, os.X_OK) for path in (PKEXEC, ADMIN))
    if state == 'active':
        result = 'on'
    elif state in ('activating', 'deactivating'):
        result = 'starting' if state == 'activating' else 'stopping'
    elif available:
        result = 'off'
    else:
        result = 'unavailable'
    error = f'{name} failed to start. Check the system journal.' if state == 'failed' else ''
    if not available:
        error = f'{name} is unavailable.'
    elif not can_change:
        error = 'Sharing authorization is unavailable.'
    return {'state': result, 'canChange': can_change, 'error': error}


def status():
    user = pwd.getpwuid(os.getuid()).pw_name
    units = system_status()
    files = service_status(FILES, '/usr/sbin/smbd', 'Samba File Sharing', units)
    login = service_status(LOGIN, '/usr/sbin/sshd', 'OpenSSH Remote Login', units)
    vnc = screen()
    vnc.update(canChange=vnc['state'] != 'unavailable')
    files['shares'], folder_error = file_shares(user)
    if folder_error:
        files['error'] = folder_error
    files['external'] = units.get('smbd.service', {}).get('ActiveState') == 'active'
    login['external'] = any(units.get(unit, {}).get('ActiveState') == 'active'
                            for unit in ('ssh.service', 'ssh.socket'))
    host = socket.gethostname()
    interface = os.environ.get('NEXTSPACE_PREVIEW_SHARING_INTERFACE')
    return {'host': host, 'computerName': computer_name(host), 'user': user, 'address': address(interface),
            'preview': interface is not None,
            'canChangeNames': all(os.access(path, os.X_OK) for path in (PKEXEC, ADMIN, '/usr/bin/hostnamectl')),
            'services': [vnc, files, login]}


def update(action, request):
    if action in ('screen-on', 'screen-off'):
        desired = 'on' if action == 'screen-on' else 'off'
        reply = screen('start ' + request.get('password', '') if desired == 'on' else 'stop')
        deadline = time.monotonic() + 10
        while reply['state'] in ('starting', 'stopping') and not reply['error'] and time.monotonic() < deadline:
            time.sleep(0.1)
            reply = screen()
        if reply['state'] != desired or reply['error']:
            return reply['error'] or 'Screen Sharing did not reach the requested state.'
        return ''
    command = [PKEXEC, '--disable-internal-agent', ADMIN, action]
    result = subprocess.run(command, input=json.dumps(request), text=True, capture_output=True, timeout=180)
    if result.returncode == 126:
        return 'Authorization was canceled.'
    if result.returncode:
        return (result.stderr.strip().splitlines() or ['Sharing could not be changed.'])[-1]
    return ''


def main():
    action = sys.argv[1]
    error = ''
    if action != 'status':
        try:
            error = update(action, json.load(sys.stdin))
        except (OSError, ValueError, subprocess.SubprocessError):
            error = 'The Sharing request failed or timed out.'
    result = status()
    result['error'] = error
    print(json.dumps(result))


if __name__ == '__main__':
    main()
