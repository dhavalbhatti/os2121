"""Local AI policy shared by desktop, Chromium and the isolated provider brokers."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from common import database,states,PROVIDERS

APPS=('files','notes','word','settings','calculator','history','builder','library','store','chromium')
CHANNELS=('screen','microphone','clipboard','context','documents','settings','windows','projects','browser','memory','computer','pointer','keyboard','developer')
TOOLS={'computer':'computer','developer':'developer','open_app':'windows','tile_apps':'windows','show_desktop':'windows','create_note':'documents',
    'manage_files':'documents','documents':'documents','save_draft':'documents','share_selected_text':'documents',
    'read_active_app':'context','share_window_context':'screen','change_preference':'settings','set_volume':'settings',
    'system_information':'settings','open_updates':'settings','check_updates':'settings','control_desktop':'settings',
    'device':'settings','activity':'memory','browser':'browser','browser_tab':'browser','library':'projects',
    'workspace':'windows','run_task':'plan','auth_browser':'browser'}
BLOCKED='AI access is paused or restricted. Open Security & Privacy to review access.'
MODES=('normal','paused','disabled','lockdown','hold')
NETWORK='org.freedesktop.NetworkManager'


def prepare(con):
    con.execute('CREATE TABLE IF NOT EXISTS guard60(k TEXT PRIMARY KEY,v TEXT NOT NULL)')
    con.execute('CREATE TABLE IF NOT EXISTS security_events60(id INTEGER PRIMARY KEY, stamp INTEGER, subject TEXT, event TEXT, result TEXT)')


def get(con,key,default=None):
    prepare(con)
    row=con.execute('SELECT v FROM guard60 WHERE k=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(con,key,value):
    prepare(con)
    con.execute('INSERT OR REPLACE INTO guard60 VALUES(?,?)',(key,json.dumps(value)))


def audit(con,subject,event,outcome):
    # Only internal labels. No prompts, paths, page contents, domains or undo payloads.
    prepare(con)
    if subject.startswith('chatgpt/') and 'memory' in disabled(con,subject):return
    con.execute('INSERT INTO security_events60(stamp,subject,event,result) VALUES(?,?,?,?)',
                (int(time.time()),subject,event,outcome))
    con.execute('DELETE FROM security_events60 WHERE id<=(SELECT max(id)-300 FROM security_events60) OR stamp<?',
                (int(time.time())-86400*get(con,'days',7),))


def identity(provider,account=''):
    if provider=='chatgpt':
        if not re.fullmatch('[0-9a-f]{32}',account or ''):raise ValueError('Sign in to ChatGPT first.')
        return provider+'/'+account
    if provider not in PROVIDERS:raise ValueError('Choose an AI workspace.')
    return provider


def disabled(con,subject):
    blocked=set(get(con,'deny/'+subject,[]))
    if subject.startswith('chatgpt/'):
        import ai_access
        blocked.update(ai_access.policy(con,subject.split('/')[1])['blocked'])
    return blocked


def verify_owner():
    from screen_service import unlocked
    if not unlocked():raise ValueError('Unlock your active local session first.')
    pid=os.getpid()
    start=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
    try:
        subprocess.run(['/usr/bin/pkcheck','--action-id','com.os2121.security.verify','--process',
                        f'{pid},{start},{os.getuid()}','--allow-user-interaction'],
                       stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                       timeout=90,check=True)
    except (OSError,subprocess.SubprocessError):
        raise ValueError('Local account verification was cancelled or unavailable.') from None
    if not unlocked():raise ValueError('Your desktop session changed.')


def required(tool,args):
    if tool not in TOOLS:raise ValueError('Unregistered AI capability.')
    op=args.get('operation','')
    needs={TOOLS[tool]}
    if tool=='computer':
        from computer_use import validate,scopes
        validate(args)
        needs.update(scopes(args))
    if tool=='developer':
        if op not in ('list','read','replace','diff','test','export','reset'):
            raise ValueError('Unsupported development action.')
        needs.update(('files','documents','projects'))
    if tool=='control_desktop' and op=='show_desktop':needs={'windows'}
    if tool=='open_app':needs.add(args.get('app'))
    if tool=='tile_apps':needs.update((args.get('left'),args.get('right')))
    if tool=='documents':
        needs.add(args.get('app'))
        if op=='export':needs.add('files')
    if tool in ('manage_files','save_draft','share_selected_text'):needs.add('files')
    if tool=='create_note':needs.add('notes')
    if tool in ('browser','browser_tab','auth_browser'):
        needs.add('chromium')
        if op in ('launch','open','search'):needs.add('windows')
        if op in ('click','follow','up','down'):needs.add('pointer')
        if op in ('fill','fill_search'):needs.add('keyboard')
    if tool in ('share_window_context','read_active_app'):needs.add('context')
    if tool in ('system_information','open_updates','change_preference','device','check_updates','set_volume'):needs.add('settings')
    if tool=='library':
        needs.add('library')
        if op=='search':needs.add('files')
        if op=='history':needs.add('history')
        if op=='extensions':needs.add('store')
        if op=='apps':needs.add('builder')
        if op=='projects':needs.add('files')
    if tool=='activity':needs.add('history')
    if tool=='workspace':
        group={'show_folder':'files','show_note':'notes','show_word':'word','build':'builder',
               'calculate':'calculator','extension':'store','resolution':'settings','scale':'settings',
               'project_save':'files','project_open':'files','live':'context'}
        if op in ('minimize','close','clean_status'):needs.add(args.get('app'))
        elif op in group:
            needs.discard('windows')
            needs.add(group[op])
        else:raise ValueError('Unregistered desktop operation.')
    if None in needs or not needs<=set(APPS+CHANNELS+('plan',)):raise ValueError('Unsupported application.')
    return needs


def level(con):
    if get(con,'mode','normal')!='normal':return get(con,'mode')
    if get(con,'remote',0):return 'hold'
    network=get(con,'network','')
    return 'normal' if network and network in get(con,'known',[]) and get(con,'inspected',False) else 'caution'


def check(con,subject='',needs=()):
    if get(con,'mode','normal')!='normal' or get(con,'remote',0):raise ValueError(BLOCKED)
    if subject:
        denied=disabled(con,subject)
        if 'provider' in denied or denied.intersection(needs):raise ValueError(BLOCKED)
        # A whole-screen view, restored layout or active excerpt could cross an app block.
        if (denied.intersection(APPS) or "browser" in denied) and set(needs).intersection(('screen','context','layout')):
            raise ValueError('App restrictions prevent sharing the entire view or restoring this layout.')
    return get(con,'revision',0)


def authorize(con,subject,tool,args,verify=False):
    needs=required(tool,args)
    op=args.get('operation')
    if tool=='workspace' and op in ('project_save','project_open'):needs.add('layout')
    if tool=='activity' and op=='undo' and disabled(con,subject).intersection(APPS):
        raise ValueError('Review application restrictions before restoring an edit.')
    if tool in ('computer','developer') and not subject.startswith('chatgpt/'):
        raise ValueError('Use a signed-in ChatGPT workspace.')
    if tool=='computer' and op=='view':
        # A capture can include other apps, browsers and document windows.
        needs.update(('documents','memory','projects','browser','settings'))
    revision=check(con,subject,needs)
    if verify and ((tool=='device' and op in ('restart','shutdown','connect_network','connect_bluetooth','disconnect_bluetooth'))
            or (level(con)=='caution' and ((tool=='computer' and op in ('type','key')) or (tool=='browser' and op in ('click','fill'))
                 or (tool in ('documents','manage_files') and op in ('replace','move','rename'))))):
        verify_owner()
        if revision!=check(con,subject,needs):raise ValueError('Permissions changed. Request the action again.')
    return revision


def current(con):
    provider=states(con)['workspace']
    if provider not in PROVIDERS:return ''
    if provider!='chatgpt':return identity(provider)
    from native import dispatch
    info=dispatch(con,'agents.status',{},None)['chatgpt']
    return identity(provider,info['account']) if info.get('connected') else ''


def enforce_channel(con,channels):
    subject=current(con)
    if not subject and states(con)['workspace']=='chatgpt':
        # Local dictation works before provider login. No account context is sent.
        if set(channels)-{'microphone','clipboard'}:raise ValueError('Sign in to ChatGPT first.')
    return check(con,subject,channels)


def stop(desktop):
    import voice,conversation
    desktop.revoke()
    for provider in PROVIDERS:conversation.cancel(provider)
    with voice.lock:
        rec=voice.active
        if rec:
            rec.cancel.set()
            rec.stop.set()
            rec.data.update(state='cancelled',text='',level=0)
    from gi.repository import GLib
    def update():
        desktop.host.web.run_javascript('window.magnesiumEmergency?.()',None,None,None)
        return False
    GLib.idle_add(update)


def invalidate(con):
    put(con,'revision',get(con,'revision',0)+1)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='browser55'").fetchone():
        con.execute("UPDATE browser55 SET config=? WHERE json_extract(config,'$.state')='pending'",('{"state":"off"}',))


def interrupt(con,desktop,action):
    if not con.in_transaction:con.execute('BEGIN IMMEDIATE')
    if action not in ('stop','paused','disabled','lockdown','hold'):raise ValueError('Unknown protection.')
    old=get(con,'mode','normal')
    if action!='stop' and MODES.index(action)>MODES.index(old):put(con,'mode',action)
    invalidate(con)
    audit(con,'system',action,'Stopped')
    con.commit()
    stop(desktop)


def network_state():
    def lines(cmd):
        return subprocess.check_output(cmd,text=True,timeout=4,stderr=subprocess.DEVNULL,
             env={**os.environ,'LC_ALL':'C'}).strip().splitlines()
    network=''
    try:
        active=lines(['/usr/bin/nmcli','-t','-f','UUID,TYPE','connection','show','--active'])
        keys=sorted(line.partition(':')[0] for line in active if line.partition(':')[2] not in ('loopback','bridge','tun') and re.fullmatch('[a-f0-9-]{36}',line.partition(':')[0]))
        if keys:network=hashlib.sha256(('|'.join(keys)).encode()).hexdigest()
    except (OSError,subprocess.SubprocessError):pass
    try:
        sessions=lines(['/usr/bin/loginctl','list-sessions','--no-legend','--no-pager'])
        remote=0
        for line in sessions:
            parts=line.split()
            if len(parts)<2 or parts[1]!=str(os.getuid()):continue
            props=lines(['/usr/bin/loginctl','show-session',parts[0],'-p','Remote','-p','State'])
            if 'Remote=yes' in props and 'State=closing' not in props:remote+=1
        return network,remote,bool(sessions)
    except (OSError,subprocess.SubprocessError):return network,0,False


def refresh(con,desktop,observed):
    network,remote,checked=observed
    previous=get(con,'network',None)
    count=get(con,'remote',0)
    put(con,'inspected',checked)
    put(con,'network',network)
    if checked:put(con,'remote',remote)
    if remote and (count!=remote or get(con,'mode','normal')=='normal'):
        interrupt(con,desktop,'hold')
    elif previous!=network and previous is not None:
        audit(con,'system','Network profile changed','Recognized' if level(con)=='normal' else 'Review')
        invalidate(con)
        con.commit()
        stop(desktop)


def watch(desktop):
    from gi.repository import Gio,GLib
    queued=threading.Event()
    def changed(*unused):queued.set()
    def monitor():
        while True:
            queued.wait()
            time.sleep(.35)
            queued.clear()
            try:
                with closing(database()) as con,con:
                    refresh(con,desktop,network_state())
                def notify():
                    desktop.host.web.run_javascript('window.magnesiumSecurityChanged?.()',None,None,None)
                    return False
                GLib.idle_add(notify)
            except Exception as exc:
                print('Security status unavailable',type(exc).__name__)
    if getattr(desktop,'session_available',False):
        for name,iface,member in [('org.freedesktop.login1','org.freedesktop.login1.Manager','SessionNew'),
                                   ('org.freedesktop.login1','org.freedesktop.login1.Manager','SessionRemoved'),
                                   (NETWORK,'org.freedesktop.NetworkManager','StateChanged'),
                                   (NETWORK,'org.freedesktop.DBus.Properties','PropertiesChanged')]:
            def event(bus,sender,path,interface,signal,params,*args):
                if signal!='PropertiesChanged' or 'PrimaryConnection' in params.unpack()[1]:changed()
            desktop.system.signal_subscribe(name,iface,member,None,None,Gio.DBusSignalFlags.NONE,event)
    threading.Thread(target=monitor,daemon=True,name='security-session').start()
    changed()


def developer_seconds(con,desktop,subject):
    grant=getattr(desktop,'development',None)
    if not isinstance(grant,tuple):return 0
    account,generation,revision,end=grant
    if (subject,generation,revision)!=(account,desktop.generation,get(con,'revision',0)):return 0
    if get(con,'mode','normal')!='normal' or get(con,'remote',0):return 0
    return max(0,int(end-time.clock_gettime(time.CLOCK_BOOTTIME)))


def require_developer(con,desktop,subject):
    authorize(con,subject,'developer',{'operation':'list'})
    if not get(con,'inspected',False) or not developer_seconds(con,desktop,subject):
        raise ValueError('Enable Developer Mode locally in Settings → Security & Privacy for 15 minutes.')


def status(con,subject,desktop=None):
    import voice,conversation
    with voice.lock:
        recording=bool(voice.active and voice.active.data.get('state') in ('listening','processing'))
    with conversation.lock:running=list(conversation.running)
    network=get(con,'network','')
    known=get(con,'known',[])
    allowed=get(con,'deny/'+subject,[]) if subject else []
    days=get(con,'days',7)
    con.execute('DELETE FROM security_events60 WHERE stamp<?',(int(time.time())-days*86400,))
    rows=con.execute('SELECT stamp,event,result FROM security_events60 WHERE subject IN (?,?) AND stamp>=? ORDER BY id DESC LIMIT 80',
                     ('system',subject,int(time.time())-days*86400)).fetchall()
    return dict(developerSeconds=developer_seconds(con,desktop,subject),mode=get(con,'mode','normal'),level=level(con),recording=recording,running=running,
                network=bool(network),familiar=bool(network and network in known),known=len(known),
                checked=get(con,'inspected',False),remote=get(con,'remote',0),subject=subject,denied=allowed,
                revision=get(con,'revision',0),days=days,events=[list(r) for r in rows])


def manage(con,desktop,action,params):
    from screen_service import unlocked
    if action in ('stop','paused','disabled','lockdown'):
        interrupt(con,desktop,action)
        return True
    if not unlocked():raise ValueError('Unlock the current session.')
    if action=='summary':return dict(level=level(con))
    subject=current(con)
    if action=='shortcut':
        # Voice and typed shortcuts also go through the same account policy.
        command=params.get('command','')
        shortcuts={'open '+name:{name,'windows'} for name in APPS}
        shortcuts.update({'open browser':{'chromium','browser'},'open updates':{'settings'},
            'show desktop':{'windows'},'show windows':{'windows'},'tile notes and files':{'notes','files','windows'},
            'open workspace':{'browser','chromium'},'start focus':{'settings'},'stop focus':{'settings'},
            'resume my last task':{'memory','layout'},'resume last task':{'memory','layout'}})
        check(con,subject,shortcuts.get(command,()))
        return True
    if action=='status':
        refresh(con,desktop,network_state())
        return status(con,subject,desktop)
    if action not in ('developer','resume','remember','forget','rule','clear','retention'):raise ValueError('Unknown security request.')
    rev=get(con,'revision',0)
    if params.get('revision')!=rev or params.get('subject')!=subject:raise ValueError('Refresh Security & Privacy first.')
    network=get(con,'network','')
    rules=set(get(con,'deny/'+subject,[]))
    target=params.get('target')
    if action=='rule':
        if not subject or target not in APPS+CHANNELS+('provider',) or type(params.get('deny'))!=bool:
            raise ValueError('Choose an application or permission.')
        if params['deny']:rules.add(target)
        else:rules.discard(target)
    enable=action=='developer' and params.get('enable') is True
    if action=='developer':
        if type(params.get('enable')) is not bool or not subject.startswith('chatgpt/'):
            raise ValueError('Choose a signed-in ChatGPT account.')
        if enable:
            authorize(con,subject,'developer',{'operation':'list'})
            generation=desktop.generation
            if not desktop.session_available:raise ValueError('Session lock monitoring is unavailable.')
    if enable or action in ('resume','remember','clear','retention') or (action=='rule' and not params['deny']):
        if get(con,'remote',0):raise ValueError('End the remote session before restoring access.')
        verify_owner()
        if rev!=get(con,'revision',0) or subject!=current(con) or not unlocked():raise ValueError('Security state changed.')
    if action=='resume':
        fresh,remote,checked=network_state()
        if not checked or remote:raise ValueError('Confirm the local session and disconnect remote logins first.')
    if action=='remember':
        if not network or network!=network_state()[0]:raise ValueError('No stable network profile available.')
    if enable:
        _,remote,checked=network_state()
        if remote or not checked or generation!=desktop.generation or current(con)!=subject or not unlocked():
            raise ValueError('Verify the local session and end any remote logins first.')
    # Recheck under a write lock. A concurrent emergency stop or account
    # switch must win over a dialog that was waiting for local verification.
    if not con.in_transaction:con.execute('BEGIN IMMEDIATE')
    if rev!=get(con,'revision',0):raise ValueError('Security state changed. Refresh first.')
    if enable:
        authorize(con,subject,'developer',{'operation':'list'})
        put(con,'inspected',True)
    if action=='resume':put(con,'mode','normal')
    if action=='remember':
        put(con,'known',list(dict.fromkeys(get(con,'known',[])+[network]))[-16:])
    if action=='forget':put(con,'known',[])
    if action=='rule':
        put(con,'deny/'+subject,sorted(rules))
        if target in ('browser','chromium') and params['deny'] and subject.startswith('chatgpt/'):
            from browser_access import clear
            clear(con,subject.split('/')[1])
    if action=='retention':
        if params.get('days') not in (1,7,30):raise ValueError('Select a retention period.')
        put(con,'days',params['days'])
    if action=='clear':con.execute('DELETE FROM security_events60')
    invalidate(con)
    event=action
    if action=='rule':event+=' '+target
    if action=='developer':event+=' on' if enable else ' off'
    audit(con,subject if action in ('rule','developer') else 'system',event,'Blocked' if params.get('deny') else 'Updated')
    con.commit()
    if action=='developer':
        if enable:
            desktop.development=(subject,generation,rev+1,time.clock_gettime(time.CLOCK_BOOTTIME)+900)
        else:stop(desktop)
    if action in ('resume','rule','forget'):stop(desktop)
    return status(con,subject,desktop)
