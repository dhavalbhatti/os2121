"""Persist the account-specific window-sharing switch used by the desktop and agent."""
import fcntl
import json
import os
from pathlib import Path
import tempfile

from common import PROVIDERS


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
        except (FileNotFoundError, UnicodeError, ValueError, AttributeError):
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
