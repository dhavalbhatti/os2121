"""Host-only, one-shot X11 window sharing for native provider clients."""
import base64
import io
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata

PROVIDERS = {'chatgpt': 'ChatGPT', 'claude': 'Claude', 'gemini': 'Gemini'}
MAX_IMAGE_BYTES = 850_000


def enabled(provider):
    config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'os2121/window-awareness.json'
    try:
        fd = os.open(config, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return False
            prefs = json.loads(f.read(4097))
        if not isinstance(prefs, dict):
            return False
        grants = prefs.get('providers')
        return isinstance(grants, dict) and grants.get(provider) is True
    except (OSError, ValueError, TypeError):
        return False


def clean(text):
    return ''.join(ch if not unicodedata.category(ch).startswith('C') else ' ' for ch in text)[:300].strip()


def dialog(Gtk, title, prompt, accept, widget=None, accepted_value=None):
    window = Gtk.Dialog(title=title, modal=True)
    window.set_keep_above(True)
    window.set_border_width(14)
    window.add_button('Cancel', Gtk.ResponseType.CANCEL)
    window.add_button(accept, Gtk.ResponseType.OK)
    window.set_default_response(Gtk.ResponseType.CANCEL)
    content = window.get_content_area()
    content.set_spacing(12)
    label = Gtk.Label(label=prompt, xalign=0)
    label.set_max_width_chars(76)
    label.set_line_wrap(True)
    content.pack_start(label, False, False, 0)
    if widget is not None:
        content.pack_start(widget, True, True, 0)
    window.show_all()
    window.get_widget_for_response(Gtk.ResponseType.CANCEL).grab_focus()
    try:
        if window.run() != Gtk.ResponseType.OK:
            return None
        return accepted_value() if accepted_value is not None else True
    finally:
        window.destroy()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def root_ids(screen, display, X, prop):
    atom = display.intern_atom(prop, only_if_exists=True)
    if not atom:
        return []
    data = screen.root.get_full_property(atom, X.AnyPropertyType)
    return list(data.value) if data is not None and data.format == 32 else []


def identity(window, display, X):
    if window.get_attributes().map_state != X.IsViewable:
        raise ValueError('That window is minimized or closed.')
    atom = display.intern_atom('_NET_WM_NAME', only_if_exists=True)
    data = window.get_property(atom, X.AnyPropertyType, 0, 400) if atom else None
    if data is not None and data.format == 8:
        title = bytes(data.value).decode('utf-8', errors='replace')
    else:
        title = window.get_wm_name() or ''
    if isinstance(title, bytes):
        title = title.decode('utf-8', errors='replace')
    classes = window.get_wm_class() or ('', '')
    return clean(str(classes[-1]) or '') or 'Application', clean(title) or 'Untitled window'


def pick(Gtk, display, X, error, mode, name):
    screen = display.screen()
    active = root_ids(screen, display, X, '_NET_ACTIVE_WINDOW')
    ids = root_ids(screen, display, X, '_NET_CLIENT_LIST_STACKING')
    if not ids:
        ids = root_ids(screen, display, X, '_NET_CLIENT_LIST')
    choices = []
    picker = Gtk.ComboBoxText()
    for wid in reversed(ids):
        if wid == screen.root.id:
            continue
        win = display.create_resource_object('window', wid)
        try:
            app, title = identity(win, display, X)
        except (error.XError, ValueError):
            continue
        choices.append((win, app, title))
        picker.append_text(f'{app}  ·  {title}')
    if not choices:
        raise ValueError('No visible application windows are available.')
    picker.set_active(next((i for i, (win, _, _) in enumerate(choices) if win.id in active), 0))
    detail = 'You will review a still image before sharing.' if mode == 'screenshot' else 'You will review the application name and title before sharing.'
    def selected():
        index = picker.get_active()
        return choices[index] if index >= 0 else None
    return dialog(Gtk, f'Choose a window for {name}', detail, 'Preview', picker, selected)


def jpeg(window, display, X, error):
    from PIL import Image
    from Xlib.ext import composite
    if not display.has_extension('Composite'):
        raise ValueError('Individual window capture is unavailable on this display.')
    version = display.composite_query_version()
    if (version.major_version, version.minor_version) < (0, 2):
        raise ValueError('This display cannot isolate one application window.')
    # XComposite returns a pixmap of the chosen client window. Capturing the
    # root or cropping monitor pixels could inadvertently include other apps.
    # Closing the display also releases automatic redirection on every exit.
    redirect_error = error.CatchError()
    window.composite_redirect_window(composite.RedirectAutomatic, onerror=redirect_error)
    display.sync()
    if redirect_error.get_error():
        raise ValueError('The display refused isolated capture of that window.')
    name_error = error.CatchError()
    pix = window.composite_name_window_pixmap(onerror=name_error)
    display.sync()
    if name_error.get_error():
        raise ValueError('The selected window could not provide an image.')
    try:
        geom = pix.get_geometry()
        if not (0 < geom.width * geom.height <= 20_000_000):
            raise ValueError('Resize the selected window and try again.')
        visual = window.get_attributes().visual
        visuals = (v for depth in display.screen().allowed_depths for v in depth.visuals)
        masks = next(((v.red_mask, v.green_mask, v.blue_mask) for v in visuals if v.visual_id == visual), None)
        fmts = display.display.info.pixmap_formats
        fmt = next((f for f in fmts if f.depth == geom.depth), None)
        if (geom.depth not in (24, 32) or fmt is None or fmt.bits_per_pixel != 32
                or display.display.info.image_byte_order != X.LSBFirst or masks != (0xff0000, 0xff00, 0xff)):
            raise ValueError('This window pixel format cannot be shared.')
        shot = pix.get_image(0, 0, geom.width, geom.height, X.ZPixmap, 0xffffffff)
        if not shot:
            raise ValueError('The application did not provide an image.')
        image = Image.frombytes('RGB', (geom.width, geom.height), shot.data, 'raw', 'BGRX')
        image.thumbnail((1440, 1024), Image.Resampling.LANCZOS)
        with io.BytesIO() as out:
            image.save(out, format='JPEG', quality=82, optimize=True)
            data = out.getvalue()
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError('Resize the window to share a smaller image.')
        return data
    finally:
        pix.free()


def execute(provider, mode):
    name = PROVIDERS[provider]
    if not enabled(provider):
        return {'ok': False, 'message': 'Window awareness is off. Enable it in the desktop command bar to request a one-time share.'}
    if not os.getenv('DISPLAY') or os.getenv('XDG_SESSION_TYPE', '').lower() == 'wayland':
        raise ValueError('Individual window sharing requires the Magnesium X11 session.')
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import GdkPixbuf, Gtk
    from Xlib import X, display as xdisplay, error
    ready, _ = Gtk.init_check()
    if not ready:
        raise ValueError('The desktop cannot show the window picker.')
    scope = 'a still image' if mode == 'screenshot' else 'the application name and window title'
    denied = {'ok': False, 'message': 'Window sharing was cancelled.'}
    if not dialog(Gtk, f'Window request from {name}', f'{name} is requesting {scope} of one window. Choose which window to review.', 'Choose window'):
        return denied
    if not enabled(provider):
        return denied
    display = xdisplay.Display()
    try:
        chosen = pick(Gtk, display, X, error, mode, name)
        if not chosen or not enabled(provider):
            return denied
        win, app, title = chosen
        if identity(win, display, X) != (app, title):
            raise ValueError('The selected window changed. Choose it again.')
        scoped_details = f'Application: {app}\nWindow title: {title}'
        if mode == 'details':
            if not dialog(Gtk, f'Share window details with {name}?', scoped_details, 'Share these details'):
                return denied
            result = {'ok': True, 'message': scoped_details}
        else:
            data = jpeg(win, display, X, error)
            loader = GdkPixbuf.PixbufLoader.new_with_type('jpeg')
            loader.write(data)
            loader.close()
            # Preserve the exact image for review, allowing scrolling on small
            # displays. Only this byte sequence is returned after approval.
            view = Gtk.ScrolledWindow()
            view.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            view.set_size_request(min(760, max(220, display.screen().width_in_pixels // 2)),
                                  min(450, max(150, display.screen().height_in_pixels // 3)))
            view.add(Gtk.Image.new_from_pixbuf(loader.get_pixbuf()))
            if not dialog(Gtk, f'Share this window image with {name}?',
                          f'{scoped_details}\nReview the image. It will be shared once.', 'Share this image', view):
                return denied
            result = {'ok': True, 'message': scoped_details, 'jpeg': base64.b64encode(data).decode('ascii')}
        return result if enabled(provider) else denied
    except error.XError:
        raise ValueError('The selected window became unavailable. Choose it again.') from None
    finally:
        display.close()


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3 or sys.argv[1] not in PROVIDERS or sys.argv[2] not in ('details','screenshot'):
            raise ValueError('Unsupported window request.')
        result = execute(sys.argv[1], sys.argv[2])
    except ValueError as exc:
        result = {'ok': False, 'message': str(exc)}
    except Exception:
        result = {'ok': False, 'message': 'The application window could not be shared on this display.'}
    print(json.dumps(result))
