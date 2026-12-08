"""Select advertised X11 modes and follow VMware's host-preferred mode on RandR updates."""
import logging
import os
import re
import secrets
import select
import subprocess
import threading
import time
from contextlib import closing
from common import check, database

lock = threading.RLock()
pending = None
last_hint = {}
TIMEOUT = 15
HEADER = re.compile(r'^(\S+) connected( primary)? (\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)(.*)$')
SIZE = re.compile(r'(\d+)x(\d+)(?:i)?')


def outputs(text):
    result = {}
    target = None
    bounds = re.search(r'current \d+ x \d+, maximum (\d+) x (\d+)', text)
    for line in text.splitlines():
        if line and not line[0].isspace():
            target = None
            header = HEADER.match(line)
            if header:
                name, primary, width, height, x, y, rest = header.groups()
                mm = re.search(r'(\d+)mm x (\d+)mm', rest)
                target = dict(size=f'{width}x{height}', rate='', sizes={}, preferred=None,
                              primary=bool(primary), width=int(width), height=int(height),
                              x=int(x.replace('+-','-')), y=int(y.replace('+-','-')),
                              mmWidth=int(mm[1]) if mm else 0, mmHeight=int(mm[2]) if mm else 0,
                              rotated=bool(re.match(r'\s+(left|right)\b', rest)),
                              maximum=[int(bounds[1]),int(bounds[2])] if bounds else None)
                result[name] = target
        elif target is not None:
            fields = line.split()
            if len(fields) < 2 or not SIZE.fullmatch(fields[0]):
                continue
            size = fields[0]
            rates = []
            for token in fields[1:]:
                hz = token.rstrip('*+')
                if not re.fullmatch(r'\d+(?:\.\d+)?', hz):
                    continue
                rates.append(hz)
                if '*' in token:
                    # The mode dimensions can differ from the rotated output rectangle.
                    target['size'], target['rate'] = size, hz
                if '+' in token and target['preferred'] is None:
                    target['preferred'] = (size, hz)
            if rates:
                target['sizes'][size] = rates
    return result


def query(probe=False):
    return outputs(check(['xrandr', '--query' if probe else '--current']))


def preference(output, *, set_value=False, mode=None):
    with closing(database()) as con, con:
        con.execute('CREATE TABLE IF NOT EXISTS display_modes (output TEXT PRIMARY KEY, mode TEXT, rate TEXT)')
        if set_value:
            if mode:
                con.execute('INSERT OR REPLACE INTO display_modes VALUES(?,?,?)', (output, *mode))
            else:
                con.execute('DELETE FROM display_modes WHERE output=?', (output,))
        row = con.execute('SELECT mode,rate FROM display_modes WHERE output=?', (output,)).fetchone()
        return tuple(row) if row else None


def supported(monitor, mode):
    if not mode or mode[1] not in monitor['sizes'].get(mode[0], ()):
        return False
    if monitor['maximum']:
        width, height = map(int, SIZE.fullmatch(mode[0]).groups())
        if monitor['rotated']:
            width, height = height, width
        return (width + max(0, monitor['x']) <= monitor['maximum'][0]
                and height + max(0, monitor['y']) <= monitor['maximum'][1])
    return True


def apply(output, mode):
    check(['xrandr', '--output', output, '--mode', mode[0], '--rate', mode[1]])


def synchronize(probe=False, resume=None):
    with lock:
        monitors = query(probe)
        if resume is not None:
            if resume not in monitors:
                raise ValueError('The selected display is disconnected.')
            if pending and pending['output'] == resume:
                finish(pending['token'], False)
                monitors = query()
            preference(resume, set_value=True)
            last_hint.pop(resume, None)
        for name in list(last_hint):
            if name not in monitors:
                last_hint.pop(name)
        for name, monitor in monitors.items():
            if (resume is not None and name != resume) or (pending and pending['output'] == name):
                continue
            hint = monitor['preferred']
            saved = preference(name)
            if not saved and name in last_hint and last_hint[name] == hint:
                continue
            chosen = saved or hint
            # Only a preferred mode or a confirmed user selection may change the guest.
            # Never fall through to the largest advertised resolution.
            if supported(monitor, chosen) and chosen != (monitor['size'], monitor['rate']):
                apply(name, chosen)
            last_hint[name] = hint


def _watch():
    from Xlib import display as xdisplay
    from Xlib.ext import randr
    from Xlib.error import XError, DisplayError, ConnectionClosedError
    connection = None
    try:
        connection = xdisplay.Display()
        if not connection.has_extension('RANDR'):
            return
        mask = (randr.RRScreenChangeNotifyMask | randr.RRCrtcChangeNotifyMask |
                randr.RROutputChangeNotifyMask | randr.RROutputPropertyNotifyMask)
        root = connection.screen().root
        root.xrandr_select_input(mask)
        connection.sync()
        while True:
            try:
                synchronize(probe=True)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                logging.info('VMware display update: %s', error)
            # KMS updates can change an output's mode list without changing root-window
            # geometry. Periodically reconcile drivers that omit the RandR event.
            if not connection.pending_events():
                select.select([connection.fileno()], [], [], 15)
            if connection.pending_events():
                time.sleep(.15)
                while connection.pending_events():
                    connection.next_event()
    except (XError, DisplayError, ConnectionClosedError, OSError) as error:
        logging.info('RandR event listener ended: %s', error)
    finally:
        if connection:
            try:
                connection.close()
            except (OSError, ConnectionClosedError):
                pass


def start_tracking():
    from display import virtual
    if os.environ.get('DISPLAY') and virtual() == 'vmware':
        threading.Thread(name='vmware-randr', target=_watch, daemon=True).start()


def finish(token, keep):
    global pending
    with lock:
        if pending is None or token != pending['token']:
            return False
        change = pending
        pending = None
        change['timer'].cancel()
        current = query().get(change['output'])
        if not current or (current['size'], current['rate']) != change['new']:
            return False
        if keep:
            preference(change['output'], set_value=True, mode=change['new'])
        elif supported(current, change['old']):
            apply(change['output'], change['old'])
        return True


def dispatch(method, args):
    global pending
    if method == 'modes':
        return query()
    if method in ('keepMode', 'undoMode'):
        return finish(args.get('token'), method == 'keepMode')
    if method != 'tryMode':
        raise ValueError('Unknown display action.')
    with lock:
        if pending:
            finish(pending['token'], False)
        output, size, rate = (args.get(key) for key in ('output', 'size', 'rate'))
        if not all(isinstance(value, str) for value in (output, size, rate)):
            raise ValueError('Choose a connected display mode.')
        monitor = query().get(output)
        new = (size,rate)
        if not monitor or not supported(monitor,new):
            raise ValueError('This display mode is no longer available.')
        old = (monitor['size'], monitor['rate'])
        if not supported(monitor, old):
            raise ValueError('The active display mode could not be identified.')
        if old == new:
            preference(output, set_value=True, mode=new)
            return None
        token = secrets.token_urlsafe(16)
        timer = threading.Timer(TIMEOUT, finish, args=(token, False))
        timer.daemon = True
        apply(output, new)
        pending = dict(token=token, output=output, old=old, new=new, timer=timer)
        timer.start()
        return {'token': token, 'seconds': TIMEOUT}
