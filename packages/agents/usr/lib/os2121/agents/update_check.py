"""Unprivileged read-only check. Installation remains in System Updates."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import Request,urlopen

KEY='/usr/share/keyrings/os2121-archive-keyring.gpg'


def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'OS2121-Magnesium/0.4.6','Cache-Control':'no-cache'}),timeout=12) as response:
        data=response.read(2000001)
        if response.geturl()!=url or len(data)>2000000:
            raise ValueError('Unexpected catalog response.')
        return data


def candidate(base,arch):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'InRelease'
        path.write_bytes(fetch(base+'InRelease'))
        meta=Path(tmp)/'verified'
        subprocess.run(['/usr/bin/sqv','--keyring',KEY,'--cleartext','--output',str(meta),str(path)],
                       timeout=8,capture_output=True,check=True)
        member='main/binary-'+arch+'/Packages'
        match=re.search(r'^ +([a-f0-9]{64}) +(\d+) +'+re.escape(member)+'$',meta.read_text(),re.M)
        if not match: raise ValueError('No signed architecture entry.')
        data=fetch(base+member)
        if hashlib.sha256(data).hexdigest()!=match[1] or len(data)!=int(match[2]):
            raise ValueError('Index verification failed.')
        versions=re.findall(r'^Package: os2121-desktop\nVersion: ([0-9.-]+)$',data.decode(),re.M)
        if not versions: raise ValueError('No desktop entry.')
        return max(versions,key=lambda v:tuple(int(i) for i in re.split('[.-]',v)))


def check():
    arch=subprocess.check_output(['/usr/bin/dpkg','--print-architecture'],text=True,timeout=5).strip()
    if arch not in ('amd64','arm64'): raise ValueError('Architecture unavailable.')
    installed=subprocess.check_output(['/usr/bin/dpkg-query','-W','-f=$'+'{Version}','os2121-desktop'],text=True,timeout=5).strip()
    for origin in ('https://updates.os2121.com/','https://os2121-updates.pages.dev/'):
        try: version=candidate(origin+'apps/dists/stable/',arch)
        except (OSError,ValueError,subprocess.SubprocessError): continue
        return f'Installed {installed}. Latest signed desktop catalog lists {version}. Open System Updates for package checks and installation.'
    raise ValueError('Could not verify the signed catalog. Open System Updates.')
