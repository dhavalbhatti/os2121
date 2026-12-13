"""Per-login screen service in the Magnesium shell. No remote listener or frame cache."""
import json
import math
import os
import subprocess
import threading
import time
from common import PROVIDERS, states
from awareness import preference

HELPER = '/usr/lib/os2121/agents/window-share.py'
LABEL = {'chatgpt':'ChatGPT', 'claude':'Claude Code', 'gemini':'Antigravity'}
DURATION = 600


def unlocked():
    # light-locker switches away from the guest's graphical login. Refuse
    # inactive sessions as well as sessions explicitly marked locked by logind.
    if os.environ.get('XDG_SESSION_TYPE') != 'x11' or not os.environ.get('DISPLAY'):
        return False
    session = os.environ.get('XDG_SESSION_ID') or 'self'
    try:
        result = subprocess.run(['/usr/bin/loginctl','show-session',session,
                                 '-p','Active','-p','LockedHint'], capture_output=True,
                                text=True, timeout=3, check=True)
        values = result.stdout.splitlines()
        return 'Active=yes' in values and 'LockedHint=no' in values
    except (OSError, subprocess.SubprocessError):
        return False


def grab(provider, preview=False):
    try:
        proc = subprocess.run(['/usr/bin/python3','-I',HELPER,provider,'preview' if preview else 'automatic'],
                              capture_output=True, timeout=150 if preview else 12, check=True)
        if len(proc.stdout)>1_500_000:
            raise ValueError('Screen image too large.')
        result = json.loads(proc.stdout)
    except (OSError,subprocess.SubprocessError,json.JSONDecodeError):
        raise ValueError('Could not read the guest display. Try Preview display in Screen awareness.') from None
    if not result.get('ok'):
        raise ValueError(result.get('message','Screen capture stopped.'))
    return result


class ScreenService:
    """Authorization is bound to the selected workspace and lives only in memory."""
    def __init__(self):
        self.lock = threading.RLock()
        self.capture = threading.Lock()
        self.generation = 0
        self.reset()

    def reset(self):
        with self.lock:
            self.generation += 1
            self.provider = self.mode = ''
            self.until = 0
            self.frames = 0

    def status(self, provider):
        with self.lock:
            if self.until and time.clock_gettime(time.CLOCK_BOOTTIME) >= self.until:
                self.reset()
            if self.provider != provider:
                return dict(mode='',remaining=0,frames=0)
            return dict(mode=self.mode,remaining=max(0,math.ceil(self.until-time.clock_gettime(time.CLOCK_BOOTTIME))),
                        frames=self.frames,grant=self.generation)

    def check(self, con, provider):
        if provider not in PROVIDERS or states(con)['workspace'] != provider:
            raise ValueError('Choose the matching workspace first.')
        if not preference({'provider':provider}):
            self.reset()
            raise ValueError('Screen awareness is off.')
        if not unlocked():
            self.reset()
            raise ValueError('Unlock the active Magnesium desktop before sharing the display.')

    def control(self, con, action, params, ask):
        provider = params.get('provider')
        if provider not in PROVIDERS or provider != states(con)['workspace']:
            raise ValueError('Choose a workspace first.')
        if action == 'stop':
            self.reset()
            return self.status(provider)
        if action == 'status':
            if self.status(provider)['mode'] and (not unlocked() or not preference({'provider':provider})):
                self.reset()
            return self.status(provider)
        self.check(con, provider)
        if action == 'preview':
            with self.capture:
                self.check(con, provider)
                result = grab(provider, preview=True)
                return result['pixels']
        mode = params.get('mode')
        if action != 'arm' or mode not in ('smart','session'):
            raise ValueError('Choose a screen sharing mode.')
        with self.lock:
            current = self.status(provider)
            if current['mode'] == mode:
                return current
            generation = self.generation
        when = ('each message you send from the bottom bar' if mode == 'session'
                else 'bottom-bar questions about what is on screen')
        if not ask('confirm',f'Share the guest display with {LABEL[provider]} for 10 minutes?',
                   f'A fresh screenshot will accompany {when}. It can include private text, notifications and other visible windows. '
                   'Hide sensitive information first. No video is recorded. Use the eye to stop sharing at any time.'):
            raise ValueError('Screen sharing declined. No prompt sent.')
        self.check(con, provider)
        with self.lock:
            if generation != self.generation:
                raise ValueError('The sharing session changed. Ask again.')
            self.reset()
            self.mode, self.provider = mode, provider
            self.until = time.clock_gettime(time.CLOCK_BOOTTIME)+DURATION
            return self.status(provider)

    def verify(self, con, provider, grant, mode):
        self.check(con, provider)
        status = self.status(provider)
        if not status['mode'] or status['mode'] != mode or type(grant) is not int or status['grant'] != grant:
            raise ValueError('Screen sharing ended. Ask again to start a new session.')

    def frame(self, con, provider, grant, mode):
        if not self.capture.acquire(blocking=False):
            raise ValueError('Another display request is in progress.')
        try:
            self.verify(con, provider, grant, mode)
            shot = grab(provider)
            self.verify(con, provider, grant, mode)
            with self.lock:
                if self.generation != grant:
                    raise ValueError('Screen sharing stopped.')
                self.frames += 1
            return shot
        finally:
            self.capture.release()
