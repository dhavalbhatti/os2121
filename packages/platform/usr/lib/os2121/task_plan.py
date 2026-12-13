"""Bounded plans for new content. No opaque commands, existing-item edits or system changes."""
import json
import re
from pathlib import PurePosixPath
from permissions import classify, canonical, folder_rule, ALWAYS

APPS=('notes','files','calculator','settings','word','history','builder','library','store')
BATCH=('open_app','tile_apps','workspace','documents','manage_files','create_note')
LAST='$lastWord'


def check_path(path,suffixes=()):
    folder_rule('names',path)
    parent,_,name=path.rpartition('/')
    if not parent or path.split('/')[0] not in ('Projects','Generated','Downloads'):
        raise ValueError('Use Projects, Generated or Downloads for a task plan.')
    if len(path.split('/'))>32 or any(len(p.encode())>255 for p in path.split('/')):
        raise ValueError('Use a shorter path.')
    if suffixes and PurePosixPath(name).suffix.lower() not in suffixes:
        raise ValueError('Choose a supported filename.')


def validate(steps):
    if not isinstance(steps,list) or not 2<=len(steps)<=20 or len(json.dumps(steps))>170000:
        raise ValueError('Use 2–20 steps with a bounded preview.')
    result=[]
    has_word=False
    for step in steps:
        if not isinstance(step,dict) or set(step)!={'tool','arguments'} or step['tool'] not in BATCH:
            raise ValueError('A task can only create new items or arrange local apps.')
        tool,a=step['tool'],step['arguments']
        if not isinstance(a,dict) or not all(isinstance(s,str) and len(s.encode())<=32768 and
                all(c.isprintable() or c in "\n\t\r" for c in s) for s in a.values()):
            raise ValueError('Use plain text in task steps.')
        op=a.get('operation')
        keys=set(a)
        title=a.get('title','Untitled')
        text=a.get('text','')
        ok=False
        if tool=='open_app' and keys=={'app'} and a['app'] in APPS:
            label='Open '+a['app']
            ok=True
        elif tool=='tile_apps' and keys=={'left','right'} and a['left'] in APPS and a['right'] in APPS and a['left']!=a['right']:
            label='Tile '+a['left']+' and '+a['right']
            ok=True
        elif tool=='manage_files' and op in ('mkdir','create') and keys==({'path','operation'} if op=='mkdir' else {'path','operation','text'}):
            check_path(a['path'],() if op=='mkdir' else ('.txt','.md','.csv'))
            label=('Create folder ' if op=='mkdir' else 'Create file ')+a['path']
            ok=True
        elif tool=='create_note' or (tool=='documents' and op=='create' and a.get('app') in ('notes','word')):
            if tool=='create_note': ok=keys=={'title','text'} and len(title)<=96 and 0<len(text.strip()) and len(text)<=32000
            else: ok=keys in ({'operation','app','text','title'},{'operation','app','text'})
            ok=ok and 0<len(title.strip()) and len(title)<=180 and title.isprintable()
            label='Create '+a.get('app','note')+' “'+title+'”'
            if a.get('app')=='word': has_word=True
        elif tool=='documents' and op=='export' and keys=={'app','operation','id','path'}:
            ok=a['app']=='word' and a['id']==LAST and has_word
            check_path(a['path'],('.docx',))
            label='Export the preceding new Word draft to '+a['path']
        elif tool=='workspace' and op=='build' and keys in ({'operation','value','kind'},{'operation','value','kind','text'}):
            ok=(a['kind'] in ('checklist','pad','counter','timer') and a['value'].isprintable()
                and 0<len(a['value'].strip())<=64 and len(text.splitlines())<=40
                and all(0<len(s)<=150 and s.isprintable() for s in text.splitlines()))
            label='Create '+a['kind']+' · '+a['value']
        elif tool=='workspace' and op=='calculate' and keys=={'operation','value'}:
            ok=bool(re.fullmatch(r'[0-9eE+*/(). -]{1,200}',a['value']))
            label='Calculate '+a['value']
        if not ok: raise ValueError('This operation cannot be bundled. Review it separately.')
        r=classify(tool,a,{'owned':True})
        if r.limit!=ALWAYS: raise ValueError('This step needs individual review.')
        result.append((canonical(tool,a),r,(label,text)))
    return result
