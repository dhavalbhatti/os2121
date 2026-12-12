"""Handle a small set of provider requests inside the active Magnesium session."""
import json
import uuid

import gi
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk
from common import database, notes, states, output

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
  <method name="Request">
    <arg type="s" direction="in" name="provider"/>
    <arg type="s" direction="in" name="action"/>
    <arg type="s" direction="in" name="arguments"/>
    <arg type="b" direction="out" name="completed"/>
    <arg type="s" direction="out" name="message"/>
  </method></interface></node>'''


def validate(action, args):
    if not isinstance(args, dict):
        raise ValueError('Invalid request.')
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
        manager.connect('script-message-received::magnesiumVoiceDismissed', self.voice_dismissed)
        if not manager.register_script_message_handler('magnesiumVoiceDismissed'):
            raise RuntimeError('Unable to register the voice shortcut.')
        manager.connect('script-message-received::magnesiumActionDone', self.completed)
        if not manager.register_script_message_handler('magnesiumActionDone'):
            raise RuntimeError('Unable to register desktop action acknowledgements.')

    def consent(self, provider, question, body):
        dialog = Gtk.Dialog(title=PROVIDERS[provider] + ' · Desktop request',
                            transient_for=self.host.window, modal=True)
        dialog.add_button('Cancel', Gtk.ResponseType.CANCEL)
        dialog.add_button('Create note' if body is not None else 'Allow once', Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.set_keep_above(True)
        box = dialog.get_content_area()
        box.set_border_width(16)
        box.set_spacing(12)
        label = Gtk.Label(label=question, xalign=0, wrap=True)
        box.pack_start(label, False, False, 0)
        if body is not None:
            dialog.set_default_size(560, 360)
            scroller = Gtk.ScrolledWindow()
            view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            view.get_buffer().set_text(body)
            scroller.add(view)
            box.pack_start(scroller, True, True, 0)
        timer = GLib.timeout_add_seconds(150, lambda: (dialog.response(Gtk.ResponseType.CANCEL), True)[1])
        try:
            dialog.show_all()
            dialog.present()
            return dialog.run() == Gtk.ResponseType.OK
        finally:
            GLib.source_remove(timer)
            dialog.destroy()

    def show_voice(self, invocation):
        if self.busy or not self.host.uri_guard(self.host.web):
            invocation.return_dbus_error('com.os2121.Magnesium.Busy', 'Desktop is unavailable.')
            return
        external = self.host.screen.get_active_window()
        shell = self.host.window.get_window()
        # Show desktop iconifies the foreground window. Remember it while the
        # voice panel is open so Escape can restore the app that owned focus.
        if external is not None and external != shell:
            self.voice_return = external
        output(['wmctrl', '-k', 'on'])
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
        output(['wmctrl', '-k', 'off'])
        if isinstance(original, GdkX11.X11Window):
            output(['wmctrl', '-ia', hex(original.get_xid())])
        else:
            original.focus(Gdk.CURRENT_TIME)

    def request(self, connection, sender, path, interface, method, values, invocation):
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
            question, ids = validate(action, args)
            check_workspace(provider)
            if not self.host.uri_guard(self.host.web):
                raise ValueError('Open the Magnesium desktop first.')
            if not self.consent(provider, question, args.get('text')):
                raise ValueError('Desktop request declined.')
            check_workspace(provider)
            if action == 'create_note':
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
                    let ok = false;
                    try { ok = (await window.magnesiumAgentLayout(provider, ids)) === true; } catch (_) {}
                    window.webkit.messageHandlers.magnesiumActionDone.postMessage(JSON.stringify({token, ok}));
                })''' + '(' + ','.join(json.dumps(v) for v in (provider, ids, token)) + ');'
                timer = GLib.timeout_add_seconds(15, self.expired)
                message = 'Opened ' + APPS[ids[0]] + '.' if len(ids) == 1 else 'Tiled ' + ' and '.join(APPS[i] for i in ids) + '.'
                self.pending = (token, invocation, timer, message)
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
        _, invocation, timer, description = self.pending
        self.pending = None
        self.busy = False
        GLib.source_remove(timer)
        ok = ack.get('ok') is True
        invocation.return_value(GLib.Variant('(bs)', (ok, description if ok else 'The desktop could not apply that layout.')))

    def expired(self):
        if self.pending:
            self.pending[1].return_value(GLib.Variant('(bs)', (False, 'The desktop did not confirm the requested layout.')))
            self.pending = None
        self.busy = False
        return GLib.SOURCE_REMOVE
