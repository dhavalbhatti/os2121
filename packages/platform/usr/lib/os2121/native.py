"""Native operations offered only to the packaged Magnesium shell."""
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
from common import PROVIDERS, check, output, launch, notes, states, set_setting, note_event
from display import display_info, virtual
import file_preview

def bounded(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not 0<=value<=100:
        raise ValueError('Choose a value between 0 and 100.')
    return round(value)

def status():
    nm=output(['nmcli','-t','-f','STATE','general'])
    volume=output(['wpctl','get-volume','@DEFAULT_AUDIO_SINK@'])
    parsed=re.search(r'Volume:\s+([\d.]+)', volume)
    battery=next((p for p in Path('/sys/class/power_supply').glob('*/capacity') if p.is_file()),None)
    light=next(Path('/sys/class/backlight').glob('*/actual_brightness'),None)
    try: level=round(100*int(light.read_text())/int((light.parent/'max_brightness').read_text())) if light else None
    except (OSError,ValueError,ZeroDivisionError): level=None
    try: capacity=int(battery.read_text()) if battery else None
    except (OSError,ValueError): capacity=None
    return dict(online=nm.startswith('connected'), volume=min(100,round(float(parsed[1])*100)) if parsed else None,
                muted='[MUTED]' in volume, virtualization=virtual(),display=display_info(),
                battery=capacity,brightness=level)

def folders():
    return {k:Path.home()/'OS2121'/k for k in ['Projects','Shared','Generated','Chats']} | {'Downloads':Path.home()/'Downloads'}

def file_path(args, with_name=True):
    root=folders().get(args.get('location'))
    if root is None: raise ValueError('Unknown file location.')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not with_name: return root
    name=args.get('name')
    if not isinstance(name,str) or not name or name in ('.','..') or Path(name).name!=name:
        raise ValueError('Select one file in this folder.')
    path=root/name
    if path.is_symlink(): raise ValueError('Open symbolic links from the native file manager.')
    path.stat()
    return path

def files(con,method,args,dialog):
    if method=='list':
        root=file_path(args,False)
        rows=[]
        for p in root.iterdir():
            try:
                st=p.lstat()
                if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)) or p.name.startswith('.'): continue
                rows.append(dict(name=p.name,size=st.st_size,mtime=datetime.datetime.fromtimestamp(st.st_mtime,datetime.timezone.utc).isoformat(),isDir=p.is_dir()))
            except OSError: continue
        return sorted(rows,key=lambda r:(not r['isDir'],r['name'].casefold()))
    if method=='import':
        root=file_path(args,False)
        name=dialog('open','Import into '+args['location'])
        if name is None: return False
        with Path(name).open('rb') as src:
            dest=root/Path(name).name
            with dest.open('xb') as target:
                try: shutil.copyfileobj(src,target)
                except Exception:
                    dest.unlink(missing_ok=True)
                    raise
        note_event(con,'Imported file',dest.name)
        return True
    p=file_path(args)
    if method=='preview':
        return file_preview.preview(con,p,args.get('page',1))
    if method in ('draft','save','discard'):
        result=file_preview.edit(con,p,method,args)
        if method=='save':note_event(con,'Edited file',p.name)
        return result
    if method=='read':
        if not p.is_file() or p.suffix.lower() not in ('.txt','.md','.csv','.json','.log','.tsv'): raise ValueError('Choose a text document.')
        if p.stat().st_size>1024*1024: raise ValueError('Open files larger than 1 MiB in the native viewer.')
        return {'text':p.read_text(encoding='utf-8-sig')}
    if method=='export':
        if not p.is_file(): raise ValueError('Choose a regular file.')
        name=dialog('save','Export '+p.name,p.name)
        if name is None: return False
        dest=Path(name)
        if dest.exists() and dest.samefile(p): return True
        atomic_copy(p,dest)
        note_event(con,'Exported file',p.name)
        return True
    if method=='open':
        if p.is_dir(): launch(['thunar',str(p)])
        elif not p.is_file(): raise ValueError('Choose a regular file.')
        elif p.suffix.lower() in file_preview.AUDIO_SUFFIXES|file_preview.VIDEO_SUFFIXES and shutil.which('mpv'):
            launch(['mpv','--no-config','--no-ytdl','--force-window=yes','--',str(p)])
        elif p.suffix.lower() in {'.pdf'}|file_preview.TEXT_SUFFIXES|file_preview.IMAGE_SUFFIXES|file_preview.AUDIO_SUFFIXES|file_preview.VIDEO_SUFFIXES:
            launch(['chromium','--user-data-dir='+str(Path.home()/'.config/os2121/viewer'),'--no-first-run','--app='+p.as_uri()])
        else:
            launch(['thunar','--select',str(p)])
        note_event(con,'Opened file',p.name)
        return True
    raise ValueError('Unsupported file action.')

def atomic_copy(src,dest):
    fd,tmp=tempfile.mkstemp(prefix='.os2121-',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as target, src.open('rb') as source:
            shutil.copyfileobj(source,target,1024*1024)
            target.flush();os.fsync(target.fileno())
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def window_list():
    result=[]
    for line in output(['wmctrl','-lx']).splitlines():
        parts=line.split(None,4)
        if len(parts)<5: continue
        wid,desk,kind,host,title=parts
        if 'os2121-shell' in kind.lower() or title=='OS2121 Magnesium Desktop': continue
        if re.fullmatch(r'0x[0-9a-fA-F]+',wid) and desk!='-1':
            result.append({'id':wid,'title':title,'class':kind})
    return result

def windows(method,args):
    if method=='list': return window_list()
    if method=='desktop':
        check(['wmctrl','-k','on']);return True
    wid=args.get('id')
    if not any(x['id']==wid for x in window_list()): raise ValueError('This window has closed.')
    if method=='minimize': check(['xdotool','windowminimize',str(int(wid,16))])
    elif method=='close': check(['wmctrl','-ic',wid])
    elif method=='focus':
        check(['wmctrl','-k','off']); check(['wmctrl','-ia',wid])
    elif method=='restore':
        check(['wmctrl','-ia',wid]);check(['wmctrl','-ir',wid,'-b','add,maximized_vert,maximized_horz'])
    elif method=='tile':
        side=args.get('side')
        if side not in ('left','right'): raise ValueError('Choose a side.')
        rect=re.search(r'WA:\s*(-?\d+),(-?\d+)\s+(\d+)x(\d+)',output(['wmctrl','-d']))
        if not rect: raise ValueError('The window manager is unavailable.')
        x,y,w,h=map(int,rect.groups())
        left=w//2
        if side=='right': x+=left;w-=left
        else: w=left
        check(['wmctrl','-ir',wid,'-b','remove,maximized_vert,maximized_horz'])
        check(['wmctrl','-ir',wid,'-e',f'0,{x},{y},{w},{h}'])
    else: raise ValueError('Unsupported window control.')
    return True

FEATURES={'chatgpt':{'chat','library','images','projects'},'claude':{'chat','artifacts','projects','skills'},'gemini':{'chat','gems','images','canvas'}}
APPS={
  'chromium':['chromium','--no-first-run','--new-window'], 'browser':['chromium','--no-first-run','--new-window'],
  'network':['nm-connection-editor'], 'audio':['pavucontrol'],'bluetooth':['blueman-manager'],
  'files':['thunar'], 'recorder':['gnome-sound-recorder'], 'capture':['xfce4-screenshooter'],
  'updates':['/usr/bin/os2121-updates'], 'feedback':['/usr/bin/os2121-feedback'],
}

def dispatch(con,action,args,dialog):
    if not isinstance(args,dict): raise ValueError('Invalid action parameters.')
    if action=='state.get': return states(con)
    if action=='settings.set':
        key=args.get('key')
        if key=='workspace': raise ValueError('Use the workspace selector.')
        return set_setting(con,key,args.get('value'))
    if action=='workspaces.select':
        result=set_setting(con,'workspace',args.get('id'))
        note_event(con,'Selected workspace',result['workspace'])
        return result
    if action=='apps.launch':
        name=args.get('id','')
        if name in APPS: cmd=APPS[name]
        else:
            provider,sep,feature=name.partition('-')
            if provider not in PROVIDERS or sep and feature not in FEATURES[provider]|{'assistant'}:
                raise ValueError('Unknown application.')
            cmd=['os2121-agent','assistant',provider] if feature=='assistant' else ['os2121-agent','open',provider,feature or 'chat']
        output(['wmctrl','-k','off'])
        launch(cmd);note_event(con,'Opened application',name)
        return True
    if action=='agents.status': return json.loads(check(['os2121-agent','status']))
    if action=='system.status': return status()
    if action=='system.volume': check(['wpctl','set-volume','@DEFAULT_AUDIO_SINK@',str(bounded(args.get('value')))+'%']);return True
    if action=='system.mute': check(['wpctl','set-mute','@DEFAULT_AUDIO_SINK@','toggle']);return True
    if action=='system.brightness':
        if not list(Path('/sys/class/backlight').glob('*/brightness')): raise ValueError('This display has no guest-controlled backlight.')
        check(['brightnessctl','--class=backlight','set',str(max(1,bounded(args.get('value'))))+'%']);return True
    if action=='display.fit':
        info=display_info()
        if virtual()=='vmware':
            if not info['vmwareTools']: raise ValueError('VMware guest service is not running.')
            if not info['autoFit']: launch(['vmware-user-suid-wrapper'])
        elif info['output']: check(['xrandr','--output',info['output'],'--auto'])
        else: raise ValueError('No connected display found.')
        return True
    if action=='system.power':
        power=args.get('action')
        if power=='lock':check(['dm-tool','lock']);return True
        if power not in ('restart','shutdown'): raise ValueError('Unknown power action.')
        if dialog('confirm',('Restart' if power=='restart' else 'Shut down')+' OS2121?', 'Save your work before continuing.'):
            check(['systemctl','reboot' if power=='restart' else 'poweroff']);return True
        return False
    if action=='voice.listen':
        result=json.loads(check(['/usr/lib/os2121/voice-command'],timeout=18))
        if not isinstance(result,dict) or not isinstance(result.get('command'),str): raise ValueError('The voice command was not recognized.')
        return {'command':result['command']}
    if action.startswith('windows.'): return windows(action[8:],args)
    if action.startswith('files.'): return files(con,action[6:],args,dialog)
    if action=='notes.export':
        row=con.execute('SELECT * FROM notes WHERE id=?',(args.get('id'),)).fetchone()
        if not row: raise ValueError('Note is unavailable.')
        name=dialog('save','Export note',re.sub(r'[/\x00-\x1f]','_',row['title'])[:140]+'.md')
        if not name:return False
        target=Path(name)
        fd,tmp=tempfile.mkstemp(prefix='.os2121-',dir=target.parent)
        try:
            with os.fdopen(fd,'w') as f: f.write(row['text']);f.flush();os.fsync(f.fileno())
            os.replace(tmp,target)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        note_event(con,'Exported note',row['title']);return True
    if action.startswith('notes.'): return notes(con,action[6:],args)
    if action=='history.list':
        return [dict(row) for row in con.execute('SELECT * FROM events ORDER BY rowid DESC LIMIT 400')]
    raise ValueError('Unsupported desktop action.')
