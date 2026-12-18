"""Run the packaged interrupted-upgrade handler using each real index and a simulated dpkg."""
import runpy,os,subprocess,tempfile
from pathlib import Path as P
from unittest.mock import patch
os.chdir(P(__file__).resolve().parents[1])
api=runpy.run_path('build/os2121-updates/usr/lib/os2121/apt-update')
t=api['tracks']
for arch in ('amd64','arm64'):
    entries=P('dist/apt/dists/alpha/main/binary-'+arch+'/Packages').read_text().strip().split('\n\n')
    targets={}
    for entry in entries:
        props=dict(r.split(': ',1) for r in entry.splitlines() if ': ' in r and not r.startswith(' '))
        if props['Version']=='0.22.4-1':targets[props['Package']]=props['Version']
    assert len(targets)==7 and set(targets)<=set(api['COMPONENTS'])
    for test in ('partial','interrupted','mismatch'):
        with tempfile.TemporaryDirectory() as tmp:
            t.ROOT=P(tmp)/'state'
            t.SOURCE=P(tmp)/'test.sources'
            t.SOURCE.write_text(t.entry('alpha'))
            t.select('alpha')
            t.begin(targets)
            pending=['os2121-platform','os2121-agents']
            called=[]
            def simulate(cmd,**kw):
                if cmd[0]=='/usr/bin/dpkg-query':
                    lines=['other\tunpacked\t1.0']
                    for name,v in targets.items():
                        if test=='mismatch' and name==pending[0]:v='0.22.0-3'
                        if test=='partial' and name=='os2121-desktop':v='0.22.0-3'
                        state='installed' if called or name not in pending else 'unpacked'
                        lines.append('\t'.join([name,state,v]))
                    return subprocess.CompletedProcess(cmd,0,'\n'.join(lines)+'\n','')
                assert cmd==['/usr/bin/dpkg','--force-confold','--configure',*sorted(pending)]
                called.append(cmd)
                return subprocess.CompletedProcess(cmd,0,'','')
            with patch('subprocess.run',side_effect=simulate):
                if test=='mismatch':
                    try:api['action'](['recover'],None)
                    except RuntimeError:pass
                    else:raise AssertionError('wrong version accepted')
                    assert not called and t.status()['interrupted']
                else:
                    assert api['action'](['recover'],None)['complete']==(test=='interrupted')
                    assert len(called)==1 and not t.status()['interrupted']
            assert t.active()=='alpha'
            print('PASS',arch,test,'Alpha retained. Simulated package configuration.')
