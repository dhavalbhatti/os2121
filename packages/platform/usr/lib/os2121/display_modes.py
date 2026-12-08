"""Offer only connected XRandR modes. Restore the original if a change is not confirmed."""
import re
import secrets
import threading
from common import check

lock = threading.RLock()
pending = None
TIMEOUT = 15


def outputs(text):
    result = {}
    target = None
    for line in text.splitlines():
        if line and not line.startswith(' '):
            header = re.match(r'^(\S+) connected(?: primary)? (\d+x\d+)[+-]\d+[+-]\d+', line)
            target = None
            if header:
                target = {'size': header[2], 'rate': '', 'sizes': {}}
                result[header[1]] = target
        elif target is not None:
            mode = re.match(r'^\s+(\d+x\d+)\s+(.+)', line)
            if not mode:
                continue
            rates = []
            for token in mode[2].split():
                hz = token.rstrip('*+')
                if re.fullmatch(r'\d+(?:\.\d+)?', hz):
                    rates.append(hz)
                    if '*' in token:
                        target['rate'] = hz
            if rates:
                target['sizes'][mode[1]] = rates
    return result


def query():
    return outputs(check(['xrandr', '--current']))


def apply(output, size, rate):
    check(['xrandr', '--output', output, '--mode', size, '--rate', rate])


def finish(token, keep):
    global pending
    with lock:
        if pending is None or token != pending['token']:
            return False
        change = pending
        pending = None
        change['timer'].cancel()
        if not keep:
            current = query().get(change['output'])
            # A host resize or a disconnected monitor supersedes this preview.
            if current and (current['size'], current['rate']) == change['new']:
                apply(change['output'], *change['old'])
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
        if not monitor or rate not in monitor['sizes'].get(size, ()):
            raise ValueError('This display mode is no longer available.')
        old = (monitor['size'], monitor['rate'])
        if old[1] not in monitor['sizes'].get(old[0], ()):
            raise ValueError('The active display mode could not be identified.')
        if old == (size, rate):
            return None
        token = secrets.token_urlsafe(16)
        timer = threading.Timer(TIMEOUT, finish, args=(token, False))
        timer.daemon = True
        apply(output, size, rate)
        pending = dict(token=token, output=output, old=old, new=(size, rate), timer=timer)
        timer.start()
        return {'token': token, 'seconds': TIMEOUT}
