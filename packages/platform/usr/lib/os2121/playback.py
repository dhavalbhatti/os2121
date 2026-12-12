"""User-scoped WirePlumber 0.5 playback policy for the Fusion sound card."""
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from common import RUNTIME, output, run

# The ARM guest's CPU string need not identify its hypervisor. The login
# session uses guest-tools detect, so don't depend on cpu.vm.name here.
# Sort after Debian's alsa-vm.conf (1024 period / 2048 headroom). Leave
# inputs, Bluetooth, USB and multi-channel/pro-audio routes alone.
BUFFERED = b"""# Managed by OS2121 Magnesium. Change under Sound & network.
monitor.alsa.rules = [
  {
    matches = [ { node.name = "~^alsa_output[.]pci-.*[.]analog-stereo$" } ]
    actions = {
      update-props = {
        audio.rate = 48000
        api.alsa.period-size = 1024
        api.alsa.headroom = 3072
      }
    }
  }
]
"""
STANDARD = b"""# OS2121 Magnesium: use Debian playback defaults.
"""
MODES = {'buffered': BUFFERED, 'standard': STANDARD}


def location():
    base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
    return base/'wireplumber/wireplumber.conf.d/zz-os2121-playback.conf'


def read_policy(path):
    if path.is_symlink():
        raise ValueError('A custom WirePlumber link is in use.')
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    if data not in MODES.values():
        raise ValueError('A custom WirePlumber configuration is in use.')
    return data


def write_policy(path, data):
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def reload_policy():
    result = run(['systemctl', '--user', 'try-restart', 'wireplumber.service'], timeout=6)
    if result.returncode:
        raise ValueError('Could not reload the sound service. Restart the guest and try again.')


def configure(vm, mode=None):
    if mode is not None and (vm != 'vmware' or not isinstance(mode, str) or mode not in MODES):
        raise ValueError('Invalid VMware playback setting.')
    path = location()
    if vm != 'vmware' and not path.is_symlink() and not path.exists():
        return False
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (RUNTIME/'playback.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read_policy(path)
        if vm == 'vmware':
            new = MODES[mode] if mode else old or BUFFERED
        else:
            # A home folder may move to another machine. Retain an opt-out.
            new = STANDARD if old == STANDARD else None
        if old == new:
            return False
        write_policy(path, new)
        try:
            reload_policy()
        except (ValueError, OSError, subprocess.TimeoutExpired):
            write_policy(path, old)
            try:
                reload_policy()
            except (ValueError, OSError, subprocess.TimeoutExpired):
                pass
            raise
        return True


def details():
    try:
        policy = read_policy(location())
    except (OSError, ValueError):
        policy = 'custom'
    mode = 'custom' if policy == 'custom' else 'buffered' if policy == BUFFERED else 'standard'
    # Read only the default output, on demand. Never open a recording stream.
    props = output(['wpctl', 'inspect', '@DEFAULT_AUDIO_SINK@'])
    def prop(key):
        found = re.search(r'^\s*\*?\s*' + re.escape(key) + r'\s*=\s*"([^"]*)"', props, re.M)
        return found[1][:128] if found else ''
    return dict(mode=mode, name=prop('node.description') or prop('node.nick'),
                rate=prop('audio.rate'), headroom=prop('api.alsa.headroom'),
                matched=bool(re.fullmatch(r'alsa_output\.pci-.*\.analog-stereo', prop('node.name'))))


if __name__ == '__main__':
    try:
        if configure(sys.argv[1]):
            print('Updated Magnesium playback policy.', flush=True)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print('Playback policy unchanged:', error, file=sys.stderr, flush=True)
