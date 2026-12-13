"""Per-turn working copy. Only public, packaged interface files are in scope."""
import ctypes as ct
import difflib
import json
import os
from pathlib import Path
import re
import uuid
import unicodedata

from intelligence import directory,review,verified_login

ROOT=Path('/usr/share/os2121/shell')
PREFIX='packages/shell/usr/share/os2121/shell/'
STYLES=('eclipse.css','shell.css','materials.css','apps.css','reply.css','stack.css','voice.css')
SCRIPTS=('eclipse.js','work.js','word.js','scroll.js','stack.js','focus.js','reply.js')
FILES=STYLES+SCRIPTS+('index.html','shell.js','computer.js')


def save(kind,suffix,text):
    if not text or len(text.encode())>90000:raise ValueError('Choose a smaller report or patch.')
    name=kind+'-'+uuid.uuid4().hex[:12]+'.'+suffix
    review('Save a new file in Generated · '+name+'?',text)
    verified_login()
    with directory(['Generated'],create_root=True) as d:
        verified_login()
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=d)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as out:
                out.write(text)
                out.flush()
                os.fsync(out.fileno())
            verified_login()
        except BaseException:
            os.unlink(name,dir_fd=d)
            raise
    return 'Saved Generated/'+name


def source(name):
    if name not in FILES:raise ValueError('Choose a packaged UI file from developer list.')
    path=ROOT/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>512000:
        raise ValueError('Installed source unavailable.')
    return path.read_text(encoding='utf-8')


def syntax(js):
    # JavaScriptCore parses the candidate without ever evaluating it.
    lib=ct.CDLL('libjavascriptcoregtk-4.1.so.0')
    ptr=ct.c_void_p
    def bind(name,out,*args):
        f=getattr(lib,name)
        f.restype=out
        f.argtypes=args
        return f
    ctx=bind('JSGlobalContextCreate',ptr,ptr)(None)
    script=bind('JSStringCreateWithUTF8CString',ptr,ct.c_char_p)(js.encode())
    try:
        if not bind('JSCheckScriptSyntax',ct.c_bool,ptr,ptr,ptr,ct.c_int,ptr)(ctx,script,None,1,None):
            raise ValueError('Invalid JavaScript syntax. The working copy is unchanged.')
    finally:
        bind('JSStringRelease',None,ptr)(script)
        bind('JSGlobalContextRelease',None,ptr)(ctx)


def patch(changes):
    lines=[]
    for name,(old,new) in sorted(changes.items()):
        if source(name)!=old:raise ValueError('Installed files changed. Reset this working copy.')
        lines.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+PREFIX+name,'b/'+PREFIX+name))
    result=''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n' for line in lines)
    if len(result.encode())>30000:raise ValueError('Make a smaller, focused change.')
    return result


def check_text(s):
    if len(s)>8000 or any(c not in '\n\t' and unicodedata.category(c) in ('Cc','Cf','Cs') for c in s):
        raise ValueError('Use a short, visible text replacement.')


def execute(changes,args):
    op=args['operation']
    expected={'read':{'file'},'replace':{'file','before','after'}}.get(op,set())
    if op=='read' and 'line' in args:expected.add('line')
    if set(args)!={'operation'}|expected:raise ValueError('Specify only the required fields.')
    if op=='list':
        text=json.dumps(dict(styles=STYLES,scriptsSyntaxOnly=SCRIPTS,readOnly=FILES[len(STYLES+SCRIPTS):],
                             changed=sorted(changes),lifetime='This request only'))
        review('Share the packaged UI source inventory?',text)
        return text
    if op=='read':
        name=args['file']
        text=changes[name][1] if name in changes else source(name)
        line=args.get('line','1')
        if not re.fullmatch('[1-9][0-9]{0,4}',line):raise ValueError('Use a positive line number.')
        rows=text.splitlines(keepends=True)
        start=int(line)-1
        if start>=len(rows):raise ValueError('Line outside the source file.')
        excerpt=''.join(rows[start:start+100])[:14000]
        review('Share '+name+' from line '+line+' with ChatGPT?',excerpt)
        return json.dumps(dict(file=name,line=int(line),lines=len(rows),source=excerpt))
    if op=='replace':
        name=args['file']
        if name not in STYLES+SCRIPTS:raise ValueError('That source is read-only.')
        before,after=args['before'],args['after']
        for value in (before,after):check_text(value)
        if not before or before==after:raise ValueError('Choose a single nonempty match and change it.')
        old,current=changes.get(name,(None,None))
        if old is None:old=current=source(name)
        if current.count(before)!=1:raise ValueError('Select a unique source excerpt.')
        new=current.replace(before,after,1)
        if name in SCRIPTS:syntax(new)
        elif not new.strip() or new.count('{')!=new.count('}'):
            raise ValueError('Check the stylesheet braces before testing.')
        candidate=dict(changes)
        candidate[name]=(old,new)
        if old==new:del candidate[name]
        body=patch(candidate)
        review('Change the private copy of '+name+'? Review the resulting patch.',body or 'Restore the installed source.')
        verified_login()
        changes.clear()
        changes.update(candidate)
        return 'Updated this request’s working copy only. Test before export.'
    if op=='reset':
        review('Discard this request’s private edits?',', '.join(sorted(changes)))
        changes.clear()
        return 'Working copy cleared.'
    body=patch(changes)
    if op=='diff':
        review('Share the working diff with ChatGPT?',body or 'No changes.')
        return body or 'No changes.'
    if op=='export' and not body:raise ValueError('No changes to export.')
    if op in ('test','export'):
        from studio75 import compare
        review('Test the private UI copy?', 'Measure the installed and proposed styles on synthetic desktops. Edited scripts receive a syntax check only.\n'+body)
        verified_login()
        result=compare(ROOT,{name:new for name,(_,new) in changes.items() if name in STYLES})
        verified_login()
        result['syntaxOnly']=[name for name in changes if name in SCRIPTS]
        if op=='test':return json.dumps(result)
        if result['regressions']:raise ValueError('New layout issues detected. Run test and revise the copy.')
        if body!=patch(changes):raise ValueError('Source changed before export.')
        return save('magnesium','patch',body)+' · Review and test before applying. No installation changed.'
    raise ValueError('Unsupported development action.')
