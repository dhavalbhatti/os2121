from pathlib import Path as P
import os,sys,subprocess as sp,hashlib,shutil,json,base64
os.chdir(P(__file__).resolve().parents[1])
source=P('references')
live=(source/'previous-live.json').read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(live)=='a814865f9c6513fa97d68f8ffc386fd3134d60b384ab9ef179143de6b99f6b47'
details=json.loads(live)
assert details['info']['version']=='0.22.0-3'
for c in ('apps','apt','agents'):
 d=P('references')/('' if c=='apps' else c)
 d.mkdir(exist_ok=True)
 label=c+'/dists/alpha/'
 signed=d/'InRelease'
 signed.write_bytes(base64.b64decode(details['files'][label+'InRelease']['data']))
 verified=d/'checked'
 verified.unlink(missing_ok=True)
 assert sp.check_output(['sqv','--keyring','references/archive.gpg','--cleartext','--output',str(verified),str(signed)]).strip()==b'D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A'
 k='main/binary-arm64/Packages'
 digest=next(line.split()[0] for line in verified.read_text().splitlines() if line.endswith(' '+k))
 data=(d/'Packages').read_bytes()
 assert sha(data)==digest==details['files'][label+k]['index']
 (d/'Packages').write_bytes(data)
 print('Verified original',c,len(data))
P("base").mkdir(exist_ok=True)
count=0
for item in P('references/apt/Packages').read_text().strip().split('\n\n'):
 meta=dict(row.split(': ',1) for row in item.splitlines() if ': ' in row and not row.startswith(' '))
 if meta['Version']!='0.22.0-3':continue
 raw=(source/(meta['Package']+'.deb')).read_bytes()
 assert sha(raw)==meta['SHA256'] and len(raw)==int(meta['Size'])
 name=meta['Package']
 f=P('references',name+'.deb')
 assert not (P('base')/name).exists(), 'Extract in a fresh build directory'
 sp.run(['dpkg-deb','-R',str(f),'base/'+name],check=True)
 count+=1
assert count==7
print('Verified and extracted',count,'signed-index packages')
