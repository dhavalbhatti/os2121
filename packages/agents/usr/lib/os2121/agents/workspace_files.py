"""Bounded edits in Files, Notes and Word, with version-checked inverses."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import uuid
import word_document
from common import notes, now
from intelligence import parts, directory, review, files, move_new, review_hook
import permissions

LIMIT = 32768


def expect(args, required, optional=()):
    if not set(required)<=set(args)<=set(required)|set(optional):
        raise ValueError('Check the arguments for this operation.')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def provenance(item,rev,save=False):
    hook=review_hook.get()
    if not hook: return False
    _,account,con=hook
    if save:
        permissions.remember_item(con,account,item,rev)
        return True
    return permissions.created_here(con,account,item,rev)


def share(value,**details):
    text=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=1)
    if len(text)>24000:
        text=text[:24000]+'\n… excerpt only'
    review('Share this content with ChatGPT?',text,**details)
    return text


def bounded(text):
    if not isinstance(text,str) or len(text.encode())>LIMIT or any(ord(c)<32 and c not in '\t\n\r' for c in text):
        raise ValueError('Choose plain text of up to 32 KiB.')
    return text


def document(con,args):
    kind=args.get('app')
    op=args.get('operation')
    base={'app','operation'}
    if kind not in ('notes','word'):
        raise ValueError('Choose Notes or Word.')
    table='notes' if kind=='notes' else 'word_drafts'
    if kind=='word':
        word_document.dispatch(con,'list',{},None,None)
    if op=='list':
        expect(args,base)
        return share([dict(r) for r in con.execute('SELECT id,title,updated FROM '+table+' ORDER BY updated DESC LIMIT 80')]),None
    old=None
    owned=False
    if op!='create':
        base.add('id')
        row=con.execute('SELECT * FROM '+table+' WHERE id=?',(args.get('id'),)).fetchone()
        if not row:
            raise ValueError('Select a saved item from the current list.')
        old=dict(row)
        owned=provenance([kind,old['id']],permissions.digest(old))
    if op=='read':
        expect(args,base)
        return share(old),None
    if op=='export' and kind=='word':
        expect(args,base|{'path'})
        path=parts(args['path'])
        if len(path)<2 or not path[-1].lower().endswith('.docx'):
            raise ValueError('Provide a new .docx destination.')
        review('Export Word text as a new document?',args['path']+'\n\n'+old['title']+'\n\n'+old['text'],owned=owned)
        if dict(con.execute('SELECT * FROM word_drafts WHERE id=?',(old['id'],)).fetchone() or {})!=old:
            raise ValueError('The draft changed during approval.')
        with directory(path[:-1],True) as parent:
            word_document.write_copy(Path('/proc/self/fd')/str(parent)/path[-1],old['text'])
        return 'Exported a new Word copy.',None
    if op not in ('replace','append','create'):
        raise ValueError('Unsupported document action.')
    expect(args,base|{'text'},{'title'})
    title=bounded(args.get('title',old['title'] if old else 'Untitled'))
    if not title.strip() or len(title)>180 or len(title.splitlines())!=1:
        raise ValueError('Use a short, single-line title.')
    text=bounded(args['text'])
    if old:
        bounded(old['text'])
        if op=='append':
            text=bounded(old['text']+text)
    preview=('Original\n'+old['title']+'\n'+old['text']+'\n\n' if old else '')+'Proposed\n'+title+'\n'+text
    review(op.capitalize()+' in '+kind.title()+'?',preview,owned=owned)
    if old:
        stamp=now()
        cursor=con.execute('UPDATE '+table+' SET title=?,text=?,updated=? WHERE id=? AND text=? AND title=? AND updated=?',
                           (title,text,stamp,old['id'],old['text'],old['title'],old['updated']))
        if cursor.rowcount!=1:
            raise ValueError('The item changed. Read it again.')
        if owned:
            provenance([kind,old['id']],permissions.digest(dict(id=old['id'],title=title,text=text,updated=stamp)),True)
        reversal=dict(kind=kind,old=old,expected=digest(json.dumps([title,text,stamp]).encode()))
        return 'Saved '+old['id'],reversal
    if kind=='notes':
        item=notes(con,'save',dict(title=title,text=text))
    else:
        item=word_document.dispatch(con,'new',{},None,None)
        word_document.dispatch(con,'save',dict(id=item['id'],title=title,text=text),None,None)
    row=con.execute('SELECT * FROM '+table+' WHERE id=?',(item['id'],)).fetchone()
    provenance([kind,item['id']],permissions.digest(dict(row)),True)
    return 'Created '+item['id'],None


def snapshot(fd,name):
    with os.fdopen(os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd),'rb') as src:
        meta=os.fstat(src.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1 or meta.st_uid!=os.getuid():
            raise ValueError('Choose an owned regular file with no other links.')
        return src.read(LIMIT+1),meta


def identity(meta):
    return [meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns]


def write_checked(parent,name,version,data):
    # Share the Files editor lock. Resolve every name relative to the pinned directory.
    lock=os.open('.os2121-edit.lock',os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW|os.O_NONBLOCK,0o600,dir_fd=parent)
    with os.fdopen(lock,'wb') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        current,meta=snapshot(parent,name)
        if digest(current)!=version or meta.st_mode&0o7111:
            raise ValueError('File changed or is executable. Reopen it in Files.')
        tmp='.os2121-edit-'+uuid.uuid4().hex
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
        try:
            with os.fdopen(fd,'wb') as out:
                out.write(data)
                out.flush()
                os.fchmod(out.fileno(),meta.st_mode&0o666)
                os.fsync(out.fileno())
            if identity(meta)!=identity(os.stat(name,dir_fd=parent,follow_symlinks=False)):
                raise ValueError('File changed during save.')
            os.replace(tmp,name,src_dir_fd=parent,dst_dir_fd=parent)
            os.fsync(parent)
        finally:
            try: os.unlink(tmp,dir_fd=parent)
            except FileNotFoundError: pass


def manage(args):
    op=args['operation']
    path=args['path']
    fields=parts(path)
    if op in ('move','rename'):
        target=parts(args['destination'])
        if len(fields)<2 or len(target)<2 or fields[0]=='Chats' or target[0]=='Chats':
            raise ValueError('Choose a user file outside Chats.')
        with directory(fields[:-1]) as src:
            _,meta=snapshot(src,fields[-1])
        message=files(args)
        return message,dict(kind='move',path=args['destination'],destination=path,identity=identity(meta))
    if op in ('list','create','mkdir'):
        message=files(args)
        if op=='create':
            with directory(fields[:-1]) as src:
                data,meta=snapshot(src,fields[-1])
                if data==args['text'].encode():
                    provenance(['file',path],permissions.digest([identity(meta),digest(data)]),True)
        return message,None
    if op not in ('read','replace','append','copy') or len(fields)<2:
        raise ValueError('Choose an item in Files.')
    expect(args,{'operation','path'}|({'destination'} if op=='copy' else set() if op=='read' else {'text'}))
    name=fields[-1]
    suffix=Path(name).suffix.lower()
    if suffix not in ('.txt','.md','.csv','.docx'):
        raise ValueError('Choose a text, Markdown, CSV or Word file.')
    with directory(fields[:-1]) as src:
        data,meta=snapshot(src,name)
        owned=provenance(['file',path],permissions.digest([identity(meta),digest(data)]))
        item='created' if owned else permissions.digest(identity(meta)[:2])
        if suffix=='.docx' and op=='read':
            if meta.st_size>16*1024*1024:
                raise ValueError('Choose a Word file under 16 MiB.')
            with tempfile.TemporaryDirectory() as tmp:
                staged=Path(tmp)/'document.docx'
                with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=src),'rb') as f:
                    if identity(os.fstat(f.fileno()))!=identity(meta): raise ValueError('File changed.')
                    staged.write_bytes(f.read(meta.st_size))
                text=word_document.document_text(staged)
            return share(text,file=item),None
        if len(data)>LIMIT or suffix=='.docx':
            raise ValueError('Choose a plain text file up to 32 KiB, or export Word as a new copy.')
        old=bounded(data.decode('utf-8'))
        if op=='read':
            return share(path+'\n\n'+old,file=item),None
        if op=='copy':
            return files(dict(operation='create',path=args['destination'],text=old)),None
        if fields[0]=='Chats':
            raise ValueError('Chat transcripts are read-only.')
        new=bounded((old if op=='append' else '')+args['text'])
        review('Save changes to '+path+'?', 'Original\n'+old+'\n\nProposed\n'+new,file=item,owned=owned)
        write_checked(src,name,digest(data),new.encode())
        if owned:
            saved,meta=snapshot(src,name)
            if saved==new.encode(): provenance(['file',path],permissions.digest([identity(meta),digest(saved)]),True)
        return 'Saved '+path,dict(kind='file',path=path,old=old,expected=digest(new.encode()))


def reverse(con,data):
    kind=data['kind']
    if kind=='move':
        a,b=parts(data['path']),parts(data['destination'])
        review('Move back without overwriting?',data['path']+'\nTo\n'+data['destination'],undo=data['path'])
        with directory(a[:-1]) as src,directory(b[:-1]) as dst:
            _,meta=snapshot(src,a[-1])
            if identity(meta)!=data['identity']: raise ValueError('File changed since the move.')
            move_new(src,a[-1],dst,b[-1])
    elif kind=='file':
        a=parts(data['path'])
        review('Restore the earlier file?',data['path']+'\n\n'+data['old'],undo=data['path'])
        with directory(a[:-1]) as fd:
            write_checked(fd,a[-1],data['expected'],data['old'].encode())
    elif kind in ('word','notes'):
        table='notes' if kind=='notes' else 'word_drafts'
        old=data['old']
        row=con.execute('SELECT title,text,updated FROM '+table+' WHERE id=?',(old['id'],)).fetchone()
        if not row or digest(json.dumps(list(row)).encode())!=data['expected']:
            raise ValueError('This document has changed since the edit.')
        review('Restore the earlier '+kind.title()+' version?',old['title']+'\n'+old['text'],undo=kind+'/'+old['id'])
        if con.execute('UPDATE '+table+' SET title=?, text=?,updated=? WHERE id=? AND title=? AND text=? AND updated=?',
                       (old['title'],old['text'],now(),old['id'],*row)).rowcount!=1:
            raise ValueError('Document changed during review.')
    else:
        raise ValueError('This step cannot be reversed.')
