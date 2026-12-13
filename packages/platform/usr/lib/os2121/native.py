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
import time
from common import PROVIDERS, check, output, launch, notes, states, set_setting, note_event
from display import display_info, virtual
import file_preview
from surface_windows import windows, launch_window, open_updates
import provider_features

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

def folder_parts(value):
    if not isinstance(value,str) or len(value)>2048:
        raise ValueError('Invalid folder path.')
    parts=value.split('/') if value else []
    if len(parts)>48 or any(not name or name.startswith('.') or chr(0) in name or len(os.fsencode(name))>255 for name in parts):
        raise ValueError('Select a folder within Files.')
    return parts

def file_path(args, with_name=True):
    root=folders().get(args.get('location'))
    if root is None: raise ValueError('Unknown file location.')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    for part in folder_parts(args.get('directory','')):
        root=root/part
        if root.is_symlink() or not root.is_dir():
            raise ValueError('This folder is no longer available.')
    if not with_name: return root
    name=args.get('name')
    if not isinstance(name,str) or not name or name in ('.','..') or chr(0) in name or Path(name).name!=name:
        raise ValueError('Select one file in this folder.')
    path=root/name
    if path.is_symlink(): raise ValueError('Open symbolic links from the native file manager.')
    path.stat()
    return path

def library_index(root):
    rows=[]
    scanned=0
    for directory, children, names in os.walk(root,followlinks=False):
        where=Path(directory)
        children[:]=sorted(d for d in children if not d.startswith('.') and not (where/d).is_symlink())
        relative=where.relative_to(root).as_posix()
        if relative=='.':relative=''
        if len(relative)>2048 or len(relative.split('/'))>=48:children.clear()
        scanned+=1
        for name in sorted(names):
            if name.startswith('.'):continue
            try:
                st=(where/name).lstat()
                if not stat.S_ISREG(st.st_mode):continue
                rows.append(dict(name=name,directory=relative,mtime=datetime.datetime.fromtimestamp(st.st_mtime,datetime.timezone.utc).isoformat()))
            except (OSError,ValueError,OverflowError):continue
            if len(rows)>=3000:return dict(items=rows,partial=True)
        if scanned>=3000:return dict(items=rows,partial=True)
    return dict(items=rows,partial=False)

def files(con,method,args,dialog):
    if method=='index':return library_index(file_path(args,False))
    if method=='mkdir':
        root=file_path(args,False)
        name=args.get('name')
        if not isinstance(name,str) or not name.strip() or len(folder_parts(name))!=1:
            raise ValueError('Give the new folder a name.')
        (root/name).mkdir(mode=0o700)
        note_event(con,'Created folder',name)
        return True
    if method=='list':
        root=file_path(args,False)
        rows=[]
        for p in root.iterdir():
            try:
                st=p.lstat()
                if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)) or p.name.startswith('.'): continue
                rows.append(dict(name=p.name,size=st.st_size,mtime=datetime.datetime.fromtimestamp(st.st_mtime,datetime.timezone.utc).isoformat(),isDir=stat.S_ISDIR(st.st_mode)))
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
    if method=='createZip':
        from archive_view import create
        name=create(file_path(args,False),args.get('items'),args.get('name'))
        note_event(con,'Created ZIP',name)
        return name
    p=file_path(args)
    if method=='pdfSearch': return file_preview.search_pdf(p,args.get('query'))
    if method=='extract': return file_preview.extract_archive(con,p)
    if method=='transcript': return file_preview.transcript(p,args.get('index'))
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
    if method=='hostExport':
        import host_drop
        if not p.is_file(): raise ValueError('Choose a regular file.')
        if not host_drop.export(p,dialog,atomic_copy): return False
        note_event(con,'Sent file to host',p.name)
        return True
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

FEATURES=provider_features.FEATURES
APPS={
  'chromium':['chromium','--no-first-run','--new-window'], 'browser':['chromium','--no-first-run','--new-window'],
  'chat-archive':['/usr/bin/os2121-chat-archive'],
  'network':['nm-connection-editor'], 'audio':['pavucontrol'],'bluetooth':['blueman-manager'],
  'files':['thunar'], 'recorder':['gnome-sound-recorder'], 'capture':['xfce4-screenshooter'],
  'updates':['/usr/bin/os2121-updates'], 'feedback':['/usr/bin/os2121-feedback'],
  'terminal':['/usr/bin/os2121-terminal'],
}

def dispatch(con,action,args,dialog):
    if not isinstance(args,dict): raise ValueError('Invalid action parameters.')
    if action.startswith('features.'):
        return provider_features.dispatch(con,action.split('.',1)[1],args)
    if action in ('voice.model','voice.prepare','voice.inputs','voice.select','voice.start','voice.status','voice.stop','voice.cancel','voice.copy'):
        import voice
        return voice.dispatch(action.split('.',1)[1],args)
    if action=='state.get':
        config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
        return dict(states(con), forceClassic=(config/'os2121'/'classic').is_file())
    if action=='settings.set':
        key=args.get('key')
        if key=='workspace': raise ValueError('Use the workspace selector.')
        return set_setting(con,key,args.get('value'),snapshot=not args.get('ackOnly'))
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
        if name=='updates':
            result=open_updates(cmd)
        elif name in ('browser','chromium','terminal') or (name not in APPS and feature!='assistant'):
            result=launch_window(cmd,name if name in APPS else provider)
        else:
            result=launch(cmd)
        note_event(con,'Opened application',name)
        return result
    if action=='agents.status': return json.loads(check(['os2121-agent','status']))
    if action=='audio.playback' and virtual()=='vmware':
        import playback
        if 'mode' in args:
            playback.configure('vmware', args['mode'])
        return playback.details()
    if action=='system.status': return status()
    if action=='system.volume': check(['wpctl','set-volume','@DEFAULT_AUDIO_SINK@',str(bounded(args.get('value')))+'%']);return True
    if action=='system.mute': check(['wpctl','set-mute','@DEFAULT_AUDIO_SINK@','toggle']);return True
    if action=='system.brightness':
        if not list(Path('/sys/class/backlight').glob('*/brightness')): raise ValueError('This display has no guest-controlled backlight.')
        check(['brightnessctl','--class=backlight','set',str(max(1,bounded(args.get('value'))))+'%']);return True
    if action in ('display.primary', 'display.modes', 'display.tryMode', 'display.keepMode', 'display.undoMode'):
        import display_modes
        return display_modes.dispatch(action.split('.', 1)[1], args)
    if action in ('display.fit','display.reconnect'):
        info=display_info()
        if virtual()=='vmware':
            if action=='display.fit' and not info['output']:
                raise ValueError('No active VMware display was reported. Open VMware diagnostics in Display settings.')
            if not info['vmwareTools']:
                # A deliberate recovery click uses systemd's existing authorization.
                check(['systemctl','start','open-vm-tools.service'], timeout=90)
                if output(['systemctl','is-active','open-vm-tools.service']) != 'active':
                    raise ValueError('Debian did not start the VMware Tools system service. Restart the guest and check VMware diagnostics.')
            if action=='display.fit':
                import display_modes
                # Release the manual override before asking Fusion for new geometry.
                name=info['output']
                before=(info['pixelWidth'],info['pixelHeight'])
                display_modes.synchronize(probe=True, resume=name)
                monitor=display_modes.query().get(name, {})
                current=(monitor.get('width'),monitor.get('height'))
                if current==before and info['vmwareTools']:
                    # On vmwgfx the X11 vmusr plugin backs off to resolutionKMS
                    # in the system service. Restarting vmusr alone cannot resend
                    # that service's resolution_server capability to Fusion.
                    check(['systemctl','restart','open-vm-tools.service'], timeout=90)
            check(['/usr/lib/os2121/guest-tools','restart'], timeout=45)
            if action=='display.fit':
                for attempt in range(8):
                    display_modes.synchronize(probe=True)
                    monitor=display_modes.query().get(name, {})
                    current=(monitor.get('width'),monitor.get('height'))
                    if current!=before and all(current):
                        break
                    if attempt<7:
                        time.sleep(.2)
                return dict(changed=bool(all(current) and current!=before),
                            width=current[0],height=current[1])
        elif action=='display.reconnect': raise ValueError('Guest integration is available in VMware.')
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
    if action.startswith('word.'):
        import word_document
        return word_document.dispatch(con, action[5:], args, dialog, file_path)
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
