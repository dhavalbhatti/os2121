"""Exercise package transport independently of signed catalog failover."""
import hashlib
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('mirror_updater', str(root/'packages/updates/usr/lib/os2121/apt-update'))
spec = importlib.util.spec_from_loader(loader.name, loader)
up = importlib.util.module_from_spec(spec)
loader.exec_module(up)


class Mirrors(unittest.TestCase):
    def setUp(self):
        self.stage = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.targets = {'os2121-agents':'0.3.0-1', 'os2121-shell':'0.3.0-1'}
        self.files = {name+'_'+version+'_all.deb':name.encode() for name,version in self.targets.items()}
        self.lines = ["'%s/pool/main/%s' %s %d SHA256:%s" %
                      (up.AGENTS if 'agents' in k else up.APPS, k, k, len(v), hashlib.sha256(v).hexdigest())
                      for k,v in self.files.items()]
        self.calls = []
        self.errors = {}
        self.enterContext(patch.object(up, 'run', side_effect=self.simulate))
        self.enterContext(patch.object(up.os, 'chown'))

    def simulate(self, args, **kw):
        if '--print-uris' in args:
            return '\n'.join(self.lines)
        self.assertEqual(kw['program'], '/usr/lib/apt/apt-helper')
        url, path, sha = args[-3:]
        self.calls.append(url)
        path = Path(path)
        content = self.files[path.name]
        self.assertEqual(sha, 'SHA256:' + hashlib.sha256(content).hexdigest())
        failure = self.errors.get(url.split('/')[2])
        if failure == 'timeout':
            path.write_bytes(content[:2])
            raise RuntimeError('Connection timed out')
        if failure == 'bad-hash':
            content = b'x' * len(content)
        if failure == 'symlink':
            path.symlink_to('/dev/null')
        else:
            path.write_bytes(content)

    def fetch(self):
        return up.download_archives([], self.targets, Mock(), self.stage, os.getuid())

    def test_primary_downloads_skip_legacy_hosts(self):
        self.fetch()
        self.assertEqual(len(self.calls),2)
        self.assertTrue(all(url.startswith("https://updates.os2121.com/") for url in self.calls))

    def test_timeout_switches_hosts_and_keeps_good_route(self):
        self.errors = {'updates.os2121.com':'timeout'}
        paths = self.fetch()
        self.assertEqual(len(paths),2)
        self.assertEqual(len(self.calls),3)
        self.assertTrue(self.calls[0].startswith(up.AGENTS))
        self.assertTrue(all(u.startswith(up.PAGES) for u in self.calls[1:]))
        self.assertIn('/apps/',self.calls[2])
        self.assertEqual({Path(p).name:Path(p).read_bytes() for p in paths},self.files)

    def test_preferred_cdn_can_fail_over_to_github(self):
        self.lines = [l.replace(up.AGENTS,up.CDN+'main/apt-agents').replace(
            up.APPS,up.CDN+'main/apt-apps') for l in self.lines]
        self.errors = {'cdn.jsdelivr.net':'timeout'}
        self.fetch()
        self.assertTrue(self.calls[0].startswith(up.CDN))
        self.assertTrue(self.calls[-1].startswith(up.RAW))

    def test_corrupt_or_linked_bytes_fail_closed(self):
        self.errors = {'updates.os2121.com':'bad-hash','os2121-updates.pages.dev':'bad-hash','raw.githubusercontent.com':'bad-hash', 'cdn.jsdelivr.net':'symlink'}
        with self.assertRaisesRegex(RuntimeError,'No changes installed'):
            self.fetch()
        self.assertFalse(list(self.stage.iterdir()))

    def test_wrong_version_missing_duplicate_and_weak_hash(self):
        first, second = self.lines
        for lines in ([first], [first,second,first], [first.replace('0.3.0-1','0.1.0-1'),second],
                      [first.replace('SHA256:', 'MD5Sum:'),second]):
            self.lines=lines
            with self.assertRaises(RuntimeError):
                self.fetch()
        self.assertFalse(self.calls)

    def test_install_has_no_remote_magnesium_source(self):
        full=up.source_options(self.stage/'all.sources')
        self.assertEqual(up.install_sources(full,[],None),full)
        with self.assertRaises(RuntimeError):
            up.install_sources(full,['test.deb'],None)
        install=self.stage/'install.sources'
        install.write_text(up.debian_source(up.DEBIAN,'trixie'))
        self.assertEqual(up.install_sources(full,['test.deb'],None),up.source_options(install))
