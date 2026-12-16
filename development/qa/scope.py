"""Ensure no unrelated runtime changes are included."""
import hashlib,os
from pathlib import Path as P
os.chdir(P(__file__).resolve().parents[1])
def tree(folder):
    return {p.relative_to(folder).as_posix():(p.stat().st_mode,hashlib.sha256(p.read_bytes()).hexdigest()) for p in P(folder).rglob('*') if p.is_file()}
old,new=tree('base'),tree('build')
assert old.keys()==new.keys()
assert all(new[k][0]==old[k][0] for k in old)
changed={p for p in new if old[p]!=new[p]}
ctrl={p for p in old if p.endswith('/DEBIAN/control')}
assert len(ctrl)==7
for f in ctrl:assert (P('base')/f).read_text().replace('0.21.3-1','0.21.4-1')==(P('build')/f).read_text()
patch='os2121-updates/usr/lib/os2121/apt-update'
assert (P('base')/patch).read_text().replace('"0.21.3-1") and Path','"0.21.3-1","0.21.4-1") and Path')==(P('build')/patch).read_text()
shell='os2121-shell/usr/share/os2121/shell/'
assert changed==ctrl|{patch,'os2121-desktop/usr/share/doc/os2121-desktop/whats-new.txt'}|{shell+n for n in ('motion.js','shell.js','magnesium.css','palette.css')},changed
print('PASS seven controls, release notes, two updater version entries and four shell assets only')
print('PASS other runtime bytes unchanged including browser, terminal launchers, native bridge, audio, channel defaults and recovery')
