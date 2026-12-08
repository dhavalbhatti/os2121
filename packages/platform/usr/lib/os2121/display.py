"""X11 virtual-mode tracking, shell zoom and toolkit text DPI."""
import json
import os
import re
import signal
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from common import RUNTIME, FINISHES, database, output, check

OPENBOX = Path('/usr/share/os2121/platform/openbox.xml')
VM = None

def virtual():
    global VM
    if VM is None:
        VM=output(['systemd-detect-virt','--vm']) or 'none'
    return VM

def modes(raw):
    match=re.search(r'current (\d+) x (\d+)',raw)
    width,height=(int(match[1]),int(match[2])) if match else (1024,768)
    displays=[]
    for line in raw.splitlines():
        m=re.match(r'^(\S+) connected( primary)? (\d+)x(\d+)\+(-?\d+)\+(-?\d+).*? (\d+)mm x (\d+)mm',line)
        if m:
            displays.append(dict(name=m[1],primary=bool(m[2]),width=int(m[3]),height=int(m[4]),mm=int(m[7])))
    primary=next((d for d in displays if d['primary']),displays[0] if displays else {})
    return width,height,primary

def resolve(scale, display, width, vm):
    if scale!='auto': return float(scale)
    mm=display.get('mm',0)
    if vm=='vmware':
        # Fusion's virtual millimetres often encode 96 DPI at any guest resolution.
        # Scale the logical workspace up only at large presented pixel widths.
        return 2 if width>=3200 else 1.5 if width>=2450 else 1.25 if width>=2200 else 1
    ppi=display.get('width',width)*25.4/mm if 45<=mm<=2000 else 0
    return 2 if ppi>205 else 1.5 if ppi>=165 else 1.25 if ppi>=135 else 1

def display_info(scale=None):
    if not scale:
        con=database()
        try:
            row=con.execute("SELECT value FROM settings WHERE key='scale'").fetchone()
            scale=row[0].strip('"') if row else 'auto'
        finally: con.close()
    raw=output(['xrandr','--current'])
    w,h,target=modes(raw)
    active=output(['systemctl','is-active','open-vm-tools.service'])=='active' if virtual()=='vmware' else False
    user_agent=bool(output(['pgrep','-u',str(os.getuid()),'-f',r'^(/usr/bin/)?vmtoolsd -n vmusr( |$)'])) if active else False
    return dict(width=w,height=h,scale=scale,resolvedScale=resolve(scale,target,target.get('width',w),virtual()),
                vmwareTools=active,autoFit=user_agent,vmblockMounted=os.path.ismount('/run/vmblock-fuse'),
                output=target.get('name',''))

def atomic(path, data):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f: f.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def configure(scale=None, refresh=True):
    info=display_info(scale)
    scalar=info['resolvedScale']
    dpi=round(96*scalar)
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    root=ET.fromstring(OPENBOX.read_text())
    ns={'o':'http://openbox.org/3.4/rc'}
    ET.register_namespace('',ns['o'])
    for key,lower,fraction,upper in [('top',44,.058,60),('bottom',55,.075,77)]:
        pixels=max(lower*scalar,min(info['height']*fraction,upper*scalar))
        root.find('o:margins/o:'+key,ns).text=str(round(pixels))
    ob=ET.tostring(root,encoding='unicode')
    config=RUNTIME/'rc.xml'
    changed=not config.exists() or config.read_text()!=ob
    if changed: atomic(config,ob)
    xs=RUNTIME/'xsettings.conf'
    con=database()
    try:
        row=con.execute("SELECT value FROM settings WHERE key='finish'").fetchone()
        finish=json.loads(row[0]) if row else 'magnesium'
    finally:
        con.close()
    if finish not in FINISHES: finish='magnesium'
    xdata=f'Xft/DPI {dpi*1024}\nXft/Antialias 1\nXft/Hinting 1\nXft/HintStyle "hintslight"\nGtk/FontName "Sans 10"\nNet/ThemeName "Magnesium-{finish}"\n'
    dpi_changed=not xs.exists() or xs.read_text()!=xdata
    if dpi_changed: atomic(xs,xdata)
    if refresh and changed: output(['openbox','--reconfigure'])
    if refresh and dpi_changed:
        try:
            pid=int((RUNTIME/'xsettings.pid').read_text())
            if Path(f'/proc/{pid}/comm').read_text().strip()=='xsettingsd': os.kill(pid,signal.SIGHUP)
        except (ValueError,OSError): pass
    return info
