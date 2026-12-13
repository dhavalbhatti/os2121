"""Offline protocol fixtures using a real loopback callback, signed test identity and mock cloud."""
import concurrent.futures
import hashlib
import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from urllib import error, parse, request

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packages/platform/usr/lib/os2121'))
sys.path.insert(0,str(ROOT/'packages/agents/usr/lib/os2121/agents'))
import chatgpt, chatgpt_auth as auth, common, conversation


class Connection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.signing.public_key()))
        cls.key.update(kid='test', use='sig')

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.tmp), XDG_CONFIG_HOME=str(self.tmp/'.config')))
        self.enterContext(patch.object(common, 'DATA', self.tmp/'data'))
        self.enterContext(patch.object(conversation,'sessions',{}))
        self.pool = self.enterContext(concurrent.futures.ThreadPoolExecutor(max_workers=2))
        self.enterContext(patch.object(auth,'document',side_effect=self.api))
        self.grants = auth.SCOPES
        self.client = 'oaiapp_fixture'
        self.subject = 'testing'
        self.bad_nonce = False
        self.denied = False
        self.exchange = 0

    def api(self, url, form=None, **kw):
        if url.endswith('/jwks.json'):
            return {'keys':[self.key]}
        if url.endswith('/models'):
            self.assertEqual(kw['bearer'], 'access')
            return dict(models=[dict(visibility='hide',slug='hidden'),dict(visibility='list',slug='desktop')])
        self.assertEqual(url, auth.TOKEN)
        self.assertEqual(form['client_id'],self.client)
        self.assertEqual(form['resource'],auth.API)
        if form['grant_type']=='refresh_token':
            self.assertNotIn('scope', form)
            self.assertEqual(form['refresh_token'],'refresh')
            return dict(expires_in=3600,access_token='next',refresh_token='rotated')
        self.exchange += 1
        self.assertEqual(self.params['redirect_uri'],form['redirect_uri'])
        self.assertEqual(form['code'],'fixture')
        code_challenge = hashlib.sha256(form['code_verifier'].encode()).digest()
        self.assertEqual(self.params['code_challenge'],base64.urlsafe_b64encode(code_challenge).decode().rstrip('='))
        claims = dict(iss=auth.ISSUER,aud=self.client,sub=self.subject,exp=int(time.time())+3600,
                      iat=int(time.time()),nonce='wrong' if self.bad_nonce else self.params['nonce'])
        return dict(scope=self.grants,expires_in=3600,access_token='access',refresh_token='refresh',
                    id_token=jwt.encode(claims, self.signing, algorithm='RS256',headers={'kid':'test'}))

    def browser(self, url):
        u = parse.urlsplit(url)
        self.assertEqual(u.hostname,'auth.openai.com')
        self.params = p = dict(parse.parse_qsl(u.query))
        self.assertEqual(p['ext_agent_host_id'],auth.read()['host'])
        self.assertEqual(parse.urlsplit(p['redirect_uri']).hostname,'127.0.0.1')
        self.assertEqual(p['code_challenge_method'],'S256')
        self.assertEqual(p['scope'],auth.SCOPES)
        result = dict(state=p['state'], code='fixture')
        if p['client_id']==auth.REGISTER:
            result['client_id'] = self.client
            self.assertEqual(p['agent_name_hint'],'OS2121 Magnesium')
        else:
            self.assertEqual(p['client_id'],self.client)
            self.assertNotIn('agent_name_hint',p)
        if self.denied:
            result['error']='access_denied'
        def callback():
            opener = request.build_opener(request.ProxyHandler({}))
            with self.assertRaises(error.HTTPError) as caught:
                opener.open(p['redirect_uri']+'?code=bad&state=no', timeout=3)
            self.assertEqual(caught.exception.code,400)
            with opener.open(p['redirect_uri']+'?'+parse.urlencode(result), timeout=3) as r:
                self.assertEqual(r.status,200)
                self.assertNotIn(b'fixture',r.read())
        self.done = self.pool.submit(callback)

    def login(self, key=''):
        try:
            auth.manage('login',key,self.browser)
        finally:
            self.done.result(timeout=5)
        return auth.status()['account']

    def test_login_refresh_reconnect_and_logout(self):
        key=self.login()
        self.assertEqual(self.exchange,1)
        self.assertNotIn('refresh',json.dumps(auth.status()))
        self.assertEqual((auth.directory()/'accounts.json').stat().st_mode & 0o777,0o600)
        self.assertEqual(auth.access(key),'access')
        host=auth.read()['host']
        self.assertEqual(auth.access(key,True),'next')
        self.assertEqual(auth.read()['profiles'][key]['tokens']['refresh_token'],'rotated')
        with patch.object(auth,'revoke',return_value=True):
            auth.manage('logout',key,None)
        self.assertFalse(auth.status()['connected'])
        self.assertNotIn('tokens',auth.read()['profiles'][key])
        self.assertEqual(self.login(key),key)
        self.assertEqual(auth.read()['host'],host)

    def test_refuse_wrong_nonce(self):
        self.bad_nonce=True
        with self.assertRaises(auth.Problem):
            self.login()
        self.assertFalse(auth.status()['connected'])

    def test_denial_does_not_exchange(self):
        self.denied=True
        with self.assertRaises(auth.Problem):
            self.login()
        self.assertEqual(self.exchange,0)

    def test_identity_only_cannot_chat(self):
        self.grants='openid profile email'
        with self.assertRaises(auth.Reauthorize):
            self.login()
        self.assertFalse(auth.status()['connected'])

    def test_returning_identity_must_match(self):
        key=self.login()
        self.subject='different'
        with self.assertRaises(auth.Problem):
            self.login(key)
        self.assertEqual(auth.read()['profiles'][key]['subject'],'testing')

    def test_account_scoped_history_after_restart(self):
        key=self.login()
        with common.database() as con, patch.object(conversation,'call_client',return_value='OK') as client:
            common.set_setting(con,'workspace','chatgpt')
            params=dict(provider='chatgpt', account=key, text='what section?', app='settings',
                        visible=['settings','notes','unexpected'],section='Display')
            conversation.dispatch(con,'ask',params)
            self.assertNotIn('Current section: Display',client.call_args.args[1]['text'])
            import permissions
            permissions.persist(con,key,permissions.Rule('app_names'))
            conversation.dispatch(con,'ask',params)
            self.assertIn('Current section: Display',client.call_args.args[1]['text'])
            self.assertNotIn('unexpected',client.call_args.args[1]['text'])
        con.close()
        conversation.sessions.clear()
        with common.database() as con:
            self.assertEqual(conversation.dispatch(con,'load',params)[0]['reply'],'OK')
            self.assertEqual(conversation.dispatch(con,'load',dict(params,account='f'*32)),[])
            conversation.dispatch(con,'new',params)
            self.assertEqual(conversation.dispatch(con,'load',params),[])
        con.close()

    def test_switch_separates_registrations(self):
        first=self.login()
        self.client='oaiapp_two'
        second=self.login()
        self.assertNotEqual(first,second)
        with self.assertRaises(auth.Reauthorize):
            auth.access(first)
        auth.manage('select',first,None)
        self.assertEqual(auth.status()['account'],first)

    @staticmethod
    def event(items):
        obj = dict(type='response.completed',response=dict(status='completed',output=items))
        return io.BytesIO(('event: response.completed\ndata: '+json.dumps(obj)+'\n\n').encode())

    def test_conversation_tools_and_image(self):
        key=self.login()
        action=dict(type='function_call', namespace='magnesium',name='open_app',call_id='1',arguments='{"app":"settings"}')
        response=dict(type='message', content=[dict(type='output_text',text='Settings is open.')])
        handle = Mock(return_value=dict(ok=True,message='Opened Settings.'))
        with patch.object(auth,'fetch',side_effect=[self.event([action]),self.event([response])]) as fetch:
            answer=chatgpt.ask(key,'Please show my settings','jpegdata',handle)
        self.assertEqual(answer,'Settings is open.')
        handle.assert_called_once_with('chatgpt',dict(op='open_app',arguments={'app':'settings'}))
        req=fetch.call_args.kwargs['body']
        self.assertEqual(req['tools'][0]['type'],'namespace')
        self.assertTrue(req['stream'])
        self.assertFalse(req['store'])
        self.assertEqual(req['model'],'desktop')
        self.assertEqual(req['input'][0]['content'][1]['image_url'],'data:image/jpeg;base64,jpegdata')
        self.assertEqual(req['input'][-1]['type'],'function_call_output')

    def test_followup_reviewed_frame_is_a_model_image_only(self):
        key=self.login()
        action=dict(type='function_call',namespace='magnesium',name='computer',call_id='1',
                    arguments=json.dumps(dict(operation='view',app='desktop')))
        response=dict(type='message',content=[dict(type='output_text',text='Reviewed.')])
        frame=base64.b64encode(bytes.fromhex('ffd8ffd9')).decode()
        handle=Mock(return_value=dict(ok=True,message='Reviewed',frame=frame))
        with patch.object(auth,'fetch',side_effect=[self.event([action]),self.event([response])]) as fetch:
            self.assertEqual(chatgpt.ask(key,'Review',None,handle),'Reviewed.')
        sent=fetch.call_args.kwargs['body']['input']
        self.assertEqual(sent[-1]['content'][-1]['image_url'],'data:image/jpeg;base64,'+frame)
        self.assertNotIn(frame,sent[-2]['output'])
        self.assertNotIn('frame',sent[-2]['output'])

    def test_no_partial_actions_or_unapproved_tools(self):
        key=self.login()
        handle=Mock()
        action=dict(type='function_call',namespace='magnesium',name='shell',call_id='1',arguments='{}')
        for result in (self.event([action]),io.BytesIO(b'data: {"type":"response.output_text.delta","delta":"hello"}\n\n'),
                       io.BytesIO(b'data: {"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}\n\n')):
            with patch.object(auth,'fetch',return_value=result),self.assertRaises(auth.Problem):
                chatgpt.ask(key,'help',None,handle)
        handle.assert_not_called()

    def test_missing_pane_at_limit_still_summarizes(self):
        key=self.login()
        calls=[dict(type='function_call',namespace='magnesium',name='computer',call_id=str(i),
                    arguments='{"operation":"inspect","app":"desktop"}') for i in range(19)]
        calls.append(dict(type='function_call',namespace='magnesium',name='read_active_app',call_id='20',arguments='{}'))
        handle=Mock(side_effect=[dict(ok=True,message='Checked')]*19+[dict(ok=False,unavailable=True,message='Missing')])
        answer=dict(type='message',content=[dict(type='output_text',text='Desktop checked. No pane.')])
        with patch.object(auth,'fetch',side_effect=[self.event(calls),self.event([answer])]) as fetch:
            self.assertEqual(chatgpt.ask(key,'Check desktop',None,handle),'Desktop checked. No pane.')
            self.assertEqual(fetch.call_args.kwargs['body']['tool_choice'],'none')
            self.assertEqual(handle.call_count,20)

    def test_long_turn_stops_at_decline(self):
        key=self.login()
        calls=[dict(type='function_call',namespace='magnesium',name='open_app',call_id=str(i),
                    arguments='{"app":"settings"}') for i in range(8)]
        handle=Mock(side_effect=[dict(ok=True,message='Opened.')]*6+[dict(ok=False,message='Declined.')])
        with patch.object(auth,'fetch',return_value=self.event(calls)):
            answer=chatgpt.ask(key,'Arrange my workspace',None,handle)
        self.assertEqual(handle.call_count,7)
        self.assertIn('Declined.',answer)
        self.assertIn('Completed',answer)
