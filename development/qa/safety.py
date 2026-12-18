"""Offline request lifetime and partial-result tests. No real display, identity or provider."""
import os,sys,json,threading,contextlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
os.chdir(Path(__file__).resolve().parents[1])
p=Path('build/os2121-platform/usr/lib/os2121')
ag=Path('build/os2121-agents/usr/lib/os2121/agents')
sys.path[:0]=[str(ag.resolve()),str(p.resolve())]
import chatgpt as cg,task_frames as tf,computer_use as cu,security60
assert 'developer' not in [d['name'] for d in cg.tools()[0]['tools']]
assert 'developer' in [d['name'] for d in cg.tools(True)[0]['tools']]
assert 'screen' in cu.scopes({'operation':'view','app':'desktop'})
for op in ['audit','inspect','survey']:
    assert not {'developer','screen'}.intersection(cu.scopes({'operation':op,'app':'desktop'}))
with patch.object(security60,'get',lambda db,k,default=None:default),patch.object(security60,'disabled',lambda db,who:set()):
    for op in ['audit','inspect','survey']:
        security60.authorize(None,'chatgpt/test','computer',dict(operation=op,app='desktop'))
    try:security60.require_developer(None,NS(),'chatgpt/test')
    except ValueError:pass
    else:raise AssertionError('Source guard absent')
print('PASS runtime checks use no developer or screen capability, source work stays gated')
class Inline:
    def __init__(self,target,daemon):self.target=target
    def start(self):self.target()
def fail(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('Unexpected approval')
def run(mode='smart',choice='frames',queued=False,changed=False):
    proc=NS(board_request=queued)
    captures=[];choices=[];returned=[];activity=[]
    service=NS(generation=4,capture=threading.Lock(),check=lambda *a:True)
    def ask(steps,options):
        choices.append(options)
        assert options==['manual','frames']
        return choice
    def grab(name):
        if changed:service.generation+=1
        captures.append(name)
        return dict(jpeg='mock')
    ui=NS(host=NS(sharing=service,web=NS(run_javascript=lambda *a:activity.append(a))),generation=7,ask_permission=ask)
    mocks={'gi.repository':NS(GLib=NS(idle_add=lambda fn,*args:fn(*args),Variant=lambda kind,v:v)),
           'screen_service':NS(grab=grab),'conversation':NS(current_turn=lambda account:proc)}
    def req():
        return tf.request(ui,'test','unique',8,lambda:True,NS(return_value=returned.append))
    with patch.dict(sys.modules,mocks),patch.object(threading,'Thread',Inline),patch.object(tf,'database',lambda:NS(close=lambda:None)),patch.object(tf.eclipse,'options',lambda *a:dict(profile=mode)),patch.object(tf.eclipse,'annotate',lambda *a:None):
        if mode=='restricted' or queued:
            req();req()
            assert not choices and not captures and returned==[(True,'manual')]*2
        elif choice=='deny':
            fail(req);fail(req)
            assert not captures and len(choices)==1
        elif choice=='manual':
            req();req()
            assert len(choices)==1 and not captures and returned==[(True,'manual')]*2
        elif changed:
            req()
            assert not returned[0][0] and 'mock' not in returned[0][1] and not service.capture.locked()
        else:
            req();req()
            assert len(choices)==len(activity)==1 and len(captures)==2 and returned==[(True,'frame:mock')]*2
            grant=proc.eclipse_stills
            assert 299<grant.until-tf.clock()<=300
            ui.generation+=1
            fail(req)
            ui.generation-=1
            with patch.object(tf,'clock',lambda:grant.until):fail(req)
            for _ in range(6):req()
            fail(req);assert len(captures)==8
for mode in ('custom','routine','restricted','smart','advanced'):run(mode)
run(queued=True);run(choice='deny');run(choice='manual');run(changed=True)
print('PASS profile and queue limits, explicit consent, manual selection reuse, decline, expiry, generation change and in-flight revocation')
def tool(id,name,**args):
    return dict(type='function_call',call_id=id,name=name,namespace='magnesium',arguments=json.dumps(args))
first=tool('a','computer',operation='audit',app='desktop')
next1=tool('b','computer',operation='view',app='desktop')
last=tool('c','open_app',app='calculator')
answer=dict(type='message',content=[dict(type='output_text',text='A measured result.')])
def exercise(case):
    status={};ran=[];requests=[]
    responses=[[first],[answer]] if case=='ok' else [[first,next1,last],[answer] if case=='blocked' else [last]]
    def fake_fetch(url,bearer,body):
        requests.append(json.loads(json.dumps(body)))
        if case=='interrupted' and len(requests)>1:raise TimeoutError()
        return contextlib.nullcontext(responses.pop(0))
    def handle(who,args):
        ran.append(args['op'])
        if len(ran)==1:return dict(ok=True,message='{}')
        return dict(ok=False,message='Declined.')
    with patch.object(cg.auth,'access',lambda k:'test'),patch.object(cg.auth,'fetch',fake_fetch),patch.object(cg,'choose_model',lambda *a:'fake'),patch.object(cg,'stream',lambda v:v):
        message=cg.ask('test','Review theme',None,handle,status)
    assert len(requests)==2 and status['completed']==(case=='ok')
    if case=='ok':
        assert message=='A measured result.' and ran==['computer']
    else:
        assert ran==['computer','computer'] and 'Partially completed' in message and 'Declined.' in message
        assert requests[-1]['tool_choice']=='none'
        assert [i['call_id'] for i in requests[-1]['input'] if i.get('type')=='function_call_output']==['a','b','c']
        if case=='blocked':assert 'A measured result.' in message
for case in ('ok','blocked','unexpected_tool','interrupted'):exercise(case)
print('PASS provider simulation, blocked steps halt remaining tools, text-only conclusion, interrupted follow-up, full success')
