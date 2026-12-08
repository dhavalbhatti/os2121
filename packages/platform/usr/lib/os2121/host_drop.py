"""Export a file to a VMware shared folder explicitly selected by the user."""
import os
import threading
from pathlib import Path

from common import RUNTIME, check, output
from display import virtual

MOUNT = RUNTIME / 'host-folders'
MOUNT_LOCK = threading.Lock()


def shares():
    if virtual() != 'vmware':
        return []
    return sorted(name for name in output(['vmware-hgfsclient']).splitlines()
                  if name and name not in ('.', '..') and Path(name).name == name)


def mounted():
    return output(['findmnt', '--noheadings', '--mountpoint', str(MOUNT),
                   '--output', 'FSTYPE']) == 'fuse.vmhgfs-fuse'


def export(source, dialog, copy):
    offered = shares()
    if not offered:
        raise ValueError('Enable a shared folder in Fusion to send a file to your Mac, or choose Export copy.')
    with MOUNT_LOCK:
        MOUNT.mkdir(mode=0o700, parents=True, exist_ok=True)
        if MOUNT.is_symlink():
            raise ValueError('The shared-folder mount point is unavailable.')
        if not mounted():
            check(['vmhgfs-fuse', '.host:/', str(MOUNT), '-o',
                   'subtype=vmhgfs-fuse,nosuid,nodev,noexec'])
        if not mounted():
            raise ValueError('The shared folder could not be mounted. Choose Export copy for a local destination.')

    start = MOUNT / offered[0] if len(offered) == 1 else MOUNT
    selected = dialog('save', 'Send to a VMware shared folder', (str(start), source.name))
    if not selected:
        return False

    path = Path(selected)
    if not path.is_absolute() or path.name in ('', '.', '..'):
        raise ValueError('Choose a file inside a shared folder.')
    # Pin the selected directory before checking its real location. An existing
    # destination is replaced only after the GTK overwrite confirmation.
    directory = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_CLOEXEC)
    try:
        pinned = Path('/proc/self/fd') / str(directory)
        target = pinned.resolve(strict=True)
        relative = target.relative_to(MOUNT) if target.is_relative_to(MOUNT) else None
        if (relative is None or not relative.parts or relative.parts[0] not in shares()
                or not mounted() or os.fstat(directory).st_dev != MOUNT.stat().st_dev):
            raise ValueError('Choose a location inside an enabled VMware shared folder.')
        copy(source, pinned / path.name)
    finally:
        os.close(directory)
    return True
