"""Desktop checks use local fixtures. No VM, provider accounts or cloud requests."""
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLATFORM=ROOT/'packages/platform/usr/lib/os2121'
AGENTS=ROOT/'packages/agents/usr/lib/os2121/agents'
sys.path.insert(0,str(PLATFORM))
sys.path.insert(0,str(AGENTS))
import awareness, common, conversation, display, launcher
share=runpy.run_path(str(AGENTS/'window-share.py'))
with patch.dict(sys.modules,{'gi':Mock(), 'gi.repository':SimpleNamespace(GLib=None,Gtk=None)}):
    archive=runpy.run_path(str(ROOT/'packages/platform/usr/bin/os2121-chat-archive'))

class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,{'HOME':str(self.root),'XDG_CONFIG_HOME':str(self.root/'.config')}))
        self.enterContext(patch.object(common,'DATA',self.root/'data'))
        self.con=common.database()
        self.addCleanup(self.con.close)
        with self.con:
            common.set_setting(self.con,'workspace','chatgpt')

    def test_on_at_first_login_optout_retained_and_isolated(self):
        for key in common.PROVIDERS:
            self.assertTrue(awareness.preference({'provider':key}))
            self.assertTrue(share['enabled'](key))
        self.assertFalse(awareness.preference({'provider':'chatgpt','enabled':False}))
        self.assertFalse(share['enabled']('chatgpt'))
        self.assertTrue(share['enabled']('claude'))
        self.assertFalse(awareness.preference({'provider':'chatgpt'}))

    def test_disabled_screen_has_no_call(self):
        awareness.preference({'provider':'chatgpt','enabled':False})
        with patch.object(conversation,'call_client') as call, self.assertRaises(ValueError):
            conversation.dispatch(self.con,'ask',dict(provider='chatgpt',screen=True,text='describe'))
        call.assert_not_called()

    def test_in_bar_turns_and_resume(self):
        params={'provider':'chatgpt','text':'Desktop question','app':'notes'}
        with patch.object(conversation,'call_client',return_value='Local test answer') as client:
            r=conversation.dispatch(self.con,'ask',params)
            path=self.root/'OS2121/Chats'/r['file']
            self.assertIn('Local test answer',path.read_text())
            self.assertIn('Active desktop app: notes',client.call_args.args[1]['text'])
            conversation.dispatch(self.con,'ask',{**params,'text':'follow up'})
            self.assertIn('Local test answer',client.call_args.args[1]['text'])
            listing=conversation.dispatch(self.con,'list',params)
            self.assertEqual(len(listing),1)
            self.assertEqual(conversation.dispatch(self.con,'new',params),[])
            self.assertEqual(len(conversation.dispatch(self.con,'resume',{**params,**listing[0]})),2)
            with self.assertRaises(ValueError):
                conversation.dispatch(self.con,'ask',dict(provider='gemini',text='other'))
            self.assertEqual(client.call_count,2)

    def test_headless(self):
        for p in ('claude','gemini'):
            cmd,data=launcher.prompt_argv(p,'private prompt',True)
            self.assertNotIn('private prompt',' '.join(cmd))
            self.assertNotIn('chromium',' '.join(cmd))
            self.assertTrue('--print' in cmd or 'exec' in cmd)
        self.assertTrue(launcher.has_client('chatgpt'))
        self.assertIsNone(launcher.PROVIDERS['chatgpt'][1])
        with self.assertRaises(ValueError):
            launcher.install_client('chatgpt',[])

    def test_inbox_is_local_idempotent_and_reads_multiple_parts(self):
        archive['inbox']()
        chats=self.root/'OS2121/Chats'
        with zipfile.ZipFile(chats/'Inbox/export.zip','w') as z:
            for i in (1,2):
                z.writestr(f'conversations-{i}.json',json.dumps([{'title':f'Test {i}','mapping':{}}]))
            z.writestr('../unrelated','not a conversation')
        archive['inbox']()
        archive['inbox']()
        self.assertEqual(len(list(chats.glob('Conversations-*.json'))),2)
        self.assertFalse((chats/'unrelated').exists())

    def test_retina(self):
        self.assertEqual(display.automatic({'width':3456,'height':2168},'vmware')[0],2)
        self.assertEqual(display.automatic({'width':5120,'height':2880},'vmware')[0],2)
        self.assertEqual(display.automatic({'width':1280,'height':800},'vmware')[0],1)

    def test_greeter_and_tools(self):
        settings=ROOT/'packages/platform/etc/lightdm/lightdm.conf.d/80-os2121.conf'
        self.assertIn('greeter-hide-users=false',settings.read_text())
        self.assertNotIn('autologin',settings.read_text())
        self.assertIn('open-vm-tools-desktop',(ROOT/'packages/platform/DEBIAN/control').read_text())

if __name__=='__main__':
    unittest.main()
