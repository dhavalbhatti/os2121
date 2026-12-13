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
from pathlib import Path
from common import check, database

lock = threading.RLock()
pending = None
last_hint = {}
TIMEOUT = 15
HEADER = re.compile(r'^(\S+) connected( primary)? (\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)(.*)$')
SIZE = re.compile(r'(\d+)x(\d+)(?:i)?')
# The vendor X11 plugin creates vmw-autofit-WxH modes; other X servers
# append a CVT refresh suffix. Preserve each XID's actual name for --mode.
MODE_NAME = re.compile(r'(?:vmw-autofit-)?(\d+x\d+i?)(?:_\d+(?:\.\d+)?)?')
RATE = re.compile(r'(\d+(?:\.\d+)?)([ *+]*)')
PRESETS = ('1920x1080', '1920x1200', '2560x1440', '2560x1600', '2880x1800',
           '3024x1964', '3456x2168', '3456x2234', '3840x2160', '5120x2880')
PREVIEW_HELPER = '/usr/lib/os2121/vmware-mode-preview'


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
                target = dict(size=f'{width}x{height}', rate='', sizes={}, names={}, preferred=None,
                              primary=bool(primary), width=int(width), height=int(height),
                              x=int(x.replace('+-','-')), y=int(y.replace('+-','-')),
                              mmWidth=int(mm[1]) if mm else 0, mmHeight=int(mm[2]) if mm else 0,
                              rotated=bool(re.match(r'\s+(left|right)\b', rest)),
                              maximum=[int(bounds[1]),int(bounds[2])] if bounds else None)
                result[name] = target
        elif target is not None:
            fields = line.split()
            alias = MODE_NAME.fullmatch(fields[0]) if fields else None
            if not alias:
                continue
            size = alias[1]
            # xrandr prints flag columns independently ("60.00*+" or "60.00  +").
            tokens = RATE.finditer(' '.join(fields[1:]))
            for match in tokens:
                hz, flags = match.groups()
                rates = target['sizes'].setdefault(size, [])
                if hz not in rates:
                    rates.append(hz)
                names = target['names'].setdefault(size, {})
                if hz not in names or '*' in flags:
                    names[hz] = fields[0]
                if '*' in flags:
                    target['size'], target['rate'] = size, hz
                if '+' in flags and target['preferred'] is None:
                    target['preferred'] = (size, hz)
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


def fits(monitor, size):
    match = SIZE.fullmatch(size)
    if not match:
        return False
    if monitor['maximum']:
        width, height = map(int, match.groups())
        if monitor['rotated']:
            width, height = height, width
        return (width + max(0, monitor['x']) <= monitor['maximum'][0]
                and height + max(0, monitor['y']) <= monitor['maximum'][1])
    return True


def supported(monitor, mode):
    return bool(mode and mode[1] in monitor['sizes'].get(mode[0], ()) and fits(monitor, mode[0]))


def eligible(monitors, name):
    from display import virtual
    monitor = monitors.get(name)
    return (virtual() == 'vmware' and len(monitors) == 1 and monitor and
            re.fullmatch(r'Virtual-?\d+', name) and not monitor['rotated']
            and monitor['x'] == monitor['y'] == 0 and
            Path('/usr/bin/vmwgfxctrl').is_file())


def apply(output, mode, monitor):
    name = monitor['names'][mode[0]][mode[1]]
    argv = ['xrandr', '--output', output, '--mode', name]
    if float(mode[1]) > 0:
        argv.extend(['--rate', mode[1]])
    check(argv)


def active(monitor):
    return (monitor['size'], monitor['rate'])


def driver_mode(output, size):
    # A KMS topology change raises a hotplug event. Reprobe until Xorg lists
    # the newly created hardware mode, then select the driver's refresh rate.
    for _ in range(20):
        monitor = query(probe=True).get(output)
        if monitor and size in monitor['sizes']:
            hint = monitor['preferred']
            mode = hint if hint and hint[0] == size else (size, monitor['sizes'][size][0])
            if monitor['size'] != size:
                apply(output, mode, monitor)
            current = query().get(output)
            if current and current['size'] == size and supported(current, active(current)):
                return active(current)
        time.sleep(.1)
    raise ValueError(f'The VMware display driver did not enable {size} pixels.')


def end_driver_preview(process, keep):
    if process:
        try:
            process.communicate('keep\n' if keep else 'revert\n', timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            # EOF or helper-side timeout independently restores its old KMS hint.
            if process.stdin and not process.stdin.closed:
                process.stdin.close()


def start_driver_preview(output, old, size):
    process = subprocess.Popen(['/usr/bin/pkexec', PREVIEW_HELPER, old, size], text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        ready, _, _ = select.select([process.stdout], [], [], 10)
        if not ready:
            raise ValueError('The VMware mode request timed out. Check the display driver.')
        if process.stdout.readline().strip() != 'ready':
            detail = process.stderr.read(320).strip()
            raise ValueError(detail or 'The VMware display driver declined the requested size.')
        return process, driver_mode(output, size)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        end_driver_preview(process, False)
        try:
            driver_mode(output, old)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        raise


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
                apply(name, chosen, monitor)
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
        output = change['output']
        current = None
        try:
            current = query().get(output)
            unchanged = current and active(current) == change['new']
        finally:
            end_driver_preview(change['driver'], bool(keep and current and active(current) == change['new']))
        if not unchanged:
            return False
        if keep:
            # Driver-created sizes track the next real host geometry change.
            # Ordinary RandR modes explicitly kept by the user survive login.
            mode = None if change['follow_host'] else change['new']
            preference(output, set_value=True, mode=mode)
            last_hint[output] = current['preferred']
        elif change['driver']:
            driver_mode(output, change['old'][0])
        elif supported(current, change['old']):
            apply(output, change['old'], current)
        return True


def dispatch(method, args):
    global pending
    if method == 'primary':
        # A local Settings choice only. No mode changes or output disabling.
        with lock:
            name=args.get('output')
            if pending or not isinstance(name,str) or name not in query():
                raise ValueError('Finish the preview and choose a connected display.')
            check(['xrandr','--output',name,'--primary'])
            if not query().get(name,{}).get('primary'):
                raise ValueError('Could not switch the desktop display. Refresh displays.')
            return True
    if method == 'modes':
        monitors = query(probe=True)
        for name, monitor in monitors.items():
            monitor['suggested'] = []
            if eligible(monitors, name):
                monitor['suggested'] = [size for size in PRESETS
                                        if size not in monitor['sizes'] and fits(monitor, size)]
        return monitors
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
        monitors = query(probe=True)
        monitor = monitors.get(output)
        new = (size,rate)
        use_driver = bool(monitor and size in PRESETS and not rate and fits(monitor, size)
                          and eligible(monitors, output))
        if not monitor or not (use_driver or supported(monitor, new)):
            raise ValueError('This display mode is no longer available. Refresh display modes.')
        old = active(monitor)
        if not supported(monitor, old):
            raise ValueError('Xorg could not identify the active mode for a safe preview.')
        if old == new:
            # Clicking Apply on an unchanged low-resolution mode must not pin it.
            if args.get('followHost') is True:
                preference(output, set_value=True)
                last_hint[output] = monitor['preferred']
            return None
        token = secrets.token_urlsafe(16)
        timer = threading.Timer(TIMEOUT, finish, args=(token, False))
        timer.daemon = True
        driver = None
        if use_driver:
            driver, new = start_driver_preview(output, old[0], size)
        else:
            apply(output, new, monitor)
            actual = query().get(output)
            if not actual or active(actual) != new:
                if actual and supported(actual, old):
                    apply(output, old, actual)
                raise ValueError(f'Xorg did not switch {output} to {size} at the selected refresh rate.')
        pending = dict(token=token, output=output, old=old, new=new, timer=timer, driver=driver,
                       follow_host=bool(driver) or args.get('followHost') is True)
        timer.start()
        return {'token': token, 'seconds': TIMEOUT}
