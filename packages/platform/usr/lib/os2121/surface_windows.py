"""Place real X11 client windows inside the Magnesium canvas."""
import re
import subprocess
import threading
import time

from common import APP_ENV, check, launch, output

LAYOUT_LOCK = threading.RLock()
LAUNCH_LOCK = threading.Lock()
TARGETS = {
    'chatgpt': ('os2121-chatgpt', 'chatgpt.com.'),
    'claude': ('os2121-claude', 'claude.ai.'),
    'gemini': ('os2121-gemini', 'gemini.google.com.'),
    'chromium': ('chromium',),
    'browser': ('chromium',),
    'terminal': ('xterm',),
}


def window_list():
    active = output(['xprop', '-root', '_NET_ACTIVE_WINDOW'])
    active_id = re.search(r'0x[\da-f]+', active, re.I)
    focused = int(active_id[0], 16) if active_id else None
    result = []
    for line in output(['wmctrl', '-lx']).splitlines():
        row = line.split(None, 4)
        if len(row) < 5:
            continue
        wid, desk, kind, _, title = row
        if 'os2121-shell' in kind.lower() or desk == '-1' or not re.fullmatch(r'0x[\da-f]+', wid, re.I):
            continue
        result.append({'id': wid, 'title': title, 'class': kind, 'active': int(wid, 16) == focused})
    return result


def open_updates(cmd):
    """Return the mapped GTK window so the shell can display it in its canvas."""
    def main_window():
        return next((win for win in window_list()
                     if 'os2121-updates' in win['class'].casefold().split('.')
                     and win['title'] == 'System updates'), None)

    with LAUNCH_LOCK:
        win = main_window()
        if win is None:
            process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       env=APP_ENV, start_new_session=True)
            deadline = time.monotonic() + 10
            while win is None:
                win = main_window()
                if win is not None:
                    break
                if process.poll() is not None:
                    raise ValueError('System updates closed during startup. Open Terminal and run os2121-updates to see the error.')
                if time.monotonic() >= deadline:
                    raise ValueError('The System updates window has not appeared. Check Window stack or open Terminal and run os2121-updates.')
                time.sleep(.12)
        check(['wmctrl', '-ia', win['id']])
        return {'window': win}


def launch_window(cmd, target):
    with LAUNCH_LOCK:
        before = {row['id'] for row in window_list()}
        launch(cmd)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for win in window_list():
                if win['id'] not in before and any(token in win['class'].lower() for token in TARGETS[target]):
                    return {'window': win}
            time.sleep(.12)
        # Chromium may activate an already-open app window on a second launch.
        for win in window_list():
            if win['active'] and any(token in win['class'].lower() for token in TARGETS[target]):
                return {'window': win}
    # For slow cold starts or clients with a custom class the normal WM work
    # area still applies. The user can select the window through the stack.
    return {'window': None}


def place(slots):
    if not isinstance(slots, list) or not 1 <= len(slots) <= 2 or any(not isinstance(s, dict) for s in slots):
        raise ValueError('Choose one or two window panes.')
    from display import modes,primary_bounds
    x0,y0,width,height=primary_bounds(*modes(output(['xrandr','--current'])))
    if not width or not height:
        x0=y0=0
        width,height=map(int,check(['xdotool','getdisplaygeometry']).split())
    current = {w['id'] for w in window_list()}
    layouts = {}
    for pane in slots:
        wid = pane.get('id')
        if not isinstance(wid, str) or wid not in current:
            continue  # A window can close between rendering a pane and measuring it.
        edges = [pane.get(k) for k in ('left', 'top', 'right', 'bottom')]
        if any(type(n) not in (float, int) or not 0 <= n <= 1 for n in edges):
            raise ValueError('Invalid pane bounds.')
        x, y, right, bottom = [round(n * s) for n, s in zip(edges, (width, height, width, height))]
        if right <= x or bottom <= y:
            raise ValueError('This window pane has no visible area.')
        layouts[wid] = (x0 + x, y0 + y, right - x, bottom - y)
    if not layouts:
        return False

    # Showing the desktop may have hidden multiple clients. Keep background
    # normal windows minimized after restoring the selected panes. Leave modal
    # dialogs and transient sign-in/popover windows under their owner's control.
    with LAYOUT_LOCK:
        output(['wmctrl', '-k', 'off'])
        for row in window_list():
            wid = row['id']
            if wid in layouts:
                continue
            props = output(['xprop', '-id', wid, '_NET_WM_STATE', '_NET_WM_WINDOW_TYPE', 'WM_TRANSIENT_FOR'])
            if ('_NET_WM_WINDOW_TYPE_NORMAL' in props and '_NET_WM_STATE_HIDDEN' not in props
                    and not re.search(r'WM_TRANSIENT_FOR.*window id # 0x[1-9a-f]', props, re.I)):
                output(['xdotool', 'windowminimize', str(int(wid, 16))])
        for wid, (x, y, w, h) in layouts.items():
            state = output(['xprop', '-id', wid, '_NET_WM_STATE'])
            if '_NET_WM_STATE_HIDDEN' in state:
                check(['wmctrl', '-ia', wid])
            if '_NET_WM_STATE_FULLSCREEN' in state:
                check(['wmctrl','-ir',wid,'-b','remove,fullscreen'])
            if '_NET_WM_STATE_MAXIMIZED' in state:
                check(['wmctrl', '-ir', wid, '-b', 'remove,maximized_vert,maximized_horz'])
            check(['wmctrl', '-ir', wid, '-e', f'0,{x},{y},{w},{h}'])
    return True


def windows(method, args):
    if method == 'list':
        return window_list()
    if method == 'place':
        return place(args.get('slots'))
    if method == 'desktop':
        with LAYOUT_LOCK:
            check(['wmctrl', '-k', 'on'])
        return True
    wid = args.get('id')
    if wid not in {x['id'] for x in window_list()}:
        raise ValueError('This window has closed.')
    if method == 'minimize':
        check(['xdotool', 'windowminimize', str(int(wid, 16))])
    elif method == 'close':
        check(['wmctrl', '-ic', wid])
    elif method == 'focus':
        check(['wmctrl', '-k', 'off'])
        check(['wmctrl', '-ia', wid])
    elif method == 'restore':
        check(['wmctrl', '-ia', wid])
        check(['wmctrl', '-ir', wid, '-b', 'add,maximized_vert,maximized_horz'])
    elif method == 'tile':
        side = args.get('side')
        if side not in ('left', 'right'):
            raise ValueError('Choose a side.')
        area = re.search(r'WA:\s*(-?\d+),(-?\d+)\s+(\d+)x(\d+)', output(['wmctrl', '-d']))
        if not area:
            raise ValueError('The window manager is unavailable.')
        x, y, w, h = map(int, area.groups())
        left = w // 2
        if side == 'right':
            x, w = x + left, w - left
        else:
            w = left
        check(['wmctrl', '-ir', wid, '-b', 'remove,maximized_vert,maximized_horz'])
        check(['wmctrl', '-ir', wid, '-e', f'0,{x},{y},{w},{h}'])
    else:
        raise ValueError('Unsupported window control.')
    return True
