"""Tests for paired Chromium policy, isolated from live accounts and sites."""
import base64
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1]/'packages'
BROKER=ROOT/'browser/usr/lib/os2121'
EXT=ROOT/'agents/usr/share/os2121/tab'
sys.path[:0]=[str(BROKER),str(ROOT/'platform/usr/lib/os2121'),str(ROOT/'agents/usr/lib/os2121/agents')]
import common
import browser_access as web
import access_settings


class Browser(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj,key in ((common,'DATA'),(web,'RUNTIME')):
            change=patch.object(obj,key,Path(tmp.name))
            change.start()
            self.addCleanup(change.stop)
        self.db=common.database()
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO settings VALUES('workspace','\"chatgpt\"')")
        self.db.commit()
        self.account='a'*32
        self.desktop=Mock()
        self.desktop.book.dashboard.return_value={}
        self.cfg=dict(caps=list(web.ACTIONS),sites=['https://site.invalid'],mode='always')
        self.approve=Mock()

    def connect(self):
        with patch.object(web,'launch') as start:
            web.manage(self.db,self.account,'connect',self.cfg,self.desktop)
        self.assertEqual(start.call_args.args[0],['chromium','--no-first-run','--new-window'])
        self.assertEqual(web.pending(self.db,'c'*32),{})
        return dict(type='pair',profile='b'*32,nonce=web.pending(self.db,self.account)['nonce'],sites=self.cfg['sites'])

    def paired(self):
        params=self.connect()
        with self.db:web.pair(self.db,self.account,params)
        return params

    def test_stable_extension_and_native_host(self):
        manifest=json.loads((EXT/'manifest.json').read_text())
        identity=hashlib.sha256(base64.b64decode(manifest['key'])).hexdigest()[:32].translate(str.maketrans('0123456789abcdef','abcdefghijklmnop'))
        self.assertEqual(identity,web.IDENTITY)
        self.assertEqual(manifest['incognito'],'not_allowed')
        self.assertEqual(manifest['optional_host_permissions'],['https://*/*'])
        etc=ROOT/'browser/etc/chromium'
        self.assertEqual(json.loads((etc/'native-messaging-hosts/com.os2121.browser.json').read_text())['allowed_origins'],[web.SETUP.rsplit('/',1)[0]+'/'])
        self.assertEqual(json.loads((etc/'policies/managed/os2121-browser.json').read_text())['ExtensionSettings'][identity]['toolbar_pin'],'default_pinned')
        host=runpy.run_path(str(BROKER/'browser-host'))
        raw=json.dumps(dict(type='hello')).encode()
        with patch('select.select',return_value=([0],[],[])),patch('os.read',side_effect=[struct.pack('=I',len(raw)),raw[:2],raw[2:]]):
            self.assertEqual(host['receive']()['type'],'hello')

    def test_desktop_request_shape(self):
        def call(params):
            return access_settings.manage(self.db,self.desktop,'browser',params,lambda:self.account,Mock())
        self.assertEqual(call(dict(operation='status'))['state'],'new')
        with self.assertRaises(ValueError):call(dict(operation='connect',**self.cfg))
        with patch.object(web,'launch'):
            self.assertEqual(call(dict(account=self.account,operation='connect',**self.cfg))['state'],'pending')
        self.assertEqual(call(dict(account=self.account,operation='disable'))['state'],'off')

    def test_account_nonce_expiry_and_replay(self):
        p=self.connect()
        for user,args in [('c'*32,p),(self.account,dict(p,nonce='')),(self.account,dict(p,sites=['*']))]:
            with self.assertRaises(ValueError):web.pair(self.db,user,args)
        with patch('time.time',return_value=1e12),self.assertRaises(ValueError):web.pair(self.db,self.account,p)
        web.pair(self.db,self.account,p)
        with self.assertRaises(ValueError):web.pair(self.db,self.account,p)

    def test_scope_and_revocation(self):
        self.cfg['caps']=['read']
        self.paired()
        with self.assertRaisesRegex(ValueError,'disabled'):web.execute(self.account,{'operation':'launch'},lambda:True,self.approve)
        access_settings.manage(self.db,self.desktop,'revoke',{},lambda:self.account,Mock())
        self.assertEqual(web.load(self.db,self.account),{'state':'off'})

    def test_unpaired_open_does_not_grant_page_access(self):
        url='https://www.youtube.com/'
        with patch.object(web,'launch') as start:
            for state in ('new','off','pending'):
                with self.db:web.store(self.db,self.account,dict(state=state))
                def use(op,**kw):
                    return web.execute(self.account,dict(operation=op,**kw),lambda:True,self.approve)
                use('launch')
                start.assert_called_with(['chromium','--no-first-run','--new-window'])
                use('open',url=url)
                start.assert_called_with(['chromium','--no-first-run','--new-tab',url])
                self.assertEqual(self.approve.call_args.args[-1],'once')
                use('search',query='cat & dog',engine='youtube')
                self.assertTrue(start.call_args.args[0][-1].endswith('cat+%26+dog'))
                with self.assertRaises(web.PairRequired):use('read')
                self.assertEqual(web.load(self.db,self.account)['state'],state)

    def test_unpaired_revocation(self):
        cmd=dict(operation='open',url='https://www.youtube.com/')
        with patch.object(web,'launch') as start:
            with self.assertRaises(ValueError):
                web.execute(self.account,cmd,Mock(side_effect=[True,False]),self.approve)
            with self.assertRaises(ValueError):
                web.execute(self.account,cmd,lambda:True,Mock(side_effect=ValueError('Declined')))
            with self.db:web.security60.put(self.db,'deny/chatgpt/'+self.account,['chromium'])
            with self.assertRaises(ValueError):web.execute(self.account,cmd,lambda:True,self.approve)
            start.assert_not_called()

    def test_public_sites_and_queries(self):
        for url in ('file:///etc','https://127.0.0.1','https://a.local','https://u@site.invalid',
                    'https://site.invalid:88/','https://example.org/?access_token=x','https://abc\\foo.com','http://a.example'):
            with self.assertRaises(ValueError):web.parse(dict(operation='open',url=url))
        for engine,prefix in web.ENGINES.items():
            cap,cmd=web.parse(dict(operation='search',query='x & y',engine=engine))
            self.assertEqual(cmd['url'],prefix+'x+%26+y')
        for arg in [dict(operation='click',target='arbitrary'),dict(operation='read',url='https://site.invalid'),dict(operation='eval')]:
            with self.assertRaises(ValueError):web.parse(arg)

    def test_routine_individual_and_timed(self):
        self.paired()
        for op,extra,level in [('read',{},None),('click',{'target':'f'*32},'once'),('fill',{'target':'e'*32,'value':'text'},'ten'),
                               ('close',{'tab':'a'*32},'once'),('reload',{},'once')]:
            self.approve.reset_mock()
            with patch.object(web,'connected',return_value=True),patch.object(web,'exchange',side_effect=[
                    dict(origin='https://site.invalid',ticket='t'),dict(content='ok')]) as channel:
                self.assertEqual(web.execute(self.account,dict(operation=op,**extra),lambda:True,self.approve),'ok')
                self.assertEqual([call.args[1]['phase'] for call in channel.call_args_list],['preview','apply'])
                if level:self.assertEqual(self.approve.call_args.args[-1],level)
                else:self.approve.assert_not_called()

    def test_revoke_while_reviewing(self):
        self.paired()
        def revoke(*args):
            with self.db:web.clear(self.db,self.account)
        with patch.object(web,'connected',return_value=True),patch.object(web,'exchange',return_value=dict(ticket='t')) as channel:
            with self.assertRaisesRegex(ValueError,'ended'):
                web.execute(self.account,dict(operation='back'),lambda:True,revoke)
            channel.assert_called_once()
