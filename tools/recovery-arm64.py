"""Entry point for the offline ARM64 ZIP. Run as the logged-in desktop user."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile

KEYRING = '/usr/share/keyrings/os2121-archive-keyring.gpg'
PACKAGES = {
    'os2121-updates', 'os2121-desktop', 'os2121-agents', 'os2121-platform', 'os2121-shell',
    'python3-cryptography', 'python3-cffi-backend', 'python3-jwt', 'python3-bcrypt',
}
OPTIONS = ['-o', 'Dir::Etc::sourcelist=-', '-o', 'Dir::Etc::sourceparts=-',
           '-o', 'DPkg::Lock::Timeout=30', '--no-remove', '--no-install-recommends']


def extract(bundle, folder, keyring):
    with zipfile.ZipFile(bundle) as z:
        manifest = folder/'SHA256SUMS'
        signature = folder/'SHA256SUMS.asc'
        for file in (manifest, signature):
            file.write_bytes(z.read(file.name))
        subprocess.run(['/usr/bin/sqv','--keyring',keyring,'--signature-file',str(signature),str(manifest)],
                       check=True, stdout=subprocess.DEVNULL)
        packages = {}
        for line in manifest.read_text('ascii').splitlines():
            digest, name = line.split('  ')
            if not re.fullmatch(r'[a-f0-9]{64}',digest) or not re.fullmatch(r'[a-zA-Z0-9_+.~-]+',name):
                raise ValueError('Invalid manifest')
            content = z.read(name)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError('Incorrect checksum for '+name)
            if name == '__main__.py':
                continue
            package, version, arch = name.split('_')
            if package not in PACKAGES or package in packages or arch not in ('arm64.deb','all.deb'):
                raise ValueError('Unexpected package')
            path = folder/name
            path.write_bytes(content)
            packages[package] = (version, str(path))
        if set(packages) != PACKAGES:
            raise ValueError('Incomplete update')
        return packages


def installed(name):
    data = subprocess.run(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Version}',name],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,text=True)
    return data.stdout[10:] if data.stdout.startswith('installed ') else ''


def pending(packages):
    if not installed('os2121-desktop'):
        raise ValueError('Run this in the installed OS2121 desktop.')
    keep = []
    for name,(version,path) in packages.items():
        current = installed(name)
        if current and subprocess.run(['/usr/bin/dpkg','--compare-versions',current,'ge',version]).returncode == 0:
            continue
        keep.append(path)
    return keep


def main():
    arch = subprocess.check_output(['/usr/bin/dpkg','--print-architecture'],text=True).strip()
    if arch != 'arm64' or os.geteuid()==0:
        raise ValueError('Run as the normal user inside the ARM64 guest.')
    if len(sys.argv) != 1:
        raise ValueError('This update accepts no arguments.')
    with tempfile.TemporaryDirectory(prefix='os2121-repair-',dir='/tmp') as temp:
        print('Verifying OS2121 Magnesium 0.3.0-2 against your installed archive key…',flush=True)
        packages = extract(sys.argv[0],Path(temp),KEYRING)
        files = pending(packages)
        if files:
            args = ['/usr/bin/apt-get',*OPTIONS,'install',*files]
            subprocess.run([args[0],'--simulate',*args[1:]],check=True)
            print('Approve the offline update in the system password dialog.',flush=True)
            subprocess.run(['/usr/bin/pkexec',args[0],'-y',*args[1:]],check=True)
            if pending(packages):
                raise ValueError('The installation did not finish. Review the package messages above.')
        print('OS2121 Magnesium 0.3.0-2 is installed. Save your work and restart the guest.')


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        sys.exit('Update stopped. '+str(error))
