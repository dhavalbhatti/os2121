"""Per-session grant lifecycle, image routing and denial checks without an account."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packages/platform/usr/lib/os2121'))
sys.path.insert(0,str(ROOT/'packages/agents/usr/lib/os2121/agents'))
import common,conversation,screen_service as screen,launcher,awareness

class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,{'HOME':str(self.root),'XDG_CONFIG_HOME':str(self.root/'.config'),
                                                'XDG_RUNTIME_DIR':str(self.root)}))
        self.enterContext(patch.object(common,'DATA',self.root/'data'))
        self.con=common.database()
        self.addCleanup(self.con.close)
        with self.con:
            common.set_setting(self.con,'workspace','chatgpt')
        self.host=screen.ScreenService()
        self.ask=Mock(return_value=True)
        self.ready=self.enterContext(patch.object(screen,'unlocked',return_value=True))
        self.capture=self.enterContext(patch.object(screen,'grab',side_effect=[
            {'jpeg':'image-one','pixels':'3456 × 2168'},{'jpeg':'image-two','pixels':'3456 × 2168'}]))
        self.client=self.enterContext(patch.object(conversation,'call_client',return_value='A desktop image'))
        self.params={'provider':'chatgpt','text':'What am I looking at right now?','app':'files'}

    def arm(self,mode='smart'):
        result=self.host.control(self.con,'arm',dict(provider='chatgpt',mode=mode),self.ask)
        return dict(self.params,display=mode,grant=result['grant'])

    def turn(self,params):
        return conversation.dispatch(self.con,'ask',params,self.host)

    def test_no_grant_no_image(self):
        with self.assertRaises(ValueError):
            self.turn(dict(self.params,display='smart',grant=0))
        self.client.assert_not_called()
        self.capture.assert_not_called()

    def test_cancel_authorization(self):
        self.ask.return_value=False
        with self.assertRaises(ValueError):
            self.arm()
        self.capture.assert_not_called()
        self.assertFalse(self.host.status('chatgpt')['mode'])

    def test_fresh_screen_for_each_approved_question(self):
        for name in ('image-one','image-two'):
            self.assertEqual(self.turn(self.arm())['pixels'],'3456 × 2168')
            payload=self.client.call_args.args[1]
            self.assertEqual(payload['frame'],name)
            self.assertIn('Active desktop app: files',payload['text'])
            self.assertNotIn('image-one',payload['text'])
        self.ask.assert_called_once()
        self.assertEqual(self.host.status('chatgpt')['frames'],2)
        self.turn(self.params)
        self.assertNotIn('frame',self.client.call_args.args[1])
        self.assertEqual(self.capture.call_count,2)
        for f in (self.root/'OS2121/Chats').glob('*.md'):
            self.assertNotIn('image-one',f.read_text())

    def test_stop_and_reauthorize(self):
        first=self.arm()
        self.host.control(self.con,'stop',self.params,self.ask)
        self.assertNotEqual(first['grant'],self.arm()['grant'])
        with self.assertRaises(ValueError):self.turn(first)
        self.client.assert_not_called()

    def test_expiry(self):
        with patch.object(screen.time,'clock_gettime',return_value=10):
            params=self.arm('session')
        with patch.object(screen.time,'clock_gettime',return_value=611),self.assertRaises(ValueError):
            self.turn(params)
        self.client.assert_not_called()

    def test_off_preserved(self):
        params=self.arm()
        awareness.preference({'provider':'chatgpt','enabled':False})
        with self.assertRaises(ValueError):self.turn(params)
        self.capture.assert_not_called()
        self.client.assert_not_called()

    def test_lock_revokes_grant(self):
        params=self.arm()
        self.ready.return_value=False
        with self.assertRaises(ValueError):self.turn(params)
        self.assertFalse(self.host.status('chatgpt')['mode'])
        self.client.assert_not_called()

    def test_stop_during_capture(self):
        def revoke(*_):
            self.host.reset()
            return {'jpeg':'discard','pixels':'800 × 600'}
        self.capture.side_effect=revoke
        with self.assertRaises(ValueError):self.turn(self.arm())
        self.client.assert_not_called()

    def test_no_cross_provider_or_mode(self):
        params=self.arm()
        with self.assertRaises(ValueError):self.turn(dict(params,provider='claude'))
        with self.assertRaises(ValueError):self.turn(dict(params,display='session'))
        self.client.assert_not_called()

    def test_preview_never_reaches_client(self):
        pixels=self.host.control(self.con,'preview',self.params,self.ask)
        self.assertEqual(pixels,'3456 × 2168')
        self.capture.assert_called_once_with('chatgpt',preview=True)
        self.assertFalse(self.host.status('chatgpt')['mode'])
        self.client.assert_not_called()

    def test_launcher_passes_image_in_memory_without_vendor_installer(self):
        image = base64.b64encode(b'\xff\xd8fixture\xff\xd9').decode()
        inp = json.dumps({'account':'a'*32,'text':'current view','frame':image})
        self.enterContext(patch.object(launcher.chatgpt_auth,'status',return_value={'connected':True}))
        self.enterContext(patch.object(launcher,'service',side_effect=AssertionError('CLI launched')))
        self.enterContext(patch.object(sys,'stdin',io.StringIO(inp)))
        with patch.object(launcher.chatgpt,'ask',return_value='fixture answer') as ask, redirect_stdout(io.StringIO()) as out:
            launcher.serve_prompt('chatgpt')
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[:3],('a'*32,'current view',image))
        # The turn-scoped handler must check account continuity before a tool runs.
        with patch.object(launcher.chatgpt_auth,'status',return_value={'connected':True,'account':'different'}):
            self.assertFalse(ask.call_args.args[3]('chatgpt',dict(op='open_app',arguments={'app':'notes'}))['ok'])
        self.assertEqual(json.loads(out.getvalue())['answer'],'fixture answer')
        self.assertFalse(list(self.root.rglob('selection.jpg')))
