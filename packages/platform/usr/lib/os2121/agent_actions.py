"""Handle a small set of provider requests inside the active Magnesium session."""
import json
import uuid
import re
import unicodedata

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk
from common import database, notes, states, output, FINISHES
from conversation import turn_account
from screen_service import unlocked
from threading import RLock

BUS = 'com.os2121.Magnesium'
PATH = '/com/os2121/Magnesium'
INTERFACE = 'com.os2121.Magnesium.Actions'
APPS = {
    'files': 'Files', 'notes': 'Notes', 'settings': 'Settings',
    'calculator': 'Calculator', 'history': 'Activity', 'builder': 'App Builder',
    'word': 'Word', 'library': 'Library', 'store': 'Extensions'
}
PROVIDERS = {'chatgpt': 'ChatGPT', 'claude': 'Claude', 'gemini': 'Gemini'}
XML = '''<node><interface name="com.os2121.Magnesium.Actions">
  <method name="ShowVoice"/>
  <method name="ShareScreen"/>
  <method name="StopAI"/>
  <method name="Request">
    <arg type="s" direction="in" name="provider"/>
    <arg type="s" direction="in" name="action"/>
    <arg type="s" direction="in" name="arguments"/>
    <arg type="b" direction="out" name="completed"/>
    <arg type="s" direction="out" name="message"/>
  </method></interface></node>'''


def validate(action, args):
    if action=='computer':
        from computer_use import validate as computer_request
        return computer_request(args)
    if not isinstance(args, dict):
        raise ValueError('Invalid request.')
    if action=='workspace_action':
        op=args.get('operation')
        value=args.get('value')
        if op=='live' and len(args)==1:
            return '',args
        if op=='clean_status' and set(args)=={'operation','app'} and args['app'] in ('notes','files','word'):
            return '',args
        if op=='close' and set(args)=={'operation','app','clean'} and args['clean'] is True and args['app'] in ('notes','files','word'):
            return 'Close saved '+APPS[args['app']]+'?',args
        if op in ('minimize','close') and set(args)=={'operation','app'} and args['app'] in APPS:
            return op.capitalize()+' '+APPS[args['app']]+'?',args
        def clean(text,limit):
            return isinstance(text,str) and 0<len(text)<=limit and not any(unicodedata.category(c).startswith('C') for c in text)
        if op=='resolution' and set(args)=={'operation','output','size','rate'}:
            if (re.fullmatch(r'[a-zA-Z0-9_.:-]{1,80}',args['output']) and re.fullmatch('[0-9]{3,5}x[0-9]{3,5}',args['size'])
                and re.fullmatch(r'(?:[0-9]{1,4}(?:[.][0-9]{1,5})?)?',args['rate'])):
                return 'Preview '+args['size']+' on '+args['output']+' '+args['rate']+'?',args
        if not clean(value,1024):
            raise ValueError('Specify a desktop target.')
        if op=='extension' and set(args)=={'operation','name','value'} and args['name'] in ('wordCount','readingTime') and value in ('on','off'):
            return 'Switch the built-in '+args['name']+' extension '+value+'?',args
        if op=='build' and set(args)=={'operation','kind','value','items'}:
            if (args['kind'] in ('checklist','counter','timer','pad') and len(value)<=64 and isinstance(args['items'],list)
                and len(args['items'])<=40 and all(clean(item,150) for item in args['items'])):
                return 'Create '+args['kind']+' app “'+value+'”?\n'+'\n'.join(args['items']),args
        if set(args)=={'operation','value'}:
            from common import SCALES
            if op=='scale' and value in SCALES:
                return 'Preview display scale '+value+'?',args
            if op=='calculate' and re.fullmatch(r'[0-9eE+*/(). -]{1,200}',value):
                return 'Calculate '+value+'?',args
            if op=='project_save' and len(value)<=96:
                return 'Save the current layout and selection as “'+value+'”?',args
            if op in ('project_open','show_note','show_word') and re.fullmatch('[a-f0-9-]{32,36}',value):
                return op.replace('_',' ').capitalize()+' '+value+'?',args
            if op=='show_folder' and value.split('/')[0] in ('Projects','Shared','Chats','Downloads','Generated') and all(x and not x.startswith('.') for x in value.split('/')):
                return 'Show '+value+' in Files?',args
        raise ValueError('Unsupported workspace action.')
    if action=='show_desktop' and args=={'operation':'show_desktop'}:
        return 'Show the desktop and minimize visible windows?',args
    if action=='change_preference':
        choices={'finish':FINISHES,'motion':('on','off'),
                 'section':('Display','Appearance','Accounts','Sound & network','Privacy','System')}
        if len(args)!=1: raise ValueError('Choose one preference.')
        key,value=next(iter(args.items()))
        if key not in choices or value not in choices[key]:
            raise ValueError('Unsupported preference.')
        return ('Show Settings → '+value+'?' if key=='section' else f'Change {key} to {value}?'), args
    keys = {'open_app': ('app',), 'tile_apps': ('left', 'right'), 'create_note': ('title', 'text')}
    if action not in keys or set(args) != set(keys[action]):
        raise ValueError('Unsupported desktop action.')
    if action == 'create_note':
        for key, limit in (('title', 96), ('text', 32000)):
            value = args[key]
            if not isinstance(value, str) or len(value) > limit or not value.strip() or '\x00' in value:
                raise ValueError('Supply a title of up to 96 characters and text of up to 32,000 characters.')
        if len(args['title'].splitlines()) != 1:
            raise ValueError('Use a single line for the note title.')
        return f'Create a new note named “{args["title"]}”?', None
    ids = [args[k] for k in keys[action]]
    if any(not isinstance(i, str) or i not in APPS for i in ids):
        raise ValueError('Choose a supported Magnesium app.')
    if len(ids) != len(set(ids)):
        raise ValueError('Choose two different apps to tile.')
    if len(ids) == 1:
        return f'Open {APPS[ids[0]]}?', ids
    return f'Tile {APPS[ids[0]]} on the left and {APPS[ids[1]]} on the right?', ids


def check_workspace(provider):
    con = database()
    try:
        if states(con)['workspace'] != provider:
            raise ValueError('Select the requesting provider in the Magnesium workspace selector first.')
    finally:
        con.close()


class DesktopActions:
    def __init__(self, host, manager):
        self.host = host
        self.busy = False
        self.pending = None
        self.info = Gio.DBusNodeInfo.new_for_xml(XML)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.registration = self.bus.register_object(PATH, self.info.interfaces[0], self.request, None, None)
        self.owner = Gio.bus_own_name_on_connection(self.bus, BUS, Gio.BusNameOwnerFlags.NONE, None, None)
        self.voice_return = None
        self.guard = RLock()
        self.grant = ''
        from permissions import PermissionBook
        self.book=PermissionBook()
        self.generation = 0
        self.session_available = False
        try:
            self.system=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
            for iface, member in [('org.freedesktop.login1.Session','Lock'),
                                  ('org.freedesktop.DBus.Properties','PropertiesChanged')]:
                self.system.signal_subscribe('org.freedesktop.login1',iface,member,None,None,
                    Gio.DBusSignalFlags.NONE,self.login_event)
            self.session_available=True
        except GLib.Error:
            pass
        manager.connect('script-message-received::magnesiumVoiceDismissed', self.voice_dismissed)
        if not manager.register_script_message_handler('magnesiumVoiceDismissed'):
            raise RuntimeError('Unable to register the voice shortcut.')
        manager.connect('script-message-received::magnesiumActionDone', self.completed)
        if not manager.register_script_message_handler('magnesiumActionDone'):
            raise RuntimeError('Unable to register desktop action acknowledgements.')

    def login_event(self, connection, sender, path, interface, member, params, *unused):
        def cutoff():
            import security60
            security60.stop(self)
        if member=='Lock':
            cutoff()
        elif member=='PropertiesChanged':
            kind,properties,_=params.unpack()
            if kind=='org.freedesktop.login1.Session' and (properties.get('LockedHint') or properties.get('Active') is False):
                cutoff()

    def revoke(self):
        with self.guard:
            self.grant=''
            self.development=None
            self.generation+=1
            if hasattr(self,'book'):
                self.book.reset()
                self.publish_permissions('')
                self.host.sharing.reset()
                from conversation import cancel
                cancel('chatgpt')
            from common import RUNTIME
            try: (RUNTIME/'shared-tab.sock').unlink(missing_ok=True)
            except OSError: pass

    def sender_account(self,connection,sender):
        result=connection.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus',
                    'GetConnectionUnixProcessID',GLib.Variant('(s)',(sender,)),GLib.VariantType.new('(u)'),
                    Gio.DBusCallFlags.NONE,1500,None)
        return turn_account(result.unpack()[0])

    def consent(self, provider, question, body, routine=False, timeout=150):
        dialog = Gtk.Dialog(title=PROVIDERS[provider] + ' · Desktop request',
                            transient_for=self.host.window, modal=True)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button('Allow once', Gtk.ResponseType.OK)
        if routine:
            dialog.add_button('Allow for session',Gtk.ResponseType.YES)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.set_keep_above(True)
        box = dialog.get_content_area()
        box.set_border_width(16)
        box.set_spacing(12)
        label = Gtk.Label(label=question, xalign=0, wrap=True)
        box.pack_start(label, False, False, 0)
        if routine:
            box.pack_start(Gtk.Label(label='Session access lets this ChatGPT account open, tile and minimize built-in apps and show the desktop until you lock, switch accounts or revoke it under Settings → Security & Privacy.',wrap=True,xalign=0),False,False,0)
        if body is not None:
            dialog.set_default_size(560, 360)
            scroller = Gtk.ScrolledWindow()
            view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            view.get_buffer().set_text(body)
            scroller.add(view)
            box.pack_start(scroller, True, True, 0)
        timer = GLib.timeout_add_seconds(timeout, lambda: (dialog.response(Gtk.ResponseType.CANCEL), True)[1])
        try:
            dialog.show_all()
            dialog.present()
            result=dialog.run()
            if routine and result==Gtk.ResponseType.YES: return 'session'
            return result==Gtk.ResponseType.OK
        finally:
            GLib.source_remove(timer)
            dialog.destroy()

    def publish_permissions(self,account):
        rows=self.book.snapshot(account) if account else []
        def send():
            if self.host.uri_guard(self.host.web):
                self.host.web.run_javascript('window.magnesiumPermissions?.('+json.dumps(rows)+','+json.dumps(not account)+');',None,None,None)
            return False
        GLib.idle_add(send)

    def ask_permission(self,steps,choices):
        batch='task' in choices
        title='Allow this entire task?' if batch else steps[0][2][0]
        win=Gtk.Dialog(title='ChatGPT · AI access',transient_for=self.host.window,modal=True)
        win.set_keep_above(True)
        win.set_default_size(570,410 if batch or any(r[2][1] for r in steps) else 230)
        win.add_button("Don't allow",Gtk.ResponseType.CANCEL)
        win.set_default_response(Gtk.ResponseType.CANCEL)
        box=win.get_content_area()
        box.set_spacing(10)
        box.set_border_width(16)
        heading=Gtk.Label(label=title,xalign=0,wrap=True)
        heading.set_max_width_chars(62)
        box.pack_start(heading,False,False,0)
        labels={'once':'Allow once','ten':'Allow for 10 minutes','always':'Always allow',
                'task':'Allow this entire task','review':'Review each action'}
        info=[]
        if batch:
            info.extend(f'{n}. {pair[0]}' for n,(_,_,pair) in enumerate(steps,1))
            info.append('\nTask approval covers only the listed steps. Execution stops on failure.')
        if 'ten' in choices or 'always' in choices:
            info.append('\nReusable access for this ChatGPT account covers')
            info.extend('• '+s for s in dict.fromkeys(r.description for _,r,_ in steps))
            info.append('Manage or revoke in Settings → Security & Privacy → AI access.')
        for n,(_,_,pair) in enumerate(steps,1):
            if pair[1]:
                if batch: info.append('\nStep '+str(n)+' · '+pair[0])
                info.append(pair[1])
        if info:
            pane=Gtk.ScrolledWindow()
            view=Gtk.TextView(editable=False,cursor_visible=False,wrap_mode=Gtk.WrapMode.WORD_CHAR)
            view.get_buffer().set_text('\n'.join(info))
            pane.add(view)
            box.pack_start(pane,True,True,0)
        # Stack choices so that all four remain visible at high scale.
        for n,choice in enumerate(choices,1):
            button=Gtk.Button(label=labels[choice])
            button.connect('clicked',lambda _,response=n:win.response(response))
            box.pack_start(button,False,False,0)
        timer=GLib.timeout_add_seconds(150,lambda:(win.response(Gtk.ResponseType.CANCEL),True)[1])
        try:
            win.show_all()
            win.present()
            answer=win.run()
            decision=choices[answer-1] if 0<answer<=len(choices) else 'deny'
        finally:
            GLib.source_remove(timer)
            win.destroy()
        if decision=='always':
            # Run polkit outside GTK, keeping Lock and StopAI responsive.
            from security60 import verify_owner
            from threading import Thread
            from concurrent.futures import Future
            done=Future()
            loop=GLib.MainLoop()
            def verify():
                try:done.set_result(verify_owner())
                except Exception as exc:done.set_exception(exc)
                finally:GLib.idle_add(loop.quit)
            Thread(target=verify,daemon=True).start()
            loop.run()
            done.result()
        return decision

    def permit(self,account,sender,valid,action,args,question='',body=''):
        from permissions import classify,canonical
        import task_plan
        force=action=='permission_review' and args.get('individual') is True
        if action=='permission_done':
            self.book.end_plan(sender)
            return 'ended'
        if action=='permission_plan':
            steps=task_plan.validate(args['steps'])
            batch=True
        else:
            batch=False
            detail={}
            if action=='permission_review':
                question,body=args['title'],args['content']
                detail=args.get('detail',{})
                action,args=args['tool'],args['args']
                if args.get('id')==task_plan.LAST and not detail.get('owned'):
                    raise ValueError('The new draft changed. Review it before exporting.')
            if action=='workspace_action' and args.get('operation')=='close':
                # Only close panes with no unsaved editors. The shell also checks again before closing.
                detail={'clean':args.get('clean') is True or args.get('app') in ('calculator','history','library','store','settings')}
            rule=classify(action,args,detail)
            steps=[(canonical(action,args),rule,(question,body or ''))]
        result=self.book.approve(account,sender,steps,self.ask_permission,valid,
                                 can_time=self.session_available,batch=batch,force=force)
        self.publish_permissions(account)
        return result

    def show_voice(self, invocation):
        if self.busy or not self.host.uri_guard(self.host.web):
            invocation.return_dbus_error('com.os2121.Magnesium.Busy', 'Desktop is unavailable.')
            return
        external = self.host.screen.get_active_window()
        shell = self.host.window.get_window()
        # The global voice shortcut uses the same live drawer as the dock.
        # Remember keyboard focus without changing the window layout.
        if external is not None and external != shell:
            self.voice_return = external
        self.host.web.grab_focus()
        if shell is not None:
            shell.focus(Gdk.CURRENT_TIME)
        self.host.web.run_javascript('window.magnesiumGlobalVoice?.();', None, None, None)
        invocation.return_value(GLib.Variant('()', ()))

    def voice_dismissed(self, manager, message):
        original, self.voice_return = self.voice_return, None
        if original is None or not self.host.uri_guard(self.host.web):
            return
        if message.get_js_value().to_string() != 'dismiss' or original.is_destroyed():
            return
        active = self.host.screen.get_active_window()
        if active not in (None, original, self.host.window.get_window()):
            return
        if isinstance(original, GdkX11.X11Window):
            output(['wmctrl', '-ia', hex(original.get_xid())])
        else:
            original.focus(Gdk.CURRENT_TIME)

    def run_browser(self,account,sender,args,valid,invocation):
        from concurrent.futures import Future
        from threading import Thread
        from browser_access import execute,PairRequired
        from permissions import Rule,canonical,TIMED,ONCE
        def on_ui(fn):
            future=Future()
            def dispatch():
                if future.set_running_or_notify_cancel():
                    try:future.set_result(fn())
                    except Exception as exc:future.set_exception(exc)
                return False
            GLib.idle_add(dispatch)
            try:return future.result(timeout=157)
            finally:future.cancel()
        def approve(cap,origin,detail,level):
            def review():
                if not valid():raise ValueError('This session ended.')
                rule=Rule('web_'+cap,origin,TIMED if level=='ten' else ONCE)
                steps=[(canonical('browser',args),rule,('Allow this Chromium action?',origin+'\n\n'+detail))]
                self.book.approve(account,sender,steps,self.ask_permission,valid,can_time=self.session_available)
                self.publish_permissions(account)
            on_ui(review)
        def offer_setup():
            if valid():
                self.host.web.run_javascript('window.magnesiumOfferBrowser?.()',None,None,None)
            return False
        def finish(ok,text):
            self.host.web.run_javascript('window.magnesiumBrowserActivity?.(false)',None,None,None)
            self.busy=False
            invocation.return_value(GLib.Variant('(bs)',(ok,text)))
            return False
        def run():
            try:
                reply=execute(account,args,lambda:on_ui(valid),approve)
                GLib.idle_add(finish,True,reply)
            except PairRequired as exc:
                GLib.idle_add(offer_setup)
                GLib.idle_add(finish,False,str(exc))
            except ValueError as exc:
                GLib.idle_add(finish,False,str(exc)[:300])
            except Exception:
                GLib.idle_add(finish,False,'Chromium disconnected. Check the tab and Browser Access before retrying.')
        self.host.web.run_javascript('window.magnesiumBrowserActivity?.(true)',None,None,None)
        Thread(target=run,daemon=True).start()

    def request(self, connection, sender, path, interface, method, values, invocation):
        if method=='StopAI':
            from security60 import interrupt
            from contextlib import closing
            with closing(database()) as con:interrupt(con,self,'stop')
            invocation.return_value(GLib.Variant('()',()))
            return
        if method == 'ShareScreen':
            if not self.host.uri_guard(self.host.web):
                invocation.return_dbus_error('com.os2121.Magnesium.Busy', 'Desktop is unavailable.')
                return
            self.host.web.run_javascript('window.magnesiumCopyScreen?.();', None, None, None)
            invocation.return_value(GLib.Variant('()', ()))
            return
        if method == 'ShowVoice':
            self.show_voice(invocation)
            return
        if self.busy:
            invocation.return_value(GLib.Variant('(bs)', (False, 'Another desktop request is awaiting review.')))
            return
        self.busy = True
        try:
            provider, action, raw = values.unpack()
            if method != 'Request' or provider not in PROVIDERS or len(raw) > 240000:
                raise ValueError('Invalid desktop request.')
            args = json.loads(raw)
            permission=action in ('developer_check','browser','permission_review','permission_plan','permission_done')
            if permission and (provider!='chatgpt' or not isinstance(args,dict)):
                raise ValueError('Start a signed-in desktop request first.')
            if not permission: question, ids = validate(action, args)
            check_workspace(provider)
            if not self.host.uri_guard(self.host.web):
                raise ValueError('Open the Magnesium desktop first.')
            if action in ('computer','show_desktop','change_preference','workspace_action') and provider!='chatgpt':
                raise ValueError('Choose ChatGPT first.')
            account=self.sender_account(connection,sender) if provider=='chatgpt' else ''
            if provider=='chatgpt' and not account:
                raise ValueError('Start the action in your signed-in desktop chat.')
            if not unlocked():
                self.revoke()
                raise ValueError('Unlock the active desktop first.')
            import security60
            from contextlib import closing
            subject=security60.identity(provider,account)
            def policy():
                with closing(database()) as con:
                    if action=='developer_check':
                        security60.require_developer(con,self,subject)
                    elif action=='permission_plan':
                        for step in args['steps']:
                            security60.authorize(con,subject,step['tool'],step['arguments'])
                    elif action=='permission_review':
                        security60.authorize(con,subject,args['tool'],args['args'])
                        if args['tool']=='developer':security60.require_developer(con,self,subject)
                    elif action!='permission_done':
                        security60.authorize(con,subject,'workspace' if action=='workspace_action' else action,args)
                    return security60.check(con,subject)
            revision=policy()
            generation=self.generation
            def valid():
                check_workspace(provider)
                return (generation==self.generation and unlocked() and policy()==revision and self.host.uri_guard(self.host.web)
                        and self.sender_account(connection,sender)==account)
            if action=='developer_check':
                if args or not valid():raise ValueError('Developer Mode ended.')
                invocation.return_value(GLib.Variant('(bs)',(True,'Verified')))
                self.busy=False
                return
            if action=='browser':
                self.run_browser(account,sender,args,valid,invocation)
                return
            if permission:
                decision=self.permit(account,sender,valid,action,args)
                invocation.return_value(GLib.Variant('(bs)',(True,decision)))
                self.busy=False
                return
            op=args.get('operation') if action=='workspace_action' else None
            routine=bool(self.session_available and account and
                         (action in ('open_app','tile_apps','show_desktop') or op=='minimize'))
            with self.guard:
                generation=self.generation
                allowed=routine and self.grant==account
            body=args.get('value') if action=='computer' else args.get('text')
            if action=='computer':
                # Bind target references to this process and Security & Privacy generation.
                ids['owner']=[sender,generation,revision]
            if op=='build' and args['items']:
                question,body=question.split('\n',1)
            if account and hasattr(self,'book') and op not in ('live','clean_status'):
                decision=self.permit(account,sender,valid,action,args,question,body)
            else:
                decision=op in ('live','clean_status') or allowed or self.consent(provider,question,body,routine)
            if not decision: raise ValueError('Desktop request declined.')
            check_workspace(provider)
            if policy()!=revision or not unlocked() or (account and self.sender_account(connection,sender)!=account):
                self.revoke()
                raise ValueError('Desktop request expired.')
            with self.guard:
                if generation!=self.generation: raise ValueError('Desktop authorization changed.')
                if routine and decision=='session': self.grant=account
            if op=='scale':
                # Only preview WebKit zoom. Persist GTK/X11 scale after Keep.
                from display import display_info
                old_zoom=self.host.web.get_zoom_level()
                info=display_info(args['value'],include_integration=False)
                try:
                    self.host.web.set_zoom_level(float(info['resolvedScale'])/max(1,self.host.web.get_scale_factor()))
                    keep=self.consent(provider,'Keep this desktop scale? This preview expires after 15 seconds.',None,timeout=15)
                finally:
                    self.host.web.set_zoom_level(old_zoom)
                if not keep or not unlocked() or generation!=self.generation or self.sender_account(connection,sender)!=account:
                    raise ValueError('Display scale was not confirmed.')
                check_workspace(provider)
            if op=='resolution':
                import display_modes
                trial=display_modes.dispatch('tryMode',args)
                kept=True
                if trial:
                    try:
                        kept=bool(self.consent(provider,'Keep this display mode? It will revert automatically in '+str(trial['seconds'])+' seconds.',None,timeout=trial['seconds']))
                        kept=kept and unlocked() and generation==self.generation and self.sender_account(connection,sender)==account
                        kept=kept and display_modes.finish(trial['token'],True)
                    finally:
                        display_modes.finish(trial['token'],False)
                invocation.return_value(GLib.Variant('(bs)',(kept,'Display mode kept.' if kept else 'Display mode was not confirmed.')))
            elif action == 'create_note':
                con = database()
                try:
                    with con:
                        notes(con, 'save', args)
                finally:
                    con.close()
                invocation.return_value(GLib.Variant('(bs)', (True, 'Created a new note in Magnesium Notes.')))
            else:
                token = uuid.uuid4().hex
                script = '''(async (provider, ids, token) => {
                    let ok=false, result='';
                    try { const value=await window.magnesiumAgentLayout(provider,ids);
                      ok=value===true || typeof value==='string'; if(typeof value==='string')result=value; } catch (_) {}
                    window.webkit.messageHandlers.magnesiumActionDone.postMessage(JSON.stringify({token, ok, result}));
                })''' + '(' + ','.join(json.dumps(v) for v in (provider, ids, token)) + ');'
                timer = GLib.timeout_add_seconds(15, self.expired)
                if op:
                    message='Completed '+op.replace('_',' ')+'.'
                elif action=='computer':message='Computer action completed.'
                elif action=='show_desktop':
                    message='Showed the desktop.'
                elif action=='change_preference':
                    message='Applied the approved Settings request.'
                else:
                    message = 'Opened ' + APPS[ids[0]] + '.' if len(ids) == 1 else 'Tiled ' + ' and '.join(APPS[i] for i in ids) + '.'
                self.pending = (token, invocation, timer, message, generation)
                self.host.web.run_javascript(script, None, None, None)
                return
        except Exception as err:
            if self.pending:
                GLib.source_remove(self.pending[2])
                self.pending = None
            invocation.return_value(GLib.Variant('(bs)', (False, str(err)[:200])))
        self.busy = False

    def completed(self, manager, message):
        if not self.pending or not self.host.uri_guard(self.host.web):
            return
        try:
            ack = json.loads(message.get_js_value().to_string())
            if not isinstance(ack, dict) or ack.get('token') != self.pending[0]:
                return
        except (ValueError, AttributeError):
            return
        _, invocation, timer, description, generation = self.pending
        self.pending = None
        self.busy = False
        GLib.source_remove(timer)
        ok = ack.get('ok') is True and generation==self.generation and unlocked()
        value=ack.get('result')
        if isinstance(value,str) and value and len(value)<=48000:
            description=value
        elif value:
            ok=False
        invocation.return_value(GLib.Variant('(bs)', (ok, description if ok else 'The desktop could not apply that layout.')))

    def expired(self):
        if self.pending:
            self.pending[1].return_value(GLib.Variant('(bs)', (False, 'The desktop did not confirm the requested layout.')))
            self.pending = None
        self.busy = False
        return GLib.SOURCE_REMOVE
