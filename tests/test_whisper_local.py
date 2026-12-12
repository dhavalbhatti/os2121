"""Local recognition and model provisioning, without real audio devices or a network."""
from pathlib import Path
import hashlib
import io
import sys
import threading
import tempfile
import os
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packages/platform/usr/lib/os2121'))
import whisper_local as w
import voice

class LocalSpeech(unittest.TestCase):
    def setUp(self):
        self.temp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.payload=b'checked model'
        self.decoder=self.temp/'recognizer'
        self.decoder.write_text('#!/bin/sh\ncat >/dev/null\nsleep 0.3\necho "hello $2"\n')
        self.decoder.chmod(0o700)
        self.enterContext(patch.multiple(w,CACHE=self.temp/'cache',RUNTIME=self.temp,
            STATUS=self.temp/'status',SIZE=len(self.payload),DIGEST=hashlib.sha256(self.payload).hexdigest(),
            engine=lambda:self.decoder))
        self.enterContext(patch.object(w.os,'umask'))
        self.mock_download=self.enterContext(patch.object(w.urllib.request,'urlopen'))

    def response(self,data):
        f=io.BytesIO(data)
        f.geturl=lambda:'https://test.invalid/model'
        return f

    def test_pinned_model_retry_and_cache(self):
        self.mock_download.side_effect=[OSError(),self.response(self.payload)]
        w.prepare()
        self.assertEqual(w.status()['state'],'ready')
        self.assertEqual(w.status()['percent'],100)
        w.prepare()
        self.assertEqual(self.mock_download.call_count,2)
        self.assertEqual(w.recognize(b'\0'*150000,'hi',threading.Event()),'hello hi')
        (w.CACHE/w.MODEL).write_bytes(b'x'*w.SIZE)
        with self.assertRaises(ValueError):w.recognize(b'','gu',threading.Event())
        self.assertEqual(w.status()['state'],'missing')

    def test_wrong_digest_and_truncated_download(self):
        self.mock_download.side_effect=[self.response(b'x'*w.SIZE),self.response(b'x')]
        w.prepare()
        self.assertEqual(w.status()['state'],'missing')
        self.assertFalse((w.CACHE/w.MODEL).exists())
        self.assertFalse(list(w.CACHE.glob('*.part')))

    def test_cancellation_and_bad_language(self):
        self.mock_download.return_value=self.response(self.payload)
        w.prepare()
        e=threading.Event()
        e.set()
        self.assertEqual(w.recognize(b'\0'*12000,'gu',e),'')
        with self.assertRaises(ValueError):w.recognize(b'', '--version', e)

    def test_voice_uses_worker_and_protects_locked_desktop(self):
        rec=voice.Recording('mock','ask','auto')
        with patch.object(rec,'capture',return_value=bytearray(19000)),patch.object(w,'recognize',return_value='hello') as worker:
            rec.work()
            worker.assert_called_once_with(bytearray(19000),'auto',rec.cancel)
        self.assertEqual(rec.data['text'],'hello')
        with patch.object(voice,'active',rec),patch('screen_service.unlocked',return_value=False):
            self.assertEqual(voice.dispatch('status',{'id':rec.id})['text'],'')
            self.assertEqual(rec.data['state'],'cancelled')
            with self.assertRaises(ValueError):voice.start('review','gu')
