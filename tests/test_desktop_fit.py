"""Exercise the native placement and focus paths without a graphical seat."""
from pathlib import Path
from types import SimpleNamespace as Box
import os
import subprocess
import sys
from unittest import TestCase
from unittest.mock import Mock,patch
import gi
import gi.repository

root=Path(__file__).resolve().parents[1]/'packages/platform'
sys.path.insert(0,str(root/'usr/lib/os2121'))
import display,display_modes,surface_windows
gi.require_version('GdkX11','3.0')
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
with patch.object(gi,'require_version'),patch.object(gi.repository,'WebKit2',Mock(),create=True):
    from host import Host

DOUBLE="""Screen 0: minimum 320 x 200, current 7040 x 2880, maximum 16384 x 16384
eDP-1 connected 1920x1080+0+400 (normal left inverted right x axis y axis) 344mm x 194mm
DP-2 connected primary 5120x2880+1920+0 (normal left inverted right x axis y axis) 598mm x 336mm
"""


class DesktopFit(TestCase):
    def setUp(self):
        self.host=h=Host.__new__(Host)
        h.target=h.display_state=None
        h.window=Mock()
        h.web=Mock()
        h.window.get_mapped.return_value=True
        h.web.get_scale_factor.return_value=2
        h.web.get_zoom_level.return_value=1.0
        self.screen=h.window.get_display.return_value.get_primary_monitor.return_value
        self.screen.get_geometry.return_value=Box(x=0,y=0,width=2560,height=1440)
        self.surface=h.window.get_window.return_value
        self.surface.get_origin.return_value=(1,0,60)
        self.surface.get_width.return_value=2560
        self.surface.get_height.return_value=1440
        h.uri_guard=lambda web:False
        h.schedule_fit=Mock()

    def test_displaced_by_top_bar_after_map(self):
        h=self.host
        h.position(dict(resolvedScale=2))
        self.surface.move_resize.assert_called_once_with(0,0,2560,1440)
        h.web.set_zoom_level.assert_not_called()
        self.surface.get_origin.return_value=(1,0,0)
        h.fit_window()
        self.surface.move_resize.assert_called_once()

    def test_resize_during_startup_and_hotplug(self):
        h=self.host
        h.window.get_mapped.return_value=False
        h.web.get_scale_factor.return_value=1
        h.position(dict(resolvedScale=1.5,pixelWidth=800,pixelHeight=600))
        h.window.resize.assert_called_with(2560,1440)
        h.web.set_zoom_level.assert_called_with(1.5)
        h.window.get_mapped.return_value=True
        self.screen.get_geometry.return_value=Box(x=1920,y=80,width=1080,height=1920)
        h.position(dict(resolvedScale=1.25))
        self.surface.move_resize.assert_called_with(1920,80,1080,1920)
        self.screen.get_geometry.return_value=Box(x=0,y=0,width=1366,height=768)
        h.position(dict(resolvedScale=1))
        self.surface.move_resize.assert_called_with(0,0,1366,768)
        h.window.get_window.return_value.focus.assert_not_called()

    def test_bounded_correction(self):
        h=self.host
        h.position(dict(resolvedScale=2))
        for _ in range(25):h.fit_window()
        self.assertLessEqual(self.surface.move_resize.call_count,4)
        self.surface.resize.assert_called_once_with(2560,1380)
        self.assertEqual(h.window.resize.call_count,5)
        h.window.resize.assert_called_with(2560,1380)

    def test_native_focus_only_after_click(self):
        h=self.host
        h.window.is_active.return_value=False
        h.web.has_focus.return_value=False
        h.input_pressed(h.web,Box(button=3,time=100))
        self.surface.focus.assert_not_called()
        self.assertFalse(h.input_pressed(h.web,Box(button=1,time=200)))
        self.surface.focus.assert_called_once_with(200)
        h.web.grab_focus.assert_called_once()

    def test_primary_not_combined(self):
        with patch.object(display,'output',return_value=DOUBLE),patch.object(display,'virtual',return_value='none'):
            data=display.display_info('auto',include_integration=False)
        self.assertEqual((data['output'],data['pixelX'],data['pixelWidth'],data['resolvedScale']),('DP-2',1920,5120,2))
        with patch.object(surface_windows,'window_list',return_value=[dict(id='0x1')]),patch.object(surface_windows,'output',side_effect=lambda a:DOUBLE if a[0]=='xrandr' else ''),patch.object(surface_windows,'check') as run:
            surface_windows.place([dict(id='0x1',left=0,top=.05,right=.5,bottom=.95)])
        run.assert_called_with(['wmctrl','-ir','0x1','-e','0,1920,144,2560,2592'])

    def test_change_primary_requires_connected_output(self):
        with patch.object(display_modes,'query',return_value=display_modes.outputs(DOUBLE)),patch.object(display_modes,'check') as run:
            with self.assertRaises(ValueError): display_modes.dispatch('primary',dict(output='missing'))
            run.assert_not_called()
            self.assertTrue(display_modes.dispatch('primary',dict(output='DP-2')))
            run.assert_called_once_with(['xrandr','--output','DP-2','--primary'])

    def test_density_and_zoom_fallback(self):
        for width,height,mmw,mmh in [(1920,1080,465,262),(2560,1440,597,336),(3840,2160,708,398),
                                  (5120,2880,598,336),(1080,1920,344,194),(3456,2234,345,223)]:
            screen=dict(width=width,height=height,mmWidth=mmw,mmHeight=mmh,rotated=width<height)
            self.assertEqual(display.automatic(screen,'none')[1],'physical-size')
            for scale in (1,1.25,1.33,1.5,1.75,2,2.66,4):
                fit=display.fit_scale(scale,width,height)
                self.assertGreaterEqual(width/fit,540)
                self.assertGreaterEqual(height/fit,360)
        self.assertEqual(display.fit_scale(2,5120,2880),2)
        self.assertEqual(display.fit_scale(2,800,600),800/540)
        self.assertEqual(display.fit_scale(2,5120,2880),2)

    def test_num_lock_before_login_and_session(self):
        hook=root/'usr/lib/os2121/numlock-on'
        self.assertTrue(os.access(hook,os.X_OK))
        self.assertIn('numlockx on',hook.read_text())
        self.assertIn('numlockx',(root/'DEBIAN/control').read_text())
        config=root/'usr/share/lightdm/lightdm.conf.d/60-os2121-numlock.conf'
        self.assertIn('greeter-setup-script=/usr/lib/os2121/numlock-on',config.read_text())
        session=(root/'usr/bin/os2121-session').read_text()
        self.assertLess(session.index('/usr/lib/os2121/numlock-on'),session.index('openbox --config-file'))
        subprocess.run([str(hook)],env={},check=True)
