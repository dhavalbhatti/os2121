"""Exercise the permission broker, account settings, and the real file/document paths."""
from pathlib import Path
import os
import sys
import tempfile
from unittest import TestCase
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'packages/platform/usr/lib/os2121'),str(ROOT/'packages/agents/usr/lib/os2121/agents')]
import access_settings,agent_actions,ai_access,common,controller,permissions as p,task_plan,word_document


def step(tool,**kw):
    return dict(tool=tool,arguments=kw)


class Permissions(TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,HOME=str(self.home),XDG_CONFIG_HOME=str(self.home/'config')))
        self.enterContext(patch.object(common,'DATA',self.home/'data'))
        self.enterContext(patch('screen_service.unlocked',return_value=True))
        self.account='a'*32
        self.con=common.database()
        self.addCleanup(self.con.close)
        self.controller=controller.Controller(self.account,bridge=True)
        self.time=100
        self.host=agent_actions.DesktopActions.__new__(agent_actions.DesktopActions)
        self.book=self.host.book=p.PermissionBook(lambda:self.time)
        self.host.generation=0
        self.host.session_available=True
        self.host.ask_permission=Mock(return_value='once')
        self.host.publish_permissions=Mock()
        self.host.revoke=self.book.reset
        self.plan=[
            step('manage_files',operation='mkdir',path='Projects/Business Research'),
            step('documents',operation='create',app='word',title='Market',text='One\nTwo\nThree\nFour\nFive'),
            step('documents',operation='export',app='word',id=task_plan.LAST,path='Projects/Business Research/Market.docx'),
            step('workspace',operation='build',value='Research',kind='checklist',text='Market\nCustomers'),
            step('tile_apps',left='files',right='notes')]
        self.folder=self.home/'OS2121/Projects/Business Research'

    def request(self,cmd):
        action,args=cmd['op'],cmd['arguments']
        try:
            question=''
            if not action.startswith('permission_'): question,_=agent_actions.validate(action,args)
            mode=self.host.permit(self.account,':1.6',lambda:True,action,args,question)
            return dict(ok=True,message=mode)
        except ValueError as exc:
            return dict(ok=False,message=str(exc))

    def send(self,tool,success=True,**kw):
        result=self.controller.run(dict(op=tool,arguments=kw),self.request,lambda:True)
        self.assertEqual(success,result['ok'],result)
        return result['message']

    def settings(self,action,accept=True,**params):
        with self.con:
            return access_settings.manage(self.con,self.host,action,dict(account=self.account,**params),
                                          lambda:self.account,lambda *a:accept)

    def test_five_step_plan(self):
        self.host.ask_permission.return_value='task'
        self.send('run_task',steps=self.plan)
        self.assertIn('Five',word_document.document_text(self.folder/'Market.docx'))
        self.host.ask_permission.assert_called_once()
        self.assertIsNone(self.book.plan)
        self.assertFalse(self.book.snapshot(self.account))
        self.send('run_task',False,steps=self.plan)
        self.assertEqual(self.host.ask_permission.call_count,2)

    def test_individual_review_stops_at_denial(self):
        self.host.ask_permission.side_effect=['review','once','deny']
        message=self.send('run_task',False,steps=self.plan)
        self.assertIn('1 of 5',message)
        self.assertTrue(self.folder.is_dir())
        self.assertEqual(self.host.ask_permission.call_args.args[1],['once'])
        self.assertIsNone(self.book.review_owner)

    def test_no_unsafe_plans(self):
        for item in (step('device',operation='restart'),step('manage_files',operation='mkdir',path='Projects/../a'),
                     step('documents',operation='export',id='real',app='word',path='Downloads/My.docx'),
                     step('manage_files',operation='replace',path='Projects/sample.txt',text='edit')):
            self.send('run_task',False,steps=[self.plan[0],item])
        self.settings('configure',blocked=['windows'])
        self.send('run_task',False,steps=self.plan)
        self.host.ask_permission.assert_not_called()
        self.assertFalse(self.folder.exists())

    def test_exact_order_and_sender(self):
        steps=task_plan.validate(self.plan)
        for sender,one in [(':2',steps[0]),(':1',steps[1])]:
            self.book.approve(self.account,':1',steps,lambda *_:'task',lambda:True,batch=True)
            with self.assertRaises(ValueError):
                self.book.approve(self.account,sender,[one],lambda *_:'deny',lambda:True)
            self.assertIsNone(self.book.plan)

    def test_timed_grant_does_not_slide_or_cross_accounts(self):
        self.host.ask_permission.return_value='ten'
        self.send('open_app',app='files')
        self.time+=599
        self.send('tile_apps',left='notes',right='settings')
        self.host.ask_permission.assert_called_once()
        self.assertEqual(self.book.snapshot(self.account)[0]['remaining'],1)
        self.assertEqual(self.book.snapshot('b'*32),[])
        self.time+=1
        self.send('open_app',app='files')
        self.assertEqual(self.host.ask_permission.call_count,2)
        self.settings('end')
        self.assertFalse(self.book.snapshot(self.account))

    def test_session_changes_during_dialog(self):
        def revoke(*args):
            self.book.reset()
            return 'always'
        self.host.ask_permission.side_effect=revoke
        self.send('open_app',False,app='files')
        self.assertFalse(self.settings('read')['permanent'])

    def test_once_only(self):
        self.host.ask_permission.return_value='always'
        self.send('workspace',False,operation='extension',value='on',name='wordCount')
        self.assertEqual(self.host.ask_permission.call_args.args[1],['once'])
        for action,args in [('device',dict(operation=k)) for k in
              ('scale','resolution','connect_network','connect_bluetooth','lock','restart','shutdown')]+[
              ('set_volume',dict(percent=71)),('control_desktop',dict(operation='unmute')),
              ('browser_tab',dict(operation='fill_search')),('documents',dict(operation='replace')),
              ('manage_files',dict(operation='replace',path='Projects/x.txt'))]:
            self.assertEqual(p.classify(action,args,dict(session='s',origin='o')).limit,p.ONCE)

    def test_no_always_for_context_or_read(self):
        for op,args,extra in [('browser_tab',dict(operation='read'),dict(session='tab1',origin='site')),
                              ('read_active_app',{},dict(pane='notes')),('device',dict(operation='audio'),{}),
                              ('manage_files',dict(operation='read',path='Projects/x.txt'),dict(file='f')),
                              ('library',dict(operation='history'),{})]:
            self.assertEqual(p.classify(op,args,extra).limit,p.TIMED)
        tab=lambda key:p.classify('browser_tab',dict(operation='read'),dict(session=key,origin='site')).key
        self.assertNotEqual(tab('s1'),tab('s2'))

    def test_folder_scope_and_draft_revision(self):
        self.host.ask_permission.return_value='always'
        self.send('manage_files',operation='create',path='Projects/a.txt',text='First')
        self.send('manage_files',operation='create',path='Projects/b.txt',text='Second')
        self.host.ask_permission.assert_called_once()
        self.send('manage_files',operation='append',path='Projects/a.txt',text='+')
        self.send('manage_files',operation='append',path='Projects/a.txt',text='+')
        self.assertEqual(self.host.ask_permission.call_count,2)
        self.host.ask_permission.return_value='deny'
        self.send('manage_files',False,operation='create',path='Downloads/c.txt',text='Third')
        f=self.home/'OS2121/Projects/a.txt'
        f.write_text('Manual')
        self.send('manage_files',False,operation='append',path='Projects/a.txt',text='+')
        self.assertNotIn('always',self.host.ask_permission.call_args.args[1])
        self.assertEqual(f.read_text(),'Manual')

    def test_changed_word_requires_new_permission(self):
        self.host.ask_permission.return_value='always'
        key=self.send('documents',operation='create',app='word',title='New',text='a').split()[-1]
        self.send('documents',operation='append',app='word',id=key,text='b')
        with self.con: self.con.execute('UPDATE word_drafts SET text=? WHERE id=?',('user',key))
        self.send('documents',False,operation='append',app='word',id=key,text='c')
        self.assertNotIn('always',self.host.ask_permission.call_args.args[1])

    def test_preferences_revoke_and_scope(self):
        self.settings('setup',accept=False)
        self.settings('setup')
        self.assertFalse(self.settings('read')['permanent'])
        data=self.settings('routine')
        self.assertEqual(len(data['permanent']),len(p.ROUTINE))
        self.assertFalse(self.book.dashboard(self.con,'b'*32)['permanent'])
        self.settings('end')
        self.send('open_app',app='settings')
        self.host.ask_permission.assert_not_called()
        self.settings('remove',id=p.Rule('windows').key)
        self.send('open_app',app='settings')
        self.host.ask_permission.assert_called_once()
        self.assertFalse(self.settings('revoke')['permanent'])
        self.assertFalse(self.settings('clear')['reviews'])

    def test_folder_settings(self):
        self.settings('folder',kind='new_files',folder='Projects')
        self.send('manage_files',operation='mkdir',path='Projects/Test')
        self.host.ask_permission.assert_not_called()
        self.assertFalse(self.settings('configure',blocked=['documents'])['permanent'])
        self.settings('configure',blocked=[])
        for name in ['Shared','Chats','/tmp','Projects/../Downloads','Projects/.private']:
            with self.assertRaises(ValueError): self.settings('folder',kind='new_files',folder=name)

    def test_update_catalog(self):
        import update_check
        root=str(ROOT/'apt-apps/dists/stable')+'/'
        with patch.object(update_check,'KEY',str(ROOT/'release/archive-verification-public.asc')):
            with patch.object(update_check,'fetch',side_effect=lambda path:Path(path).read_bytes()):
                self.assertRegex(update_check.candidate(root,'arm64'),r'^[0-9.]+-[0-9]+$')
            with patch.object(update_check,'fetch',side_effect=lambda path:Path(path).read_bytes() if path.endswith('InRelease') else b'changed'):
                with self.assertRaises(ValueError): update_check.candidate(root,'arm64')
