from pathlib import Path
import sys,os,re,subprocess as sp,hashlib
os.chdir(Path(__file__).resolve().parents[1])
DIR=Path('qa/apt').resolve()
DIR.mkdir(exist_ok=True)
for p in ['lists/partial','archives/partial','empty','log']:(DIR/p).mkdir(parents=True,exist_ok=True)
def pars(t):return {l.split(': ',1)[0]:l.split(': ',1)[1] for l in t.splitlines() if l[0]!=' ' and ': ' in l}
baseline=Path('references/apt/Packages').read_text().strip().split('\n\n')
new=Path('dist/apt/dists/alpha/main/binary-arm64/Packages').read_text().strip().split('\n\n')
for p in new:
 d=pars(p)
 if d['Version']=='0.22.4-1':
    f=Path('dist')/d['Filename']
    assert hashlib.sha256(f.read_bytes()).hexdigest()==d['SHA256']
extra=set()
for p in new:
 d=pars(p)
 if d['Version'] in ('0.22.0-3','0.22.4-1','0.19.0-1','0.17.0-1','0.16.0-1','0.15.4-1','0.15.3-1','0.15.1-1','0.15.0-1','0.14.1-1','0.14.0-1','0.13.0-1','0.12.0-1','0.11.0-1','0.10.0-1','0.15.2-1','0.2.0-1','0.9.8-1'):
    for part in d.get('Depends','').split(','):
        if part and not part.strip().startswith('os2121-'): extra.add(part.strip().split()[0])
for arch in ['arm64','amd64']:
 for series,cols,channels in [('0.22.0-3',8,['apps','agents']),('0.22.0-3',8,['apt'])]:
    status=''
    for x in baseline:
        d=pars(x);pkg=d['Package']
        if pkg=='os2121-feedback':
            if d['Version']!='0.2.0-1':continue
        elif d['Version']!=series or (cols==6 and pkg in ('os2121-security','os2121-browser')):continue
        status+=x.replace('\nVersion:', '\nStatus: install ok installed\nVersion:')+'\n\n'
    assert status.count('Package: os2121-')==cols,(series,cols)
    for pkg in sorted(extra):
        status+=f'Package: {pkg}\nStatus: install ok installed\nArchitecture: {arch}\nVersion: 9999.0\nDescription: Test dependency placeholder\n\n'
    (DIR/'status').write_text(status)
    manifest=''
    for c in channels:
        manifest+=f'deb [arch={arch}] https://local.test/{c} alpha main\n'
        path=Path(f'dist/{c}/dists/alpha/main/binary-{arch}/Packages')
        (DIR/f'lists/local.test_{c}_dists_alpha_main_binary-{arch}_Packages').write_bytes(path.read_bytes())
    (DIR/'sources.list').write_text(manifest)
    conf=['-o',f'APT::Architecture={arch}','-o',f'APT::Architectures::={arch}','-o','Dir::Etc::Parts='+str(DIR/'empty'),'-o','Dir::Etc::sourcelist='+str(DIR/'sources.list'),'-o','Dir::Etc::sourceparts=-','-o','Dir::State::status='+str(DIR/'status'),'-o','Dir::State::lists='+str(DIR/'lists'),'-o','Dir::State::extended_states='+str(DIR/'states'),'-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','-o','Dir::Cache::archives='+str(DIR/'archives'),'-o','Dir::Log='+str(DIR/'log'),'-o','Dir::Etc::preferencesparts=-','-o','Dir::Etc::preferences=-']
    res=sp.run(['/usr/bin/apt-get',*conf,'-s','--with-new-pkgs','--no-remove','upgrade'],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,env={'LANG':'C','PATH':'/usr/bin:/bin','APT_CONFIG':'/dev/null'})
    (DIR/f'{arch}-{series}-{cols}-{channels[0]}.txt').write_text(res.stdout)
    inst=[l for l in res.stdout.splitlines() if l.startswith('Inst ')]
    assert not res.returncode and 'Remv ' not in res.stdout and len(inst)==cols-1 and all('(0.22.4-1 ' in l and l.startswith('Inst os2121-') for l in inst),res.stdout[:990]
    print('PASS',series,arch,cols,'packages:',len(inst),'upgrades, no removals')
