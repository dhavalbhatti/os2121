"""Confirm that the packages contain exactly the validated files."""
import os,sys,tempfile,json,subprocess,hashlib
from pathlib import Path as P
os.chdir(P(__file__).resolve().parents[1])
def check(cmd):subprocess.run(cmd,check=True)
for f in P('src/overlay').rglob('*'):
    if not f.is_file():continue
    target=P('build')/f.relative_to('src/overlay')
    assert target.read_bytes()==f.read_bytes()
    if f.suffix=='.js':check(['node','--check',str(target)])
for f in P('build').rglob('*.py'):compile(f.read_bytes(),str(f),'exec')
print('PASS Python syntax, changed JS syntax and overlay identity')
with tempfile.TemporaryDirectory() as t:
    pkgs=list(P('dist/pool/main').glob('*.deb'))
    assert len(pkgs)==7
    for pkg in pkgs:
        name=pkg.name.split('_')[0]
        check(['dpkg-deb','-R',str(pkg),t+'/'+name])
        check(['diff','--no-dereference','-qr', 'build/'+name,t+'/'+name])
        base=P('base')/name
        for f in base.rglob('*'):
            if f.is_file():
                g=P(t)/f.relative_to('base')
                assert g.stat().st_mode&0o777==f.stat().st_mode&0o777,g
        for f in (P(t)/name/'DEBIAN').iterdir():
            if f.name in ('postinst','preinst','prerm','postrm') and f.read_bytes().startswith(b'#!/bin/sh'):check(['dash','-n',str(f)])
print('PASS seven extracted payloads and controls, modes preserved')
