"""Host-only, one-shot X11 capture for Magnesium and native provider clients."""
import base64
from datetime import datetime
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
    except FileNotFoundError:
        return provider in PROVIDERS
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
    manual = mode in ('copy', 'save')
    if manual or mode in ('screenshot','attach'):
        choices.append((screen.root, 'Entire display', 'All visible windows'))
        picker.append_text('Entire display (all visible windows)')
    if not choices:
        raise ValueError('No visible application windows are available.')
    picker.set_active(next((i for i, (win, _, _) in enumerate(choices) if win.id in active), 0))
    if manual:
        detail = 'Select a window or choose the entire display to include every visible window.'
    elif mode in ('screenshot','attach'):
        detail = 'Choose one window or the entire guest display. Preview the image before sharing.'
    else:
        detail = 'You will review the application name and title before sharing.'
    def selected():
        index = picker.get_active()
        return choices[index] if index >= 0 else None
    return dialog(Gtk, 'Choose what to capture' if manual else f'Choose a window for {name}', detail, 'Preview', picker, selected)


def window_pixmap(window, display, error):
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
    return pix


def jpeg(window, display, X, error, whole_display, manual):
    from PIL import Image
    source = display.screen().root if whole_display else window_pixmap(window, display, error)
    try:
        geom = source.get_geometry()
        if not (0 < geom.width * geom.height <= 24_000_000):
            raise ValueError('Choose a smaller window or display resolution and try again.')
        visual = window.get_attributes().visual
        visuals = (v for depth in display.screen().allowed_depths for v in depth.visuals)
        masks = next(((v.red_mask, v.green_mask, v.blue_mask) for v in visuals if v.visual_id == visual), None)
        fmts = display.display.info.pixmap_formats
        fmt = next((f for f in fmts if f.depth == geom.depth), None)
        if (geom.depth not in (24, 32) or fmt is None or fmt.bits_per_pixel != 32
                or display.display.info.image_byte_order != X.LSBFirst or masks != (0xff0000, 0xff00, 0xff)):
            raise ValueError('This window pixel format cannot be shared.')
        shot = source.get_image(0, 0, geom.width, geom.height, X.ZPixmap, 0xffffffff)
        if not shot:
            raise ValueError('The application did not provide an image.')
        image = Image.frombytes('RGB', (geom.width, geom.height), shot.data, 'raw', 'BGRX')
        # Keep Retina text legible. Adapt compression before reducing dimensions.
        sizes = [(2560,1920,90)] if manual else [(2048,1440,88),(2048,1440,72),(1600,1200,70),(1280,900,65)]
        for w,h,quality in sizes:
            image.thumbnail((w,h),Image.Resampling.LANCZOS)
            with io.BytesIO() as out:
                image.save(out,format='JPEG',quality=quality,optimize=True)
                data = out.getvalue()
            if len(data) <= (5_000_000 if manual else MAX_IMAGE_BYTES):
                return data
        raise ValueError('Resize the window to share a smaller image.')
    finally:
        if not whole_display:
            source.free()


def save_image(Gtk, Gio, GLib, data, provider):
    chooser = Gtk.FileChooserDialog(title='Save screenshot', action=Gtk.FileChooserAction.SAVE)
    chooser.set_keep_above(True)
    chooser.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Save', Gtk.ResponseType.OK)
    chooser.set_do_overwrite_confirmation(True)
    pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    if pictures and Path(pictures).is_dir():
        chooser.set_current_folder(pictures)
    chooser.set_current_name(datetime.now().strftime('OS2121-%Y%m%d-%H%M%S.jpg'))
    try:
        if chooser.run() != Gtk.ResponseType.OK or not enabled(provider):
            return False
        path = chooser.get_filename()
        if not path:
            raise ValueError('Choose a local file for the screenshot.')
        try:
            Gio.File.new_for_path(path).replace_contents(data, None, False, Gio.FileCreateFlags.PRIVATE, None)
        except GLib.Error as exc:
            raise ValueError(f'The screenshot could not be saved. {exc.message}') from None
        return True
    finally:
        chooser.destroy()


def execute(provider, mode):
    name = PROVIDERS[provider]
    if not enabled(provider):
        return {'ok': False, 'message': 'Window awareness is off. Enable it in the desktop command bar to request a one-time share.'}
    if not os.getenv('DISPLAY') or os.getenv('XDG_SESSION_TYPE', '').lower() == 'wayland':
        raise ValueError('Individual window sharing requires the Magnesium X11 session.')
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk
    from Xlib import X, display as xdisplay, error
    ready, _ = Gtk.init_check()
    if not ready:
        raise ValueError('The desktop cannot show the window picker.')
    manual = mode in ('copy', 'save')
    denied = {'ok': False, 'cancelled': True, 'message': 'Window sharing was cancelled.'}
    if not manual and mode not in ('attach','preview','automatic'):
        scope = 'a still image' if mode == 'screenshot' else 'the application name and window title'
        if not dialog(Gtk, f'Window request from {name}', f'{name} is requesting {scope} of one window. Choose which window to review.', 'Choose window'):
            return denied
    if not enabled(provider):
        return denied
    display = xdisplay.Display()
    try:
        if mode in ('preview','automatic'):
            # Only the desktop host chooses automatic mode, after it has
            # authorized this turn. No agent tool exposes that mode.
            screen = display.screen()
            pixels = f'{screen.width_in_pixels} × {screen.height_in_pixels}'
            display.sync()
            data = jpeg(screen.root, display, X, error, True, False)
            if not enabled(provider):
                return denied
            if mode == 'automatic':
                return {'ok':True, 'pixels':pixels, 'jpeg':base64.b64encode(data).decode('ascii')}
            loader = GdkPixbuf.PixbufLoader.new_with_type('jpeg')
            loader.write(data)
            loader.close()
            picture = loader.get_pixbuf()
            ratio = min(1, 780 / picture.get_width(), 440 / picture.get_height(),
                        .75 * screen.width_in_pixels / picture.get_width(),
                        .55 * screen.height_in_pixels / picture.get_height())
            scaled = picture.scale_simple(max(1,int(picture.get_width()*ratio)),
                                           max(1,int(picture.get_height()*ratio)), GdkPixbuf.InterpType.BILINEAR)
            dialog(Gtk,'Guest screen preview',pixels+' · Local preview only. No image sent.',
                   'Done',Gtk.Image.new_from_pixbuf(scaled))
            return {'ok':True,'pixels':pixels}
        chosen = pick(Gtk, display, X, error, mode, name)
        if not chosen or not enabled(provider):
            return denied
        win, app, title = chosen
        whole_display = win.id == display.screen().root.id
        if not whole_display and identity(win, display, X) != (app, title):
            raise ValueError('The selected window changed. Choose it again.')
        scoped_details = 'Entire display · All visible windows' if whole_display else f'Application: {app}\nWindow title: {title}'
        if mode == 'details':
            if not dialog(Gtk, f'Share window details with {name}?', scoped_details, 'Share these details'):
                return denied
            result = {'ok': True, 'message': scoped_details}
        else:
            if whole_display:
                # Let windows underneath the just-dismissed picker repaint.
                Gdk.Display.get_default().sync()
                settle = GLib.MainLoop()
                GLib.timeout_add(220, settle.quit)
                settle.run()
            data = jpeg(win, display, X, error, whole_display, manual)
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
            preview_title = 'Review screenshot' if manual else f'Share this window image with {name}?'
            hint, action = {
                'attach': ('Send this still with your prompt to ' + name + '?', 'Share with ' + name),
                'copy': ('Paste it into your open chat, then send it when ready.', 'Copy image'),
                'save': ('Save the image locally, then attach it in your open chat.', 'Choose where to save'),
                'screenshot': ('The reviewed image will be shared once.', 'Share this image'),
            }[mode]
            if not dialog(Gtk, preview_title, f'{scoped_details}\n{hint}', action, view) or not enabled(provider):
                return denied
            if mode == 'save':
                return {'ok': True} if save_image(Gtk, Gio, GLib, data, provider) else denied
            result = {'ok': True, 'message': scoped_details, 'jpeg': base64.b64encode(data).decode('ascii')}
        return result if enabled(provider) else denied
    except error.XError:
        raise ValueError('The selected window became unavailable. Choose it again.') from None
    finally:
        display.close()


if __name__ == '__main__':
    try:
        if len(sys.argv) != 3 or sys.argv[1] not in PROVIDERS or sys.argv[2] not in ('details','screenshot','copy','save','attach','preview','automatic'):
            raise ValueError('Unsupported window request.')
        result = execute(sys.argv[1], sys.argv[2])
    except ValueError as exc:
        result = {'ok': False, 'message': str(exc)}
    except Exception:
        result = {'ok': False, 'message': 'The application window could not be shared on this display.'}
    print(json.dumps(result))
