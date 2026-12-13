"""Local, per-profile AI policy. The assistant cannot grant itself access."""
import json
import re
from common import now

SCOPES = ('windows', 'context', 'documents', 'settings', 'browser', 'projects', 'memory')


def prepare(con, account):
    if not isinstance(account, str) or not re.fullmatch('[a-f0-9]{32}', account):
        raise ValueError('Select a signed-in ChatGPT account.')
    con.execute('CREATE TABLE IF NOT EXISTS ai_policy (account TEXT PRIMARY KEY, blocked TEXT NOT NULL)')
    con.execute('''CREATE TABLE IF NOT EXISTS ai_activity (
        id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, task TEXT NOT NULL, stamp TEXT NOT NULL,
        action TEXT NOT NULL, outcome TEXT NOT NULL, reversal TEXT)''')


def policy(con, account):
    prepare(con, account)
    row = con.execute('SELECT blocked FROM ai_policy WHERE account=?', (account,)).fetchone()
    return dict(configured=bool(row), blocked=json.loads(row[0]) if row else [])


def configure(con, account, blocked):
    prepare(con, account)
    if not isinstance(blocked, list) or not all(v in SCOPES for v in blocked):
        raise ValueError('Choose one of the desktop permission groups.')
    if 'memory' in blocked:
        clear(con, account)
    con.execute('INSERT OR REPLACE INTO ai_policy VALUES(?,?)', (account, json.dumps(sorted(set(blocked)))))


def clear(con, account):
    prepare(con, account)
    con.execute('DELETE FROM ai_activity WHERE account=?', (account,))
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recent_tasks'").fetchone():
        con.execute('DELETE FROM recent_tasks WHERE scope=?', ('chatgpt/'+account,))


def record(con, account, task, action, outcome, reversal=None):
    if 'memory' in policy(con, account)['blocked']:
        return None
    cursor=con.execute('INSERT INTO ai_activity(account,task,stamp,action,outcome,reversal) VALUES(?,?,?,?,?,?)',
                (account,task,now(),action,outcome,json.dumps(reversal) if reversal else None))
    con.execute('''DELETE FROM ai_activity WHERE account=? AND id NOT IN
                 (SELECT id FROM ai_activity WHERE account=? ORDER BY id DESC LIMIT 100)''', (account,account))

    return cursor.lastrowid


def finish(con,account,row_id,outcome,inverse=None):
    if row_id:
        con.execute('UPDATE ai_activity SET outcome=?,reversal=? WHERE account=? AND id=?',
                    (outcome,json.dumps(inverse) if inverse else None,account,row_id))


def history(con, account):
    prepare(con, account)
    return [dict(row) for row in con.execute('''SELECT id,task,stamp,action,outcome,reversal IS NOT NULL AS undo
        FROM ai_activity WHERE account=? ORDER BY id DESC LIMIT 100''', (account,))]
