"""OS2121 O21 Installer. Single app allowlist. A chosen file is only ever compared."""
import hashlib,os,sys,stat,fcntl,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
SETUP=HERE/'OS2121-Benchmark-Setup.pyz'
BUNDLED=HERE.parents[2]/'share/os2121/packages/OS2121-Benchmark.o21'
DIGEST='07f381be3e2fba0e6b034fba38c961d2a526bef0f2bedc3a0ea40adfacafaaba'
SETUP_DIGEST='d189fd7c3c6effc40a1305eac141e4de821dcc926f051f2b221d8c2a39c48ffe'
ARGS=sys.argv[1:]
if not __debug__ or os.geteuid()==0 or sys.version_info < (3,11):
    sys.exit('Use the regular OS2121 user session and system Python.')
os.umask(0o077)
if SETUP.is_symlink() or hashlib.sha256(SETUP.read_bytes()).hexdigest()!=SETUP_DIGEST:
    sys.exit('The bundled setup could not be verified. Restore it through Updates.')
sys.path.insert(0,str(SETUP))
sys.argv[0]=str(SETUP)
import installer,builder
from skin import Gtk, Gdk, GLib, theme, window, scroll, stack, box, put, pad, lab, btn, brand, cls

class Refusal(Exception):
    pass

def verify(path):
    """Pass bytes of the built-in, verified instrument to the local installer only."""
    if path.suffix.casefold()!='.o21' or not path.is_absolute():
        raise Refusal('Choose a local file ending in .o21.')
    reference,assets=installer.package()
    if builder.sha(reference)!=DIGEST:
        raise Refusal('The built-in package changed. Restore it through Updates.')
    try:
        if not stat.S_ISREG(path.lstat().st_mode):raise Refusal('Select a regular local file. Links and devices cannot be used.')
        fd=os.open(path,os.O_CLOEXEC|os.O_NOFOLLOW|os.O_RDONLY|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size!=len(reference) or f.read(len(reference)+1)!=reference:
                raise Refusal('This edition accepts only the original OS2121 Benchmark v1 package. Choose the included copy or check the file source.')
    except OSError as e:raise Refusal('The package is no longer readable. Choose a local copy and try again.') from e
    if 'measure' not in sys.modules:installer.module('measure',assets['measure.py'])
    import measure
    if measure.arch() not in ('amd64','arm64'):raise Refusal('This package needs OS2121 on Intel or ARM64.')
    return measure

def current():
    home=Path.home()
    if not home.is_absolute() or home.stat().st_uid!=os.geteuid():raise Refusal('Open your own OS2121 account first.')
    for p in [installer.APP,installer.ENTRY]:
        for d in p.parents:
            if d==home:break
            if d.is_symlink() or (d.exists() and (not d.is_dir() or d.stat().st_uid!=os.getuid())):
                raise Refusal('The installation folder is redirected or belongs to another account. Your files were left in place.')
        if p.is_symlink() or (p.exists() and (not p.is_file() or p.stat().st_uid!=os.getuid() or p.stat().st_nlink!=1)):
            raise Refusal('A linked or unexpected item occupies an app location. Review your local files first.')
    try:installed=installer.status()
    except ValueError as e:raise Refusal('Another version or changed file is already present. Keep it and review your files before continuing.') from e
    return 'installed' if installed else ('partial' if installer.APP.exists() or installer.ENTRY.exists() else 'available')

@contextlib.contextmanager
def exclusive():
    fd=os.open(Path.home(),os.O_DIRECTORY|os.O_CLOEXEC|os.O_RDONLY)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise Refusal('Another change is in progress. Review the app again when it finishes.')
        yield
    finally:os.close(fd)

def change(path,old,action):
    with exclusive():
        measure=verify(path)
        state=current()
        if state!=old:raise Refusal('The installation changed in another window. Review it again before continuing.')
        if action=='install' and state in ('available','partial'):
            if measure.osver()=='Unknown':raise Refusal('The OS2121 desktop is missing. Check Updates first.')
            installer.install()
            if current()!='installed':raise Refusal('Installation incomplete. Open the installer to repair it.')
        elif action=='remove' and state=='installed':
            installer.remove()
            if current()!='available':raise Refusal('Removal incomplete. Reopen O21 Installer to check the app.')
        else:raise Refusal('Review the current installation before changing it.')

def launch(path,mode):
    verify(path)
    state=current()
    if mode=='--open' and state!='installed':raise Refusal('Install or repair Benchmark before opening it.')
    if mode not in ('--portable','--open'):raise Refusal('Unknown action.')
    os.execv('/usr/bin/python3',['/usr/bin/python3','-I','-B',str(SETUP),mode])

def control(text,callback,style='soft'):
    b=btn(text,callback,style)
    b.set_size_request(-1,44)
    b.get_accessible().set_name(text)
    return b

def pair(parent,name,value):
    b=put(parent,box(gap=10))
    put(b,lab(name,'sub'),True)
    put(b,lab(value,'strong'))
    return b

def divider(parent):put(parent,Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

class Installer:
    def __init__(self,path=BUNDLED,start=False):
        self.w=window('O21 Installer',596,626)
        self.w.set_icon_name('system-software-install')
        self.w.set_size_request(374,330)
        self.root=stack(0)
        self.w.add(self.root)
        self.w.connect('key-press-event',self.key)
        self.path=path
        self.busy=False
        self.review(start=start)

    def key(self,w,event):
        if event.keyval==Gdk.KEY_Escape:
            if self.page in ('details','remove'):self.review()
            else:self.w.destroy()
            return True
        return False

    def frame(self,page,caption):
        self.page=page
        for e in self.root.get_children():e.destroy()
        top=put(self.root,box(gap=10,style='mast'))
        put(top,lab('O21 Installer','brand'),True)
        if page in ('details','remove'):
            self.safe=put(top,control('Back',self.review,'quiet'))
        else:self.safe=put(top,control('Open .o21…',self.choose,'quiet'))
        self.area=stack(16)
        put(self.root,scroll(pad(self.area,22)),True)
        put(self.area,lab(caption,'eyebrow'))
        self.footer=put(self.root,pad(box(gap=10),16))
        self.footer.set_margin_top(6)
        self.footer.set_halign(Gtk.Align.END)
        return self.area

    def draw(self,focus=None):
        self.w.show_all()
        (focus or self.safe).grab_focus()

    def action(self,title,fn,style='primary'):
        def safe():
            if self.busy:return
            try:fn()
            except Exception as e:self.block(e)
        return put(self.footer,control(title,safe,style))

    def choose(self):
        d=Gtk.FileChooserNative.new('Open an O21 package',self.w,Gtk.FileChooserAction.OPEN,'Review','Cancel')
        d.set_local_only(True)
        filt=Gtk.FileFilter();filt.set_name('O21 packages');filt.add_pattern('*.[oO]21');d.add_filter(filt)
        try:
            if d.run()!=Gtk.ResponseType.ACCEPT:return
            file=d.get_filename()
            if not file:return
            self.path=Path(file)
        finally:d.destroy()
        self.review()

    def block(self,e):
        self.busy=False
        a=self.frame('blocked','REVIEW NEEDED')
        put(a,lab('Can’t continue','hero'))
        card=put(a,stack(13,'card'))
        put(card,lab(str(e) if isinstance(e,(Refusal,ValueError)) else 'The operation could not finish. Check the package, free space and local folder permissions, then review again.','body',True))
        divider(card)
        put(card,lab('No access to your account or reports is granted by opening a package.','sub',True))
        self.action('Close',self.w.destroy,'quiet')
        self.action('Review included app',self.included)
        self.draw()

    def included(self):
        self.path=BUNDLED
        self.review()

    def modify(self,action):
        self.busy=True
        try:change(self.path,self.state,action)
        except Exception as e:self.block(e);return
        finally:self.busy=False
        self.review(note='Installed for you' if action=='install' else 'App removed  ·  Reports kept')

    def review(self,start=False,note=None):
        try:
            verify(self.path)
            self.state=current()
            ready=self.state=='installed'
            if start and ready:return launch(self.path,'--open')
        except Exception as e:return self.block(e)
        partial=self.state=='partial'
        a=self.frame('review','PACKAGE REVIEW' if not ready else 'INSTALLED APP')
        head=put(a,box(gap=15));put(head,brand(64))
        left=put(head,stack(4),True)
        put(left,lab('Benchmark','hero'))
        put(left,lab('OS2121   ·   Version 1.0.0','sub'))
        if note:put(a,lab(note,'good',True))
        elif partial:put(a,lab('Setup was interrupted. Repair restores only the missing app files.','warn',True))
        else:put(a,lab('Measure this desktop and compare saved runs before and after an update.','body',True))
        card=put(a,stack(12,'card'))
        pair(card,'Package','Included with OS2121' if self.path==BUNDLED else 'Selected .o21 file')
        divider(card)
        pair(card,'Signature','Verified by OS2121')
        divider(card)
        pair(card,'Access','Your account only')
        put(a,lab(('Removing the app keeps your profile and reports.' if ready else 'Installs the app and shortcut for you.')+' Tests run on request. Results stay on this computer.','sub',True))
        detail=put(a,control('Method and version history',self.details,'quiet'))
        detail.set_halign(Gtk.Align.START)
        if ready:
            self.action('Remove…',self.confirm,'danger')
            self.action('Open Benchmark',lambda:launch(self.path,'--open'))
        else:
            self.action('Cancel',self.w.destroy,'quiet')
            if not partial:self.action('Run once',lambda:launch(self.path,'--portable'),'soft')
            self.action('Repair' if partial else 'Install for me',lambda:self.modify('install'))
        self.draw()

    def confirm(self):
        a=self.frame('remove','YOUR ACCOUNT')
        put(a,lab('Remove Benchmark?','hero',True))
        card=put(a,stack(12,'card'))
        put(card,lab('The app and its menu shortcut will be removed. Close any open test before continuing.','body',True))
        divider(card)
        put(card,lab('Your profile, saved reports and comparison history stay here. You can reinstall from the Hub.','body',True))
        cancel=self.action('Keep app',self.review,'soft')
        self.action('Remove app',lambda:self.modify('remove'),'danger')
        self.draw(cancel)

    def details(self):
        a=self.frame('details','BENCHMARK   /   V1')
        put(a,lab('How results are measured','hero',True))
        for title,desc in (
            ('Quick and Full','Quick samples five idle seconds and three trials. Full samples three ten-minute idle windows and seven trials. Use Full to compare the same machine before and after an update.'),
            ('What counts','Startup where available, idle use, test window timing, frame pacing, compression and temporary file operations. Browser and Guided checks are separate.'),
            ('Reading a change','Match the test, device and conditions. A direction needs at least three readings and a change above 10%, the metric floor and twice the larger median absolute deviation. Repeat unexpected results.'),
            ('Access and storage','Tests use system statistics, temporary data and local test files. No provider access or automatic uploads. Open History to back up results in OS2121/Generated/Benchmark.'),
            ('Version 1.0.0   ·   19 December 2026','The first integrated edition adds Files and Hub access. The original portable workload and comparison rules are unchanged. See Help in Benchmark for the complete guide.')):
            part=put(a,stack(8,'card'));put(part,lab(title,'strong',True));put(part,lab(desc,'body',True))
        self.action('Done',self.review)
        self.draw()

def main():
    if not Gtk.init_check()[0]:sys.exit('Open O21 Installer in your desktop session.')
    GLib.set_application_name('O21 Installer')
    style=theme()
    if len(ARGS)>1:sys.exit('Open a single local package at a time.')
    start=ARGS==['--benchmark']
    path=BUNDLED if start or not ARGS else Path(ARGS[0])
    app=Installer(path,start)
    Gtk.main()
if __name__=='__main__':main()
