"""Test the signed-in desktop tools on a disposable home directory."""
import json
import os
import sys
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import Mock,patch
from threading import RLock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'packages/platform/usr/lib/os2121'),str(ROOT/'packages/agents/usr/lib/os2121/agents')]
import common,conversation,intelligence,chatgpt,agent_actions


class DesktopIntelligence(TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,HOME=str(self.home),XDG_CONFIG_HOME=str(self.home/'config')))
        self.enterContext(patch.object(common,'DATA',self.home/'data'))
        self.enterContext(patch.object(common,'RUNTIME',self.home/'run'))
        self.review=self.enterContext(patch.object(intelligence,'review'))
        self.con=common.database()
        self.addCleanup(self.con.close)
        with self.con: common.set_setting(self.con,'workspace','chatgpt')

    def test_tool_contract(self):
        tools={t['name'] for t in chatgpt.tools()[0]['tools']}
        self.assertTrue({'manage_files','read_active_app','browser_tab','change_preference'}<=tools)
        self.assertEqual(tools,chatgpt.ALLOWED)
        for args in ({'shell':'x'},{'motion':'on','finish':'snow'},{'section':'Unknown'}):
            with self.assertRaises(ValueError):agent_actions.validate('change_preference',args)
        self.assertTrue(agent_actions.validate('change_preference',{'finish':'snow'}))

    def test_described_settings_match_validated_actions(self):
        tools={t['name']:t['parameters']['properties'] for t in chatgpt.tools()[0]['tools']}
        prefs=tools['change_preference']
        self.assertEqual(set(prefs),{'section','finish','motion'})
        for key,field in prefs.items():
            for value in field['enum']:
                agent_actions.validate('change_preference',{key:value})
                if key!='motion':
                    self.assertIn(value.replace('-',' ').lower(),' '.join(chatgpt.INSTRUCTIONS.lower().split()))
        self.assertEqual(set(tools['control_desktop']['operation']['enum']),{'mute','unmute','show_desktop'})
        self.assertEqual(tools['set_volume']['percent'],{'type':'integer','minimum':0,'maximum':100})
        for key in ('resolution','scale','account','network','microphone','privacy'):
            with self.assertRaises(ValueError):
                agent_actions.validate('change_preference',{key:'on'})

    def test_create_move_rename_and_no_replace(self):
        files=intelligence.files
        files(dict(operation='mkdir',path='Projects/Work'))
        files(dict(operation='create',path='Generated/report.md',text='content'))
        files(dict(operation='move',path='Generated/report.md',destination='Projects/Work/report.md'))
        files(dict(operation='rename',path='Projects/Work/report.md',destination='Projects/Work/test.md'))
        self.assertIn('test.md',files(dict(operation='list',path='Projects/Work')))
        with self.assertRaises(FileExistsError):
            files(dict(operation='create',path='Projects/Work/test.md',text='different'))
        files(dict(operation='create',path='Projects/Work/new.md',text='other'))
        with self.assertRaises(FileExistsError):
            files(dict(operation='rename',path='Projects/Work/new.md',destination='Projects/Work/test.md'))
        self.assertEqual((self.home/'OS2121/Projects/Work/test.md').read_text(),'content')
        self.assertEqual(self.review.call_count,8)

    def test_file_refusals(self):
        for bad in ('Projects/../file','/etc','Projects/.ssh','Shared/test\nfile','Projects//test'):
            with self.assertRaises(ValueError):intelligence.parts(bad)
        root=self.home/'OS2121/Projects'
        root.mkdir(parents=True)
        (root/'link').symlink_to(self.home)
        with self.assertRaises(OSError):
            intelligence.files(dict(operation='create',path='Projects/link/escape.txt',text='hi'))
        self.review.side_effect=ValueError('Declined')
        with self.assertRaises(ValueError):
            intelligence.files(dict(operation='mkdir',path='Projects/New'))
        self.assertFalse((root/'New').exists())

    def test_eclipse_reviewed_text(self):
        d=dict(provider='chatgpt',account='c'*32,app='files',text='Explain',reviewed='Just my selection',excerpt='Private pane')
        def ask(**options):
            with self.con:return conversation.dispatch(self.con,'ask',dict(d,**options))
        with patch.object(conversation,'call_client',return_value='ok') as client:
            ask()
            req=client.call_args.args[1]
            self.assertIn(d['reviewed'],req['text'])
            self.assertNotIn(d['excerpt'],str(req))
            self.assertNotIn(d['reviewed'],str(conversation.dispatch(self.con,'load',d)))
            for invalid in [dict(screen=True),dict(account=''),dict(reviewed='X'*6001),dict(reviewed=[])]:
                with self.assertRaises(ValueError):ask(**invalid)
            with patch.object(conversation,'preference',return_value=False):
                with self.assertRaises(ValueError):ask()
            self.assertEqual(client.call_count,1)

    def test_eclipse_recovery(self):
        import native
        def read():return native.dispatch(self.con,'state.get',{},None)
        self.assertFalse(read()['forceClassic'])
        for key in ['classic','largeText','contrast']:
            self.assertFalse(read()[key])
            with self.assertRaises(ValueError):common.set_setting(self.con,key,'False')
            common.set_setting(self.con,key,True)
            self.assertTrue(read()[key])
        path=self.home/'config/os2121/classic'
        path.parent.mkdir(exist_ok=True,parents=True)
        path.touch()
        self.assertTrue(read()['forceClassic'])
        path.unlink()
        self.assertFalse(read()['forceClassic'])

    def test_local_tasks_and_excerpt(self):
        params=dict(provider='chatgpt',account='a'*32,app='files',text='Read my folder',excerpt='Secret sample')
        def chat(action,**extra):
            with self.con:return conversation.dispatch(self.con,action,dict(params,**extra))
        with patch.object(conversation,'call_client',return_value='ok') as client:
            result=chat('ask')
            self.assertNotIn('Secret sample',client.call_args.args[1]['text'])
            self.assertIn('Secret sample',client.call_args.args[1]['excerpt'])
        for i in range(13):
            chat('checkpoint',session=result['session'],record=dict(workspace='chatgpt',layout=['files'],filesTab='Shared'))
        self.assertEqual(len(chat('tasks')),12)
        self.assertEqual(chat('tasks')[0]['record']['filesTab'],'Shared')
        self.assertFalse(chat('tasks',account='b'*32))
        chat('clearTasks')
        self.assertFalse(chat('tasks'))
        self.assertTrue(chat('load'))

    def test_session_grant_never_covers_writes(self):
        cls=agent_actions.DesktopActions
        actions=cls.__new__(cls)
        actions.busy=False
        actions.pending=None
        actions.guard=RLock()
        actions.generation=0
        actions.grant=''
        actions.session_available=True
        actions.host=Mock()
        actions.sender_account=Mock(return_value='a'*32)
        actions.consent=Mock(side_effect=['session',False,False,False])
        self.enterContext(patch.object(agent_actions,'unlocked',return_value=True))
        self.enterContext(patch.object(agent_actions.GLib,'timeout_add_seconds',return_value=88))
        def send(name,**args):
            val=Mock()
            val.unpack.return_value=('chatgpt',name,json.dumps(args))
            actions.request(Mock(),'sender','x','x','Request',val,Mock())
            actions.busy=False
            actions.pending=None
        send('open_app',app='settings')
        self.assertEqual(actions.grant,'a'*32)
        send('tile_apps',left='files',right='notes')
        self.assertEqual(actions.consent.call_count,1)
        send('create_note',title='example',text='text')
        send('change_preference',motion='off')
        self.assertEqual(actions.consent.call_count,3)
        self.assertEqual(actions.host.web.run_javascript.call_count,2)
        actions.login_event(None,None,None,None,'Lock',None)
        send('open_app',app='notes')
        self.assertEqual(actions.consent.call_count,4)
        self.assertFalse(actions.grant)
