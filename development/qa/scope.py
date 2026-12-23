from pathlib import Path as P
import ast,hashlib,subprocess as sp,os,tempfile,runpy,json
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def tree(d):
 return {str(p.relative_to(d)):(p.lstat().st_mode,os.readlink(p) if p.is_symlink() else H(p) if p.is_file() else None) for p in d.rglob('*')}
os.chdir(P(__file__).resolve().parents[1]);a=P('base');b=P('build');before=tree(a);after=tree(b)
assert before.keys()==after.keys() and all(before[k][0]==after[k][0] for k in before)
changes={k for k in before if before[k]!=after[k]}
controls={k for k in changes if k.endswith('/DEBIAN/control')}
assert len(controls)==7
v='os2121-shell/usr/share/os2121/shell/voice.js'
g='os2121-agents/usr/bin/os2121-bridge'
u='os2121-updates/usr/lib/os2121/apt-update'
assert changes==controls|{v,g,u,v.replace('/voice.js','/quick-voice.js'),v.replace('/voice.js','/recovery-voice.js'),v.replace('/voice.js','/recovery-quick-voice.js')}
assert H(b/v.replace('/voice.js','/quick-voice.js'))=='91b7fb4b71dab23f49446e5a6282b34398621aa0f37852e95106b3b04a54789f'
for k in controls|{g}:assert (a/k).read_bytes().replace(b'0.22.0-3',b'0.22.4-1')==(b/k).read_bytes()
assert (a/u).read_text().replace('"0.22.0-3") and Path','"0.22.0-3","0.22.4-1") and Path')==(b/u).read_text()
assert H(b/v.replace('/voice.js','/voice.js'))=='57bf2e8de65523639eb6de4c96cd97f1d1039eb4efae176de2f64f5214adbca1'
assert H(b/v.replace('/voice.js','/recovery-voice.js'))=='fd53e12eac9c351c30153667d16370422276e4922ff0d1b3e6934ab61433cc14'
assert H(b/v.replace('/voice.js','/recovery-quick-voice.js'))=='717b6dc66bd989f0a989a94aded0cb10d86eb42e53be3bfa338a9cb696c28d75'
pins=next(ast.literal_eval(x.value) for x in ast.parse((b/g).read_text()).body if isinstance(x,ast.Assign) and getattr(x.targets[0],'id','')=='PINS')
for k,h in pins.items():
 files=list(b.glob('*'+k));assert files and all(H(f)==h for f in files)
print('Identical modes, links, paths and',len(before)-13,'unchanged entries,',len(pins),'bridge integrity pins. Only voice and version bookkeeping differ.')
