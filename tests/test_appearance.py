"""Magnesium's browser and toolkit themes share the desktop finish."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT / 'packages/platform'
DESKTOP = ROOT / 'packages/shell/usr/share/os2121/shell/materials.css'
sys.path[:0] = [str(PLATFORM / 'usr/lib/os2121'), str(ROOT / 'tools')]
import common
import display
from native_themes import install_finishes


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        install_finishes(self.root, DESKTOP)
        self.themes = self.root / 'usr/share/themes'

    def test_finish_palette(self):
        self.assertEqual({p.name for p in self.themes.iterdir()},
                         {'Magnesium-' + f for f in common.FINISHES})
        for name in common.FINISHES:
            theme = self.themes / ('Magnesium-' + name)
            body = DESKTOP.read_text().split(f':root[data-finish="{name}"] {{')[1].split('}')[0]
            colors = dict(re.findall(r'--([a-z0-9-]+):\s*(#[0-9a-f]+);', body))
            scheme = 'light' if name in ('snow', 'magnesium-matte') else 'dark'
            self.assertEqual((theme / 'color-scheme').read_text().strip(), scheme)
            for toolkit in ['gtk-3.0', 'gtk-4.0']:
                directory = theme / toolkit
                css = (directory / 'gtk.css').read_text()
                self.assertEqual(css, (directory / 'gtk-dark.css').read_text())
                self.assertEqual('-dark.css' in css, scheme == 'dark')
                for node in ['window.background.chromium', 'headerbar.chromium.titlebar',
                             'textview.chromium.view', 'entry.chromium', 'menubar.chromium']:
                    self.assertIn(node, css)
                for key, token in [('theme_bg_color', 'surface'), ('mg_panel', 'surface-2'),
                                   ('theme_base_color', 'field'), ('theme_text_color', 'text'),
                                   ('theme_selected_bg_color', 'accent')]:
                    self.assertIn(f'@define-color {key} {colors[token]};', css)
            menu = (theme / 'openbox-3/themerc').read_text()
            self.assertIn('menu.items.active.bg.color: ' + colors['accent'], menu)
            self.assertIn('osd.bg.color: ' + colors['surface'], menu)
            self.assertIn('--surface: ' + colors['surface'], (theme / 'preview.css').read_text())
            self.assertIn('VT100.background: ' + colors['field'], (theme / 'Xresources').read_text())

    def test_login_changes_and_idle_refresh(self):
        runtime = self.root / 'run'
        self.enterContext(patch.object(common, 'DATA', self.root / 'data'))
        self.enterContext(patch.multiple(display, RUNTIME=runtime, THEMES=self.themes,
            OPENBOX=PLATFORM / 'usr/share/os2121/platform/openbox.xml'))
        self.enterContext(patch.object(display, 'display_info', return_value={
            'resolvedScale': 2, 'pixelHeight': 2880, 'pixelWidth': 5120, 'height': 1440}))
        publish = self.enterContext(patch.object(display, 'publish_appearance'))
        reconfigure = self.enterContext(patch.object(display, 'output'))
        xrdb = self.enterContext(patch.object(display.subprocess, 'run'))
        db = common.database()
        self.addCleanup(db.close)
        for i, name in enumerate([*common.FINISHES, '../unknown']):
            with db:
                db.execute("INSERT OR REPLACE INTO settings VALUES ('finish',?)", (json.dumps(name),))
            theme = 'Magnesium-' + (name if name in common.FINISHES else 'magnesium')
            display.configure(refresh=i > 0)
            xs = (runtime / 'xsettings.conf').read_text()
            self.assertIn(f'Net/ThemeName "{theme}"', xs)
            self.assertIn('Gdk/WindowScalingFactor 2', xs)
            ob = ElementTree.parse(runtime / 'rc.xml')
            self.assertEqual(ob.findtext('{*}theme/{*}name'), theme)
            for rail in ('top','bottom'):
                self.assertEqual(ob.findtext('{*}margins/{*}'+rail),'252')
            publish.assert_called_with(theme, startup=i == 0)
            self.assertIn('XTerm*VT100.foreground:', xrdb.call_args.kwargs['input'])
            display.configure()
            self.assertEqual(reconfigure.call_count, i)
            self.assertEqual(publish.call_count, i + 1)
            self.assertEqual(xrdb.call_count, i + 1)

    def test_browser_launch_scoping(self):
        appearance = PLATFORM / 'etc/chromium.d/os2121-appearance'
        tab = ROOT / 'packages/agents/etc/chromium.d/os2121-tab'
        def launch(*args, desktop='magnesium'):
            script = f'. "{appearance}"\n. "{tab}"\nprintf "%s\\n%s" "$XDG_CURRENT_DESKTOP" "$CHROMIUM_FLAGS"'
            return subprocess.check_output(['/bin/sh','-eu','-c',script,'chromium',*args],
                env={'XDG_SESSION_DESKTOP':desktop,'XDG_CURRENT_DESKTOP':'OS2121',
                     'CHROMIUM_FLAGS':'--existing'},text=True)
        self.assertEqual(launch(desktop='other'), 'OS2121\n--existing')
        self.assertIn('OS2121:XFCE\n--existing --gtk-version=3 --load-extension=', launch('--new-window'))
        for arg in ['--user-data-dir=/some path', '--guest', '--incognito']:
            self.assertEqual(launch(arg), 'OS2121:XFCE\n--existing --gtk-version=3')
        self.assertNotIn('--gtk-version=3', launch('--gtk-version=4'))
