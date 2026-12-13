"""Expose a Magnesium drawer above mapped Openbox clients without minimizing them.

The WebKit desktop owns the drawer and all its input. On X11, temporarily
exclude just its rectangle from the bounding region of overlapping Openbox
frames. Never change an application's own shape, geometry or mapped state.
The helper owns the X connection so EOF from the shell also restores frames.
"""
import json
import math
import os
import select
import sys


def panel_rect(bounds, x, y, width, height):
    if not isinstance(bounds, list) or len(bounds) != 4 or not all(
            type(n) in (float, int) and 0 <= n <= 1 for n in bounds):
        return None
    left, top, right, bottom = bounds
    if left >= right or top >= bottom:
        return None
    return (x + math.floor(left * width), y + math.floor(top * height),
            x + math.ceil(right * width), y + math.ceil(bottom * height))


def subtract(rectangles, cut):
    """Keep the portions of the original shape outside the menu."""
    for x, y, w, h in rectangles:
        l, t, r, b = max(x, cut[0]), max(y, cut[1]), min(x + w, cut[2]), min(y + h, cut[3])
        if l >= r or t >= b:
            yield x, y, w, h
            continue
        if y < t:
            yield x, y, w, t - y
        if x < l:
            yield x, t, l - x, b - t
        if r < x + w:
            yield r, t, x + w - r, b - t
        if b < y + h:
            yield x, b, w, y + h - b


class Drawer:
    def __init__(self, display, shell):
        from Xlib import X, Xatom, error
        from Xlib.ext import shape
        self.X, self.Xatom, self.shape = X, Xatom, shape
        self.gone = (error.BadWindow, error.BadDrawable, error.BadMatch)
        self.display, self.shell = display, shell
        self.root = display.screen().root
        self.clients = display.intern_atom('_NET_CLIENT_LIST_STACKING')
        self.kind = display.intern_atom('_NET_WM_WINDOW_TYPE')
        self.normal = display.intern_atom('_NET_WM_WINDOW_TYPE_NORMAL')
        self.state = display.intern_atom('_NET_WM_STATE')
        self.modal = display.intern_atom('_NET_WM_STATE_MODAL')
        self.bounds = None
        self.frames = {}

    def snapshot(self, frame):
        kind = self.shape.SK.Bounding
        if not frame.shape_query_extents().bounding_shaped:
            return None
        return tuple((r.x, r.y, r.width, r.height) for r in frame.shape_get_rectangles(kind).rectangles)

    def assign(self, frame, rectangles):
        kind, op = self.shape.SK.Bounding, self.shape.SO.Set
        if rectangles is None:
            frame.shape_mask(op, kind, 0, 0, self.X.NONE)
        else:
            frame.shape_rectangles(op, kind, self.X.Unsorted, 0, 0, rectangles)

    def restore(self, frame):
        owner, before, applied, _ = self.frames.pop(frame)
        try:
            frame.shape_select_input(False)
            if owner.query_tree().parent == frame and self.snapshot(frame) == applied:
                self.assign(frame, before)
        except self.gone:
            pass  # A client may close while its menu is open.

    def update_frame(self, client, panel):
        if client.get_attributes().map_state != self.X.IsViewable or client.get_wm_transient_for():
            return None
        kind = client.get_full_property(self.kind, self.Xatom.ATOM)
        if kind and (not len(kind.value) or kind.value[0] != self.normal):
            return None
        state = client.get_full_property(self.state, self.Xatom.ATOM)
        if state and self.modal in state.value:
            return None
        # Only reparented ordinary clients. Skip popups, desktop surfaces,
        # transient dialogs and windows that the WM has not yet framed.
        frame = client.query_tree().parent
        if frame == self.root or frame.query_tree().parent != self.root:
            return None
        geo = frame.get_geometry()
        cut = (panel[0] - geo.x, panel[1] - geo.y, panel[2] - geo.x, panel[3] - geo.y)
        if cut[2] <= 0 or cut[3] <= 0 or cut[0] >= geo.width or cut[1] >= geo.height:
            return None
        current = self.snapshot(frame)
        saved = self.frames.get(frame)
        key = (cut, geo.width, geo.height)
        if saved and saved[0] == client and saved[2] == current:
            if saved[3] == key:
                return frame
            before = saved[1]
        else:
            before = current  # Openbox may have refreshed its frame shape.
        base = before if before is not None else ((0, 0, geo.width, geo.height),)
        remaining = tuple(subtract(base, cut))
        if len(remaining) > 16000:
            return None
        frame.shape_select_input(True)
        self.assign(frame, remaining)
        self.frames[frame] = (client, before, self.snapshot(frame), key)
        return frame

    def apply(self, bounds):
        wanted = set()
        try:
            if bounds is None:
                return
            geo = self.shell.get_geometry()
            origin = self.root.translate_coords(self.shell, 0, 0)
            panel = panel_rect(bounds, origin.x, origin.y, geo.width, geo.height)
            if not panel:
                return
            stacking = self.root.get_full_property(self.clients, self.Xatom.WINDOW)
            ids = list(stacking.value) if stacking else []
            if self.shell.id not in ids:
                return
            for wid in ids[ids.index(self.shell.id) + 1:]:
                client = self.display.create_resource_object('window', wid)
                try:
                    frame = self.update_frame(client, panel)
                    if frame:
                        wanted.add(frame)
                except self.gone:
                    continue
        finally:
            for frame in set(self.frames) - wanted:
                self.restore(frame)
            self.display.flush()

    def watch(self, stream):
        # Sleep between geometry changes. The single ordered pipe also prevents
        # an old resize from reopening an overlay after a quick second click.
        X = self.X
        changes = (X.MapNotify, X.UnmapNotify, X.ConfigureNotify, X.DestroyNotify, X.ReparentNotify)
        shape_event = self.display.query_extension('SHAPE').first_event
        pending = b''
        try:
            while True:
                ready, _, _ = select.select([stream, self.display], [], [],
                                             0 if self.display.pending_events() else None)
                dirty = False
                if stream in ready:
                    chunk = os.read(stream, 65536)
                    if not chunk:
                        break
                    *lines, pending = (pending + chunk).split(b'\n')
                    if lines:
                        self.bounds = json.loads(lines[-1])
                        mask = X.SubstructureNotifyMask | X.PropertyChangeMask if self.bounds else 0
                        self.root.change_attributes(event_mask=mask)
                        dirty = True
                while self.display.pending_events():
                    event = self.display.next_event()
                    if self.bounds and (event.type in changes or event.type == shape_event or
                            (event.type == X.PropertyNotify and event.atom == self.clients)):
                        dirty = True
                if dirty:
                    self.apply(self.bounds)
        finally:
            self.apply(None)


def main():
    from Xlib import display, error
    connection = display.Display()
    if not connection.has_extension('SHAPE'):
        raise RuntimeError('The X11 desktop requires the SHAPE extension for native panels.')
    def handle_error(exc, request):
        if not isinstance(exc, (error.BadWindow, error.BadDrawable)):
            print('Magnesium menu overlay:', exc, file=sys.stderr)
    connection.set_error_handler(handle_error)
    try:
        shell = connection.create_resource_object('window', int(sys.argv[1]))
        Drawer(connection, shell).watch(sys.stdin.fileno())
    finally:
        connection.close()


if __name__ == '__main__':
    main()
