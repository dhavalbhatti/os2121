"""Guest GPU selection and recovery behavior without a display server."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packages/platform/usr/lib/os2121'))
import rendering

class RenderingTests(unittest.TestCase):
    def test_vmware_accelerated(self):
        report='direct rendering: Yes\nOpenGL renderer string: SVGA3D; build: RELEASE; LLVM'
        self.assertEqual(rendering.renderer_report(report)[0],'hardware')
        self.assertEqual(rendering.renderer_report('Accelerated: no\n'+report)[0],'software')

    def test_indirect_or_software(self):
        self.assertEqual(rendering.renderer_report('direct rendering: No\nAccelerated: yes')[0],'unknown')
        for name in ['llvmpipe','softpipe','lavapipe','SwiftShader','swrast']:
            kind,_=rendering.renderer_report('Accelerated: yes\nOpenGL renderer string: '+name)
            self.assertEqual(kind,'software',name)

    def test_software_retry_overrides_hardware(self):
        with patch.dict(os.environ,OS2121_OPENGL='hardware:SVGA3D',OS2121_SHELL_RENDERER=''):
            self.assertEqual(rendering.graphics_details()['shellRendering'],'accelerated')
            os.environ['OS2121_SHELL_RENDERER']='software'
            self.assertEqual(rendering.graphics_details()['shellRendering'],'software')

    def test_unverified_renderer_is_automatic(self):
        with patch.dict(os.environ,OS2121_OPENGL='unknown:',OS2121_SHELL_RENDERER=''):
            self.assertEqual(rendering.shell_policy(),'automatic')
