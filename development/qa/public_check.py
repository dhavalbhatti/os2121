"""Read-only delivery checks against the archived reference bytes. No package installation."""
from pathlib import Path as P
import json,hashlib,sys,os,subprocess as sp,time,datetime as dt,concurrent.futures as cf,base64
os.chdir(P(__file__).resolve().parents[1])
D=P('dist')
target=sys.argv[1]
assert target in ('stage','alpha','both')
sha=lambda b:hashlib.sha256(b).hexdigest()
host='https://os2121-channels.os2121official.workers.dev/'
tasks={}
def add(name,value):
    tasks[host+name]=value
old=json.loads(P('references/previous-live.json').read_text())
info=json.loads((D/'info.json').read_text())
if target=='stage':
    for f in (D/'pool/main').glob('*.deb'):add('apt/'+f.relative_to(D).as_posix(),f.read_bytes())
    for f in (D/'indexes').iterdir():add('apt/dists/alpha/main/binary-arm64/by-hash/SHA256/'+f.name,f.read_bytes())
else:
    for suite in ['alpha','beta','stable']:
        current=suite=='alpha' or (suite=='beta' and target=='both')
        add('releases/'+suite+'.json',{**(info if current else old['info']),'suite':suite})
        for part in ('apt','apps','agents'):
            prefix=f'{part}/dists/{suite}/'
            raw=(D/prefix/'InRelease').read_bytes() if current else (P('references')/('' if part=='apps' else part)/'InRelease').read_bytes()
            if not current and suite=='beta':raw=base64.b64decode(json.loads(P('references/parent-beta.json').read_text())['files'][prefix+'InRelease']['data'])
            add(prefix+'InRelease',raw)
            if current:
                for arch in ['arm64','amd64']:
                    loc=prefix+f'main/binary-{arch}/Packages.gz'
                    add(loc,(D/loc).read_bytes())
    for name in ['updates.os2121.com','os2121-updates.pages.dev']:
        tasks['https://'+name+'/releases/current.json']=old['info']
        for group in ['apt','apps','agents']:
            path=group+'/dists/stable/InRelease'
            tasks['https://'+name+'/'+path]=base64.b64decode(old['files'][path]['data'])
def verify(url):
    expected=tasks[url]
    for n in range(3):
        if n:time.sleep(2)
        r=sp.run(['curl','-fsS','--max-time','45','--connect-timeout','8','-H','Cache-Control: no-cache',url],capture_output=True)
        try:ok=r.returncode==0 and (json.loads(r.stdout)==expected if type(expected)==dict else r.stdout==expected)
        except ValueError:ok=False
        if ok:break
    return dict(url=url,ok=ok,bytes=len(r.stdout),sha256=sha(r.stdout),at=dt.datetime.now(dt.timezone.utc).isoformat(),err=r.stderr.decode(errors='replace')[:96])
with cf.ThreadPoolExecutor(6) as pool: result=list(pool.map(verify,tasks))
P('reports/public-'+target+'.json').write_text(json.dumps(result,indent=2))
print(target,sum(x['ok'] for x in result),'of',len(result))
for x in result:
    if not x['ok']:print(x['url'],x['bytes'],x['err'])
assert all(x['ok'] for x in result)
