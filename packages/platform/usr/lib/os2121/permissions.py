"""Access decisions belong to the Magnesium session, never to a model response."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import math
import threading
import time
import uuid

from common import database, now
import ai_access

TEN_MINUTES = 600
ONCE, TIMED, ALWAYS = 0, 1, 2
ROUTINE = {
    'windows':'Open, arrange and minimize built-in windows',
    'clean_close':'Close saved built-in windows',
    'calculator':'Use Calculator', 'appearance':'Change finish and motion',
    'volume':'Set volume up to 70% or mute speakers', 'brightness':'Set brightness between 20% and 90%',
    'system':'Check version, screen size and VMware status',
    'panels':'Open Settings pages and System Updates',
    'updates':'Check the signed desktop update catalog',
    'app_names':'Identify built-in apps and current section'
}
FOLDERS = {'show_folder':'Open this folder in Files', 'new_files':'Create new files and folders', 'names':'List filenames', 'search':'Search filenames including subfolders',
           'export':'Export new Word copies'}
NAMES = dict(ROUTINE, inspect_layout='Inspect layout in this app', scroll_view='Scroll this app', **FOLDERS, routine='Routine actions', new_notes='Create new Notes', new_word='Create Word drafts',
             web_open='Open Chromium or a site', web_read='Read approved pages', web_tabs='Manage approved tabs',
             web_navigate='Navigate pages', web_search='Search', web_forms='Fill ordinary text fields',
             builder='Create built-in mini-apps', project_save='Save new layouts',
             project_open='Reopen this saved layout', open_item='Show this item',
             metadata='List saved items', diagnostics='Read device diagnostics',
             pane='Share app excerpts', tab_read='Read this shared tab',
             tab_move='Find text or scroll in this tab', tab_link='Follow this listed link',
             history='Review local activity', move='Move or rename in these folders',
             copy='Copy text into a new file', read='Share the selected item', append='Append to this item',
             undo='Restore this action', audio='List audio devices', speaker='Select this speaker',
             microphone='Select this microphone', networks='List saved networks', paired='List paired Bluetooth devices',
             once='Individual approval', task='Task plan', screen='Screen sharing')
SENSITIVE_FOLDERS=('Chats','Shared')

@dataclass(frozen=True)
class Rule:
    kind: str
    target: str=''
    limit: int=ALWAYS
    label: str=''

    @property
    def description(self):
        return NAMES[self.kind]+(' · '+(self.label or self.target) if self.label or self.target else '')

    @property
    def key(self):
        return digest([self.kind,self.target])


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def folder_rule(kind,folder):
    from pathlib import PurePosixPath
    if (not isinstance(folder,str) or folder.split('/')[0] not in ('Projects','Generated','Downloads','Shared','Chats')
        or len(folder)>1024 or not folder.isprintable() or '\\' in folder or str(PurePosixPath(folder))!=folder
        or any(not p or p.startswith('.') or p.strip()!=p for p in folder.split('/'))):
        raise ValueError('Choose a visible folder in Files.')
    return Rule(kind,folder,TIMED if folder.split('/')[0] in SENSITIVE_FOLDERS else ALWAYS)


def supports_saved_access(path):
    return path.split('/')[0] not in SENSITIVE_FOLDERS


def classify(tool,a,detail=None):
    """Closed list. An unknown operation never gets a reusable permission."""
    d=detail or {}
    op=a.get('operation')
    if tool=='computer' and op in ('inspect','audit','scroll'):
        return Rule('scroll_view' if op=='scroll' else 'inspect_layout',a['app'],TIMED)
    if tool=='workspace_action': tool='workspace'
    if tool in ('tile_apps','open_app','show_desktop') or (tool=='control_desktop' and op=='show_desktop'):
        return Rule('windows')
    if tool=='workspace':
        if op=='minimize': return Rule('windows')
        if op=='close' and d.get('clean'): return Rule('clean_close')
        if op=='calculate': return Rule('calculator')
        if op=='build': return Rule('builder',a.get('kind',''))
        if op=='project_save': return Rule('project_save')
        if op=='project_open': return Rule('project_open',a['value'])
        if op=='show_folder': return folder_rule('show_folder',a['value'])
        if op in ('show_note','show_word'): return Rule('open_item',op+'/'+a['value'],TIMED)
    if tool=='change_preference':
        if set(a)=={'section'}: return Rule('panels')
        if set(a) in ({'finish'},{'motion'}): return Rule('appearance')
    if tool=='control_desktop' and op=='mute': return Rule('volume')
    if tool=='set_volume' and type(a.get('percent')) is int and 0<=a['percent']<=70: return Rule('volume')
    if tool=='system_information': return Rule('system')
    if tool=='open_updates': return Rule('panels')
    if tool=='check_updates': return Rule('updates')
    if tool=='share_selected_text' and d.get('chosen'): return Rule('read',d['chosen'],TIMED)
    if tool=='create_note': return Rule('new_notes')
    if tool=='save_draft': return folder_rule('new_files','Generated')
    if tool=='device':
        if op=='brightness' and a.get('value','').isdigit() and 20<=int(a['value'])<=90: return Rule('brightness')
        if op in ('speaker','microphone'): return Rule(op,a['value'],TIMED)
        if op in ('networks','paired','audio','diagnostics','displays'):
            return Rule('diagnostics' if op=='displays' else op,op,TIMED)
        if op=='panel' and a.get('value')=='updates': return Rule('panels')
    if tool=='library':
        if op=='search': return folder_rule('search',a.get('path','Projects'))
        if op=='history': return Rule('history','Desktop',TIMED)
        if op in ('apps','projects','extensions'): return Rule('metadata',op,TIMED)
    if tool=='activity':
        if op=='list': return Rule('history','AI activity',TIMED)
        if op=='undo' and d.get('undo'): return Rule('undo',d['undo'],TIMED)
    if tool=='manage_files':
        path=a['path']
        parent=path.rpartition('/')[0]
        if op=='list': return folder_rule('names',path)
        if op in ('mkdir','create'): return folder_rule('new_files',parent)
        if op=='copy': return Rule('copy',digest([path,a['destination'].rpartition('/')[0]]),TIMED,path+' → '+a['destination'].rpartition('/')[0])
        if op in ('move','rename'): return Rule('move',digest([parent,a['destination'].rpartition('/')[0]]),TIMED,parent+' → '+a['destination'].rpartition('/')[0])
        if op in ('read','append') and d.get('file'):
            return Rule(op,path+'#'+d['file'],ALWAYS if op=='append' and d.get('owned') and supports_saved_access(path) else TIMED,path)
    if tool=='documents':
        if op=='create' and a['app'] in ('notes','word'): return Rule('new_'+a['app'])
        if op=='list': return Rule('metadata',a['app'],TIMED)
        if op=='export' and d.get('owned'): return folder_rule('export',a['path'].rpartition('/')[0])
        if op=='export': return Rule('read','Export '+a['id']+' → '+a['path'].rpartition('/')[0],TIMED)
        if op in ('read','append') and 'title' not in a:
            return Rule(op,a['app']+'/'+a['id'],ALWAYS if op=='append' and d.get('owned') else TIMED)
    if tool in ('workspace','read_active_app') and d.get('pane'):
        return Rule('pane',d['pane'],TIMED)
    if tool=='browser_tab' and d.get('session'):
        if op in ('read','headings','selection'): kind='tab_read'
        elif op in ('up','down','find'): kind='tab_move'
        elif op=='follow': kind='tab_link'
        else: return Rule('once',limit=ONCE)
        return Rule(kind,d['session']+(a['href'] if op=='follow' else ''),TIMED,d['origin'])
    return Rule('once',limit=ONCE)


def prepare(con,account):
    ai_access.prepare(con,account)
    con.execute('''CREATE TABLE IF NOT EXISTS grants46 (
       account TEXT, key TEXT, kind TEXT, target TEXT, label TEXT, PRIMARY KEY(account,key))''')
    con.execute('''CREATE TABLE IF NOT EXISTS reviews46 (
       id INTEGER PRIMARY KEY,account TEXT,stamp TEXT,kind TEXT,decision TEXT)''')
    con.execute('CREATE TABLE IF NOT EXISTS setup46(account TEXT PRIMARY KEY)')
    con.execute('''CREATE TABLE IF NOT EXISTS originals46(
        account TEXT, item TEXT, revision TEXT, PRIMARY KEY(account,item))''')


def remember_item(con,account,item,revision):
    prepare(con,account)
    con.execute('INSERT OR REPLACE INTO originals46 VALUES(?,?,?)',(account,digest(item),revision))


def created_here(con,account,item,revision):
    prepare(con,account)
    return bool(con.execute('SELECT 1 FROM originals46 WHERE account=? AND item=? AND revision=?',
                            (account,digest(item),revision)).fetchone())


def audit(con,account,kind,decision):
    if 'memory' in ai_access.policy(con,account)['blocked']: return
    con.execute('INSERT INTO reviews46(account,stamp,kind,decision) VALUES(?,?,?,?)',
                (account,now(),NAMES[kind],decision))
    con.execute('DELETE FROM reviews46 WHERE account=? AND id NOT IN (SELECT id FROM reviews46 WHERE account=? ORDER BY id DESC LIMIT 100)',(account,account))


def persist(con,account,rule):
    if rule.limit!=ALWAYS: raise ValueError('This action requires fresh approval.')
    con.execute('INSERT OR REPLACE INTO grants46 VALUES(?,?,?,?,?)',
                (account,rule.key,rule.kind,rule.target,rule.description))


def stored(con,account,rule):
    if rule.limit!=ALWAYS: return False
    return bool(con.execute('SELECT 1 FROM grants46 WHERE account=? AND key=?',(account,rule.key)).fetchone())


def canonical(tool,args):
    if tool=='workspace_action': tool='workspace'
    if tool=='workspace' and args.get('operation')=='build':
        args=dict(args)
        if 'items' not in args: args['items']=args.pop('text','').splitlines()
    return digest([tool,args])


class PermissionBook:
    """Timed grants and exact, ordered plans never leave this login session."""
    def __init__(self,clock=None):
        self.clock=clock or (lambda:time.clock_gettime(time.CLOCK_BOOTTIME))
        self.lock=threading.RLock()
        self.temporary={}
        self.plan=None
        self.review_owner=None
        self.generation=0

    def reset(self):
        with self.lock:
            self.generation+=1
            self.temporary.clear()
            self.plan=None
            self.review_owner=None

    def end_plan(self,sender):
        with self.lock:
            if self.plan and self.plan[1]==sender: self.plan=None
            if self.review_owner==sender: self.review_owner=None

    def prune(self):
        now=self.clock()
        self.temporary={k:v for k,v in self.temporary.items() if v[1]>now}
        if self.plan and self.plan[2]<=now: self.plan=None

    def snapshot(self,account):
        with self.lock:
            self.prune()
            return [dict(id=k[1],label=r.description,remaining=max(0,math.ceil(end-self.clock())))
                    for k,(r,end) in self.temporary.items() if k[0]==account]

    def dashboard(self,con,account):
        prepare(con,account)
        saved=[dict(id=row[0],label=row[1],kind=row[2],target=row[3] if row[2] in FOLDERS else '')
               for row in con.execute('SELECT key,label,kind,target FROM grants46 WHERE account=? ORDER BY label',(account,))]
        history=[dict(row) for row in con.execute('SELECT stamp,kind,decision FROM reviews46 WHERE account=? ORDER BY id DESC LIMIT 50',(account,))]
        return dict(permanent=saved,temporary=self.snapshot(account),reviews=history)

    def remove(self,con,account,key=None):
        prepare(con,account)
        with self.lock:
            self.generation+=1
            self.plan=None
            if key is None:
                self.temporary.clear()
                con.execute('DELETE FROM grants46 WHERE account=?',(account,))
                audit(con,account,'task','All grants revoked')
            else:
                self.temporary.pop((account,key),None)
                con.execute('DELETE FROM grants46 WHERE account=? AND key=?',(account,key))
                audit(con,account,'task','Grant revoked')

    def allowed(self,con,account,r):
        if r.limit==ONCE: return False
        return stored(con,account,r) or (account,r.key) in self.temporary

    def approve(self,account,sender,steps,ask,valid,can_time=True,batch=False,force=False):
        # steps are (canonical action digest, classified rule, local preview).
        with self.lock, closing(database()) as con:
            prepare(con,account)
            self.prune()
            generation=self.generation
            token,rule,_=steps[0]
            if batch:
                self.plan=None
                self.review_owner=None
            if self.review_owner==sender: force=True
            if not batch and self.plan:
                who,owner,until,queue=self.plan
                if (account,sender)==(who,owner) and queue and queue[0]==token:
                    queue.pop(0)
                    if not queue: self.plan=None
                    if not valid(): raise ValueError('Task authorization ended.')
                    return 'step'
                self.plan=None
            if not force and all(self.allowed(con,account,r) for _,r,_ in steps):
                if not valid(): raise ValueError('Session expired.')
                return 'granted'
        choices=['task','review'] if batch else ['once']
        if can_time and not force and all(r.limit>=TIMED for _,r,_ in steps): choices.append('ten')
        if not batch and rule.limit==ALWAYS and not force: choices.append('always')
        decision=ask(steps,choices)
        with self.lock,closing(database()) as con,con:
            if self.generation!=generation or not valid():
                raise ValueError('Authorization expired. Ask again.')
            prepare(con,account)
            audit(con,account,'task' if batch else rule.kind,decision if decision in choices else 'denied')
            if decision=='ten' and decision in choices:
                self.prune()
                end=self.clock()+TEN_MINUTES
                for _,r,_ in steps:
                    if not self.allowed(con,account,r): self.temporary[account,r.key]=(r,end)
            elif decision=='always' and decision in choices:
                persist(con,account,rule)
            elif decision=='review' and batch:
                self.review_owner=sender
            elif decision=='task' and batch:
                self.plan=(account,sender,self.clock()+TEN_MINUTES,[k for k,_,_ in steps])
        if decision not in choices: raise ValueError('Request declined.')
        return decision
