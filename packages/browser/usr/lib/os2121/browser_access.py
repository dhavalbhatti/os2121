"""OS-owned policy for the paired, regular Chromium profile."""
import json
import re
import socket
import time
import uuid
from contextlib import closing
from urllib.parse import quote_plus,urlsplit

import ai_access
import security60
from common import RUNTIME,database,launch,note_event,states

IDENTITY='aiggicneimafidjcmhfekfmfaaiahfcf'
SETUP='chrome-extension://'+IDENTITY+'/setup.html'
ACTIONS={'open':('launch','open'),'search':('search',),'read':('read','headings','selection'),
         'navigate':('follow','up','down','find','back','forward','reload','play','pause','click'),
         'tabs':('tabs','switch','close'),'forms':('fill',)}
ENGINES={'google':'https://www.google.com/search?q=', 'yahoo':'https://search.yahoo.com/search?p=',
         'youtube':'https://www.youtube.com/results?search_query='}
ERROR='Open Settings → Security & Privacy → Browser Access to connect Chromium.'
TOKEN=re.compile('[a-f0-9]{32}')
HOST=re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}')


def public_url(value):
    if (not isinstance(value,str) or len(value)>2048 or not value.startswith('https://')
            or not value.isascii() or not value.isprintable() or ' ' in value or '\\' in value):
        raise ValueError('Choose a public HTTPS address.')
    host=urlsplit(value).netloc.lower()
    if (not HOST.fullmatch(host) or host.endswith(('.local','.internal','.localhost','.home','.lan','.onion'))
            or re.search(r'(?i)(?:[?&#/]|^)(?:access_token|token|passw(?:or)?d|session|auth|otp|code|signature|secret)=',value)):
        raise ValueError('Private, nonstandard or sign-in addresses are unavailable.')
    return 'https://'+host


def prepare(con):
    con.execute('CREATE TABLE IF NOT EXISTS browser55(account TEXT PRIMARY KEY, config TEXT NOT NULL)')


def store(con,account,config):
    prepare(con)
    con.execute('INSERT OR REPLACE INTO browser55 VALUES(?,?)',(account,json.dumps(config)))


def clear(con,account):
    store(con,account,dict(state='off'))


def load(con,account):
    prepare(con)
    row=con.execute('SELECT config FROM browser55 WHERE account=?',(account,)).fetchone()
    return json.loads(row[0]) if row else dict(state='new')


def endpoint(profile):
    if not TOKEN.fullmatch(profile):raise ValueError(ERROR)
    return RUNTIME/('browser-'+profile+'.sock')


def connected(path):
    if not path.is_socket():return False
    try:
        with open('/proc/net/unix',encoding='utf-8',errors='replace') as sockets:
            return any(row.rstrip().endswith(' '+str(path)) for row in sockets)
    except OSError:return True


def manage(con,account,action,params,desktop):
    subject=security60.identity('chatgpt',account)
    blocked=bool({'browser','chromium','provider'}.intersection(security60.disabled(con,subject)))
    if action=='connect':security60.check(con,subject,('browser','chromium'))
    if action in ('disable','later'):
        if action=='disable':desktop.revoke()
        clear(con,account)
        note_event(con,'Browser Access','Disabled' if action=='disable' else 'Setup deferred')
    elif action=='connect':
        if blocked:raise ValueError('Allow browser requests under AI access first.')
        caps,sites,mode=params.get('caps'),params.get('sites'),params.get('mode')
        if (not isinstance(caps,list) or not caps or not all(c in ACTIONS for c in caps)
                or mode not in ('once','ten','always') or not isinstance(sites,list) or not 1<=len(sites)<=48):
            raise ValueError('Choose actions and websites first.')
        if sites!=['*']:sites=sorted(set(public_url(site) for site in sites))
        desktop.revoke()
        nonce=uuid.uuid4().hex
        store(con,account,dict(state='pending',mode=mode,sites=sites,caps=sorted(set(caps)),
                               nonce=nonce,until=time.time()+600))
        con.commit()
        # The extension opens its own private options page. No setup token in browser history.
        launch(['chromium','--no-first-run','--new-window'])
    elif action!='status':raise ValueError('Unknown browser setting.')
    cfg=load(con,account)
    result={k:cfg[k] for k in ('state','caps','mode','sites') if k in cfg}
    if cfg['state']=='pending' and time.time()>cfg['until']:result['state']='expired'
    if cfg['state']=='paired':
        path=endpoint(cfg['profile'])
        result['connected']=connected(path)
        try:result['health']=json.loads(path.with_suffix('.json').read_text())
        except (ValueError,OSError):pass
    return dict(result,account=account,blocked=blocked)


def pending(con,account):
    security60.check(con,security60.identity('chatgpt',account),('browser','chromium'))
    cfg=load(con,account)
    if (cfg['state']!='pending' or cfg.get('until',0)<=time.time() or states(con)['workspace']!='chatgpt'
            or 'browser' in ai_access.policy(con,account)['blocked']):
        return {}
    return {'nonce':cfg['nonce']}


def pair(con,account,request):
    security60.check(con,security60.identity('chatgpt',account),('browser','chromium'))
    cfg=load(con,account)
    if (states(con)['workspace']!='chatgpt' or 'browser' in ai_access.policy(con,account)['blocked']
            or cfg.get('state')!='pending' or cfg['until']<time.time()
            or request.get('nonce')!=cfg['nonce']):
        raise ValueError('Setup expired or the account changed. Start again in Settings → Security & Privacy.')
    if request['type']=='pair':
        profile=request['profile']
        if not TOKEN.fullmatch(profile) or request.get('sites')!=cfg['sites']:
            raise ValueError('Site selection changed. Please reconnect.')
        cfg.update(profile=profile,state='paired',revision=uuid.uuid4().hex)
        del cfg['nonce'],cfg['until']
        store(con,account,cfg)
        note_event(con,'Browser Access','Connected to Chromium')
    return {k:cfg[k] for k in ('caps','sites','mode')}


def parse(args):
    op=args.get('operation')
    cap=next((c for c,ops in ACTIONS.items() if op in ops),None)
    if not cap:raise ValueError('Unsupported browser operation.')
    expected={'operation'}
    expected.update({'open':['url'],'search':['query','engine'],'find':['query'],
                     'fill':['target','value'],'click':['target'],'follow':['target']}.get(op,[]))
    if op in ('switch','close') or ('tab' in args and op not in ('launch','tabs','open','search')):
        expected.add('tab')
    if set(args)!=expected or any(not isinstance(v,str) or not v.strip() or not v.isprintable() or len(v)>2048 for v in args.values()):
        raise ValueError('Check the browser command and its arguments.')
    for key in ('tab','target'):
        if key in args and not TOKEN.fullmatch(args[key]):raise ValueError('Read the tab or page again for current targets.')
    if len(args.get('query',''))>400 or len(args.get('value',''))>600:raise ValueError('Use shorter text.')
    cmd=args.copy()
    if op=='search':
        if args['engine'] not in ENGINES:raise ValueError('Choose Google, Yahoo or YouTube.')
        cmd['url']=ENGINES[args['engine']]+quote_plus(args['query'])
    if 'url' in cmd:public_url(cmd['url'])
    return cap,cmd


def exchange(path,payload,timeout=15):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        client.connect(str(path))
        client.sendall(json.dumps(payload).encode()+b'\n')
        with client.makefile('rb') as stream:line=stream.readline(90000)
        if not line.endswith(b'\n'):raise ValueError('Chromium disconnected. Check the tab before retrying.')
        result=json.loads(line)
        if not result.get('ok'):raise ValueError(result.get('error','Browser request declined.')[:260])
        return result


class PairRequired(ValueError):
    """Only the shell can offer setup. The user chooses permissions."""


def execute(account,args,valid,approve):
    args=args.copy()
    review=args.pop('_review',None)=='required'
    cap,cmd=parse(args)
    op=cmd['operation']
    with closing(database()) as con:
        subject=security60.identity('chatgpt',account)
        revision=security60.authorize(con,subject,'browser',args)
        cfg=load(con,account)
        if cfg['state']!='paired':
            if cfg['state'] not in ('new','off','pending'):raise ValueError(ERROR)
            if op not in ('launch','open','search'):
                raise PairRequired('This action needs access to the page. In Browser Access, choose the sites and actions, then select Continue in Chromium and Allow in Chromium.')
            # An explicit one-time launch gives no page or tab rights. Even if a
            # previous grant is cached, never reuse it for an unpaired request.
            def recheck():
                if (not valid() or revision!=security60.authorize(con,subject,'browser',args)
                        or cfg!=load(con,account) or states(con)['workspace']!='chatgpt'):
                    raise ValueError('The workspace or Chromium permissions changed.')
            recheck()
            if op=='launch':
                launch(['chromium','--no-first-run','--new-window'])
                return 'Asked Chromium to open a window. No page access granted.'
            url=cmd['url']
            origin=public_url(url)
            if len(url)>2048:raise ValueError('Use a shorter search or website address.')
            approve(cap,origin,'Open this exact address in Chromium once? The site may receive your query.\n'+url,'once')
            recheck()
            launch(['chromium','--no-first-run','--new-tab',url])
            return 'Sent the approved address to Chromium. Page loading and contents are unverified.'
        if cap not in cfg['caps']:raise ValueError('This browser action is disabled in Settings → Security & Privacy → Browser Access.')
        if 'tab' in cmd and 'tabs' not in cfg['caps']:
            raise ValueError('Enable tab management first.')
        if op in ('fill','click','follow') and 'read' not in cfg['caps']:
            raise ValueError('Enable reading before choosing page controls.')
        def check():
            if (not valid() or security60.authorize(con,subject,'browser',args)!=revision or states(con)['workspace']!='chatgpt' or cfg!=load(con,account)
                    or 'browser' in ai_access.policy(con,account)['blocked']):
                raise ValueError('Browser Access ended. No further actions allowed.')
        check()
        path=endpoint(cfg['profile'])
        available=connected(path)
        if not available:
            if 'open' not in cfg['caps']:raise ValueError('Open the paired Chromium profile first.')
            if cfg['mode']!='always':approve('open','Chromium','Launch Chromium',cfg['mode'])
            check()
            launch(['chromium','--no-first-run','--new-window'])
            for i in range(80):
                if connected(path):break
                time.sleep(.15)
                if i%8==0:check()
            else:raise ValueError('Chromium did not connect. Restart Chromium, then check Browser Access under Privacy.')
        check()
        request=dict(command=cmd,sites=cfg['sites'],titles='read' in cfg['caps'])
        preview=exchange(path,dict(request,phase='preview'))
        origin=preview.get('origin','Chromium')
        if origin!='Chromium':public_url(origin)
        destination=preview.get('destination')
        if destination:public_url(destination)
        level=cfg['mode']
        if op=='fill' and level=='always':level='ten'
        if (review or op in ('click','close','back','forward','reload') or preview.get('confirm')
                or (destination and cfg['sites']!=['*'] and public_url(destination) not in cfg['sites'])):
            level='once'
        if level!='always':
            detail=preview.get('detail',op)[:1200]
            if review:detail='This task has accessed other content. Review what will go to the website.\n'+detail
            if destination:detail+='\n'+destination
            if len(detail)>3400:raise ValueError('Review this destination manually.')
            if op=='fill':detail+='\nText to enter (the site may receive it immediately)\n'+cmd['value']
            check()
            approve(cap,origin,detail,level)
        check()
        result=exchange(path,dict(request,phase='apply',ticket=preview['ticket']))
        check()
        with con:
            if 'memory' not in ai_access.policy(con,account)['blocked']:
                note_event(con,'Chromium · '+op,'Completed')
        return result['content'][:14500]
