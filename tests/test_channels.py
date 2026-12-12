import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import time

root=Path(__file__).resolve().parents[1]
loader=importlib.machinery.SourceFileLoader('channel_helper',str(root/'packages/updates/usr/lib/os2121/apt-update'))
spec=importlib.util.spec_from_loader(loader.name,loader)
up=importlib.util.module_from_spec(spec)
loader.exec_module(up)

class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(up,'STATE',self.tmp))
        self.prog=up.Progress('check')
        self.versions=dict.fromkeys(up.COMPONENTS,'0.2.0-1')
        self.enterContext(patch.object(up,'current_versions',return_value=self.versions))
        self.run=self.enterContext(patch.object(up,'run',return_value=''))
        self.sources=[]
        def fake_index(feed,digest,names):
            p=Path(feed[1].split('=',1)[1])
            self.sources.append(p.read_text())
            return {k:self.versions[k] for k in names},'c'*64,10000
        self.index=self.enterContext(patch.object(up,'authoritative_indexes',side_effect=fake_index))

    def test_three_channels_without_live_git(self):
        with patch.object(up,'resolve',side_effect=AssertionError('Unexpected remote probe')):
            with up.verified(self.prog) as (full,feed,_,targets,record,current):
                config=Path(full[1].split('=',1)[1]).read_text()
                for url in (up.DEBIAN,up.AGENTS,up.APPS,up.DEBIAN+'-security'):
                    self.assertIn(url,config)
                self.assertNotIn('trusted=yes',config)
                self.assertEqual(len(self.sources),2)
                self.assertFalse(any("github" in s or "jsdelivr" in s for s in self.sources))
                self.assertFalse(record['partial'])
                self.assertEqual(targets,{})
                self.assertEqual(current,'0.2.0-1')

    def test_alias_uses_same_bucket_and_skips_github(self):
        def stale(opts,digest,names):
            source = Path(opts[1].split("=",1)[1]).read_text()
            self.assertNotIn("github", source)
            if up.ORIGIN in source:
                raise RuntimeError("DNS outage")
            self.assertIn(up.PAGES,source)
            return {k:self.versions[k] for k in names},"c"*64,10000
        self.index.side_effect=stale
        with up.verified(self.prog) as (_,_,_,_,record,_):
            self.assertIn("os2121-updates.pages.dev",record["verification_detail"])
            self.assertFalse(record["partial"])

    def test_debian_still_checked_on_desktop_outage(self):
        self.index.side_effect=RuntimeError('offline')
        with patch.object(up,'legacy_verified',side_effect=RuntimeError('offline')):
            result=up.action(['check'],self.prog)
        self.assertTrue(result['partial'])
        self.assertTrue(any(x.startswith('Debian · signed') for x in result['channels']))
        self.assertIn('unavailable',result['verification_detail'])

    def test_mirror_recovery_and_no_rewind(self):
        def index(opts,digest,names):
            if 'jsdelivr' not in Path(opts[1].split('=',1)[1]).read_text():
                raise RuntimeError('timeout')
            return dict.fromkeys(names,'0.2.1-1'),'b'*64,20000
        self.index.side_effect=index
        with up.verified(self.prog) as (_,feed,_,targets,record,_):
            self.assertEqual(targets,dict.fromkeys(self.versions,'0.2.1-1'))
            self.assertIn('jsdelivr',Path(feed[1].split('=',1)[1]).read_text())
        self.index.side_effect=lambda f,h,n:(dict.fromkeys(n,'0.2.0-1'),'c'*64,10000)
        with self.assertRaises(RuntimeError):
            up.channel_catalog(self.tmp,'AI agents',up.AGENTS,['os2121-agents'],self.versions,self.prog,2)

    def test_recovery_rejects_previously_seen_newer_package(self):
        previous = {"versions": {"os2121-agents": "0.2.2-1"}}
        (self.tmp/"apt-agents.json").write_text(json.dumps(previous))
        with self.assertRaises(RuntimeError):
            up.check_recorded_versions(self.versions, 20000, self.versions)

    def test_migrates_history_and_tries_both_backups(self):
        (self.tmp/'apt-agents.json').write_text(json.dumps({
            "versions":{"os2121-agents":"0.3.2-3"},"date":10000,"sha256":"e"*64}))
        self.index.side_effect=[
            RuntimeError("DNS outage"),
            ({"os2121-agents":"0.2.1-1"},"a"*64,20000),
            ({"os2121-agents":"0.3.2-3"},"e"*64,10000),
            ({"os2121-agents":"0.3.3-1"},"b"*64,20000)]
        source,record=up.channel_catalog(self.tmp,'Agents',up.AGENTS,
                ['os2121-agents'],self.versions,self.prog,2)
        self.assertFalse(record['primary'])
        self.assertIn("cdn.jsdelivr.net",source)
        self.assertEqual(record["versions"]["os2121-agents"],"0.3.3-1")

    def test_no_rollback_on_primary_or_backup(self):
        (self.tmp/'apt-apps.json').write_text(json.dumps({
            "versions":{"os2121-desktop":"0.3.3-1"},"date":9000}))
        with self.assertRaises(RuntimeError):
            up.channel_catalog(self.tmp,'Apps',up.APPS,['os2121-desktop'],self.versions,self.prog,2)

    def test_progress_is_numeric_and_monotone(self):
        self.prog.phase('Checking',2,12)
        self.prog.apt_status('dlstatus:1:50.0:Downloading','Index')
        self.assertEqual(self.prog.value,7)
        self.prog.apt_status('dlstatus:1:10.0:Retry','Index')
        self.assertEqual(self.prog.value,7)
        self.prog.apt_status('pmstatus:os2121-shell:80:Install','Install')
        data=json.loads((self.tmp/'progress.json').read_text())
        self.assertGreater(data['percent'],90)
        self.assertLess(data['percent'],100)

if __name__=='__main__':
    unittest.main()
