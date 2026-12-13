#!/usr/bin/python3
"""Run only the system-owned Magnesium shell in a WebKit view with local capabilities."""
import concurrent.futures
import json
import os
from pathlib import Path
import re
import sys
import subprocess
from menu_overlay import panel_rect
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
gi.require_version('GdkX11','3.0')
gi.require_version('Gtk','3.0')
gi.require_version('WebKit2','4.1')
from gi.repository import Gdk, GdkX11, GLib, Gtk, WebKit2
from display import configure, fit_scale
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
        self.panel_process=None
        self.panel_open=False
        manager=WebKit2.UserContentManager()
        manager.connect('script-message-received::magnesiumPanel',self.panel_message)
        if not manager.register_script_message_handler('magnesiumPanel'):
            raise RuntimeError('Cannot register the desktop panel channel.')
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
        self.window.set_accept_focus(True)
        self.web.set_can_focus(True)
        self.web.connect('button-press-event',self.input_pressed)
        self.window.add(self.web)
        self.window.connect('focus-out-event',self.panel_focus_out)
        self.window.connect('destroy',self.stop_panel)
        self.window.connect('destroy',Gtk.main_quit)
        self.web.connect('load-changed',lambda w,event: self.stop_panel() if event==WebKit2.LoadEvent.STARTED else None)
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
        self.target=self.display_state=None
        self.correct_left=self.pending_fit=0
        self.gtk_settings.set_property('gtk-xft-dpi',96*1024)
        self.window.connect('map-event',self.mapped)
        self.window.connect('configure-event',self.configured)
        self.window.get_display().connect('monitor-added',self.screen_changed)
        self.window.get_display().connect('monitor-removed',self.screen_changed)
        self.position(configure())
        self.window.show_all()
        # Recheck late xsettingsd and VMware changes even if the first
        # RandR event happened before the desktop started listening.
        GLib.timeout_add(1400,self.screen_changed)
        GLib.timeout_add(4200,self.screen_changed)
        self.web.load_uri(self.url)
        from display_modes import start_tracking
        start_tracking()
        try:
            from agent_actions import DesktopActions
            self.agent_actions = DesktopActions(self, manager)
            import security60
            security60.watch(self.agent_actions)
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
        self.stop_panel()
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

    def stop_panel(self,*_):
        self.panel_open=False
        if self.panel_process:
            # EOF tells the X11 helper to restore any outstanding frame regions,
            # including when the desktop host itself is being replaced.
            self.panel_process.stdin.close()
            self.panel_process=None

    def panel_message(self,manager,message):
        if not self.uri_guard(self.web): return
        try:
            raw=message.get_js_value().to_string()
            if len(raw)>512: return
            data=json.loads(raw)
            if not isinstance(data,dict) or 'bounds' not in data: return
            bounds=data['bounds']
            if bounds is not None and not panel_rect(bounds,0,0,1,1): return
            surface=self.window.get_window()
            if not surface: return
            self.panel_open=bounds is not None
            if self.panel_process is None or self.panel_process.poll() is not None:
                if not self.panel_open: return
                self.panel_process=subprocess.Popen(
                    ['/usr/bin/python3','-I',str(Path(__file__).with_name('menu_overlay.py')),
                     str(surface.get_xid())],stdin=subprocess.PIPE,bufsize=0)
                os.set_blocking(self.panel_process.stdin.fileno(),False)
            # One short atomic write per changed rectangle. Never queue a
            # GTK event behind APT, a browser launch or a database operation.
            os.write(self.panel_process.stdin.fileno(),(json.dumps(bounds)+'\n').encode())
            target=data.get('focus')
            if (not self.panel_open and isinstance(target,str) and re.fullmatch(r'0x[\da-fA-F]{1,8}',target)
                    and self.screen.get_active_window() in (None,surface)):
                for window in self.screen.get_window_stack() or []:
                    if window.get_xid()==int(target,16) and window.is_viewable() and window!=surface:
                        window.focus(Gdk.CURRENT_TIME)
                        break
        except (ValueError,TypeError,AttributeError,OSError) as exc:
            self.stop_panel()
            print(f'Magnesium menu unavailable: {exc}',file=sys.stderr,flush=True)

    def panel_focus_out(self,*_):
        if not self.panel_open: return False
        def outside():
            if not self.panel_open or self.window.is_active() or not self.uri_guard(self.web): return False
            active=self.screen.get_active_window()
            # A GTK prompt owned by the desktop can temporarily take keyboard
            # focus (for example, confirming a file). Leave its panel in place.
            if (active and active!=self.window.get_window() and
                    not any(w.get_window()==active for w in Gtk.Window.list_toplevels())
                    and active.get_type_hint()==Gdk.WindowTypeHint.NORMAL):
                self.web.run_javascript('window.magnesiumDismissPanel?.();',None,None,None)
            return False
        GLib.timeout_add(60,outside)
        return False

    def input_pressed(self,web,event):
        # A desktop-type client does not receive normal application activation.
        # Restore the keyboard on a real click, without raising the desktop or
        # taking focus from another application when a reply arrives.
        if event.button==1 and self.window.get_mapped() and web.is_sensitive():
            surface=self.window.get_window()
            if surface and not self.window.is_active():
                surface.focus(event.time)
            if not web.has_focus(): web.grab_focus()
        return False

    def position(self,info):
        self.display_state=info
        self.correct_left=4
        self.fit_window()
        self.schedule_fit(90)

    def fit_window(self):
        if not self.display_state: return
        info=self.display_state
        factor=max(1,self.web.get_scale_factor())
        # GDK knows the current logical monitor rectangle, even during startup
        # when RandR may still report the previous guest backing dimensions.
        display=self.window.get_display()
        monitor=display.get_primary_monitor()
        if not monitor and display.get_n_monitors():
            monitor=display.get_monitor_at_point(info.get('pixelX',0)//factor,info.get('pixelY',0)//factor)
        rect=monitor.get_geometry() if monitor else None
        if rect and rect.width>0 and rect.height>0:
            x,y,w,h=rect.x,rect.y,rect.width,rect.height
        elif info.get('pixelWidth') and info.get('pixelHeight'):
            x,y=info['pixelX']//factor,info['pixelY']//factor
            w,h=max(1,info['pixelWidth']//factor),max(1,info['pixelHeight']//factor)
        else:
            x=y=0
            w,h=max(1,self.screen.get_width()),max(1,self.screen.get_height())
        # Only the residual scale belongs to WebKit. The monitor geometry
        # already excludes GTK's integral backing factor. Never subtract
        # Openbox work-area margins here: the shell itself draws both bars.
        scalar=fit_scale(info.get('requestedScale',info['resolvedScale']),w*factor,h*factor)
        zoom=scalar/factor
        if abs(self.web.get_zoom_level()-zoom)>.0001:
            self.web.set_zoom_level(zoom)
        target=(x,y,w,h)
        previous=self.target
        self.target=target
        if not self.window.get_mapped():
            self.window.move(x,y)
            self.window.resize(w,h)
            return
        surface=self.window.get_window()
        if not surface: return
        actual=(*surface.get_origin()[-2:],surface.get_width(),surface.get_height())
        if actual!=target and self.correct_left>0:
            self.correct_left-=1
            self.window.move(x,y)
            self.window.resize(w,h)
            surface.move_resize(x,y,w,h)
            self.schedule_fit(160)
        elif actual!=target and self.correct_left==0:
            # Respect a persistent offset if the WM rejects desktop moves.
            # Keep the footer in the remaining space and stop retrying.
            dx,dy=actual[0]-x,actual[1]-y
            if 0<=dx<w and 0<=dy<h and (dx or dy):
                self.correct_left=-1
                self.window.resize(w-dx,h-dy)
                surface.resize(w-dx,h-dy)
        if previous and previous!=target and self.uri_guard(self.web):
            self.web.run_javascript('window.magnesiumDisplayChanged?.();',None,None,None)

    def schedule_fit(self,delay):
        if self.pending_fit: return
        def run():
            self.pending_fit=0
            self.fit_window()
            return False
        self.pending_fit=GLib.timeout_add(delay,run)

    def mapped(self,*_):
        self.correct_left=4
        self.schedule_fit(1)
        self.screen_changed()
        return False

    def configured(self,window,event):
        if self.target and self.correct_left>0 and (event.x,event.y,event.width,event.height)!=self.target:
            self.schedule_fit(60)
        return False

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
                if kind in ('confirm','always'):
                    dialog=Gtk.MessageDialog(transient_for=self.window,modal=True,message_type=Gtk.MessageType.QUESTION,
                        buttons=Gtk.ButtonsType.OK_CANCEL,text=title)
                    dialog.set_keep_above(True)
                    if kind=='always':
                        dialog.get_widget_for_response(Gtk.ResponseType.OK).set_label('Always allow')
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
        value=result.result()
        if kind=='always' and value:
            from security60 import verify_owner
            verify_owner()
        return value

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
                import security60
                if action.startswith('security.'):
                    if not desktop:raise ValueError('Restart the desktop to manage security.')
                    return security60.manage(con,desktop,action.split('.',1)[1],params)
                if action in ('voice.start','voice.listen','voice.copy','screen.arm','screen.preview','screen.copy','screen.save','chat.ask'):
                    if not desktop:raise ValueError('AI controls are unavailable. Restart the desktop.')
                    channels={'microphone'} if action.startswith('voice.') else {'screen','context'}
                    if action=='voice.copy':channels={'clipboard'}
                    if action=='chat.ask':security60.check(con)
                    else:security60.enforce_channel(con,channels)
                if action=='access.browser' and params.get('operation')=='connect':
                    security60.verify_owner()
                if action=='access.configure' and 'blocked' in params:
                    from ai_access import policy
                    if set(policy(con,params.get('account'))['blocked'])-set(params['blocked']):
                        security60.verify_owner()
                if action.startswith('access.'):
                    from access_settings import manage
                    from screen_service import unlocked
                    def selected():
                        info=dispatch(con,'agents.status',{},self.ask)['chatgpt']
                        if not desktop or not unlocked() or not info['connected'] or states(con)['workspace']!='chatgpt':
                            raise ValueError('Select ChatGPT and sign in to manage access.')
                        return info['account']
                    return manage(con,desktop,action.split('.',1)[1],params,selected,self.ask)
                if desktop and (action in ('chat.account','layout.reset') or
                    (action=='workspaces.select' and params.get('id')!=states(con)['workspace'])):
                    desktop.revoke()
                    conversation.cancel('chatgpt')
                if action in ('screen.arm','screen.stop','screen.status','screen.preview'):
                    return self.sharing.control(con,action.split('.')[1],params,self.ask)
                if action in ('workspaces.select','layout.reset') or (action=='settings.awareness' and params.get('enabled') is False):
                    self.sharing.reset()
                if action=='chat.clearTasks' and not self.ask('confirm','Clear recent tasks?',
                        'Remove saved resume points for this account. Conversations and documents will be kept.'):
                    return False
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
                        if reply['ok'] and (action in ('layout.reset','display.primary') or (action=='settings.set' and req.get('params',{}).get('key') in ('scale','finish'))):
                            self.screen_changed()
                        if reply['ok'] and action=='system.status' and self.display_state:
                            latest=reply['value'].get('display',{})
                            if latest and any(latest.get(k)!=self.display_state.get(k) for k in
                                ('output','pixelX','pixelY','pixelWidth','pixelHeight','resolvedScale')):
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
