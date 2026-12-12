"""Verify the per-user VMware profile without changing a real sound server."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'packages/platform/usr/lib/os2121'))
import playback


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {'XDG_CONFIG_HOME': str(self.root/'config')}))
        self.enterContext(patch.object(playback, 'RUNTIME', self.root/'runtime'))
        self.restart = self.enterContext(patch.object(playback, 'reload_policy'))
        self.inspect = self.enterContext(patch.object(playback, 'output', return_value=''))
        self.path = playback.location()

    def test_first_vmware_login_only(self):
        self.assertFalse(playback.configure('none'))
        self.assertFalse(self.path.exists())
        self.assertTrue(playback.configure('vmware'))
        self.assertEqual(self.path.read_bytes(), playback.BUFFERED)
        self.assertFalse(playback.configure('vmware'))
        self.restart.assert_called_once()
        self.assertTrue(playback.configure('kvm'))
        self.assertFalse(self.path.exists())

    def test_standard_persists(self):
        playback.configure('vmware')
        playback.configure('vmware', 'standard')
        self.assertFalse(playback.configure('vmware'))
        self.assertEqual(playback.details()['mode'], 'standard')
        self.assertEqual(self.restart.call_count, 2)
        self.assertTrue(playback.configure('vmware', 'buffered'))

    def test_custom_file_or_link_is_never_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b'# My audio policy')
        with self.assertRaises(ValueError):
            playback.configure('vmware')
        self.assertEqual(playback.details()['mode'], 'custom')
        other = self.path.with_suffix('.saved')
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(ValueError):
            playback.configure('vmware', 'standard')
        self.assertEqual(other.read_bytes(), b'# My audio policy')
        self.assertTrue(self.path.is_symlink())
        self.restart.assert_not_called()

    def test_failure_restores_previous_profile(self):
        playback.configure('vmware')
        self.restart.side_effect = [ValueError('reload failed'), None]
        with self.assertRaises(ValueError):
            playback.configure('vmware', 'standard')
        self.assertEqual(self.path.read_bytes(), playback.BUFFERED)
        self.assertEqual(self.restart.call_count, 3)

    def test_output_only(self):
        self.inspect.return_value = '''  * node.name = "alsa_output.pci-0000_00_01.0.analog-stereo"
    node.description = "Built-in Audio Analog Stereo"
    audio.rate = "48000"
    api.alsa.headroom = "3072"
'''
        playback.configure('vmware')
        self.assertEqual(playback.details(), dict(mode='buffered', name='Built-in Audio Analog Stereo',
                                                  rate='48000', headroom='3072', matched=True))
        self.inspect.assert_called_once_with(['wpctl', 'inspect', '@DEFAULT_AUDIO_SINK@'])
        for name in ('alsa_input.pci-1.analog-stereo', 'alsa_output.usb-1.analog-stereo',
                     'alsa_output.pci-1.hdmi-stereo', 'bluez_output.1'):
            self.inspect.return_value = f'node.name = "{name}"'
            self.assertFalse(playback.details()['matched'])

    def test_cannot_request_arbitrary_values(self):
        for mode in ('alsa', 1, {}, 'buffered\nextra'):
            with self.assertRaises(ValueError):
                playback.configure('vmware', mode)
        with self.assertRaises(ValueError):
            playback.configure('none', 'buffered')
        self.restart.assert_not_called()
