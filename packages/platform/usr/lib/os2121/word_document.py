"""Local Word document drafts and text-only OOXML interchange for Magnesium."""
import errno
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid
from xml.etree import ElementTree as ET
from xml.parsers import expat
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from common import launch, note_event, now

MAX_TEXT = 250_000
MAX_XML = 6 * 1024 * 1024
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
STRICT_W = 'http://purl.oclc.org/ooxml/wordprocessingml/main'
DOC_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
CONTENT_TYPES = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 f'<Override PartName="/word/document.xml" ContentType="{DOC_TYPE}"/></Types>')
RELATIONSHIPS = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                 'Target="word/document.xml"/></Relationships>')


def document_text(path):
    if path.suffix.lower() != '.docx' or not path.is_file():
        raise ValueError('Select a .docx document.')
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('Choose a Word document under 64 MiB for local editing.')
    # Read only main document text. Embedded objects and external relationships are unused.
    with ZipFile(path) as source:
        info = source.getinfo('word/document.xml')
        if info.file_size > MAX_XML:
            raise ValueError('This document is too large for the local editor.')
        xml = source.read(info)

    def reject_doctype(*_):
        raise ValueError('This document contains an unsupported XML declaration.')

    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.Parse(xml, True)
    root = ET.fromstring(xml)
    namespace = next((ns for ns in (W, STRICT_W) if root.tag == f'{{{ns}}}document'), None)
    if not namespace:
        raise ValueError('This file is missing its Word document body.')
    tag = lambda name: f'{{{namespace}}}{name}'
    body = root.find(tag('body'))
    if body is None:
        raise ValueError('This file is missing its Word document body.')
    lines = []
    for paragraph in body.iter(tag('p')):
        parts = []
        for element in paragraph.iter():
            if element.tag == tag('t'):
                parts.append(element.text or '')
            elif element.tag == tag('tab'):
                parts.append('\t')
            elif element.tag in (tag('br'), tag('cr')):
                parts.append('\n')
        lines.append(''.join(parts))
    text = '\n'.join(lines)
    if len(text) > MAX_TEXT:
        raise ValueError('This document exceeds the local editor limit of 250,000 characters.')
    return text


def write_copy(path, text):
    ET.register_namespace('w', W)
    document = ET.Element(f'{{{W}}}document')
    body = ET.SubElement(document, f'{{{W}}}body')
    for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        para = ET.SubElement(body, f'{{{W}}}p')
        run = ET.SubElement(para, f'{{{W}}}r')
        for index, part in enumerate(line.split('\t')):
            if index:
                ET.SubElement(run, f'{{{W}}}tab')
            if part:
                node = ET.SubElement(run, f'{{{W}}}t',
                                     {'{http://www.w3.org/XML/1998/namespace}space': 'preserve'})
                node.text = part
    # Link the fully written archive at a new name. Existing originals cannot be replaced.
    fd, temporary = tempfile.mkstemp(prefix='.os2121-word-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                archive.writestr('[Content_Types].xml', CONTENT_TYPES)
                archive.writestr('_rels/.rels', RELATIONSHIPS)
                archive.writestr('word/document.xml', ET.tostring(document, encoding='utf-8', xml_declaration=True))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError as error:
            raise ValueError('Choose a new filename for the exported Word copy.') from error
        except OSError as error:
            # Shared folders, FAT and some removable media do not allow hard links.
            if error.errno not in {errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EXDEV}:
                raise
            try:
                target = path.open('xb')
            except FileExistsError as exists:
                raise ValueError('Choose a new filename for the exported Word copy.') from exists
            try:
                with target, open(temporary, 'rb') as source:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())
            except Exception:
                path.unlink(missing_ok=True)
                raise
    finally:
        Path(temporary).unlink(missing_ok=True)


def dispatch(con, method, args, dialog, workspace_path):
    if method == 'web':
        return launch(['chromium', '--no-first-run', '--new-window', 'https://word.cloud.microsoft/'])
    if method not in ('list', 'new', 'get', 'import', 'save', 'export'):
        raise ValueError('Unknown Word action.')
    con.execute('CREATE TABLE IF NOT EXISTS word_drafts(id TEXT PRIMARY KEY, title TEXT NOT NULL, '
                'text TEXT NOT NULL, updated TEXT NOT NULL)')
    if method == 'list':
        return [dict(row) for row in con.execute('SELECT id,title,updated FROM word_drafts ORDER BY updated DESC,rowid DESC')]
    if method in ('new', 'import'):
        title, text = 'Untitled document', ''
        if method == 'import':
            path = workspace_path(args) if 'location' in args else dialog('open', 'Open a Word document')
            if not path:
                return None
            path = Path(path)
            try:
                text = document_text(path)
            except (KeyError, BadZipFile, expat.ExpatError, ET.ParseError, RuntimeError, NotImplementedError) as error:
                raise ValueError('This .docx could not be opened. Check that it is an unencrypted Word document.') from error
            title = path.stem[:180]
        doc = dict(id=uuid.uuid4().hex, title=title, text=text, updated=now())
        con.execute('INSERT INTO word_drafts VALUES(:id,:title,:text,:updated)', doc)
        return doc
    doc_id = args.get('id')
    if not isinstance(doc_id, str) or not re.fullmatch('[0-9a-f]{32}', doc_id):
        raise ValueError('Choose a document.')
    row = con.execute('SELECT * FROM word_drafts WHERE id=?', (doc_id,)).fetchone()
    if row is None:
        raise ValueError('Reopen this draft in Word.')
    if method == 'get':
        return dict(row)
    if method == 'save':
        title, text = args.get('title'), args.get('text')
        if not isinstance(title, str) or len(title) > 180 or not isinstance(text, str) or len(text) > MAX_TEXT:
            raise ValueError('Use a title of up to 180 characters and up to 250,000 characters of text.')
        if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', text):
            raise ValueError('Remove unsupported control characters before saving this draft.')
        if 'expected' in args:
            stamp=now()
            if con.execute('UPDATE word_drafts SET title=?,text=?,updated=? WHERE id=? AND updated=?',
                           (title,text,stamp,doc_id,args['expected'])).rowcount!=1:
                raise ValueError('The document changed elsewhere. Copy your edits and reopen the draft.')
            return dict(updated=stamp)
        con.execute('UPDATE word_drafts SET title=?,text=?,updated=? WHERE id=?', (title, text, now(), doc_id))
        return True
    stem = re.sub(r'[/\\\x00-\x1f]', '_', row['title']).strip()[:55] or 'Document'
    name = dialog('save', 'Export a new Word document', stem + ' - copy.docx')
    if not name:
        return None
    dest = Path(name)
    if dest.suffix.lower() != '.docx':
        dest = dest.with_name(dest.name + '.docx')
    write_copy(dest, row['text'])
    note_event(con, 'Exported Word document', dest.name)
    return dest.name
