"""Make a selective publication plan from a signed release kit. Never writes to the archive."""
import argparse,hashlib,json,os,subprocess as sp,tempfile,base64
from pathlib import Path as P
os.chdir(P(__file__).resolve().parents[1])
policy=json.loads(P('service/policy.json').read_bytes())
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--to',choices=policy['promotion_order'],action='append',required=True)
args=p.parse_args()
names=list(dict.fromkeys(args.to))
manifest=json.loads(P('manifest.json').read_text())
dist=P('dist')
def sha(data):return hashlib.sha256(data).hexdigest()
def require(condition):
    if not condition:raise SystemExit('Release validation failed. Stop before staging.')
def checked(path):
    data=(dist/path).read_bytes()
    require(manifest[path]==dict(sha=sha(data),size=len(data)))
    return data
version=json.loads((dist/'info.json').read_bytes())['version']
stage=set()
pointers={}
indexmap={}
for k in manifest:
    if k.startswith('pool/main/'):
        require(('_'+version+'_') in k)
        checked(k)
        stage.add(k)
require(bool(stage))
for suite in names:
    key=policy['suite_pointers'][suite]
    descriptor=checked(key)
    obj=json.loads(descriptor)
    require(obj['info']['suite']==suite and obj['info']['version']==version)
    blob='releases/'+sha(descriptor)+'.json'
    require(checked(blob)==descriptor)
    stage.add(blob)
    pointers[key]=blob
    for area in policy['signed_sections']:
        prefix=f'{area}/dists/{suite}/'
        signatures={k:base64.b64decode(obj['files'][prefix+k]['data'],validate=True) for k in ('Release','InRelease','Release.gpg')}
        for k,raw in signatures.items():require(raw==(dist/prefix/k).read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            output=P(tmp,'clear')
            verify=['sqv','--keyring','references/archive.gpg']
            fp=sp.check_output(verify+['--cleartext','--output',output,dist/prefix/'InRelease']).strip()
            require(fp==b'D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A' and output.read_bytes()==signatures['Release'])
            require(sp.check_output(verify+[dist/prefix/'Release.gpg',dist/prefix/'Release']).strip()==fp)
        lines=signatures['Release'].decode().splitlines()
        for line in ('Origin: OS2121','Suite: '+suite,'Codename: '+suite,'OS2121-Release: '+version):require(line in lines)
        expected={f'main/binary-{a}/Packages{ext}' for a in policy['targets'] for ext in ('','.gz')}
        for line in lines[lines.index('SHA256:')+1:]:
            digest,size,loc=line.split()
            require(loc in expected)
            expected.remove(loc)
            require(obj['files'][prefix+loc]==dict(index=digest))
            k='indexes/'+digest
            raw=checked(k)
            require(len(raw)==int(size) and sha(raw)==digest)
            stage.add(k)
            require(indexmap.setdefault((area,loc),digest)==digest)
            if area=='apt' and loc.endswith('/Packages'):
                releasefiles={}
                for block in raw.decode().strip().split('\n\n'):
                    fields=dict(l.split(': ',1) for l in block.splitlines() if ': ' in l and not l[0].isspace())
                    if fields.get('Version')==version:
                        releasefiles[fields['Filename']]=fields['SHA256']
                require(releasefiles=={k:v['sha'] for k,v in manifest.items() if k.startswith('pool/main/')})
        require(not expected)
    if suite=='stable':
        legacy=policy['legacy_stable_pointer']
        record=checked(legacy)
        old=json.loads(record)
        require(old['files']==obj['files'] and old['info']=={k:v for k,v in obj['info'].items() if k!='suite'})
        compatible='releases/'+sha(record)+'.json'
        require(checked(compatible)==record)
        stage.add(compatible)
        pointers[legacy]=compatible
print(json.dumps(dict(version=version,requested=names,stage={k:manifest[k] for k in sorted(stage)},activate=pointers),indent=2))
