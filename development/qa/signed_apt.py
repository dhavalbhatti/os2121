from pathlib import Path
import os,subprocess as sp,shutil,tempfile
os.chdir(Path(__file__).resolve().parents[1])
with tempfile.TemporaryDirectory() as d:
 t=Path(d)
 (t/'lists/partial').mkdir(parents=True)
 (t/'empty').mkdir()
 (t/'apt.conf').write_text(f'Dir::Etc::Parts "{t}/empty";\nDir::Etc::main "{t}/empty.conf";\n')
 (t/'empty.conf').touch()
 key=Path('references/archive.gpg').resolve()
 for suite in ['alpha','beta']:
  for c in ['apt','apps','agents']:
    folder=t/c/'dists'/suite
    shutil.copytree('dist/'+c+'/dists/'+suite,folder)
    for m in ('arm64','amd64'):
        a=folder/('main/binary-'+m)/'by-hash/SHA256'
        a.mkdir(parents=True)
        for p in Path('dist/indexes').iterdir(): (a/p.name).symlink_to(p.resolve())
    if suite=='alpha':(t/c/'pool').symlink_to(Path('dist/pool').resolve())
  for a,channels in [(cpu,parts) for cpu in ('arm64','amd64') for parts in (['apt'],['apps','agents'])]:
    (t/'sources.list').write_text(''.join(f'deb [signed-by={key} arch={a}] file:{t}/{c} {suite} main\n' for c in channels))
    cmd=['/usr/bin/apt-get','-o','APT::Architecture='+a,'-o','Dir::State::status=/dev/null','-o',f'Dir::State::lists={t}/lists','-o',f'Dir::Etc::sourcelist={t}/sources.list','-o',f'Dir::Etc::sourceparts={t}/empty','-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','-o','Acquire::Languages=none','-o','APT::Update::Error-Mode=any','update']
    r=sp.run(cmd,capture_output=True,text=True,env={'LANG':'C','PATH':'/usr/bin:/bin','APT_CONFIG':str(t/'apt.conf')})
    if r.returncode: print((r.stdout+r.stderr)[-1050:]);raise SystemExit(1)
    print('Signed APT refresh OK',suite,a,channels)

    if channels==['apt']:
        import runpy
        api=runpy.run_path('build/os2121-updates/usr/lib/os2121/apt-update')
        api['ENV']['APT_CONFIG']=str(t/'apt.conf')
        versions,h,stamp=api['authoritative_indexes'](cmd[1:-1],'',suite=suite)
        assert versions['os2121-desktop']=='0.21.4-1'
        print(suite,'package identity and APT version match')
