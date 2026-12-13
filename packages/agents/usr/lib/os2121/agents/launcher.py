"""OS2121 provider launchers. All host operations in this module run as the desktop user."""
import argparse
import contextlib
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import uuid

LIB = Path('/usr/lib/os2121/agents')
# The system wrapper uses python -I. Import only our packaged, root-owned code.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1]))
import chatgpt
import chatgpt_auth
import intelligence

PROVIDERS = {
    'chatgpt': ('ChatGPT', None, None),
    'claude': ('Claude', 'claude', 'https://claude.ai/install.sh'),
    'gemini': ('Gemini', 'agy', 'https://antigravity.google/cli/install.sh'),
}
URLS = {
    'chatgpt': {'chat':'https://chatgpt.com/', 'library':'https://chatgpt.com/', 'images':'https://chatgpt.com/images', 'projects':'https://chatgpt.com/',
                'gpts':'https://chatgpt.com/gpts', 'canvas':'https://chatgpt.com/'},
    'claude': {'chat':'https://claude.ai/new', 'projects':'https://claude.ai/projects','artifacts':'https://claude.ai/artifacts','skills':'https://claude.ai/customize'},
    'gemini': {'chat':'https://gemini.google.com/app','images':'https://gemini.google.com/app','canvas':'https://gemini.google.com/app','gems':'https://gemini.google.com/gems/view'},
}
AUTH_HOSTS = {
    'chatgpt': {'auth.openai.com','chatgpt.com'},
    'claude': {'claude.ai','platform.claude.com','console.anthropic.com','auth.anthropic.com'},
    'gemini': {'accounts.google.com','antigravity.google','auth.cloud.google','codeassist.google.com','antigravity.google.com'},
}
ROOT = Path.home()/'.local/share/os2121/providers'
TERMINAL = '/usr/bin/os2121-terminal' if Path('/usr/bin/os2121-terminal').is_file() else '/usr/bin/xterm'

def browser(provider, url, app):
    profile = ROOT/provider/'browser'
    profile.mkdir(parents=True,exist_ok=True,mode=0o700)
    binary = shutil.which('chromium')
    if not binary:
        raise OSError('Install Debian Chromium before opening this workspace.')
    args = [binary,'--user-data-dir='+str(profile),'--no-first-run','--no-default-browser-check',
            '--class=OS2121-'+provider,'--app='+url] if app else [binary,'--user-data-dir='+str(profile),'--new-window',url]
    subprocess.Popen(args,start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def vendor_executable(provider):
    binary=PROVIDERS[provider][1]
    return '/home/os2121/.local/bin/'+binary

def isolated(provider, workspace, endpoint=None):
    home=ROOT/provider/'client'
    home.mkdir(mode=0o700,parents=True,exist_ok=True)
    cmd=['/usr/bin/bwrap','--die-with-parent','--unshare-all','--share-net','--cap-drop','ALL','--clearenv',
         '--ro-bind','/usr','/usr','--proc','/proc','--dev','/dev','--tmpfs','/tmp','--dir','/run/os2121',
         '--dir','/etc','--dir','/home','--bind',str(home),'/home/os2121','--bind',str(workspace),'/work',
         '--dir','/opt/desktop-bin','--ro-bind',str(LIB/'auth-browser'),'/opt/desktop-bin/xdg-open']
    # Debian uses a merged /usr. Preserve the host's exact architecture-specific links.
    for name in ('bin','sbin','lib','lib64'):
        alias=Path('/')/name
        if alias.is_symlink():
            cmd.extend(['--symlink',os.readlink(alias),'/'+name])
    for name in ('resolv.conf','hosts','host.conf','nsswitch.conf','passwd','group','localtime','ld.so.cache','ssl','ca-certificates','alternatives','debian_version','os-release'):
        p=Path('/etc')/name
        if p.exists():
            cmd.extend(['--ro-bind',str(p.resolve()),str(p)])
    # Each vendor sees the same packaged, read-only instructions at its native
    # project discovery path. The disposable project never owns their content.
    filename={'chatgpt':'AGENTS.md','claude':'CLAUDE.md','gemini':'GEMINI.md'}[provider]
    cmd.extend(['--ro-bind','/usr/share/os2121/agents/OS_CONTEXT.md','/work/'+filename])
    if endpoint:
        cmd.extend(['--ro-bind',str(endpoint),'/run/os2121/desktop'])
    # Workspace-local MCP configuration for the official Antigravity client.
    if provider=='gemini':
        cmd.extend(['--dir','/work/.agents','--ro-bind',str(LIB/'mcp-config.json'),'/work/.agents/mcp_config.json'])
    env={'HOME':'/home/os2121','USER':'os2121','LOGNAME':'os2121',
         'PATH':'/opt/desktop-bin:/home/os2121/.local/bin:/usr/local/bin:/usr/bin:/bin',
         'TERM':os.environ.get('TERM','xterm-256color'),'LANG':'C.UTF-8','SHELL':'/bin/bash',
         'BROWSER':'/opt/desktop-bin/xdg-open',
         'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1'}
    for key,value in env.items():
        cmd.extend(['--setenv',key,value])
    return cmd+['--chdir','/work','--']

def has_client(provider):
    if provider == 'chatgpt':
        return True
    # Native installers may create links absolute to the private home as mounted
    # inside bwrap. Resolve them in that namespace instead of following host links.
    base=ROOT/provider/'client'
    if not base.exists():
        return False
    pending=list((Path('.local/bin')/PROVIDERS[provider][1]).parts)
    real=base
    links=0
    while pending:
        part=pending.pop(0)
        if part=='..':
            if real==base: return False
            real=real.parent
            continue
        real=real/part
        try:
            if real.is_symlink():
                links+=1
                if links>20: return False
                target=Path(os.readlink(real))
                if target.is_absolute():
                    try: target=target.relative_to('/home/os2121')
                    except ValueError: return False
                    real=base
                else:
                    real=real.parent
                pending=list(target.parts)+pending
            elif not real.exists():
                return False
        except OSError:
            return False
    return real.is_file() and os.access(real,os.X_OK)

def install_client(provider,box):
    if provider == 'chatgpt':
        raise ValueError('ChatGPT is built into the Magnesium desktop.')
    name,binary,url=PROVIDERS[provider]
    print(f'Install the official {name} client ({binary}) in this provider’s private storage?\n{url}')
    try:
        if input('Download and install [y/N]? ').strip().lower() not in ('y','yes'):
            return False
    except EOFError:
        return False
    # Download and execute inside the same isolated namespace. Fetch failures stop
    # before execution. Compilation, package managers and root are never required.
    script='set -eu\ncurl --fail --silent --show-error --location --proto "=https" --proto-redir "=https" --max-time 180 --retry 2 -o /tmp/vendor-installer "$1"\nexec /bin/bash /tmp/vendor-installer'
    rc=subprocess.run(box+['/bin/sh','-c',script,'vendor installer',url],check=False).returncode
    if rc:
        raise RuntimeError(f'{name} installer exited with status {rc}. Reopen the agent window to retry.')
    return True

def cli_argv(provider):
    executable=vendor_executable(provider)
    if provider=='claude':
        return [executable,'--tools','','--strict-mcp-config','--mcp-config',str(LIB/'mcp-config.json')]
    return [executable]

def valid_auth(provider,url):
    if not isinstance(url,str) or len(url)>12000 or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in url):
        return False
    try:
        p=urlsplit(url)
        return (p.scheme=='https' and p.hostname in AUTH_HOSTS[provider] and
                p.port in (None,443) and p.username is None and p.password is None)
    except ValueError:
        return False

def consent(label,summary):
    if intelligence.review_hook.get():
        intelligence.review('ChatGPT · Desktop request',summary)
        return True
    return subprocess.run(['/usr/bin/zenity','--question','--no-markup','--title=OS2121 · '+label,
        '--text='+summary,'--ok-label=Allow once','--cancel-label=Cancel','--default-cancel'],
        timeout=160,check=False).returncode==0

def save_draft(provider,args):
    title=args.get('title');text=args.get('text')
    if (set(args)!={'title','text'} or not isinstance(title,str) or not 1<=len(title)<=96 or
            not isinstance(text,str) or not 1<=len(text)<=32000 or not title.strip() or '\x00' in text):
        raise ValueError('Provide a short title and up to 32,000 characters of Markdown.')
    filename=re.sub(r'[^\w .-]+','-',title,flags=re.UNICODE).strip(' .-')[:80] or 'Draft'
    draft = text if text.endswith('\n') else text+'\n'
    if intelligence.review_hook.get():
        intelligence.review('Save “'+filename+'” to Generated?',draft)
        from intelligence import directory
        with directory(['Generated'],True): pass
        ok=True
    else:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8') as f:
            f.write(draft);f.flush()
            label=f'{provider} · Save “{filename}” to Generated?'
            ok=subprocess.run(['/usr/bin/zenity','--text-info','--title='+label,'--filename='+f.name,
                     '--width=720','--height=510','--ok-label=Save draft','--cancel-label=Cancel'],
                     timeout=160,check=False).returncode==0
    if not ok:
        return {'ok':False,'message':'User declined to save the draft.'}
    dest=Path.home()/'OS2121/Generated'
    dest.mkdir(parents=True,mode=0o700,exist_ok=True)
    directory=os.open(dest,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    temp_name='.os2121-'+uuid.uuid4().hex
    try:
        fd=os.open(temp_name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=directory)
        with os.fdopen(fd,'w',encoding='utf-8') as out:
            out.write(draft);out.flush();os.fsync(out.fileno())
        # Link only into a new file, including under concurrent approvals.
        for suffix in range(1,1001):
            name=filename + ('' if suffix==1 else f' ({suffix})') + '.md'
            try:
                os.link(temp_name,name,src_dir_fd=directory,dst_dir_fd=directory,follow_symlinks=False)
                break
            except FileExistsError:
                continue
        else:
            raise ValueError('Choose a different title and try again.')
        os.fsync(directory)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp_name,dir_fd=directory)
        os.close(directory)
    return {'ok':True,'message':'Saved in Files → Generated as '+name}

def share_selected_text(label):
    chosen=subprocess.run(['/usr/bin/zenity','--file-selection','--title='+label+' · Choose a file to share',
        '--file-filter=Text, CSV and Markdown | *.txt *.md *.csv *.tsv *.markdown'],
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=160,check=False)
    if chosen.returncode:
        return {'ok':False,'message':'User declined file selection.'}
    file=Path(os.fsdecode(chosen.stdout).removesuffix('\n'))
    if file.suffix.lower() not in ('.md','.markdown','.csv','.tsv','.txt'):
        raise ValueError('Choose a text, Markdown or CSV file.')
    fd=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Choose a regular text file.')
        raw=stream.read(32_769)
    if len(raw)>32_768:
        raise ValueError('Save a smaller excerpt first. Each handoff accepts up to 32 KiB.')
    try: content=raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise ValueError('Save the excerpt as UTF-8 text first.') from None
    if '\x00' in content: raise ValueError('Choose a UTF-8 text file.')
    # Preview the same in-memory bytes that will be returned even if the source
    # changes on disk while the user is considering the request.
    if intelligence.review_hook.get():
        intelligence.review('Share '+file.name+' with ChatGPT?',content,chosen=str(file))
        return {'ok':True,'message':file.name+'\n\n'+content}
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8') as f:
        f.write(content);f.flush()
        approved=subprocess.run(['/usr/bin/zenity','--text-info','--title=Share '+file.name+' with '+label+'?',
            '--filename='+f.name,'--width=720','--height=510','--ok-label=Share with '+label,
            '--cancel-label=Cancel'],timeout=160,check=False).returncode==0
    return {'ok':True,'message':file.name+'\n\n'+content} if approved else {'ok':False,'message':'File sharing was declined.'}

@lru_cache(maxsize=1)
def session_bus():
    # Keep a single D-Bus sender identity for the full ordered task.
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION)


def handle(provider,request):
    if not isinstance(request,dict) or not isinstance(request.get('arguments'),dict):
        raise ValueError('Invalid action')
    op=request.get('op');args=request['arguments'];label=PROVIDERS[provider][0]
    if provider!='chatgpt':
        import security60
        with contextlib.closing(security60.database()) as con:
            security60.authorize(con,security60.identity(provider),op,args,verify=True)
    if op=='auth_browser' and set(args)=={'url'} and valid_auth(provider,args['url']):
        domain=urlsplit(args['url']).hostname
        if not consent(label,f'Open {domain} in your {label} browser profile for account authorization?'):
            return {'ok':False,'message':'Sign-in window was declined.'}
        browser(provider,args['url'],False)
        return {'ok':True,'message':'Opened the provider sign-in window.'}
    if op=='share_window_context':
        mode=args.get('mode','details')
        if set(args)-{'mode'} or mode not in ('details','screenshot'):
            raise ValueError('Choose window details or a screenshot.')
        # The host helper owns selection, capture and final confirmation. The
        # isolated provider receives only its approved result and no X display.
        result=subprocess.run(['/usr/bin/python3','-I',str(LIB/'window-share.py'),provider,mode],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=210,check=False)
        if result.returncode or len(result.stdout)>2*1024*1024:
            return {'ok':False,'message':'Window sharing could not complete on this desktop.'}
        return json.loads(result.stdout)
    if op=='share_selected_text' and not args:
        return share_selected_text(label)
    if op=='save_draft':
        return save_draft(label,args)
    if provider=='chatgpt' and op=='control_desktop' and args=={'operation':'show_desktop'}:
        op='show_desktop'
    if provider=='chatgpt' and op in ('read_active_app','manage_files','browser_tab','control_desktop'):
        return intelligence.execute(op,args,request.get('excerpt'))
    if op in ('open_app', 'tile_apps', 'create_note') or (provider=='chatgpt' and op in ('change_preference','show_desktop','workspace_action','permission_review','permission_plan','permission_done','browser','computer','developer_check')):
        # Only the broker can reach the host bus. The running shell checks the
        # selected provider, previews and confirms each request, and reports
        # completion after the UI or database actually applies it.
        from gi.repository import Gio, GLib
        try:
            bus = session_bus()
            result = bus.call_sync('com.os2121.Magnesium', '/com/os2121/Magnesium',
                                   'com.os2121.Magnesium.Actions', 'Request',
                                   GLib.Variant('(sss)', (provider, op, json.dumps(args, ensure_ascii=False))),
                                   GLib.VariantType.new('(bs)'), Gio.DBusCallFlags.NO_AUTO_START, 180000, None)
        except GLib.Error:
            return {'ok': False, 'message': 'The active Magnesium desktop did not acknowledge this request.'}
        ok, message = result.unpack()
        return {'ok': ok, 'message': message}
    if op == 'system_information' and not args:
        if not consent(label,'Share the Magnesium version, guest display resolution and VMware Tools status?'):
            return {'ok':False,'message':'System details declined.'}
        def read(cmd):
            return subprocess.run(cmd,timeout=6,capture_output=True,text=True).stdout.strip()[:180]
        details = {
            'magnesium': read(['/usr/bin/dpkg-query','-W','-f=${Version}','os2121-desktop']),
            'pixels': read(['/usr/bin/xdotool','getdisplaygeometry']),
            'vmware': read(['/usr/bin/systemctl','is-active','open-vm-tools.service'])
        }
        return {'ok':True,'message':json.dumps(details)}
    if op == 'open_updates' and not args:
        if not consent(label,'Open the System updates window? You review and authorize installation there.'):
            return {'ok':False,'message':'Updates window declined.'}
        subprocess.Popen(['/usr/bin/os2121-updates'], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        return {'ok':True,'message':'Asked the desktop to start System updates. No packages installed.'}
    if op=='set_volume' and set(args)=={'percent'}:
        value=args['percent']
        if type(value) is not int or not 0<=value<=100:
            raise ValueError('Volume must be a whole percentage from 0 to 100.')
        if not consent(label,f'{label} requests an output volume of {value}%. Allow this change?'):
            return {'ok':False,'message':'Volume change declined.'}
        subprocess.run(['/usr/bin/wpctl','set-volume','@DEFAULT_AUDIO_SINK@',f'{value}%'],
                       check=True,timeout=7,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return {'ok':True,'message':f'Output volume set to {value}%.'}
    raise ValueError('Unsupported desktop action.')

def prompt_argv(provider, prompt, has_image):
    # Use only the official client already authorized by the user. A normal
    # turn never invokes the installer, OAuth browser or an interactive terminal.
    cmd = cli_argv(provider)
    if provider == 'claude':
        return cmd + ['--allowedTools', 'mcp__magnesium', '--print', '--output-format', 'text'], prompt
    # Keep private prompts out of the host's process list. Antigravity reads
    # the prepared request from its isolated project using its file tool.
    return cmd + ['--print', 'Read /work/request.txt as my current request and answer it. Use the Magnesium tools as needed.'], ''


def serve_prompt(provider):
    if not has_client(provider):
        raise ValueError("Connect the desktop assistant once before sending a prompt.")
    request = json.load(sys.stdin)
    import security60
    with contextlib.closing(security60.database()) as con:
        subject=security60.identity(provider,request.get('account',''))
        security60.check(con,subject,{'screen','context'} if request.get('frame') or request.get('screen') else set())
    prompt = request['text']
    if not isinstance(prompt, str) or not prompt or len(prompt) > 60000 or '\x00' in prompt:
        raise ValueError('Check the length of your message.')
    if provider == 'chatgpt' and not chatgpt_auth.status()['connected']:
        raise ValueError('Continue with ChatGPT to authorize your desktop.')
    runtime = os.environ.get('XDG_RUNTIME_DIR') or None
    with tempfile.TemporaryDirectory(prefix='os2121-turn-',dir=runtime) as tmp:
        workspace = Path(tmp)/'work'
        workspace.mkdir(mode=0o700)
        endpoint = Path(tmp)/'desktop'
        image = request.get('frame')
        if image is not None and (not isinstance(image,str) or not image or len(image)>1_200_000):
            raise ValueError('Invalid guest screen image.')
        if request.get('screen'):
            snap = subprocess.run(['/usr/bin/python3','-I',str(LIB/'window-share.py'),provider,'attach'],
                                  stdout=subprocess.PIPE, timeout=240, check=True)
            result = json.loads(snap.stdout)
            if not result.get('ok'):
                raise ValueError(result.get('message') or 'Screen request cancelled.')
            image = result['jpeg']
        if image:
            import base64
            raw = base64.b64decode(image, validate=True)
            if not raw.startswith(b'\xff\xd8') or not raw.endswith(b'\xff\xd9'):
                raise ValueError('The guest display image could not be decoded.')
            if provider != 'chatgpt':
                prompt = 'First call share_window_context in screenshot mode for the image I approved.\n' + prompt
        if provider == 'chatgpt':
            from controller import Controller
            controller=Controller(request.get('account',''),bridge=True)
            controller.disclosure=bool(image or request.get('reviewedContext'))
            def reviewed(who, action):
                info=chatgpt_auth.status()
                if not info['connected'] or info['account']!=request.get('account'):
                    return dict(ok=False,message='The account changed. Try again.')
                from common import database, states
                from screen_service import unlocked
                def available():
                    con=database()
                    try:
                        return states(con)['workspace']==who and unlocked()
                    finally:
                        con.close()
                if not available():
                    return dict(ok=False,message='Unlock the selected desktop first.')
                result=controller.run(action,lambda cmd:handle(who,dict(cmd,excerpt=request.get('excerpt'))),
                                      lambda:available() and chatgpt_auth.status().get('account')==request.get('account'))
                if not available() or chatgpt_auth.status().get('account')!=request.get('account'):
                    return dict(ok=False,message='The session changed. Review any approved changes.')
                return result
            answer = chatgpt.ask(request.get('account', ''), prompt, image, reviewed)
            print(json.dumps(dict(answer=answer)))
            return 0
        if provider == 'gemini':
            (workspace/'request.txt').write_text(prompt)
        args, data = prompt_argv(provider, prompt, image is not None)
        with tempfile.TemporaryFile() as source, tempfile.TemporaryFile() as response:
            source.write(data.encode())
            source.seek(0)
            rc = service(provider, endpoint, isolated(provider,workspace,endpoint), args, image,
                         stdin=source, stdout=response, stderr=subprocess.DEVNULL)
            response.seek(0)
            text = response.read(256000).decode('utf-8','replace').strip()
        if rc or not text:
            raise ValueError('The desktop client could not answer. Check sign-in, connection and plan access in Connect.')
        print(json.dumps({'answer': text[:60000]}))
    return 0


def service(provider,endpoint,box,argv=None,image=None,**io):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.bind(str(endpoint));server.listen(4)
        cmd=box+(argv or cli_argv(provider))
        process=subprocess.Popen(cmd, **io)
        try:
            while process.poll() is None:
                if not select.select([server],[],[],0.3)[0]:
                    continue
                with server.accept()[0] as client:
                    client.settimeout(4)
                    with client.makefile('rwb') as f:
                        try:
                            line=f.readline(512*1024)
                            if not line.endswith(b'\n'): raise ValueError('Malformed action')
                            request=json.loads(line)
                            if not isinstance(request,dict) or not isinstance(request.get('arguments'),dict):
                                raise ValueError('Invalid desktop request.')
                            if argv and request.get('op')=='auth_browser':
                                raise ValueError('Use Connect first to authorize this desktop assistant.')
                            if (image and request.get('op')=='share_window_context'
                                    and request.get('arguments',{}).get('mode')=='screenshot'):
                                reply={'ok':True,'message':'Approved screenshot for this turn','jpeg':image}
                                image=None
                            else:
                                reply=handle(provider,request)
                        except (OSError, ValueError, subprocess.SubprocessError) as e:
                            reply={'ok':False,'message':str(e) if isinstance(e,ValueError) else 'Desktop action unavailable or timed out.'}
                        with contextlib.suppress(OSError):
                            f.write((json.dumps(reply)+'\n').encode());f.flush()
        finally:
            if process.poll() is None:
                process.terminate()
        return process.wait()

def terminal(provider):
    label=PROVIDERS[provider][0]
    print(f'{label} · official client\nChoose your personal account or subscription when prompted. Usage is governed by your plan.\nDesktop actions: open or tile apps, create a note, share a chosen window or text file, save a draft, or set volume. Each action asks for your approval.\n')
    with tempfile.TemporaryDirectory(prefix='os2121-client-') as tmp:
        workspace=Path(tmp)/'work';workspace.mkdir()
        box=isolated(provider,workspace)
        # Fail closed if the platform disallows namespaces. Never start the agent
        # directly outside this environment as a fallback.
        subprocess.run(box+['/usr/bin/true'],check=True)
        if subprocess.run(box+['/usr/bin/test','-x',vendor_executable(provider)],check=False).returncode:
            if not install_client(provider,box):
                return 0
        endpoint=Path(tmp)/'desktop'
        return service(provider,endpoint,isolated(provider,workspace,endpoint))

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description='Open an OS2121 provider workspace or its official client.')
    actions=parser.add_subparsers(dest='action',required=True)
    for action in ('open','assistant','client','prompt','account'):
        p=actions.add_parser(action)
        p.add_argument('provider',choices=PROVIDERS)
        if action=='open':
            p.add_argument('feature',nargs='?',default='chat')
    actions.add_parser('status')
    args=parser.parse_args()
    if args.action in ('client','assistant'):
        import security60
        with contextlib.closing(security60.database()) as con:
            security60.check(con,args.provider if args.provider!='chatgpt' else '')
    if getattr(args, 'provider', None) == 'chatgpt' and args.action != 'open':
        try:
            if args.action == 'prompt':
                return serve_prompt('chatgpt')
            params = json.load(sys.stdin) if args.action == 'account' else {
                'operation': 'login', 'key': chatgpt_auth.status()['account']}
            result = chatgpt.account(params, lambda url: browser('chatgpt', url, True))
            print(json.dumps(dict(answer=result)))
            return 0
        except chatgpt_auth.Problem:
            raise
        except Exception:
            raise ValueError('The ChatGPT connection could not complete. Check the account, network and system time.') from None
    if args.action == 'account':
        raise ValueError('Choose ChatGPT first.')
    if args.action=='prompt':
        return serve_prompt(args.provider)
    if args.action=='status':
        clients = {p:{'installed':has_client(p),'web':bool(shutil.which('chromium'))} for p in PROVIDERS}
        clients['chatgpt'].update(chatgpt_auth.status())
        print(json.dumps(clients))
    elif args.action=='open':
        try: url=URLS[args.provider][args.feature]
        except KeyError: parser.error('Unknown feature')
        browser(args.provider,url,True)
    elif args.action=='assistant':
        label=PROVIDERS[args.provider][0]
        subprocess.Popen([TERMINAL,'-T',label+' · Magnesium','-fa','monospace','-fs','13','-geometry','95x30',
                          '-e','/usr/bin/os2121-agent','client',args.provider],start_new_session=True)
    else:
        return terminal(args.provider)
    return 0

if __name__=='__main__':
    try:
        code=main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        print(f'OS2121: {error}',file=sys.stderr)
        if sys.argv[1:2]==['client'] and sys.stdin.isatty():
            with contextlib.suppress(EOFError, KeyboardInterrupt): input('Press Enter to close. ')
        code=1
    sys.exit(code)
