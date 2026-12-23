"""Recreate the unsigned OS2121 integration from a verified parent and Benchmark input."""
from pathlib import Path as P
import sys,os,hashlib,subprocess,shutil,zipfile,json
if not __debug__:raise RuntimeError('Python checks must be enabled')
parent,setup=map(lambda f:P(f).resolve(),sys.argv[1:])
inputs=json.loads(P('src/inputs.json').read_text())
epoch=int(P('src/epoch').read_text())
os.environ['SOURCE_DATE_EPOCH']=str(epoch)
def run(*args):subprocess.run(args,check=True)
def verified(n):
 p=setup if n=='setup' else parent/n
 assert hashlib.sha256(p.read_bytes()).hexdigest()==inputs[n],n
 return p
assert not P('dist').exists()
P('build').mkdir()
for area in ['apt','apps','agents']:
 d=P('references')/('' if area=='apps' else area)
 d.mkdir(parents=True,exist_ok=True)
 prefix=area+'/dists/alpha/'
 src=verified(prefix+'InRelease')
 run('sqv','--keyring','references/archive.gpg','--cleartext',src,'--output',d/'verified-0.22.4-1')
 packages=verified(prefix+'main/binary-amd64/Packages')
 assert hashlib.sha256(packages.read_bytes()).hexdigest() in (d/'verified-0.22.4-1').read_text()
 for dest,p in [('InRelease',src),('Packages',packages)]:
  assert not (d/dest).is_symlink()
  shutil.copyfile(p,d/dest)
for n in inputs:
 if n.endswith('.deb'):
  assert inputs[n] in P('references/apt/Packages').read_text()
  run('dpkg-deb','-R',verified(n),P('build')/P(n).name.split('_')[0])
run('patch','-p1','-d','build','--fuzz=0','--batch','-i',P('src/o21.patch').resolve())
shutil.copytree('src/o21','build',dirs_exist_ok=True)
usr=P('build/os2121-platform/usr')
for name in ('os2121-o21','os2121-benchmark'):(usr/'bin'/name).chmod(0o755)
shutil.copyfile(verified('setup'),usr/'lib/os2121/o21/OS2121-Benchmark-Setup.pyz')
out=usr/'share/os2121/packages/OS2121-Benchmark.o21'
out.parent.mkdir(parents=True,exist_ok=True)
out.write_bytes(zipfile.ZipFile(setup).read(out.name))
assert hashlib.sha256(out.read_bytes()).hexdigest()=='07f381be3e2fba0e6b034fba38c961d2a526bef0f2bedc3a0ea40adfacafaaba'
pool=P('dist/pool/main')
pool.mkdir(parents=True)
version=P('VERSION').read_text().strip()
for root in sorted(P('build').iterdir()):
 for p in [*root.rglob('*'),root]:os.utime(p,(epoch,epoch),follow_symlinks=False)
 run('dpkg-deb','--root-owner-group','--threads-max=2','-Zxz','-z7','-b',root,pool/(root.name+'_'+version+'_all.deb'))
run(sys.executable,'-IB','src/index.py')
