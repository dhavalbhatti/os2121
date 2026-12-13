"""Magnesium preview for files opened by the user outside its five managed folders."""
import csv
from concurrent.futures import ThreadPoolExecutor
from html import escape
import io
import os
from pathlib import Path
import sys

# The entrypoint runs isolated from the caller's Python modules and environment.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import FINISHES, database, launch
from rendering import graphics_details
software_view = graphics_details()['graphicsAcceleration'] != 'hardware'
if software_view:
    os.environ.setdefault('WEBKIT_DISABLE_DMABUF_RENDERER', '1')
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('WebKit2', '4.1')
from gi.repository import Gio, GLib, Gtk, WebKit2
from file_open import request_open
import file_preview

STYLE = """
*{box-sizing:border-box}html{font:16px sans-serif;color:var(--text);background:var(--surface)}
body{margin:0;padding:24px}p{color:var(--muted)}pre{font:inherit;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
table{border-collapse:collapse}td{max-width:48em;padding:8px 12px;border:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere}
img{display:block;max-width:100%;height:auto;margin:auto} li{padding:5px 0;overflow-wrap:anywhere}
"""


def rich_body(result):
    kind = result['kind']
    if kind in ('pdf', 'image'):
        return '<img alt="File preview" src="' + escape(result['url'], quote=True) + '">'
    if kind == 'archive':
        entries = ''.join('<li>' + escape(item['name']) + '</li>' for item in result['entries'])
        return f"<p>{len(result['entries'])} of {result['count']} entries</p><ul>{entries}</ul>"
    if kind in ('sheet', 'csv'):
        if kind == 'csv':
            from itertools import islice
            raw = list(islice(csv.reader(io.StringIO(result['text'])), 101))
            rows = [row[:20] for row in raw[:100]]
            limited = len(raw) > 100 or any(len(row)>20 for row in raw)
        else:
            rows, limited = result['rows'], result['limited']
        table = ''.join('<tr>'+''.join('<td>'+escape(cell)+'</td>' for cell in row)+'</tr>'
                        for row in rows)
        caption = result.get('description') or 'CSV'
        if limited:
            caption += ' · partial preview'
        return '<p>' + escape(caption) + '</p><table>' + table + '</table>'
    if kind in ('text', 'office'):
        caption = result.get('description', '')
        if result.get('limited'):
            caption += ' · partial preview'
        return ('<p>'+escape(caption)+'</p>' if caption else '')+'<pre>'+escape(result['text'])+'</pre>'
    raise ValueError('This format has no local quick preview.')


def contents(path, page):
    con = database()
    try:
        with con:
            finish = con.execute("SELECT value FROM settings WHERE key='finish'").fetchone()
            finish = finish[0].strip('"') if finish else 'magnesium'
            result = file_preview.preview(con, path, page)
            # Text files such as README are also associated without an extension.
            if result['kind'] == 'other':
                with path.open('rb') as fp:
                    sample = fp.read(file_preview.TEXT_LIMIT + 1)
                typ, _ = Gio.content_type_guess(path.name, sample[:4096])
                if len(sample) <= file_preview.TEXT_LIMIT and Gio.content_type_is_a(typ, 'text/plain'):
                    result = {'kind':'text', 'text':sample.decode('utf-8-sig')}
            return finish, result, rich_body(result)
    finally:
        con.close()


def page_html(finish, body):
    if finish not in FINISHES:
        finish = 'magnesium'
    material = Path('/usr/share/os2121/shell/materials.css')
    theme = material.read_text() if material.is_file() else ':root{--text:#eee;--surface:#242424;--muted:#aaa;--line:#666}'
    return ('<!doctype html><html lang="en" data-finish="'+finish+'"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; '
            'style-src \'unsafe-inline\'"><style>'+theme+STYLE+'</style></head><body>'+body+'</body></html>')


class Preview:
    def __init__(self, path):
        self.path = path
        self.page = 1
        self.closed = False
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.window = Gtk.Window(title=path.name+' · Magnesium Files')
        self.window.set_wmclass('os2121-files', 'OS2121-Files')
        self.window.set_default_size(840, 600)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.window.add(box)
        bar = Gtk.Box(spacing=10)
        bar.set_border_width(8)
        box.pack_start(bar, False, False, 0)
        self.previous = Gtk.Button(label='Previous page')
        self.previous.connect('clicked', lambda *_: self.load(self.page-1))
        self.next = Gtk.Button(label='Next page')
        self.next.connect('clicked', lambda *_: self.load(self.page+1))
        self.status = Gtk.Label(label='Opening…', xalign=0)
        self.status.set_line_wrap(True)
        bar.pack_start(self.status, True, True, 0)
        for button in (self.previous, self.next):
            bar.pack_start(button, False, False, 0)
        reveal = Gtk.Button(label='Show in folder')
        reveal.connect('clicked', lambda *_: launch(['thunar', '--select', str(path)]))
        bar.pack_end(reveal, False, False, 0)
        if path.suffix.lower() == '.pdf':
            search = Gtk.Box(spacing=8)
            search.set_border_width(8)
            self.find_entry = Gtk.SearchEntry()
            self.find_entry.set_placeholder_text('Find in PDF')
            self.find_entry.set_max_length(160)
            self.find_entry.connect('activate', self.find)
            self.find_button = Gtk.Button(label='Find')
            self.find_button.connect('clicked', self.find)
            self.hits = Gtk.ComboBoxText()
            self.hits.set_tooltip_text('Jump to matching page')
            self.hits.connect('changed', self.select_hit)
            self.find_status = Gtk.Label(xalign=0)
            self.find_status.set_line_wrap(True)
            search.pack_start(self.find_entry, True, True, 0)
            search.pack_start(self.find_button, False, False, 0)
            search.pack_start(self.hits, False, False, 0)
            box.pack_start(search, False, False, 0)
            box.pack_start(self.find_status, False, False, 0)
        self.view = WebKit2.WebView()
        settings = self.view.get_settings()
        settings.set_property('enable-javascript', False)
        settings.set_property('enable-developer-extras', False)
        if software_view:
            settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        box.pack_start(self.view, True, True, 0)
        toolkit = self.window.get_settings()
        toolkit.connect('notify::gtk-theme-name', self.update_appearance)
        self.update_appearance(toolkit)
        self.window.connect('destroy', self.close)
        self.window.show_all()
        self.load(1)

    def update_appearance(self, toolkit, *_):
        if self.closed:
            return
        theme = toolkit.get_property('gtk-theme-name')
        manager = self.view.get_user_content_manager()
        manager.remove_all_style_sheets()
        if theme not in ('Magnesium-' + name for name in FINISHES):
            return
        try:
            css = (Path('/usr/share/themes') / theme / 'preview.css').read_text()
        except OSError:
            return  # The embedded desktop palette still works.
        manager.add_style_sheet(WebKit2.UserStyleSheet.new(
            css, WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserStyleLevel.USER, None, None))

    def find(self, *_):
        query = self.find_entry.get_text().strip()
        if not query or not self.find_button.get_sensitive():
            return
        self.find_button.set_sensitive(False)
        self.hits.remove_all()
        self.find_status.set_text('Searching…')
        future = self.pool.submit(file_preview.search_pdf, self.path, query)
        future.add_done_callback(lambda result: GLib.idle_add(self.show_hits, result))

    def show_hits(self, future):
        if self.closed:
            return False
        self.find_button.set_sensitive(True)
        try:
            result = future.result()
            hits = result['matches']
            for hit in hits:
                self.hits.append(str(hit['page']), f"Page {hit['page']} · {hit['snippet'][:40]}")
            if hits:
                status = 'First 100 matching pages' if result['limited'] else f"{len(hits)} matching page{'s' if len(hits) != 1 else ''}"
                self.hits.set_active(0)
            else:
                status = 'No matching pages.' if result['hasText'] else 'This PDF has no searchable text layer.'
        except Exception as exc:
            status = str(exc)
        self.find_status.set_text(status)
        return False

    def select_hit(self, combo):
        page = combo.get_active_id()
        if page:
            self.load(int(page))

    def load(self, number):
        self.previous.set_sensitive(False)
        self.next.set_sensitive(False)
        self.previous.set_visible(self.path.suffix.lower()=='.pdf')
        self.next.set_visible(self.path.suffix.lower()=='.pdf')
        self.status.set_text('Opening…')
        future = self.pool.submit(contents, self.path, number)
        future.add_done_callback(lambda result: GLib.idle_add(self.display, result))

    def display(self, future):
        if self.closed:
            return False
        try:
            finish, result, body = future.result()
            if result['kind']=='pdf':
                self.page = result['page']
                total = result['pages']
                self.previous.set_sensitive(self.page > 1)
                self.next.set_sensitive(self.page < total)
                self.status.set_text(f'Page {self.page} of {total}')
            else:
                self.status.set_text(self.path.name)
        except Exception as error:
            finish, body = 'magnesium', '<p>'+escape(str(error))+'</p>'
            self.status.set_text('Preview unavailable')
        self.view.load_html(page_html(finish, body), None)
        return False

    def close(self, *_):
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)
        Gtk.main_quit()


def main(args):
    os.umask(0o077)
    if len(args)>1:
        raise ValueError('Choose one file at a time.')
    Gtk.init(None)
    if args:
        path = Path(args[0]).absolute()
    else:
        picker = Gtk.FileChooserDialog(title='Open a local file', action=Gtk.FileChooserAction.OPEN)
        picker.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Open', Gtk.ResponseType.OK)
        selected = picker.get_filename() if picker.run()==Gtk.ResponseType.OK else None
        picker.destroy()
        if selected is None:
            return
        path = Path(selected)
    if not path.is_file():
        raise ValueError('Choose a regular local file.')
    if request_open(path):
        return
    path = path.resolve(strict=True)
    if path.suffix.lower() in file_preview.AUDIO_SUFFIXES | file_preview.VIDEO_SUFFIXES:
        os.execv('/usr/bin/mpv', ['mpv', '--no-config', '--no-ytdl', '--access-references=no',
                                  '--autoload-files=no', '--force-window=yes',
                                  '--title='+path.name+' · Magnesium Files', '--', str(path)])
    Preview(path)
    Gtk.main()


if __name__=='__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, GLib.Error) as error:
        dialog=Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                 text='Could not open the file')
        dialog.format_secondary_text(str(error))
        dialog.run()
        dialog.destroy()
        sys.exit(1)
