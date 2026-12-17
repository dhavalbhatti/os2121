"""Focused channel and recovery check, isolated files and simulated package states."""
import tempfile,runpy,os,sys,subprocess
from pathlib import Path
from unittest.mock import patch
os.chdir(Path(__file__).resolve().parents[1])
path=Path('build/os2121-updates/usr/lib/os2121')
api=runpy.run_path(str(path/'apt-update'))
t=api['tracks']
old=Path('build/os2121-updates/etc/apt/sources.list.d/os2121.sources').read_text()
def blocked(fn):
    try:fn()
    except (RuntimeError,ValueError):return
    raise AssertionError('Unexpectedly accepted')
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    t.vmware=lambda:True
    for case,version,expected in [('upgrade','0.19.1-1','alpha'),('new','','stable')]:
        t.ROOT=root/case
        t.SOURCE=root/(case+'.sources')
        t.SOURCE.write_text(old)
        t.migrate(version)
        assert t.active()==expected and t.SOURCE.read_text()==t.entry(expected)
        assert (t.ROOT/'pre-channels.sources.bak').read_text()==old
        t.select('beta')
        t.migrate('0.21.3-1')
        assert t.active()=='beta' and t.status()['previousChannel']==expected
        t.select('stable')
        assert t.active()=='stable' and t.status()['previousChannel']=='beta'
        blocked(lambda:t.select('other'))
        print('PASS',case,expected,'and explicit selection preserved')
    t.SOURCE.write_text('# custom\n'+old)
    t.migrate('0.19.1-1')
    assert t.SOURCE.read_text()=='# custom\n'+old
    blocked(t.active)
    print('PASS custom source preserved')
    t.SOURCE.write_text(t.entry('alpha'))
    t.select('alpha')
    pkg='os2121-shell'
    ver='0.22.0-3'
    api['action'].__globals__['STATE']=t.ROOT
    t.begin({pkg:ver})
    blocked(lambda:api['action'](['auto-run'],None))
    blocked(lambda:api['action'](['channel','stable'],None))
    blocked(lambda:api['action'](['apply','0'*64],None))
    calls=[]
    def fake(cmd,**kw):
        if cmd[0].endswith('dpkg-query'):
            state='installed' if calls else 'unpacked'
            out=f'{pkg}\t{state}\t{ver}\nother\tunpacked\t1.0\n'
        else:
            assert cmd==['/usr/bin/dpkg','--force-confold','--configure',pkg]
            calls.append(cmd)
            out=''
        return subprocess.CompletedProcess(cmd,0,stdout=out,stderr='')
    with patch('subprocess.run',side_effect=fake):
        assert api['action'](['recover'],None)['complete'] and len(calls)==1
        assert not t.status()['interrupted'] and t.status()['lastUpdate']['result']=='recovered'
        t.begin({'other':ver})
        blocked(lambda:api['action'](['recover'],None))
        assert len(calls)==1
    print('PASS interrupted plan blocks installs and switching, only pending matching OS2121 package configured in simulation')
    for suite in t.SUITES:
        path=root/f'test_dists_{suite}_InRelease'
        raw=(Path('references/stable-release') if suite=='stable' else Path(f'dist/apt/dists/{suite}/Release')).read_bytes()
        path.write_bytes(raw)
        fixture_version='0.21.3-1' if suite=='stable' else ver
        def fake_run(args,**kwargs):
            if 'indextargets' in args:return str(path).replace('InRelease','main_binary-arm64_Packages')
            return '\n'.join([f"{pkg} | {'0.2.0-1' if pkg=='os2121-feedback' else fixture_version} | example"  for pkg in api['COMPONENTS']])
        f=api['authoritative_indexes']
        with patch.dict(f.__globals__,run=fake_run):
            versions,digest,issued=f([],'',suite=suite)
            assert len(versions)==8 and versions[pkg]==fixture_version
            fixture_version='0.22.0-3' if suite=='stable' else '0.21.3-1'
            blocked(lambda:f([],'',suite=suite))
            fixture_version=versions[pkg]
            print('PASS',suite,'mismatched version refusal')
            path.write_bytes(raw.replace(b'Suite: '+suite.encode(),b'Suite: unknown'))
            blocked(lambda:f([],'',suite=suite))
            blocked(lambda:api['check_history']({'date':issued+100},versions,issued,{}))
        print('PASS',suite,'release identity, reject wrong channel and older timestamp')
