"""Check native menu geometry, cleanup, focus and authorization boundaries."""
from pathlib import Path
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch
import gi
import gi.repository

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'packages/platform/usr/lib/os2121'))
import menu_overlay
import agent_actions
with patch.object(gi, 'require_version'), patch.object(gi.repository, 'WebKit2', Mock(), create=True):
    from host import Host


class GeometryTests(unittest.TestCase):
    def test_native_pixels_and_nonzero_monitor_origin(self):
        self.assertEqual(menu_overlay.panel_rect([0, .05, .375, .9], 1920, 48, 5120, 2880),
                         (1920, 192, 3840, 2640))
        self.assertEqual(menu_overlay.panel_rect([.25, 0, .75, 1], -1399, 0, 1399, 850),
                         (-1050, 0, -349, 850))

    def test_rejects_invalid_bounds(self):
        for bad in (None, {}, [0, 0, 1], [0, 0, 1.01, 1], [0, 0, True, 1], [0, 0, float('nan'), 1],
                    [.1, 0, .1, 1], [.75, .75, .5, 1], [0, 0, '1', 1]):
            self.assertIsNone(menu_overlay.panel_rect(bad, 0, 0, 1920, 1080))

    def test_only_menu_area_is_removed_in_both_panes(self):
        def pixels(rects):
            return {(i, j) for x, y, w, h in rects for i in range(x, x+w) for j in range(y, y+h)}
        for base in ([(0, 0, 40, 48)], [(0, 0, 40, 16), (4, 16, 35, 32)]):
            for x in range(-30, 70, 4):
                for y in (-12, 0, 10, 26, 37, 62):
                    kept = list(menu_overlay.subtract(base, (x, y, x+22, y+18)))
                    self.assertEqual(pixels(kept), pixels(base) - pixels([(x, y, 22, 18)]))
                    self.assertEqual(sum(w*h for _, _, w, h in kept), len(pixels(kept)))

    def test_restore_does_not_replace_a_new_window_manager_shape(self):
        layer = menu_overlay.Drawer.__new__(menu_overlay.Drawer)
        frame, owner = Mock(), Mock()
        owner.query_tree.return_value.parent = frame
        layer.frames = {frame: (owner, None, ((0, 30, 100, 70),), None)}
        layer.snapshot = Mock(return_value=((0, 0, 30, 40),))
        layer.assign = Mock()
        layer.restore(frame)
        layer.assign.assert_not_called()
        self.assertFalse(layer.frames)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        h = self.host = Host.__new__(Host)
        h.web, h.window, h.screen = Mock(), Mock(), Mock()
        h.uri_guard = lambda web: True
        h.panel_open = False
        h.panel_process = Mock()
        h.panel_process.poll.return_value = None
        read, write = os.pipe()
        self.pipe = os.fdopen(write, 'wb', buffering=0)
        self.addCleanup(self.pipe.close)
        self.addCleanup(os.close, read)
        h.panel_process.stdin = self.pipe
        self.read = read

    def send(self, data):
        message = Mock()
        message.get_js_value.return_value.to_string.return_value = json.dumps(data)
        self.host.panel_message(None, message)

    def test_ordered_updates_and_focus_restore_without_desktop_toggle(self):
        h = self.host
        h.screen.get_active_window.return_value = h.window.get_window.return_value
        original = Mock()
        original.get_xid.return_value = 42
        h.screen.get_window_stack.return_value = [original]
        bounds = [0, .1, .4, .8]
        self.send(dict(bounds=bounds))
        self.assertTrue(h.panel_open)
        self.send(dict(bounds=None, focus='0x00002a'))
        self.assertEqual(list(map(json.loads, os.read(self.read, 1024).splitlines())), [bounds, None])
        self.assertFalse(h.panel_open)
        original.focus.assert_called_once()
        h.screen.get_active_window.return_value = Mock()
        self.send(dict(bounds=None, focus='0x00002a'))
        original.focus.assert_called_once()

    def test_reload_and_crash_close_the_restore_pipe(self):
        h = self.host
        self.send(dict(bounds=[0, .1, .5, .85]))
        h.stop_panel()
        h.stop_panel()
        self.assertTrue(self.pipe.closed)
        self.assertIsNone(h.panel_process)
        self.assertFalse(h.panel_open)

    def test_untrusted_page_and_invalid_area_are_ignored(self):
        h = self.host
        self.send(dict(bounds=[0, 0, -1, .8]))
        h.uri_guard = lambda web: False
        self.send(dict(bounds=[0, 0, .4, .8]))
        h.stop_panel()
        self.assertEqual(os.read(self.read, 256), b'')

    def test_global_voice_does_not_minimize_any_window(self):
        actions = agent_actions.DesktopActions.__new__(agent_actions.DesktopActions)
        actions.host = self.host
        actions.busy = False
        with patch.object(agent_actions, 'output') as wm:
            actions.show_voice(Mock())
            wm.assert_not_called()
            self.host.web.run_javascript.assert_called_once()


if __name__ == '__main__':
    unittest.main()
