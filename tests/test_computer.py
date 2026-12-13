"""Developer workspace, target validation, review and metadata boundaries."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/'packages'
sys.path[:0]=[str(ROOT/'platform/usr/lib/os2121'),str(ROOT/'agents/usr/lib/os2121/agents')]
import common,computer_use,permissions,controller,developer75,studio75,screen_service,security60


class ComputerTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(common,'DATA',self.root/'data'))
        self.enterContext(patch.object(controller,'preference',return_value=True))
        self.enterContext(patch.object(screen_service,'unlocked',return_value=True))
        self.enterContext(patch.object(Path,'home',return_value=self.root))
        self.enterContext(patch.object(developer75,'ROOT',ROOT/'shell/usr/share/os2121/shell'))
        self.agent=controller.Controller('a'*32,bridge=True)
        self.requests=[]
        self.developer=False
        self.allow=True
        self.owner=self.enterContext(patch.object(security60,'verify_owner'))

    def host(self,cmd):
        self.requests.append(cmd)
        if cmd['op']=='developer_check':return dict(ok=self.developer,message='Developer Mode off')
        if cmd['op']=='permission_review':return dict(ok=self.allow,message='User declined')
        if cmd['op']=='computer':
            return dict(ok=True,message=json.dumps(dict(viewport=[1440,900],controls=['private text'],geometry={})))
        if cmd['op']=='share_window_context':return dict(ok=True,jpeg='test image bytes')
        raise AssertionError('Unexpected host operation')

    def action(self,tool,op,**args):
        return self.agent.run(dict(op=tool,arguments=dict(operation=op,**args)),self.host,lambda:True)

    def test_no_arbitrary_input(self):
        ref='key-0:'+'c'*32
        for kwargs in [dict(operation='click',target='x=122,y=18'),dict(operation='type',target=ref,value='a\nb'),
                       dict(operation='key',target=ref,value='Enter'),dict(operation='menu',value='privacy'),
                       dict(operation='inspect',script='x'),dict(operation='view',path='/tmp'),
                       dict(operation='type',value='a'*161,target=ref)]:
            self.assertRaises(ValueError,computer_use.validate,dict(app='calculator',**kwargs))
        for app in ('terminal','chromium','custom-x','provider'):
            self.assertRaises(ValueError,computer_use.validate,dict(app=app,operation='inspect'))
        for op in computer_use.OPERATIONS:
            limit=permissions.classify('computer',dict(operation=op,app='calculator')).limit
            self.assertEqual(limit,permissions.TIMED if op in ('inspect','audit','scroll') else permissions.ONCE)
        self.assertEqual(permissions.classify('developer',dict(operation='read')).limit,permissions.ONCE)

    def test_developer_private_copy_and_export(self):
        filename='eclipse.css'
        before=developer75.source(filename)
        params=dict(file=filename,before='--orb: calc(6 * var(--u));',after='--orb: calc(6.1 * var(--u));')
        self.assertFalse(self.action('developer','read',file=filename)['ok'])
        self.developer=True
        self.assertTrue(self.action('developer','list')['ok'])
        self.assertIn('orb',self.action('developer','read',file=filename)['message'])
        for bad in ('../shell.js','/etc/passwd','security.js','index.html/../../passwd'):
            self.assertFalse(self.action('developer','read',file=bad)['ok'])
        self.allow=False
        self.assertFalse(self.action('developer','replace',**params)['ok'])
        self.assertFalse(self.agent.changes)
        self.allow=True
        self.assertTrue(self.action('developer','replace',**params)['ok'])
        self.assertEqual(developer75.source(filename),before)
        self.assertIn('6.1',self.action('developer','diff')['message'])
        self.assertFalse(controller.Controller('a'*32,bridge=True).changes)
        with patch.object(studio75,'compare',return_value={'regressions':['clipped']}):
            self.assertFalse(self.action('developer','export')['ok'])
        with patch.object(studio75,'compare',return_value={'regressions':[]}):
            self.assertTrue(self.action('developer','export')['ok'])
        dest=self.root/'OS2121'/'Generated'
        path=next(dest.glob('magnesium-*.patch'))
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertEqual(path.read_text(),developer75.patch(self.agent.changes))
        self.assertTrue(self.action('developer','reset')['ok'])
        self.assertFalse(self.agent.changes)

    def test_source_parser_and_symlink(self):
        developer75.syntax("throw Error('this must never run')")
        self.assertRaises(ValueError,developer75.syntax,'function(){')
        (self.root/'OS2121').mkdir()
        os.symlink(self.root,self.root/'OS2121'/'Generated')
        with patch.object(developer75,'review'):
            self.assertRaises(OSError,developer75.save,'diagnostic','json','{}')

    def test_image_limits_and_private_reports(self):
        for i in range(4):
            self.assertIn('frame',self.action('computer','view',app='desktop'))
        self.assertFalse(self.action('computer','view',app='desktop')['ok'])
        self.assertTrue(self.action('computer','type',app='library',target='library-search:'+'f'*32,value='sensitive')['ok'])
        self.owner.assert_called_once()
        self.assertTrue(self.action('computer','report',app='desktop')['ok'])
        data=next((self.root/'OS2121'/'Generated').glob('*.json')).read_text()
        self.assertIn('library-search',data)
        for private in ('private text','sensitive','test image bytes','f'*32):self.assertNotIn(private,data)
        with patch.object(controller,'preference',return_value=False):
            self.assertFalse(self.action('computer','audit',app='desktop')['ok'])
        with patch.object(screen_service,'unlocked',return_value=False):
            self.developer=True
            self.assertFalse(self.action('developer','list')['ok'])
