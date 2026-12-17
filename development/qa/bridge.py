"""No real credentials, network, display or desktop actions."""
from pathlib import Path as P
import runpy,tempfile,os,time,contextlib,io,json,secrets,sys
from unittest.mock import patch
from types import SimpleNamespace as NS
root=P(__file__).resolve().parents[1]
agents=root/'build/os2121-agents/usr/lib/os2121/agents'
sys.path[:0]=[str(agents),str(root/'build/os2121-platform/usr/lib/os2121')]
import chatgpt,common,screen_service,security60
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
g=runpy.run_path(str(root/'build/os2121-agents/usr/bin/os2121-bridge'))['cycle'].__globals__
for file,h in g['PINS'].items():
    matches=list((root/'build').glob('*/'+file[1:]))
    assert matches and all(g['sha'](p.read_bytes())==h for p in matches)
def refused(op):
    try:op()
    except (g['Stop'],g['Pause'],g['Network']):return
    raise AssertionError('should decline')
assert g['BUILD']=='0.22.0-3'
def fake_fetch(url,bearer,body):
    assert bearer=='stub' and body['store'] is False and body['tools']==[] and len(body['input'])==1
    prompt=body['input'][0]['content']
    assert len(prompt)==1 and prompt[0]['type']=='input_text'
    text=prompt[0]['text'].splitlines()[-1]
    assert text=='ACK-'+j['challenge']
    return io.BytesIO(('data: '+json.dumps({'type':'response.completed','response':{'output':[dict(type='message',content=[dict(type='output_text',text=text)])]}})+'\n\n').encode())
fresh=lambda:secrets.token_hex(16)
def job(action):return dict(action=action,run=fresh(),challenge=fresh(),deadline=int(time.time())+250)
with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
    os.umask(0o077)
    d=P(tmp)
    assert d.stat().st_mode&0o077==0
    key=g['Key'].generate()
    (d/'device.ed25519').write_bytes(key.private_bytes(g['ser'].Encoding.Raw,g['ser'].PrivateFormat.Raw,g['ser'].NoEncryption()))
    flags=dict(connected=True,account='d'*32)
    fake=lambda *args:None
    accepted=[]
    def net(route,raw):
        seq=raw.split('|')
        sig=g['base64'].urlsafe_b64decode(seq[-1]+'==')
        key.public_key().verify(sig,raw.rsplit('|',1)[0].encode())
        assert flags['account'] not in raw
        if route=='poll':return dict(j,nonce=seq[5])
        accepted.append((seq[7],seq[9],seq[10]))
        return dict(accepted=g['sha'](raw.encode()),nonce=seq[5])
    stack.enter_context(patch.dict(g,DIR=d,PERMIT=d/'enabled-v2',transport=net,validate_host=fake,channel=fake))
    for module,name,func in [(chatgpt.auth,'access',lambda account:'stub'),(chatgpt,'choose_model',lambda *x:'offline'),(chatgpt.auth,'fetch',fake_fetch),(chatgpt.auth,'status',lambda:flags),(common,'DATA',d),(screen_service,'unlocked',lambda:True)]:
        stack.enter_context(patch.object(module,name,func))
    with contextlib.closing(common.database()) as db,db:
        db.execute('INSERT INTO settings VALUES(?,?)',('workspace','"chatgpt"'))
        security60.put(db,'deny/chatgpt/'+flags['account'],['browser'])
    _,pub,pin=g['identity']()
    assert g['session']()[2]=='110'
    grant=g['sha'](fresh().encode())
    def test(mode='alpha',binding=grant):
        return g['cycle'](key,mode,pub,g['BUILD'] if mode=='alpha' else g['PARENT'],g['session'],fake,binding)
    for mode in ['pilot','alpha']:
        for action in ['HEALTH','PING','HEALTH']:
            j=job(action);assert test(mode)
        assert accepted[-3:]==[('HEALTH','HEALTHY','110'),('PING','ACK','110'),('HEALTH','HEALTHY','110')],accepted
    print('PASS real packaged adapter under simulated transport, fixed text, no tools, both modes, three signed results per mode, policy flag isolation')
    j=job('PING')
    test('pilot')
    assert accepted[-1][1]=='LIMIT'
    for a in ('ACK','ACK','LIMIT'):
        j=job('PING');test()
        assert accepted[-1][1]==a
    with patch.dict(g,guarded_ping=lambda *args:sys.exit(10)):assert test()
    # A retry can use only its original opt-in. Old ledgers carry no binding.
    ledger=d/'requests-alpha.json'
    saved=json.loads(ledger.read_bytes())
    assert saved[j['run']]['grant']==grant and grant not in saved[j['run']]['msg']
    count=len(accepted)
    with patch.dict(g,guarded_ping=lambda *args:sys.exit(10)):
        refused(lambda:test(binding=g['sha'](fresh().encode())))
        del saved[j['run']]['grant']
        g['save'](ledger,json.dumps(saved).encode())
        refused(test)
    assert len(accepted)==count and json.loads(ledger.read_bytes())==saved
    print('PASS changed and unbound grants cannot reuse results or restart a consumed PING')
    j['challenge']=fresh()
    refused(test)
    j=job('SHELL');refused(test)
    j=job('PING');j['deadline']=1;refused(test)
    j=job('PING');j['extra']='other';refused(test)
    print('PASS local allowance, retry without a second model call, challenge mismatch, unregistered task, expiry, unexpected field')
    with patch.object(screen_service,'unlocked',lambda:False):refused(test)
    with patch.dict(flags,identityOnly=True):refused(test)
    with patch.object(chatgpt,'ask',lambda *a,**kw:a[3]('tool',{})):
        assert g['ask_once']('test',fresh())=='TOOL_REFUSED'
    with patch.object(chatgpt,'ask',lambda *a,**kw:'ACK'):
        assert g['ask_once']('test',fresh())=='NO_MATCH'
    with contextlib.closing(common.database()) as db,db:security60.put(db,'mode','paused')
    refused(test)
    print('PASS locked desktop, identity-only session, attempted tool call, unconfirmed answer and paused AI')
    # Exercise the command lifecycle without installing the bridge or creating any real grant.
    with contextlib.closing(common.database()) as db,db:security60.put(db,'mode','normal')
    stack.enter_context(patch.dict(g,HERE=P(g['__file__']).resolve()))
    stack.enter_context(patch.object(sys.stdin,'isatty',lambda:True))
    stack.enter_context(patch.object(os,'geteuid',lambda:1000))
    original_stat=P.stat
    def file_stat(p,*a,**kw):
        if p==g['HERE']:return NS(st_uid=0)
        return original_stat(p,*a,**kw)
    stack.enter_context(patch.object(P,'stat',file_stat))
    stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
    ctl=g['run']
    ctl('serve')
    assert not g['PERMIT'].exists()
    with patch('builtins.input',return_value=''):refused(lambda:ctl('enable'))
    assert not g['PERMIT'].exists()
    with patch('builtins.input',return_value='RUN'):ctl('enable')
    assert g['PERMIT'].exists() and flags['account'] not in g['PERMIT'].read_text()
    calls=[]
    def one_cycle(*args):
        if not calls:
            assert args[1]=='alpha' and args[2]==pub and args[3]=='0.22.0-3'
            assert args[4]()[-1]=='110'
            with patch.dict(flags,account='e'*32):refused(args[4])
            calls.append('subsequent login')
            ctl('off')
            refused(args[4])
            return False
        raise AssertionError('second request after opt-out')
    with patch.dict(g,cycle=one_cycle),patch.object(time,'sleep',lambda seconds:None):
        ctl('serve')
        ctl('serve')
    assert calls==['subsequent login'] and not g['PERMIT'].exists()
print('PASS service off by default, cancelled setup, explicit local opt-in, later login, account isolation, in-flight stop and no restart after revocation in simulated installed environment')
