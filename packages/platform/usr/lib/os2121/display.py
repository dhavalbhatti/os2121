"""X11 virtual-mode tracking, shell zoom and toolkit text DPI."""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from common import RUNTIME, FINISHES, SCALES, database, output
import display_modes
from rendering import graphics_details

OPENBOX = Path('/usr/share/os2121/platform/openbox.xml')
THEMES = Path('/usr/share/themes')
VM = None

def virtual():
    global VM
    if VM is None:
        VM=output(['/usr/lib/os2121/guest-tools','detect']) or 'none'
    return VM

def modes(raw):
    match=re.search(r'current (\d+) x (\d+)',raw)
    width,height=(int(match[1]),int(match[2])) if match else (0,0)
    displays=display_modes.outputs(raw)
    origin=next((k for k,v in displays.items() if v['x']==v['y']==0),next(iter(displays),''))
    name=next((k for k,v in displays.items() if v['primary']),origin)
    primary={'name':name,**displays[name]} if name else {}
    return width,height,primary

def automatic(display, vm):
    width,height=display.get('width',0),display.get('height',0)
    if not width or not height:
        return 1, 'default', None
    if vm == 'none':
        mm_w,mm_h=display['mmWidth'],display['mmHeight']
        if display['rotated']:
            mm_w,mm_h=mm_h,mm_w
        if 45<=mm_w<=3000 and 45<=mm_h<=2200:
            x,y=width*25.4/mm_w,height*25.4/mm_h
            if 35 <= min(x,y) <= max(x,y) <= 600 and max(x,y) / min(x,y) < 1.2:
                dpi=(x+y)/2
                scalar=2 if dpi>=205 else 1.5 if dpi>=165 else 1.25 if dpi>=135 else 1
                return scalar, 'physical-size', round(dpi)
    # A virtual monitor's millimetres commonly encode 96 DPI at every mode.
    # Use the backing mode of one output; an ultrawide or combined canvas is
    # not by itself evidence that the host has exposed high-density pixels.
    long,short=sorted((width,height),reverse=True)
    if long>=3100 and short>=1750: scalar=2
    elif long>=2450 and short>=1450: scalar=1.5
    elif long>=2200 and short>=1260: scalar=1.25
    else: scalar=1
    return scalar, 'guest-pixels' if vm!='none' else 'default', None

def fit_scale(requested,width,height):
    """Preserve zoom when possible and keep a usable layout on a smaller output."""
    if not width or not height: return requested
    # Minimum CSS layout for both toolbars and the compact chat composer.
    return min(requested,max(1,min(width/540,height/360)))


def primary_bounds(width,height,target):
    """One output in physical root coordinates. Never span the full X11 canvas."""
    x,y=max(0,target.get('x',0)),max(0,target.get('y',0))
    w,h=target.get('width') or width,target.get('height') or height
    if width and height:
        if x>=width or y>=height: return (0,0,width,height)
        w,h=min(w,width-x),min(h,height-y)
    return x,y,w,h


def display_info(scale=None, *, include_integration=True):
    if not scale:
        con=database()
        try:
            row=con.execute("SELECT value FROM settings WHERE key='scale'").fetchone()
            scale=row[0].strip('"') if row else 'auto'
        finally: con.close()
    if scale not in SCALES: scale='auto'
    w,h,target=modes(output(['xrandr','--current']))
    vm=virtual()
    scalar,basis,dpi=automatic(target,vm)
    if scale!='auto':
        scalar,basis=float(scale),'manual'
    name=target.get('name','')
    x,y,pw,ph=primary_bounds(w,h,target)
    requested=scalar
    scalar=fit_scale(requested,pw,ph)
    info=dict(width=w,height=h,geometryKnown=bool(w and h),scale=scale,resolvedScale=scalar,
              pixelWidth=pw,pixelHeight=ph,pixelX=x,pixelY=y,requestedScale=requested,
              scaleSource=basis,detectedDpi=dpi,
              output=name)
    if include_integration:
        info.update(graphics_details())
        info.update(
            followHost=bool(vm=='vmware' and name and not display_modes.preference(name)),
            vmwareTools=vm=='vmware' and output(['systemctl','is-active','open-vm-tools.service'])=='active',
            autoFit=vm=='vmware' and bool(output(['/usr/lib/os2121/guest-tools','status'])),
            vmblockMounted=os.path.ismount('/run/vmblock-fuse'))
    return info

def atomic(path, data):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f: f.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def publish_appearance(theme, startup):
    # GTK X11 clients listen to XSettings. Libadwaita and portal clients
    # additionally consume the user's light/dark preference through GSettings.
    from gi.repository import Gio, GLib
    try:
        scheme = (THEMES / theme / 'color-scheme').read_text().strip()
        source = Gio.SettingsSchemaSource.get_default()
        schema = source.lookup('org.gnome.desktop.interface', True) if source else None
        if not schema or scheme not in ('light', 'dark'):
            return
        settings = Gio.Settings.new_full(schema, None, None)
        settings.delay()
        for key, value in [('gtk-theme', theme), ('color-scheme', 'prefer-' + scheme)]:
            if schema.has_key(key) and settings.is_writable(key) and settings.get_string(key) != value:
                settings.set_string(key, value)
        settings.apply()
        if startup:
            Gio.Settings.sync()  # mg-display exits as soon as preparation finishes.
    except (OSError, GLib.Error, ValueError) as error:
        print(f'Could not publish desktop appearance: {error}', file=sys.stderr)


def configure(scale=None, refresh=True):
    info=display_info(scale, include_integration=False)
    scalar=info['resolvedScale']
    dpi=round(96*scalar)
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    root=ET.fromstring(OPENBOX.read_text())
    ns={'o':'http://openbox.org/3.4/rc'}
    ET.register_namespace('',ns['o'])
    config=Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')
    con=database()
    try:
        row=con.execute("SELECT value FROM settings WHERE key='classic'").fetchone()
        classic=(config/'os2121'/'classic').is_file() or bool(row and json.loads(row[0]))
    finally:
        con.close()
    for key,lower,fraction,upper in [('top',44,.058,60),('bottom',55,.075,77)]:
        pixels=max(lower*scalar,min((info['pixelHeight'] or info['height'])*fraction,upper*scalar))
        if not classic:
            w,h=(info.get('pixelWidth') or info.get('width') or 0)/scalar,(info['pixelHeight'] or info['height'])/scalar
            unit=max(8,min(18,int(min(w/178,h/100)+.5)))
            pixels=min(9*unit,max(55,.1*h))*scalar
        root.find('o:margins/o:'+key,ns).text=str(round(pixels))
    con=database()
    try:
        row=con.execute("SELECT value FROM settings WHERE key='finish'").fetchone()
        finish=json.loads(row[0]) if row else 'magnesium'
    finally:
        con.close()
    if finish not in FINISHES: finish='magnesium'
    theme='Magnesium-'+finish
    root.find('o:theme/o:name',ns).text=theme
    ob=ET.tostring(root,encoding='unicode')
    config=RUNTIME/'rc.xml'
    changed=not config.exists() or config.read_text()!=ob
    if changed: atomic(config,ob)
    xs=RUNTIME/'xsettings.conf'
    # GTK exposes integral widget scale; compatible X11 clients also consume residual text DPI.
    widget_scale=max(1, int(scalar))
    xdata=f'Gdk/WindowScalingFactor {widget_scale}\nGdk/UnscaledDPI {round(96*scalar/widget_scale*1024)}\nXft/DPI {dpi*1024}\nXft/Antialias 1\nXft/Hinting 1\nXft/HintStyle "hintslight"\nGtk/FontName "Sans 10"\nNet/ThemeName "{theme}"\n'
    previous=xs.read_text() if xs.exists() else ''
    settings_changed=previous!=xdata
    if settings_changed: atomic(xs,xdata)
    theme_changed=f'Net/ThemeName "{theme}"' not in previous.splitlines()
    if not refresh or theme_changed:
        publish_appearance(theme, startup=not refresh)
    if not refresh or theme_changed or f'Xft/DPI {dpi*1024}' not in previous.splitlines():
        # Merge per-app X colors and font settings without replacing unrelated resources.
        resources=f'Xft.dpi: {dpi}\nXft.antialias: 1\nXft.hinting: 1\nXft.hintstyle: hintslight\n'
        try:
            resources+=(THEMES/theme/'Xresources').read_text()
        except OSError:
            pass
        try:
            subprocess.run(['xrdb','-nocpp','-merge'], input=resources, text=True, timeout=3, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Could not update X11 appearance: {error}', file=sys.stderr)
    if refresh and changed: output(['openbox','--reconfigure'])
    if refresh and settings_changed:
        try:
            pid=int((RUNTIME/'xsettings.pid').read_text())
            if Path(f'/proc/{pid}/comm').read_text().strip()=='xsettingsd': os.kill(pid,signal.SIGHUP)
        except (ValueError,OSError): pass
    return info
