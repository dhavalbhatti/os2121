"""Save local workspace layouts and stage explicit cross-provider file handoffs."""
import json
import os
from pathlib import Path
import stat
import tempfile
import unicodedata
import uuid

from common import PROVIDERS, note_event, now

TEXT_EXTENSIONS = {'.txt', '.md', '.csv', '.tsv', '.json', '.log'}
MAX_TEXT_BYTES = 1024 * 1024


def clean_text(value, limit, label):
    if not isinstance(value, str) or len(value) > limit or any(ord(ch) < 32 for ch in value):
        raise ValueError('Invalid ' + label + '.')
    return value


def snapshot(args):
    from native import folder_parts, folders
    name = clean_text(args.get('name'), 96, 'project name').strip()
    if not name:
        raise ValueError('Enter a project name.')
    provider = args.get('workspace', '')
    if provider not in ('', *PROVIDERS):
        raise ValueError('Select an available workspace.')
    layout = args.get('layout', [])
    if not isinstance(layout, list) or len(layout) > 2:
        raise ValueError('A layout can contain up to two visible apps.')
    panes = list(dict.fromkeys(clean_text(app, 100, 'app name') for app in layout if app))
    active = args.get('activeApp')
    folder = args.get('filesTab', 'Projects')
    if folder not in folders():
        raise ValueError('Select a Files folder.')
    directory='/'.join(folder_parts(args.get('directory','')))
    name_on_disk = clean_text(args.get('fileName') or '', 255, 'file name')
    if name_on_disk and (name_on_disk in ('.', '..') or Path(name_on_disk).name != name_on_disk):
        raise ValueError('Select a file from Files.')
    return name, dict(workspace=provider, layout=panes, activeApp=active if active in panes else next(iter(panes), ''),
                      noteId=clean_text(args.get('noteId') or '', 100, 'note'), filesTab=folder, directory=directory, fileName=name_on_disk)


def read_text_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_TEXT_BYTES:
            raise ValueError('Choose a regular text file up to 1 MiB.')
        data = stream.read(MAX_TEXT_BYTES + 1)
    if len(data) > MAX_TEXT_BYTES:
        raise ValueError('Choose a text file up to 1 MiB.')
    return data


def copy_to_shared(source, folder, data):
    if source.parent == folder:
        return source.name
    fd, scratch = tempfile.mkstemp(dir=folder, prefix='.handoff-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        index = 1
        while True:
            name = source.name if index == 1 else f'{source.stem} ({index}){source.suffix}'
            if len(os.fsencode(name)) > os.pathconf(folder, 'PC_NAME_MAX'):
                name = f'{uuid.uuid4().hex}{source.suffix}'
            destination = folder / name
            try:
                # Publishing with link preserves an existing file even during concurrent handoffs.
                os.link(scratch, destination)
                return name
            except FileExistsError:
                try:
                    if read_text_file(destination) == data:
                        return name
                except (OSError, ValueError):
                    pass
                index += 1
    finally:
        os.unlink(scratch)


def handoff(con, args):
    from native import file_path
    provider = args.get('workspace')
    if provider not in PROVIDERS:
        raise ValueError('Choose the receiving workspace.')
    source = file_path(args)
    if source.suffix.lower() not in TEXT_EXTENSIONS:
        raise ValueError('Select a text, Markdown, CSV, TSV, JSON or log file.')
    data = read_text_file(source)
    try:
        data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('Choose a UTF-8 text file.') from exc
    if b'\0' in data:
        raise ValueError('Choose a text file without binary content.')
    name = copy_to_shared(source, file_path({'location': 'Shared'}, False), data)
    note_event(con, 'Prepared second opinion', f'{provider} · Shared/{name}')
    return dict(location='Shared', name=name, workspace=provider)


def project_action(con, method, args):
    if method == 'handoff':
        return handoff(con, args)
    con.execute('CREATE TABLE IF NOT EXISTS workspace_projects ('
                'id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT UNIQUE NOT NULL, '
                'selection TEXT NOT NULL, updated TEXT NOT NULL)')
    if method == 'list':
        return [dict(row) for row in con.execute(
            "SELECT id, name, updated, json_extract(selection,'$.workspace') AS workspace FROM workspace_projects ORDER BY updated DESC, name_key")]
    if method == 'save':
        name, selected = snapshot(args)
        stamp = now()
        key = unicodedata.normalize('NFC', name).casefold()
        if args.get('newOnly') is True:
            from sqlite3 import IntegrityError
            try:
                key_id=str(uuid.uuid4())
                con.execute('INSERT INTO workspace_projects VALUES (?,?,?,?,?)',
                            (key_id,name,key,json.dumps(selected,ensure_ascii=False),stamp))
            except IntegrityError:
                raise ValueError('Choose a new project name.') from None
            note_event(con,'Saved project layout',name)
            return dict(id=key_id,name=name,updated=stamp,**selected)
        row = con.execute('INSERT INTO workspace_projects VALUES (?, ?, ?, ?, ?) '
                          'ON CONFLICT(name_key) DO UPDATE SET name=excluded.name, selection=excluded.selection, '
                          'updated=excluded.updated RETURNING id',
                          (str(uuid.uuid4()), name, key, json.dumps(selected, ensure_ascii=False), stamp)).fetchone()
        note_event(con, 'Saved project layout', name)
        return dict(id=row['id'], name=name, updated=stamp, **selected)
    if method == 'open':
        project_id = clean_text(args.get('id'), 100, 'project identifier')
        row = con.execute('SELECT * FROM workspace_projects WHERE id=?', (project_id,)).fetchone()
        if row is None:
            raise ValueError('This saved project is unavailable.')
        selected = json.loads(row['selection'])
        if selected['noteId'] and not con.execute('SELECT 1 FROM notes WHERE id=?', (selected['noteId'],)).fetchone():
            selected['noteId'] = ''
        return dict(id=row['id'], name=row['name'], updated=row['updated'], **selected)
    raise ValueError('Unknown project action.')
