"""Small, user-scoped service primitives for the local Magnesium shell."""
import datetime
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import uuid

# Capture the login environment before the host selects its own renderer.
APP_ENV = os.environ.copy()
APP_ENV.pop('OS2121_SHELL_RENDERER', None)

DATA = Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share')) / 'os2121'
RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'os2121'
FINISHES = ('magnesium', 'magnesium-matte', 'storm-matte', 'snow', 'space', 'storm')
SCALES = ('auto', '1', '1.25', '1.33', '1.5', '1.75', '2', '2.66', '4')
PROVIDERS = ('chatgpt', 'claude', 'gemini')
DEFAULTS = dict(workspace='', accessPreset='', finish='magnesium', scale='auto', onboarded=False, lastApp='', lastNote='', layout=[], pins=[], classic=False, contrast=False, largeText=False, motion=True, voiceLanguage='auto', voiceReview=False, extensions={}, customApps=[], appData={})

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')

def run(argv, timeout=8):
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, errors='replace', timeout=timeout,
                          env={**os.environ, 'LC_ALL':'C'}, check=False)

def check(argv, timeout=8):
    result = run(argv, timeout)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or f'{argv[0]} failed').strip()[:320])
    return result.stdout.strip()

def output(argv):
    try:
        result = run(argv, 3)
        return result.stdout.strip() if result.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''

def launch(argv):
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     env=APP_ENV, start_new_session=True, close_fds=True)
    return True

def database():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(DATA/'desktop.db', timeout=8)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    con.executescript('''
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, title TEXT, text TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS deleted_notes (id TEXT PRIMARY KEY, title TEXT, text TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS events (time TEXT, action TEXT, detail TEXT);
    ''')
    return con

def note_event(con, action, detail):
    con.execute('INSERT INTO events VALUES(?,?,?)', (now(), action, str(detail)[:500]))
    con.execute('DELETE FROM events WHERE rowid <= (SELECT max(rowid) - 1500 FROM events)')

def states(con):
    result=DEFAULTS.copy()
    for row in con.execute('SELECT key, value FROM settings'):
        if row['key'] in DEFAULTS:
            result[row['key']]=json.loads(row['value'])
    return result

def set_setting(con, key, value, *, snapshot=True):
    valid = (key == 'finish' and value in FINISHES or
             key == 'accessPreset' and value in ('essential','balanced','advanced') or
             key == 'scale' and value in SCALES or
             key in ('onboarded', 'motion', 'voiceReview', 'classic', 'contrast', 'largeText') and isinstance(value, bool) or
             key == 'voiceLanguage' and value in ('auto','en','hi','gu') or
             key in ('lastApp','lastNote') and isinstance(value,str) and len(value)<=100 or
             key == 'layout' and isinstance(value,list) and len(value)<=2 and all(isinstance(v,str) and len(v)<=100 for v in value) or
             key == 'extensions' and isinstance(value,dict) and
             all(k in ('wordCount','readingTime') and type(v) is bool for k,v in value.items()) or
             key == 'pins' and isinstance(value,list) and len(value)<=96 and all(isinstance(v,str) and 0<len(v)<=100 for v in value) or
             key == 'workspace' and value in PROVIDERS or
             key == 'customApps' and isinstance(value,list) and len(json.dumps(value))<=65536 or
             key == 'appData' and isinstance(value,dict) and len(json.dumps(value))<=524288)
    if not valid:
        raise ValueError('Unsupported preference or value.')
    con.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,json.dumps(value)))
    return states(con) if snapshot else True

def notes(con, method, args):
    if method == 'index':
        return [dict(row) for row in con.execute('SELECT id, title, updated FROM notes ORDER BY updated DESC')]
    if method=='list':
        return [dict(row) for row in con.execute('SELECT * FROM notes ORDER BY updated DESC')]
    if method=='save':
        name = args.get('title', '')
        body = args.get('text', '')
        if not isinstance(name,str) or not isinstance(body,str) or len(name)>500 or len(body)>2_000_000:
            raise ValueError('A note can contain up to two million characters and a 500-character title.')
        note_id=args.get('id') or str(uuid.uuid4())
        if not isinstance(note_id,str) or len(note_id)>100:
            raise ValueError('Invalid note identifier.')
        existed=con.execute('SELECT 1 FROM notes WHERE id=?',(note_id,)).fetchone()
        note=dict(id=note_id,title=name,text=body,updated=now())
        if 'expected' in args:
            cursor=con.execute('UPDATE notes SET title=?,text=?,updated=? WHERE id=? AND updated=?',
                               (name,body,note['updated'],note_id,args['expected']))
            if cursor.rowcount!=1:
                raise ValueError('The note changed elsewhere. Copy your edits and reopen the note.')
            return note
        con.execute('INSERT OR REPLACE INTO notes VALUES(:id,:title,:text,:updated)',note)
        if not existed: note_event(con,'Created note',name)
        return note
    if method == 'trash':
        return [dict(row) for row in con.execute('SELECT id, title, updated FROM deleted_notes ORDER BY updated DESC')]
    if method == 'restore':
        note_id = args.get('id')
        row = con.execute('SELECT * FROM deleted_notes WHERE id=?', (note_id,)).fetchone()
        if row is None:
            raise ValueError('This note is no longer in Recently deleted.')
        if con.execute('SELECT 1 FROM notes WHERE id=?', (note_id,)).fetchone():
            raise ValueError('A note with this identifier already exists.')
        con.execute('INSERT INTO notes SELECT * FROM deleted_notes WHERE id=?', (note_id,))
        con.execute('DELETE FROM deleted_notes WHERE id=?', (note_id,))
        note_event(con, 'Restored note', row['title'])
        return True
    if method=='delete':
        id_=args.get('id')
        row=con.execute('SELECT * FROM notes WHERE id=?',(id_,)).fetchone()
        if row is None: raise ValueError('Note is unavailable.')
        con.execute('INSERT OR REPLACE INTO deleted_notes SELECT * FROM notes WHERE id=?',(id_,))
        con.execute('DELETE FROM notes WHERE id=?',(id_,))
        note_event(con, 'Removed note', row['title'])
        return True
    raise ValueError('Unsupported note action.')
