"""Local provider feature drafts. Provider accounts and cloud history stay in Chromium."""
import os
from pathlib import Path
import re
import tempfile
import uuid

from common import note_event, now

FEATURES = {
    'chatgpt': {'chat', 'projects', 'canvas', 'gpts', 'library', 'images'},
    'claude': {'chat', 'artifacts', 'skills', 'projects'},
    'gemini': {'chat', 'images', 'gems', 'canvas'},
}


def export(row):
    directory = Path.home()/'OS2121'/'Generated'
    directory.mkdir(mode=0o700, exist_ok=True, parents=True)
    stem = re.sub(r'[^\w .-]+', '-', row['title']).strip(' .-')[:60] or 'Draft'
    fd, temporary = tempfile.mkstemp(dir=directory, prefix='.feature-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(row['body'])
            stream.flush()
            os.fsync(stream.fileno())
        for index in range(1, 1001):
            filename = (stem if index == 1 else f'{stem} ({index})') + '.md'
            try:
                os.link(temporary, directory/filename)
                return filename
            except FileExistsError:
                continue
        raise ValueError('Rename this draft before exporting another copy.')
    finally:
        os.unlink(temporary)


def dispatch(con, method, args):
    feature = args.get('feature')
    if not isinstance(feature, str):
        raise ValueError('Choose a feature app.')
    provider, _, name = feature.partition('-')
    if name == 'chat' or name not in FEATURES.get(provider, ()):
        raise ValueError('Unknown feature app.')
    con.execute('CREATE TABLE IF NOT EXISTS feature_drafts (id TEXT PRIMARY KEY, feature TEXT NOT NULL, '
                'title TEXT NOT NULL, body TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL)')
    if method == 'list':
        return [dict(row) for row in con.execute(
            'SELECT id,title,updated FROM feature_drafts WHERE feature=? ORDER BY updated DESC,id', (feature,))]
    if method == 'create':
        title = args.get('title', 'Untitled')
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError('Enter a title of up to 120 characters.')
        row = con.execute('INSERT INTO feature_drafts VALUES(?,?,?,?,0,?) RETURNING *',
                          (str(uuid.uuid4()), feature, title.strip(), '', now())).fetchone()
        note_event(con, 'Created feature draft', row['title'])
        return dict(row)
    key = args.get('id')
    if not isinstance(key, str) or len(key) > 100:
        raise ValueError('Choose a saved draft.')
    row = con.execute('SELECT * FROM feature_drafts WHERE id=? AND feature=?', (key, feature)).fetchone()
    if row is None:
        raise ValueError('This feature draft is unavailable.')
    if method == 'read':
        return dict(row)
    if method == 'save':
        title, body = args.get('title'), args.get('body')
        if not isinstance(title,str) or not isinstance(body,str) or len(title)>120 or len(body)>500_000:
            raise ValueError('Use a title up to 120 characters and a draft up to 500,000 characters.')
        version = args.get('version')
        if type(version) is not int:
            raise ValueError('Reopen this draft to load the saved version.')
        result = con.execute('UPDATE feature_drafts SET title=?,body=?,version=version+1,updated=? '
                             'WHERE id=? AND version=? RETURNING version',
                             (title.strip() or 'Untitled',body,now(),key,version)).fetchone()
        if result is None:
            raise ValueError('This draft changed in another window. Copy your text and reopen it.')
        return result['version']
    if method == 'export':
        filename = export(row)
        note_event(con,'Exported feature draft',filename)
        return filename
    raise ValueError('Unsupported feature action.')
