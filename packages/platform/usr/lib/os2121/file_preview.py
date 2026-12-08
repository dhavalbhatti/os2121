"""Bounded local document previews and recoverable UTF-8 edits for Magnesium."""
from archive_view import listing as archive_listing, extract as unpack_zip
from chat_exports import transcript

import base64
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
import unicodedata

TEXT_SUFFIXES = {'.txt', '.md', '.csv', '.tsv', '.json', '.log'}
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff'}
AUDIO_SUFFIXES = {'.mp3', '.wav', '.flac', '.ogg', '.oga', '.m4a', '.opus'}
VIDEO_SUFFIXES = {'.mp4', '.m4v', '.mkv', '.ogv', '.webm', '.mov'}
TEXT_LIMIT = 1024 * 1024
OFFICE_ENTRY_LIMIT = 6 * 1024 * 1024
DRAFTS = """CREATE TABLE IF NOT EXISTS file_drafts
            (path TEXT PRIMARY KEY, revision TEXT NOT NULL, content TEXT NOT NULL)"""


def image_url(data):
    return 'data:image/png;base64,' + base64.b64encode(data).decode('ascii')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_bytes(path):
    if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
        raise ValueError('Select a text file.')
    with path.open('rb') as src:
        data = src.read(TEXT_LIMIT + 1)
    if len(data) > TEXT_LIMIT:
        raise ValueError('Use Open original for text files larger than 1 MiB.')
    return data


def text_preview(con, path):
    data = text_bytes(path)
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError as error:
        raise ValueError('This file uses a different text encoding. Choose Open original.') from error
    con.execute(DRAFTS)
    row = con.execute('SELECT revision, content FROM file_drafts WHERE path=?', (str(path),)).fetchone()
    return dict(kind='csv' if path.suffix.lower()=='.csv' else 'text', text=text, revision=digest(data),
                draft={'revision': row[0], 'text': row[1]} if row else None)


def edit(con, path, method, args):
    if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
        raise ValueError('Select a text file.')
    con.execute(DRAFTS)
    if method == 'discard':
        con.execute('DELETE FROM file_drafts WHERE path=?', (str(path),))
        return True
    text, revision = args.get('text'), args.get('revision')
    if not isinstance(text, str) or not isinstance(revision, str) or not re.fullmatch('[a-f0-9]{64}', revision):
        raise ValueError('Reopen this file before editing.')
    data = text.encode('utf-8')
    if len(data)>TEXT_LIMIT:
        raise ValueError('Keep this text file below 1 MiB.')
    if method == 'draft':
        con.execute('INSERT OR REPLACE INTO file_drafts VALUES(?,?,?)', (str(path),revision,text))
        return True
    # Serialize saves from the shell and keep the draft on disk if the original changed.
    with (path.parent / '.os2121-edit.lock').open('ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        before = text_bytes(path)
        if digest(before) != revision:
            raise ValueError('The original changed. Your draft is available in Files. Save it to Notes or reload the original.')
        if before.startswith(b'\xef\xbb\xbf'):
            data = b'\xef\xbb\xbf' + data
        mode = stat.S_IMODE(path.stat().st_mode) & 0o777
        fd, temp = tempfile.mkstemp(prefix='.os2121-edit-', dir=path.parent)
        try:
            with os.fdopen(fd,'wb') as dest:
                os.fchmod(dest.fileno(),mode)
                dest.write(data); dest.flush(); os.fsync(dest.fileno())
            os.replace(temp,path)
            dirfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(dirfd)
            finally: os.close(dirfd)
        finally:
            Path(temp).unlink(missing_ok=True)
    con.execute('DELETE FROM file_drafts WHERE path=? AND revision=? AND content=?', (str(path),revision,text))
    return {'revision':digest(data)}


def pdf_page(path, page):
    if type(page) is not int or page < 1 or page > 100000:
        raise ValueError('Choose a valid PDF page.')
    env={**os.environ,'LC_ALL':'C'}
    info=subprocess.run(['/usr/bin/pdfinfo',str(path)],capture_output=True,env=env,timeout=12)
    match=re.search(rb'^Pages:\s+(\d+)',info.stdout,re.M)
    if not match:
        raise ValueError('This PDF could not be previewed. Open the original to access protected documents.')
    pages=int(match[1])
    page=min(page,pages)
    with tempfile.TemporaryDirectory(prefix='os2121-page-') as tmp:
        out=Path(tmp)/'page'
        subprocess.run(['/usr/bin/pdftoppm','-scale-to','1100','-f',str(page),'-l',str(page),
                        '-singlefile','-png',str(path),str(out)],env=env,stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,check=True,timeout=18)
        data=out.with_suffix('.png').read_bytes()
    return {'kind':'pdf','page':page,'pages':pages,'url':image_url(data)}


def search_pdf(path, query):
    if path.suffix.lower() != '.pdf' or not path.is_file():
        raise ValueError('Choose a PDF document.')
    if not isinstance(query, str) or not query.strip() or len(query) > 160:
        raise ValueError('Enter a search phrase of up to 160 characters.')
    def normalize(text):
        return ' '.join(unicodedata.normalize('NFKC', text).split())
    pattern = re.compile(re.escape(normalize(query)), re.IGNORECASE)
    limit = 12 * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix='os2121-pdf-find-') as tmp:
        out = Path(tmp) / 'text'
        try:
            result = subprocess.run(['/usr/bin/prlimit', f'--fsize={limit}', '--as=1073741824',
                                     '--', '/usr/bin/pdftotext', '-enc', 'UTF-8', str(path), str(out)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except subprocess.TimeoutExpired:
            raise ValueError('This PDF took too long to search. Choose Open original and use Ctrl+F.') from None
        if result.returncode or not out.exists() or out.stat().st_size >= limit:
            raise ValueError('This PDF is protected or exceeds the local search limit. Choose Open original and use Ctrl+F.')
        text = out.read_text(encoding='utf-8', errors='replace')
    matches = []
    has_text = False
    for number, page in enumerate(text.split('\f'), 1):
        page = normalize(page)
        has_text |= bool(page)
        match = pattern.search(page)
        if match:
            if len(matches) == 100:
                return {'matches':matches, 'limited':True, 'hasText':True}
            start, end = max(0, match.start()-48), min(len(page), match.end()+74)
            matches.append({'page':number, 'snippet':('…' if start else '') + page[start:end] + ('…' if end < len(page) else '')})
    return {'matches':matches, 'limited':False, 'hasText':has_text}


def office_preview(path):
    def text_of(node,tag):
        return ''.join(n.text or '' for n in node.iter('{*}'+tag))
    with ZipFile(path) as archive:
        if len(archive.infolist())>12000:
            raise ValueError('This document is too large for quick view.')
        def xml(name):
            info=archive.getinfo(name)
            if info.file_size>OFFICE_ENTRY_LIMIT:
                raise ValueError('This document is too large for quick view.')
            xml_data=archive.read(info)
            if b'<!DOCTYPE' in xml_data.upper() or b'<!ENTITY' in xml_data.upper():
                raise ValueError('This document cannot be previewed.')
            return ElementTree.fromstring(xml_data)
        names=set(archive.namelist())
        suffix=path.suffix.lower()
        if suffix=='.docx':
            paragraphs=[text_of(p,'t') for p in xml('word/document.xml').iter('{*}p')]
            text='\n\n'.join(paragraphs)
            return {'kind':'office','text':text[:180000],'description':'Document text','limited':len(text)>180000}
        if suffix=='.pptx':
            slides=sorted(((int(m[1]),n) for n in names if (m:=re.fullmatch(r'ppt/slides/slide(\d+)\.xml',n))))
            blocks=[]
            for i,name in slides[:20]:
                lines=[text_of(p,'t') for p in xml(name).iter('{*}p')]
                blocks.append('Slide '+str(i)+'\n'+'\n'.join(lines)[:8000])
            return {'kind':'office','text':'\n\n'.join(blocks),'description':'Slide text','limited':len(slides)>20}
        sheets=sorted((n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n)),key=lambda n:int(re.search(r'(\d+)\.xml',n)[1]))
        if not sheets: raise ValueError('No worksheets found.')
        strings=[]
        if 'xl/sharedStrings.xml' in names:
            strings=[text_of(s,'t') for s in xml('xl/sharedStrings.xml').iter('{*}si')]
        rows=[]
        truncated=False
        for row in xml(sheets[0]).iter('{*}row'):
            if len(rows)>=100: truncated=True;break
            cells=[]
            for cell in row.findall('{*}c'):
                ref=cell.get('r','')
                letters=re.match(r'[A-Z]+',ref)
                col=0
                for ch in (letters[0] if letters else ''):col=col*26+ord(ch)-64
                index=col-1 if col else len(cells)
                if index>=20:truncated=True;continue
                while len(cells)<=index:cells.append('')
                value=cell.findtext('{*}v','')
                if cell.get('t')=='s' and value.isdigit() and int(value)<len(strings):value=strings[int(value)]
                elif cell.get('t')=='inlineStr':value=text_of(cell,'t')
                elif not value and cell.find('{*}f') is not None:value='='+cell.findtext('{*}f','')
                cells[index]=value[:500]
            rows.append(cells)
        return {'kind':'sheet','rows':rows,'description':'First worksheet · cell values','limited':truncated or len(sheets)>1}


def preview(con,path,page=1):
    if not path.is_file(): raise ValueError('Select a regular file.')
    suffix=path.suffix.lower()
    if suffix in TEXT_SUFFIXES:return text_preview(con,path)
    if suffix=='.zip':return archive_listing(path)
    if suffix=='.pdf':return pdf_page(path,page)
    if suffix in IMAGE_SUFFIXES:
        if path.stat().st_size>40*1024*1024:raise ValueError('Use Open original for images larger than 40 MiB.')
        import gi
        gi.require_version('GdkPixbuf','2.0')
        from gi.repository import GdkPixbuf
        img=GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path),1200,900,True)
        img=img.apply_embedded_orientation()
        ok,data=img.save_to_bufferv('png',[],[])
        if not ok:raise ValueError('The image could not be decoded.')
        return {'kind':'image','url':image_url(data)}
    if suffix in AUDIO_SUFFIXES|VIDEO_SUFFIXES:
        return {'kind':'audio' if suffix in AUDIO_SUFFIXES else 'video','url':path.as_uri()}
    if suffix in {'.docx','.xlsx','.pptx'}:
        try: return office_preview(path)
        except (BadZipFile,KeyError,ElementTree.ParseError) as e:
            raise ValueError('This Office document could not be previewed.') from e
    return {'kind':'other'}

def extract_archive(con, path):
    from common import note_event
    folder = unpack_zip(path)
    note_event(con, 'Extracted ZIP', folder)
    return {'folder': folder}
