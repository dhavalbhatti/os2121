"""Deliver a local file to the running Magnesium Files workspace, if it can show it."""
import json
from pathlib import Path

from gi.repository import Gio, GLib

BUS = 'com.os2121.Files'
OBJECT = '/com/os2121/Files'
XML = """<node><interface name="com.os2121.Files">
<method name="Open"><arg name="path" type="s" direction="in"/>
<arg name="accepted" type="b" direction="out"/></method>
</interface></node>"""


def workspace_item(value):
    from native import file_path, folders
    path = Path(value)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        return None
    from file_preview import AUDIO_SUFFIXES, IMAGE_SUFFIXES, TEXT_SUFFIXES, VIDEO_SUFFIXES
    supported = AUDIO_SUFFIXES | IMAGE_SUFFIXES | TEXT_SUFFIXES | VIDEO_SUFFIXES | {
        '.pdf', '.xlsx', '.pptx', '.docx', '.zip'
    }
    if path.suffix.lower() not in supported:
        return None
    for name, root in folders().items():
        if path.is_relative_to(root):
            relative = path.parent.relative_to(root)
            item = {'location': name, 'directory': '/'.join(relative.parts), 'name': path.name}
            try:
                if file_path(item) == path:
                    return item
            except (OSError, ValueError):
                return None
    return None


def request_open(path):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        result = bus.call_sync(BUS, OBJECT, BUS, 'Open', GLib.Variant('(s)', (str(path),)),
                              GLib.VariantType.new('(b)'), Gio.DBusCallFlags.NO_AUTO_START,
                              2500, None)
        return result.unpack()[0]
    except GLib.Error:
        return False


def listen_for_files(host):
    info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]

    def on_call(connection, sender, obj, iface, name, params, reply):
        def answer(ok):
            reply.return_value(GLib.Variant('(b)', (bool(ok),)))
        try:
            item = workspace_item(params.unpack()[0])
        except (OSError, ValueError):
            item = None
        if name != 'Open' or not item or not host.uri_guard(host.web):
            answer(False)
            return
        script = ("Boolean(window.os2121CanOpenFile && window.dispatchEvent(new CustomEvent("
                  "'magnesium-file-open',{detail:" + json.dumps(item, ensure_ascii=True) + "})))")

        def finished(view, result, _data):
            try:
                answer(view.run_javascript_finish(result).get_js_value().to_boolean())
            except GLib.Error:
                answer(False)
        host.web.run_javascript(script, None, finished, None)

    def acquired(connection, name):
        connection.register_object(OBJECT, info, on_call, None, None)
    return Gio.bus_own_name(Gio.BusType.SESSION, BUS, Gio.BusNameOwnerFlags.NONE,
                            acquired, None, None)
