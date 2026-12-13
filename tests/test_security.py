"""Local policy checks with isolated users and simulated Linux sessions."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]/'packages'
sys.path[:0]=[str(ROOT/(part+'/usr/lib/os2121')) for part in ('platform','browser')]
sys.path.insert(0,str(ROOT/'agents/usr/lib/os2121/agents'))
import common,security60 as guard,chatgpt,ai_access,browser_access,screen_service,controller,access_settings,permissions


class SecurityTests(unittest.TestCase):
    def setUp(self):
        home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(common,'DATA',home/'data'))
        self.con=common.database()
        self.addCleanup(self.con.close)
        self.account='a'*32
        self.subject=guard.identity('chatgpt',self.account)
        self.desktop=Mock()
        self.desktop.book=permissions.PermissionBook()
        self.enterContext(patch.object(screen_service,'unlocked',return_value=True))
        self.selected=self.enterContext(patch.object(guard,'current',return_value=self.subject))
        self.net=self.enterContext(patch.object(guard,'network_state',return_value=('net',0,True)))
        self.owner=self.enterContext(patch.object(guard,'verify_owner'))
        self.stop=self.enterContext(patch.object(guard,'stop'))
        with self.con:
            common.set_setting(self.con,'workspace','chatgpt')
            guard.refresh(self.con,self.desktop,self.net())

    def act(self,action,**params):
        params.setdefault('revision',guard.get(self.con,'revision',0))
        params.setdefault('subject',self.subject)
        with self.con:return guard.manage(self.con,self.desktop,action,params)

    def test_registry(self):
        self.assertFalse(chatgpt.ALLOWED-set(guard.TOOLS))
        for tool in chatgpt.intelligence.TOOLS:
            if tool['name']=='workspace':
                for op in tool['parameters']['properties']['operation']['enum']:
                    self.assertTrue(guard.required('workspace',dict(operation=op,app='files')))
        for name,args in [('unknown',{}),('open_app',dict(app='terminal')),('workspace',dict(operation='unknown'))]:
            self.assertRaises(ValueError,guard.authorize,self.con,self.subject,name,args)
        self.assertRaises(ValueError,guard.identity,'chatgpt','abc')
        self.assertRaises(ValueError,guard.identity,'unknown')
        policy=ET.parse(ROOT/'security/usr/share/polkit-1/actions/com.os2121.security.policy')
        self.assertEqual(policy.findtext('.//allow_active'),'auth_self')
        for role in ('allow_inactive','allow_any'):self.assertEqual(policy.findtext('.//'+role),'no')

    def test_per_account_rules_and_cross_app_controls(self):
        self.act('rule',target='notes',deny=True)
        self.owner.assert_not_called()
        for tool,args in [('open_app',dict(app='notes')),('tile_apps',dict(left='notes',right='files')),
                          ('documents',dict(operation='append',app='notes')),('create_note',{}),
                          ('read_active_app',{}),('workspace',dict(operation='project_open'))]:
            self.assertRaises(ValueError,guard.authorize,self.con,self.subject,tool,args)
        self.assertRaises(ValueError,self.act,'shortcut',command='open notes')
        guard.authorize(self.con,'chatgpt/'+'b'*32,'open_app',dict(app='notes'))
        guard.authorize(self.con,self.subject,'open_app',dict(app='files'))
        self.act('rule',target='notes',deny=False)
        self.owner.assert_called_once()
        guard.authorize(self.con,self.subject,'open_app',dict(app='notes'))

    def test_pause_lockdown_and_stale_dialog(self):
        for action in ('paused','disabled','lockdown','stop'):
            self.act(action)
            for subject in ('','claude','gemini',self.subject):
                self.assertRaises(ValueError,guard.check,self.con,subject)
        self.assertEqual(self.act('status')['mode'],'lockdown')
        self.assertRaises(ValueError,self.act,'resume',revision=0)
        self.owner.side_effect=lambda:guard.invalidate(self.con)
        self.assertRaises(ValueError,self.act,'resume')
        self.owner.side_effect=None
        self.assertEqual(self.act('resume')['mode'],'normal')

    def test_remote_hold_remains_after_disconnection(self):
        self.net.return_value=('net',1,True)
        self.assertEqual(self.act('status')['level'],'hold')
        self.stop.assert_called_once()
        self.assertRaises(ValueError,self.act,'resume')
        self.net.return_value=('net',0,True)
        self.assertEqual(self.act('status')['level'],'hold')
        self.assertEqual(self.act('resume')['mode'],'normal')
        self.owner.assert_called_once()

    def test_network_change_verification_and_consent(self):
        self.assertEqual(guard.level(self.con),'caution')
        guard.authorize(self.con,self.subject,'browser',dict(operation='fill'),verify=True)
        self.owner.assert_called_once()
        self.assertTrue(self.act('remember')['familiar'])
        self.owner.reset_mock()
        guard.authorize(self.con,self.subject,'browser',dict(operation='fill'),verify=True)
        self.owner.assert_not_called()
        guard.authorize(self.con,self.subject,'device',dict(operation='restart'),verify=True)
        self.owner.assert_called_once()
        self.net.return_value=('other',0,True)
        self.assertEqual(self.act('status')['level'],'caution')
        self.stop.assert_called_once()

    def test_scope_revoke_and_pending_setup(self):
        with self.con:
            browser_access.store(self.con,self.account,dict(state='pending',until=9999999999,nonce='e'*32))
        self.assertTrue(browser_access.pending(self.con,self.account))
        self.act('stop')
        self.assertEqual(browser_access.pending(self.con,self.account),{})
        self.act('rule',target='chromium',deny=True)
        for tool in ('browser','browser_tab'):
            self.assertRaises(ValueError,guard.authorize,self.con,self.subject,tool,dict(operation='read'))
        self.assertRaises(ValueError,browser_access.pending,self.con,self.account)
        self.assertRaises(ValueError,self.act,'rule',subject='claude',target='provider',deny=True)

    def test_denied_before_execution_and_private_audit(self):
        self.act('rule',target='files',deny=True)
        broker=controller.Controller(self.account)
        with patch.object(broker,'apply') as execute:
            result=broker.run(dict(op='manage_files',arguments=dict(operation='read',path='Projects/private.txt')),Mock(),lambda:True)
            self.assertFalse(result['ok'])
            execute.assert_not_called()
        events=self.act('status')['events']
        self.assertIn('Blocked',str(events))
        self.assertNotIn('private.txt',str(events))
        with self.con:
            ai_access.configure(self.con,self.account,['memory'])
            guard.audit(self.con,self.subject,'open app','Completed')
        self.assertEqual(self.act('status')['events'],events)
        self.assertRaises(ValueError,self.act,'retention',days=100)

    def test_first_login_offers_only_selected_groups(self):
        for i,preset in enumerate(('essential','balanced','advanced')):
            account=str(i)*32
            with self.con:
                common.set_setting(self.con,'accessPreset',preset)
                ask=Mock(return_value=True)
                access_settings.manage(self.con,self.desktop,'setup',{'account':account},lambda:account,ask)
                self.assertEqual(ask.called,preset!='essential')
                for kind,allowed in [('windows',preset!='essential'),('brightness',preset=='advanced')]:
                    self.assertEqual(bool(permissions.stored(self.con,account,permissions.Rule(kind))),allowed)
