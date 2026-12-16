from pathlib import Path
import os,subprocess as sp,hashlib,datetime as dt,email.utils,gzip,json
os.chdir(Path(__file__).resolve().parents[1])
D=Path('dist')
def sha(d):return hashlib.sha256(d).hexdigest()
stamp=dt.datetime.fromtimestamp(int(Path('src/epoch').read_text()),dt.timezone.utc)
v='0.21.4-1'
info={'version':v,'issued':{}}
(D/'indexes').mkdir(exist_ok=True)
new=sp.check_output(['dpkg-scanpackages','-m','pool/main','/dev/null'],cwd=D).decode().strip().split('\n\n')
assert len(new)==7
for c in ['apps','agents','apt']:
 info['issued'][c]=stamp.isoformat()
 orig=Path('references')/('' if c=='apps' else c)
 old=(orig/'Packages').read_text()
 assert 'Version: '+v not in old
 lines=[l for l in (orig/'InRelease').read_text().splitlines() if not l.startswith('OS2121-Release:')]
 prefix='\n'.join('Date: '+email.utils.format_datetime(stamp,usegmt=True) if l.startswith('Date:') else l for l in lines[3:lines.index('SHA256:')+1])+'\n'
 blocks=old.strip().split('\n\n')
 blocks+=[p for p in new if c=='apt' or (p.split()[1]=='os2121-agents')==(c=='agents')]
 packages=('\n\n'.join(sorted(blocks,key=lambda p:p.splitlines()[:2]))+'\n\n').encode()
 assert all(k in packages.decode() for k in old.strip().split('\n\n'))
 assert packages.count(b'Version: 0.21.4-1')==dict(apps=6,agents=1,apt=7)[c]
 r=D/c/'dists/alpha';s=prefix
 for arch in ['amd64','arm64']:
    folder=r/f'main/binary-{arch}'
    folder.mkdir(parents=True,exist_ok=True)
    for name,data in [('Packages',packages),('Packages.gz',gzip.compress(packages,mtime=0))]:
        (folder/name).write_bytes(data)
        (D/'indexes'/sha(data)).write_bytes(data)
        s+=f' {sha(data)} {len(data):16} main/binary-{arch}/{name}\n'
 for suite in ('alpha','beta'):
    target=r.parent/suite
    if suite!='alpha':
        import shutil
        shutil.copytree(r/'main',target/'main',dirs_exist_ok=True)
    meta=s.replace('Suite: stable','Suite: '+suite).replace('Codename: stable','Codename: '+suite)
    meta=meta.replace('SHA256:',f'OS2121-Release: {v}\nSHA256:')
    assert meta.count('OS2121-Release:')==1
    assert meta.count('OS2121-Release: '+v+'\nSHA256:\n') == 1
    assert meta.count('Suite: '+suite+'\n')==meta.count('Codename: '+suite+'\n')==1
    (target/'Release').write_text(meta)
 print(c,len(blocks),len(packages))
(D/'info.json').write_text(json.dumps(info,sort_keys=True,separators=(',',':')))
