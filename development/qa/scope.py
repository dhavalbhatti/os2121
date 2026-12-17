"""Ensure the release is additive, including exact shell, motion and native artwork bytes."""
from pathlib import Path as P
import hashlib,os,stat
os.chdir(P(__file__).resolve().parents[1])
def tree(path):
    files={}
    for f in P(path).rglob('*'):
        ident=f.relative_to(path).as_posix()
        if f.is_symlink():content=os.readlink(f)
        elif f.is_file():content=hashlib.sha256(f.read_bytes()).hexdigest()
        else:content=None
        files[ident]=(f.lstat().st_mode,content)
    return files
old,new=tree('base'),tree('build')
bridge='os2121-agents/usr/bin/os2121-bridge'
assert new.keys()-old.keys()=={bridge} and not old.keys()-new.keys()
assert stat.S_IMODE(new[bridge][0])==0o755 and stat.S_ISREG(new[bridge][0])
assert all(new[k][0]==old[k][0] for k in old)
changed={p for p in old if old[p]!=new[p]}
ctrl={p for p in old if p.endswith('/DEBIAN/control')}
def before(p):return (P('base')/p).read_text()
def after(p):return (P('build')/p).read_text()
assert len(ctrl)==7
for f in ctrl:assert before(f).replace('0.21.4-1','0.22.0-3')==after(f)
patch='os2121-updates/usr/lib/os2121/apt-update'
assert before(patch).replace('"0.21.4-1") and Path','"0.21.4-1","0.22.0-3") and Path')==after(patch)
session='os2121-platform/usr/bin/os2121-session'
note='os2121-desktop/usr/share/doc/os2121-desktop/whats-new.txt'
assert after(note)==P('src/notes.txt').read_text()+before(note)
assert changed==ctrl|{patch,note,session},changed
s=after(session)
hook=s[s.index('# Optional test checks'):s.index('# Watch the first desktop')]
assert 'enabled-v2' in hook and hook.count('/usr/bin/os2121-bridge serve')==1
exit_line='    if [ -n "${bridge_pid:-}" ]; then kill "$bridge_pid" 2>/dev/null || true; fi\n'
assert s.replace(hook,'').replace(exit_line,'')==before(session)
print('PASS unchanged entries',len(old)-len(changed),'including all layout, animation, audio, authentication, AI policy, browser, graphics and application runtime assets.')
print('PASS one added executable, opt-in session hook, two updater compatibility items, release notes and seven package controls.')
