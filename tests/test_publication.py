"""Exercise release promotion with an in-memory object store and no credentials."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, call, patch

publisher=runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/publish-r2"))
publish=publisher["publish"]


class Bucket:
    class exceptions:
        class NoSuchKey(Exception):
            pass

    def __init__(self):
        self.blobs={}
        self.fail=None

    def get_object(self,Bucket,Key):
        if Key not in self.blobs:
            raise self.exceptions.NoSuchKey()
        content=self.blobs[Key]
        return {"Body":BytesIO(content),"ETag":sha256(content).hexdigest()}

    def put_object(self,Bucket,Key,Body,IfNoneMatch=None,IfMatch=None,**kwargs):
        if self.fail==Key:
            raise OSError("interrupted upload")
        if Key in self.blobs:
            if IfMatch!=sha256(self.blobs[Key]).hexdigest():
                raise RuntimeError("concurrent publisher")
        elif IfNoneMatch!="*":
            raise RuntimeError("missing conditional write")
        self.blobs[Key]=Body


def release(version,day):
    return json.dumps({"info":{"version":version,"issued":dict.fromkeys(["apt","agents","apps"],day)}}).encode()


class Publication(unittest.TestCase):
    def test_checks_both_public_hosts_and_reports_either_failure(self):
        verify = publisher["verify_public"]
        for errors in ([OSError("offline"), None], [None, ValueError("stale")], [None, None]):
            with self.subTest(errors=errors):
                probe = Mock(side_effect=errors)
                with patch.dict(verify.__globals__, probe=probe), patch("builtins.print"):
                    if any(errors):
                        with self.assertRaisesRegex(ValueError, "Public checks incomplete"):
                            verify({}, b"signed")
                    else:
                        verify({}, b"signed")
                self.assertEqual(probe.call_args_list, [
                    call({}, b"signed", "https://os2121-updates.pages.dev/"),
                    call({}, b"signed", "https://updates.os2121.com/"),
                ])

    def test_pages_only_check_cannot_publish(self):
        main = publisher["main"]
        with patch("sys.argv", ["publish-r2", "--verify-pages", "--publish"]), patch("sys.stderr"):
            with self.assertRaises(SystemExit) as stop:
                main()
        self.assertEqual(stop.exception.code, 2)

    def test_does_not_promote_a_partial_release_or_overwrite_debs(self):
        b=Bucket()
        old,new=release("1",1),release("2",2)
        publish({"old.deb":b"old"},old,b)
        b.fail="new.deb"
        with self.assertRaises(OSError):
            publish({"new.deb":b"new"},new,b)
        self.assertEqual(b.blobs["live.json"],old)
        with self.assertRaises(ValueError):
            publish({"old.deb":b"changed"},new,b)
        self.assertEqual(b.blobs["old.deb"],b"old")
        self.assertEqual(b.blobs["live.json"],old)
        b.fail=None
        publish({"new.deb":b"new"},new,b)
        self.assertEqual(b.blobs["live.json"],new)
        self.assertEqual(b.blobs["old.deb"],b"old")
        publish({"new.deb":b"new"},new,b)
        for bad in [release("3",1),release("1",3)]:
            with self.assertRaises(ValueError):
                publish({},bad,b)
        self.assertEqual(b.blobs["live.json"],new)
