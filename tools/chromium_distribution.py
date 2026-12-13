"""Optional Linux CRX packaging. Never generate a replacement identity."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def pack(staged,key):
    source=staged/'usr/share/os2121/tab'
    manifest=json.loads((source/'manifest.json').read_text())
    public=base64.b64decode(manifest['key'],validate=True)
    expected=hashlib.sha256(public).hexdigest()[:32].translate(str.maketrans('0123456789abcdef','abcdefghijklmnop'))
    if key.is_relative_to(staged) or key.is_relative_to(Path(__file__).resolve().parents[1]):
        raise SystemExit('Keep the original extension key outside the source and package trees.')
    if key.stat().st_mode&0o077:
        raise SystemExit('The original extension key must be private to its owner.')
    actual=subprocess.check_output(['openssl','pkey','-in',str(key),'-pubout','-outform','DER'],stdin=subprocess.DEVNULL)
    if actual!=public:
        raise SystemExit('Refusing to replace the OS2121 extension identity.')
    with tempfile.TemporaryDirectory(prefix='os2121-crx-') as work:
        temp=Path(work)
        shutil.copytree(source,temp/'tab')
        subprocess.run(['chromium','--no-first-run','--headless','--user-data-dir='+str(temp/'profile'),
                        '--pack-extension='+str(temp/'tab'),'--pack-extension-key='+str(key)],
                       env={**os.environ,'XDG_SESSION_DESKTOP':''},check=True,timeout=60)
        crx=temp/'tab.crx'
        if crx.read_bytes()[:8]!=b'Cr24\x03\0\0\0':
            raise SystemExit('Expected Chromium CRX3 output.')
        dest=staged/'usr/share/os2121/browser.crx'
        shutil.copyfile(crx,dest)
        dest.chmod(0o644)
    lookup=staged/'usr/share/chromium/extensions'
    lookup.mkdir(parents=True,exist_ok=True)
    registration=lookup/(expected+'.json')
    registration.write_text(json.dumps(dict(external_crx='/usr/share/os2121/browser.crx',external_version=manifest['version']))+'\n')
    registration.chmod(0o644)
    (staged/'etc/chromium.d/os2121-tab').unlink()
    shutil.rmtree(source)
