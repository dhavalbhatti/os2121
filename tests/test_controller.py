"""Controller integration using a temporary home, no desktop, devices or account."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'packages/platform/usr/lib/os2121'),str(ROOT/'packages/agents/usr/lib/os2121/agents')]
import ai_access,common,chatgpt,intelligence,controller,device_controls,agent_actions,word_document


class ControlTests(TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,HOME=str(self.home),XDG_CONFIG_HOME=str(self.home/'config')))
        self.enterContext(patch.object(common,'DATA',self.home/'data'))
        self.enterContext(patch('screen_service.unlocked',return_value=True))
        self.prompt=self.enterContext(patch('intelligence.subprocess.run',return_value=Mock(returncode=0)))
        self.key='b'*32
        self.ctl=controller.Controller(self.key)
        self.host=Mock(return_value={'ok':True,'message':'Accepted.'})
        self.con=common.database()
        self.addCleanup(self.con.close)
        self.valid=True

    def invoke(self,tool,ok=True,**args):
        res=self.ctl.run(dict(op=tool,arguments=args),self.host,lambda:self.valid)
        self.assertEqual(res['ok'],ok,res)
        return res['message']

    def test_fresh_pane_and_no_stale_fallback(self):
        self.ctl.bridge=True
        def host(cmd):
            if cmd['op']=='permission_review':return dict(ok=True)
            self.assertEqual(cmd,dict(op='workspace_action',arguments={'operation':'live'}))
            return dict(ok=True,message=json.dumps(dict(active=app,excerpt=text)))
        self.host=host
        for app,text in [('files','Projects'),('settings','Display'),('','')]:
            result=self.invoke('read_active_app',ok=bool(text))
            self.assertIn(text or 'No readable app text',result)

    def history(self):
        return ai_access.history(self.con,self.key)

    def configure(self,blocked):
        with self.con: ai_access.configure(self.con,self.key,blocked)

    def test_scopes_cannot_be_changed_by_model(self):
        self.configure(list(ai_access.SCOPES))
        for name in chatgpt.ALLOWED|{'access.configure','shell','workspace_action','__class__'}:
            self.invoke(name,False,operation='live' if name=='workspace' else 'list')
        self.host.assert_not_called()
        self.assertFalse(self.history())
        self.assertFalse(ai_access.policy(self.con,'c'*32)['blocked'])

    def test_revoked_before_write(self):
        def revoke(*a,**kw):
            self.valid=False
            return Mock(returncode=0)
        self.prompt.side_effect=revoke
        self.invoke('manage_files',False,operation='create',path='Projects/private.md',text='sensitive')
        self.assertFalse((self.home/'OS2121/Projects/private.md').exists())
        self.assertEqual(self.history()[0]['outcome'],'Stopped')

    def test_memory_and_account_isolation(self):
        self.invoke('open_app',app='files')
        self.invoke('open_app',app='word')
        self.assertEqual(len({r['task'] for r in self.history()}),1)
        self.assertFalse(ai_access.history(self.con,'c'*32))
        self.configure(['memory'])
        self.invoke('open_app',app='files')
        self.assertFalse(self.history())

    def test_edit_and_undo(self):
        self.invoke('manage_files',operation='create',path='Generated/readme.md',text='Original')
        path=self.home/'OS2121/Generated/readme.md'
        self.invoke('manage_files',operation='append',path='Generated/readme.md',text=' More')
        self.assertEqual(path.read_text(),'Original More')
        step=self.history()[0]
        self.assertTrue(step['undo'])
        self.invoke('activity',operation='undo',id=str(step['id']))
        self.assertEqual(path.read_text(),'Original')
        self.invoke('activity',False,operation='undo',id=str(step['id']))
        self.invoke('manage_files',operation='replace',path='Generated/readme.md',text='First')
        path.write_text('Manual change')
        self.invoke('activity',False,operation='undo',id=str(self.history()[0]['id']))
        self.assertEqual(path.read_text(),'Manual change')
        self.assertNotIn('Original',str(self.history()))

    def test_no_symlink_hardlink_or_execution(self):
        p=self.home/'Downloads'
        p.mkdir()
        f=p/'doc.txt'
        f.write_text('file')
        (p/'link.txt').symlink_to(f)
        self.invoke('manage_files',False,operation='read',path='Downloads/link.txt')
        (p/'hard.txt').hardlink_to(f)
        self.invoke('manage_files',False,operation='read',path='Downloads/hard.txt')
        (p/'hard.txt').unlink()
        f.chmod(0o755)
        self.invoke('manage_files',False,operation='replace',path='Downloads/doc.txt',text='code')
        self.assertEqual(f.read_text(),'file')

    def test_moves_and_guarded_reversal(self):
        path='Generated/item.md'
        self.invoke('manage_files',operation='create',path=path,text='Hello')
        self.invoke('manage_files',operation='mkdir',path='Projects/Client')
        self.invoke('manage_files',operation='move',path=path,destination='Projects/Client/item.md')
        step=self.history()[0]
        self.assertIn('item.md',self.invoke('library',operation='search',path='Projects',query='Client'))
        self.invoke('activity',operation='undo',id=str(step['id']))
        self.assertTrue((self.home/'OS2121'/path).is_file())

    def test_docs(self):
        for app in ('notes','word'):
            key=self.invoke('documents',app=app,operation='create',title='New',text='Test').split()[-1]
            self.invoke('documents',app=app,operation='append',id=key,text=' More')
            step=self.history()[0]
            self.assertIn('Test More',self.invoke('documents',app=app,operation='read',id=key))
            self.invoke('activity',operation='undo',id=str(step['id']))
            self.assertEqual(json.loads(self.invoke('documents',app=app,operation='read',id=key))['text'],'Test')
        self.invoke('documents',app='word',operation='export',id=key,path='Generated/Test.docx')
        self.assertEqual(self.invoke('manage_files',operation='read',path='Generated/Test.docx'),'Test')
        self.invoke('documents',False,app='word',operation='export',id=key,path='Generated/Test.docx')

    def test_approved_targets_only(self):
        self.invoke('device',False,operation='panel',value='terminal')
        self.invoke('device',False,operation='brightness',value='0')
        with patch.object(device_controls,'command',return_value='{}') as cmd:
            self.invoke('device',False,operation='microphone',value='--help')
            self.invoke('device',False,operation='connect_network',value='unlisted')
            self.assertEqual(cmd.call_count,1)
        self.prompt.return_value.returncode=1
        with patch.object(device_controls,'networks',return_value={'id':'Saved'}),patch.object(device_controls,'command') as cmd:
            self.invoke('device',False,operation='connect_network',value='id')
            cmd.assert_not_called()

    def test_workspace_payloads(self):
        for op,params in [('calculate',dict(value='(23+1)*4')),('live',{}),('extension',dict(name='wordCount',value='on')),
                          ('build',dict(kind='checklist',value='Trip',items=['Flight'])),('scale',dict(value='1.25')),
                          ('resolution',dict(output='Virtual-1',size='1920x1080',rate='60.00'))]:
            args=dict(operation=op,**params)
            self.assertEqual(agent_actions.validate('workspace_action',args)[1],args)
        for args in [dict(operation='minimize',app='terminal'),dict(operation='scale',value='999'),
                     dict(operation='calculate',value='open(1)'),dict(operation='extension',name='browser',value='on'),
                     dict(operation='project_open',value='../../'),dict(operation='live',text='irrelevant')]:
            with self.assertRaises(ValueError): agent_actions.validate('workspace_action',args)

    def test_tools_abort_on_decline(self):
        self.prompt.return_value.returncode=1
        self.invoke('documents',False,app='notes',operation='create',text='Secret')
        self.assertFalse(common.notes(self.con,'list',{}))
        self.assertNotIn('Secret',str(self.history()))

    def test_memory_limit(self):
        with self.con:
            for i in range(120): ai_access.record(self.con,self.key,'turn','action','Completed')
        self.assertEqual(len(self.history()),100)
