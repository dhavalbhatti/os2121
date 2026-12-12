"""Account-specific window awareness and user-initiated screenshot handoff."""
import base64
from concurrent.futures import Future
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from common import PROVIDERS

_picker = threading.Lock()


def preference(params):
    provider = params.get('provider')
    if provider not in PROVIDERS:
        raise ValueError('Choose an AI workspace first.')
    directory = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'os2121'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / 'window-awareness.json'
    with (directory / '.awareness-lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            stored = json.loads(path.read_text()).get('providers', {})
            if not isinstance(stored, dict):
                stored = {}
        except FileNotFoundError:
            stored = dict.fromkeys(PROVIDERS, True)
        except (UnicodeError, ValueError, AttributeError):
            stored = {}
        providers = {key: stored.get(key) is True for key in PROVIDERS}
        if 'enabled' in params:
            if type(params['enabled']) is not bool:
                raise ValueError('Window sharing must be on or off.')
            providers[provider] = params['enabled']
            with tempfile.NamedTemporaryFile(dir=directory, mode='w', delete=False) as out:
                try:
                    json.dump({'providers': providers}, out)
                    out.flush()
                    os.fsync(out.fileno())
                except BaseException:
                    os.unlink(out.name)
                    raise
            try:
                os.replace(out.name, path)
            finally:
                Path(out.name).unlink(missing_ok=True)
        return providers[provider]


def screenshot(action, params, workspace):
    if set(params) != {'provider'} or params['provider'] != workspace or workspace not in PROVIDERS:
        raise ValueError('Select the current workspace to capture a screenshot.')
    if not preference({'provider': workspace}):
        raise ValueError('Enable screen awareness for this workspace first.')
    if not _picker.acquire(blocking=False):
        raise ValueError('Finish the open screenshot dialog first.')
    try:
        mode = {'screen.copy': 'copy', 'screen.save': 'save'}[action]
        process = subprocess.run(['/usr/bin/python3', '-I', '/usr/lib/os2121/agents/window-share.py', workspace, mode],
                                 capture_output=True, timeout=300)
        if process.returncode or len(process.stdout) > 8_000_000:
            raise ValueError('The screenshot picker could not finish.')
        result = json.loads(process.stdout)
        if result.get('cancelled'):
            return False
        if not result.get('ok'):
            raise ValueError(result.get('message', 'The screenshot could not be captured.'))
        if mode == 'save':
            return True
        data = base64.b64decode(result['jpeg'], validate=True)
        # Magnesium owns the clipboard for the session. A short-lived capture
        # process would lose the X11 selection as soon as its dialog closed.
        from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
        finished = Future()
        def publish():
            try:
                if not preference({'provider': workspace}):
                    finished.set_result(False)
                    return False
                loader = GdkPixbuf.PixbufLoader.new_with_type('jpeg')
                loader.write(data)
                loader.close()
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(loader.get_pixbuf())
                finished.set_result(True)
            except Exception as exc:
                finished.set_exception(exc)
            return False
        GLib.idle_add(publish)
        return finished.result()
    except subprocess.TimeoutExpired:
        raise ValueError('The screenshot request expired. Open it again to capture a new image.') from None
    finally:
        _picker.release()
