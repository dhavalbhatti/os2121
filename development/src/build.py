from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import shutil,os,subprocess
os.chdir(Path(__file__).resolve().parents[1])
new='0.22.0-3'
old='0.21.4-1'
b=Path('build')
src=Path('src')
def patch(f,a,z,n=1):
    data=f.read_text()
    assert data.count(a)==n,(f,a)
    f.write_text(data.replace(a,z))
def prepare():
    if (Path('dist')/'live.json').exists() or any(Path('dist').glob('*/dists/*/InRelease')):
        raise RuntimeError('Start in a fresh unsigned workspace')
    for p in Path('base').glob('os2121-*'):
        dest=b/p.name
        if dest.exists():shutil.rmtree(dest)
        shutil.copytree(p,dest,symlinks=True)
        control=dest/'DEBIAN/control'
        raw=control.read_text()
        assert 'Version: '+old+'\n' in raw
        control.write_text(raw.replace(old,new))
    for f in sorted((src/'overlay').rglob('*')):
        if not f.is_file():continue
        dest=b/f.relative_to(src/'overlay')
        dest.parent.mkdir(parents=True,exist_ok=True)
        assert not dest.is_symlink(),dest
        shutil.copyfile(f,dest)
        dest.chmod(0o755)
    patch(b/'os2121-updates/usr/lib/os2121/apt-update','"0.21.4-1") and Path','"0.21.4-1","0.22.0-3") and Path',2)
    session=b/'os2121-platform/usr/bin/os2121-session'
    marker='# Watch the first desktop paint and keep the software recovery menu available.'
    hook="""# Optional test checks run as the signed-in user, with the session's lock state.
if [ "$vm" = vmware ] && [ -f "$HOME/.local/state/os2121-bridge/enabled-v2" ] && [ -x /usr/bin/os2121-bridge ]; then
    nice -n 15 /usr/bin/os2121-bridge serve </dev/null >/dev/null 2>&1 &
    bridge_pid=$!
fi
"""
    patch(session,marker,hook+marker)
    patch(session,'end_session() {','end_session() {\n    if [ -n "${bridge_pid:-}" ]; then kill "$bridge_pid" 2>/dev/null || true; fi')
    notes=b/'os2121-desktop/usr/share/doc/os2121-desktop/whats-new.txt'
    notes.write_text((src/'notes.txt').read_text()+notes.read_text())
def package(d):
    epoch=int(os.environ['SOURCE_DATE_EPOCH'])
    for f in [*d.rglob('*'),d]:os.utime(f,(epoch,epoch),follow_symlinks=False)
    out=Path('dist/pool/main')/f'{d.name}_{new}_all.deb'
    subprocess.run(['dpkg-deb','--root-owner-group','--threads-max=2','-Zxz','-z7','-b',str(d),str(out)],check=True)
if __name__=='__main__':
    os.environ['SOURCE_DATE_EPOCH']=Path('src/epoch').read_text().strip()
    prepare()
    Path('dist/pool/main').mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(package,b.glob('os2121-*')))
