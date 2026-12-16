"""Fetch only pinned inputs missing from a clean OS2121 source checkout. No install."""
from pathlib import Path as P
import subprocess as sp, hashlib, os, json, re, tempfile, base64
from concurrent.futures import ThreadPoolExecutor
os.chdir(P(__file__).resolve().parents[1])
root=P('references')
origin='https://os2121-channels.os2121official.workers.dev/'
digest=lambda x:hashlib.sha256(x).hexdigest()
if not __debug__:raise RuntimeError('No optimized mode')
def fetch(name,url,sha):
    dest=root/name
    dest.parent.mkdir(exist_ok=True,parents=True)
    if dest.is_file():data=dest.read_bytes()
    else:data=sp.check_output(['curl','--fail','--silent','--show-error','--retry','2','--max-time','80',origin+url])
    if digest(data)!=sha:raise ValueError('Unexpected digest for '+name)
    if not dest.exists():dest.write_bytes(data)
    return data
source=(root/'previous-live.json').read_bytes()
assert digest(source)=='bcb1c45de5b3075e596fd3a46ebcca194bf536eae05fbe5296f4e91840992f4c'
data=json.loads(source)['files']
key=root/'archive.gpg'
assert digest(key.read_bytes())=='2ef83804d7f49bc7d0a773c2414e6c468ef588f44b352e25c220bbfced29241d'
for section in ('apt','agents','apps'):
    prefix=section+'/dists/stable/'
    with tempfile.TemporaryDirectory() as t:
        inp=P(t)/'InRelease'
        inp.write_bytes(base64.b64decode(data[prefix+'InRelease']['data']))
        assert sp.check_output(['sqv','--keyring',key,'--output',P(t)/'release','--cleartext',inp]).strip()==b'D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A'
        sha=data[prefix+'main/binary-arm64/Packages']['index']
        assert any(x.split()[0]==sha for x in (P(t)/'release').read_text().splitlines() if x.endswith(' main/binary-arm64/Packages'))
        fetch(('' if section=='apps' else section+'/')+'Packages',prefix+'main/binary-arm64/by-hash/SHA256/'+sha,sha)
packages=[]
for block in (root/'apt/Packages').read_text().strip().split('\n\n'):
    m=dict(l.split(': ',1) for l in block.splitlines() if ': ' in l and not l.startswith(' '))
    if m.get('Version')!='0.21.3-1':continue
    name=m['Package']
    assert re.fullmatch(r'os2121-[a-z]+',name) and m['Filename']=='pool/main/'+name+'_0.21.3-1_all.deb'
    packages.append((name+'.deb','apt/'+m['Filename'],m['SHA256']))
assert len(packages)==len(set(i[0] for i in packages))==7
with ThreadPoolExecutor(3) as pool:list(pool.map(lambda x:fetch(*x),packages))
sp.run(['python3','-B','src/base.py'],check=True)
