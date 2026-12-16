"""Verify signatures and signed file hashes and create an immutable descriptor for this release."""
import os,hashlib,base64,json,subprocess as sp,tempfile,gzip,re
from pathlib import Path as P
os.chdir(P(__file__).resolve().parents[1])
D=P('dist')
fp='D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A'
sha=lambda b:hashlib.sha256(b).hexdigest()
info=json.loads((D/'info.json').read_bytes())
version=info['version']
assert version=='0.21.4-1'

def save(info,files,pointer):
    blob=json.dumps({'info':info,'files':files},sort_keys=True,separators=(',',':')).encode()
    loc=D/'releases'/(sha(blob)+'.json')
    for f in (loc,D/pointer):
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(blob)
    print('Release SHA-256',pointer,sha(blob))
for suite in ['alpha','beta']:
    files={}
    for c in ['apps','agents','apt']:
        base=c+'/dists/'+suite+'/'
        path=D/base
        raw=(path/'Release').read_bytes()
        assert all((line+'\n').encode() in raw for line in ['Suite: '+suite,'Codename: '+suite,'OS2121-Release: '+version])
        with tempfile.TemporaryDirectory() as tmp:
            plain=P(tmp,'Release')
            verify=['sqv','--keyring','references/archive.gpg']
            assert sp.check_output(verify+['--cleartext','--output',plain,path/'InRelease']).decode().strip()==fp
            assert plain.read_bytes()==raw
            assert sp.check_output(verify+[path/'Release.gpg',path/'Release']).decode().strip()==fp
        for name in ['Release','Release.gpg','InRelease']:
            files[base+name]={'data':base64.b64encode((path/name).read_bytes()).decode()}
        count=0
        for line in raw.decode().split('SHA256:\n')[1].splitlines():
            digest,size,name=line.split()
            data=(path/name).read_bytes()
            assert sha(data)==digest and int(size)==len(data)
            assert (D/'indexes'/digest).read_bytes()==data
            files[base+name]={'index':digest}
            if name.endswith('.gz'):
                assert gzip.decompress(data)==(path/name.removesuffix('.gz')).read_bytes()
            else:
                found=[]
                for block in data.decode().strip().split('\n\n'):
                    fields=dict(s.split(': ',1) for s in block.splitlines() if ': ' in s and s[0]!=' ')
                    if fields['Version']!=version:continue
                    assert re.fullmatch(r'pool/main/os2121-[a-z]+_0\.21\.4-1_all\.deb',fields['Filename'])
                    pkg=(D/fields['Filename']).read_bytes()
                    assert sha(pkg)==fields['SHA256'] and len(pkg)==int(fields['Size'])
                    found.append(fields['Package'])
                assert len(set(found))==len(found)=={'apps':6,'agents':1,'apt':7}[c]
            count+=1
        assert count==4
        print('Verified',c,'inline + detached',fp,'and all indexes and package hashes')
    assert len(files)==21

    save({**info,'suite':suite},files,'channels/v1/'+suite+'.json')

selected={v['index'] for v in files.values() if 'index' in v}
assert len(selected)==6
obj={str(f.relative_to(D)):{'sha':sha(f.read_bytes()),'size':f.stat().st_size} for pattern in ('pool/main/*.deb','indexes/*','releases/*.json','channels/v1/*.json') for f in D.glob(pattern) if pattern!='indexes/*' or f.name in selected}
assert len(obj)==17
P('manifest.json').write_text(json.dumps(obj,indent=2))
