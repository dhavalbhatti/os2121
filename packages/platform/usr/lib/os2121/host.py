#!/usr/bin/python3
"""Run only the system-owned Magnesium shell in a WebKit view with local capabilities."""
import concurrent.futures
import json
import os
from pathlib import Path
import re
import sys
from common import database, states
from rendering import shell_policy

# Mesa/WebKit read these at startup. The local host can use the software path
# without changing the renderer of the Chromium workspaces it launches.
POLICY = shell_policy()
SOFTWARE_RENDERING = POLICY == 'software'
if SOFTWARE_RENDERING:
    os.environ.update(WEBKIT_DISABLE_DMABUF_RENDERER='1',
                      WEBKIT_DISABLE_COMPOSITING_MODE='1', LIBGL_ALWAYS_SOFTWARE='1')
import gi
gi.require_version('Gdk','3.0')
gi.require_version('Gtk','3.0')
gi.require_version('WebKit2','4.1')
from gi.repository import Gdk, GLib, Gtk, WebKit2
from display import configure
from native import dispatch
from awareness import preference, screenshot
import conversation
from screen_service import ScreenService
from projects import project_action
from recovery import reset_layout

ENTRY=Path('/usr/share/os2121/shell/index.html')
BRIDGE="""(() => {
    const pending = new Map(); let seq = 0;
    Object.defineProperty(window, "os2121", {value: Object.freeze({
        call(action, params={}) {
            const id = ++seq;
            return new Promise((resolve,reject) => {
                pending.set(id,{resolve,reject});
                try { window.webkit.messageHandlers.magnesium.postMessage(JSON.stringify({id,action,params})); }
                catch(e) { pending.delete(id); reject(e); }
            });
        }
    })});
    Object.defineProperty(window,"__mgReply",{value:(id,result) => {
        const p = pending.get(id); if(!p) return; pending.delete(id);
        if(result.ok) p.resolve(result.value); else p.reject(new Error(result.message));
    }});
})();"""

class Host:
    def __init__(self):
        if not ENTRY.is_file(): raise RuntimeError('The os2121-shell package is missing its desktop page.')
        self.url=ENTRY.as_uri()
        self.uri_guard=lambda web: web.get_uri() and web.get_uri().split('#',1)[0]==self.url
        manager=WebKit2.UserContentManager()
        manager.connect('script-message-received::magnesium',self.on_message)
        if not manager.register_script_message_handler('magnesium'): raise RuntimeError('Cannot register desktop channel.')
        manager.add_script(WebKit2.UserScript.new(BRIDGE,WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START,[self.url],None))
        self.web=WebKit2.WebView.new_with_user_content_manager(manager)
        settings=self.web.get_settings()
        if SOFTWARE_RENDERING:
            settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        elif POLICY == 'accelerated':
            settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ALWAYS)
        # The engine owns wheel momentum and touchpad deltas on every backend.
        con=database()
        try:
            self.motion=states(con).get('motion', True)
        finally:
            con.close()
        self.gtk_settings=Gtk.Settings.get_default()
        self.gtk_settings.connect('notify::gtk-enable-animations', self.update_motion)
        self.update_motion()
        settings.set_property('enable-developer-extras',False)
        settings.set_property('javascript-can-open-windows-automatically',False)
        self.web.connect('decide-policy',self.policy)
        self.web.connect('context-menu',self.edit_menu)
        self.web.connect('permission-request',lambda view,request: (request.deny(), True)[1])
        self.web.connect('web-process-terminated',self.process_terminated)
        self.window=Gtk.Window(title='OS2121 Magnesium Desktop')
        self.window.set_wmclass('os2121-shell','OS2121-Shell')
        self.window.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        self.window.set_keep_below(True)
        self.window.set_skip_taskbar_hint(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_decorated(False)
        self.window.add(self.web)
        self.window.connect('destroy',Gtk.main_quit)
        self.crashes=0
        self.failed=False
        self.pending_resize=0
        self.resizing=False
        self.resize_again=False
        self.sharing=ScreenService()
        self.requests=concurrent.futures.ThreadPoolExecutor(max_workers=4)
        self.screen=self.window.get_screen()
        self.screen.connect('size-changed',self.screen_changed)
        self.screen.connect('monitors-changed',self.screen_changed)
        self.web.connect('notify::scale-factor',self.screen_changed)
        self.position(configure())
        self.window.show_all()
        self.web.load_uri(self.url)
        from display_modes import start_tracking
        start_tracking()
        try:
            from agent_actions import DesktopActions
            self.agent_actions = DesktopActions(self, manager)
        except (ImportError, RuntimeError, TypeError, ValueError, GLib.Error) as error:
            print(f'Magnesium desktop actions unavailable: {error}', file=sys.stderr, flush=True)

        # Users can open local files in Magnesium from Chromium or another app.
        try:
            from file_open import listen_for_files
            self.file_open_bus = listen_for_files(self)
        except (ImportError, RuntimeError, TypeError, ValueError, GLib.Error) as error:
            print(f'Magnesium external file opening unavailable: {error}', file=sys.stderr, flush=True)

    def update_motion(self,*unused):
        enabled=self.motion and self.gtk_settings.get_property('gtk-enable-animations')
        self.web.get_settings().set_enable_smooth_scrolling(bool(enabled))

    def process_terminated(self,web,reason):
        self.sharing.reset()
        if hasattr(self,'agent_actions'): self.agent_actions.revoke()
        self.crashes+=1
        print(f'Magnesium web process terminated: {reason.value_nick}',file=sys.stderr,flush=True)
        if self.crashes == 1:
            web.reload()
        else:
            self.failed=True
            self.window.destroy()

    def edit_menu(self, web, menu, event, hit):
        allowed = {WebKit2.ContextMenuAction.COPY, WebKit2.ContextMenuAction.CUT,
                   WebKit2.ContextMenuAction.PASTE, WebKit2.ContextMenuAction.SELECT_ALL}
        for item in menu.get_items():
            if item.get_stock_action() not in allowed:
                menu.remove(item)
        return menu.get_n_items() == 0

    def policy(self,web,decision,kind):
        if kind in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri=decision.get_navigation_action().get_request().get_uri()
            if kind==WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION or uri.split('#',1)[0]!=self.url:
                decision.ignore();return True
        return False

    def position(self, info):
        # GDK allocates in logical pixels. WebKit already paints at the window's
        # backing scale; apply only the residual so 200% never becomes 400%.
        Gtk.Settings.get_default().set_property('gtk-xft-dpi',96*1024)
        factor=max(1,self.web.get_scale_factor())
        self.web.set_zoom_level(float(info['resolvedScale'])/factor)
        self.window.move(0,0)
        width,height=self.screen.get_width(),self.screen.get_height()
        if info['geometryKnown']:
            width=(info['width']+factor-1)//factor
            height=(info['height']+factor-1)//factor
        self.window.resize(max(1,width),max(1,height))

    def update_geometry(self):
        # RandR and the window manager may take time to respond to a Retina
        # resize. Keep GTK interactive and serialize updates to its config.
        self.pending_resize=0
        if self.resizing:
            self.resize_again=True
            return False
        self.resizing=True
        future=self.requests.submit(configure)
        future.add_done_callback(lambda task: GLib.idle_add(self.geometry_ready,task))
        return False

    def geometry_ready(self, task):
        self.resizing=False
        if self.resize_again or self.pending_resize:
            self.resize_again=False
            if not self.pending_resize:
                self.update_geometry()
            return False
        try:
            self.position(task.result())
        except Exception as error:
            print(f'Could not refresh desktop geometry: {error}',file=sys.stderr,flush=True)
        return False

    def screen_changed(self,*_):
        if self.pending_resize: GLib.source_remove(self.pending_resize)
        self.pending_resize=GLib.timeout_add(180,self.update_geometry)

    def ask(self,kind,title,extra=None):
        result=concurrent.futures.Future()
        def show():
            dialog=None
            try:
                if kind=='confirm':
                    dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.QUESTION,
                        buttons=Gtk.ButtonsType.OK_CANCEL,text=title)
                    dialog.set_keep_above(True)
                    dialog.format_secondary_text(extra or '')
                    dialog.set_default_response(Gtk.ResponseType.CANCEL)
                    result.set_result(dialog.run()==Gtk.ResponseType.OK)
                else:
                    mode=Gtk.FileChooserAction.OPEN if kind=='open' else Gtk.FileChooserAction.SAVE
                    dialog=Gtk.FileChooserDialog(title=title,transient_for=self.window,modal=True,action=mode)
                    dialog.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Open' if kind=='open' else 'Save',Gtk.ResponseType.OK)
                    if kind=='save':
                        dialog.set_do_overwrite_confirmation(True)
                        if isinstance(extra, tuple):
                            directory, basename = extra
                            dialog.set_current_folder(str(directory))
                            dialog.set_current_name(basename)
                        else:
                            dialog.set_current_name(extra or 'Document')
                    result.set_result(dialog.get_filename() if dialog.run()==Gtk.ResponseType.OK else None)
            except Exception as e:result.set_exception(e)
            finally:
                if dialog:dialog.destroy()
            return False
        GLib.idle_add(show)
        return result.result()

    def work(self,action,params):
        if action == 'system.power' and isinstance(params,dict) and params.get('action') == 'logout':
            if not self.ask('confirm','Sign out of Magnesium?', 'Save your work before closing this desktop session.'):
                return False
            # os2121-session returns to LightDM when this particular host exits
            # successfully. Other sessions (including the host Mac) stay active.
            GLib.idle_add(self.window.destroy)
            return True
        # Window layout and input polling never use the desktop database.
        if action.startswith('windows.') or action in ('voice.status','voice.model'):
            return dispatch(None,action,params,self.ask)
        con=database()
        try:
            with con:
                desktop=getattr(self,'agent_actions',None)
                if action in ('access.read','access.configure','access.clear','access.setup'):
                    from ai_access import policy, configure as save_policy, history, clear
                    from screen_service import unlocked
                    def selected():
                        info=dispatch(con,'agents.status',{},self.ask)['chatgpt']
                        if not unlocked() or not info['connected'] or states(con)['workspace']!='chatgpt':
                            raise ValueError('Select ChatGPT and sign in to manage access.')
                        return info['account']
                    account=selected()
                    current=policy(con,account)
                    if action!='access.read' and params.get('account')!=account:
                        raise ValueError('The selected account changed.')
                    if action=='access.setup' and not current['configured']:
                        generation=desktop.generation if desktop else None
                        allow=bool(desktop and desktop.session_available and self.ask('confirm',
                            'Allow ChatGPT to arrange built-in windows this session?',
                            'Open, tile, minimize, restore and show the desktop until lock or sign-out. Cancel to ask each time. Sensitive changes still need review. Manage access and local activity in Settings → Privacy.'))
                        if selected()!=account: raise ValueError('Account changed.')
                        if allow:
                            with desktop.guard:
                                if desktop.generation!=generation: raise ValueError('Session changed.')
                                desktop.grant=account
                        save_policy(con,account,[])
                    elif action in ('access.configure','access.clear'):
                        if desktop: desktop.revoke()
                        conversation.cancel('chatgpt')
                        self.sharing.reset()
                        if action=='access.clear':
                            if self.ask('confirm','Clear AI activity and resume points?', 'Undo copies will also be removed. Chats and documents are kept.') and selected()==account:
                                clear(con,account)
                        else:
                            save_policy(con,account,params.get('blocked'))
                    if action=='access.setup': return dict(context='context' not in current['blocked'])
                    return dict(account=account,**policy(con,account),activity=history(con,account),
                                session=bool(desktop and desktop.grant==account))
                if action=='access.revoke':
                    conversation.cancel('chatgpt')
                    self.sharing.reset()
                    if desktop: desktop.revoke()
                    return True
                if desktop and (action in ('chat.account','layout.reset') or
                    (action=='workspaces.select' and params.get('id')!=states(con)['workspace'])):
                    desktop.revoke()
                    conversation.cancel('chatgpt')
                if action in ('screen.arm','screen.stop','screen.status','screen.preview'):
                    return self.sharing.control(con,action.split('.')[1],params,self.ask)
                if action in ('workspaces.select','layout.reset') or (action=='settings.awareness' and params.get('enabled') is False):
                    self.sharing.reset()
                if action.startswith("chat."):
                    return conversation.dispatch(con,action.split(".",1)[1],params,self.sharing)
                if action == 'layout.reset':
                    if self.ask('confirm','Restore the Magnesium layout?', 'Your documents, accounts, notes and saved apps stay on this device.'):
                        reset_layout(con)
                        return True
                    return False
                if action == 'settings.awareness':
                    return preference(params)
                if action in ('screen.copy', 'screen.save'):
                    return screenshot(action, params, states(con)['workspace'])
                if action.startswith('projects.'):
                    return project_action(con, action.split('.', 1)[1], params)
                return dispatch(con,action,params,self.ask)
        finally: con.close()

    def on_message(self,manager,message):
        if not self.uri_guard(self.web): return
        try:
            raw=message.get_js_value().to_string()
            if not raw or len(raw)>3_000_000: return
            req=json.loads(raw)
            ident=req.get('id'); action=req.get('action')
            if type(ident)!=int or not 0<ident<2**53 or not isinstance(action,str) or not re.fullmatch(r'[a-z]+\.[a-zA-Z]+',action): return
            result=self.requests.submit(self.work,action,req.get('params',{}))
            def done(future):
                try: reply=dict(ok=True,value=future.result())
                except Exception as e:reply=dict(ok=False,message=str(e)[:500])
                def respond():
                    if self.uri_guard(self.web):
                        if reply['ok'] and (action=='layout.reset' or (action=='settings.set' and req.get('params',{}).get('key') in ('scale','finish'))):
                            self.screen_changed()
                        if reply['ok'] and action=='layout.reset' and reply.get('value'):
                            self.motion=True
                            self.update_motion()
                        if reply['ok'] and action=='settings.set' and req.get('params',{}).get('key')=='motion':
                            self.motion=req['params']['value']
                            self.update_motion()
                        script='window.__mgReply?.('+str(ident)+','+json.dumps(reply,ensure_ascii=True,allow_nan=False)+');'
                        self.web.run_javascript(script,None,None,None)
                    return False
                GLib.idle_add(respond)
            result.add_done_callback(done)
        except (ValueError,TypeError,AttributeError):
            return

def main():
    os.umask(0o077)
    Gtk.init(None)
    host=Host()
    Gtk.main()
    host.sharing.reset()
    conversation.shutdown()
    host.requests.shutdown(wait=False,cancel_futures=True)
    return 1 if host.failed else 0

if __name__=='__main__':
    sys.exit(main())
