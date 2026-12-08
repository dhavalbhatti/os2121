"""Run with python3 -B tests/test_release_origin.py from the repository root."""
from email.utils import formatdate
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/updates/usr/lib/os2121"))
import release_origin


HEAD = "a" * 40
NOW = 1_800_000_000
RAW = b"fixture InRelease bytes, subsequently authenticated by APT\n"


def git_refs(head):
    def packet(data):
        return f"{len(data) + 4:04x}".encode() + data

    return (packet(b"# service=git-upload-pack\n") + b"0000"
            + packet(f"{head} HEAD\0multi_ack\n".encode())
            + packet(f"{head} refs/heads/main\n".encode()) + b"0000")


class Reply(io.BytesIO):
    status = 200

    def __init__(self, url, body, age=0, timestamp=NOW):
        super().__init__(body)
        self.url = url
        self.headers = {"Age": str(age), "Date": formatdate(timestamp, usegmt=True)}

    def geturl(self):
        return self.url


class ReleaseOriginTests(unittest.TestCase):
    def resolve(self, rest=HEAD, git=HEAD, raw=RAW, cdn=None):
        def respond(request, timeout):
            url = urlsplit(request.full_url)
            self.assertIn("check", parse_qs(url.query))
            if url.hostname == "api.github.com" and rest is not None:
                body = json.dumps({"ref": "refs/heads/main", "object": {"type": "commit", "sha": rest}}).encode()
            elif url.hostname == "github.com" and git is not None:
                body = git_refs(git)
            elif url.hostname == "raw.githubusercontent.com" and raw is not None:
                body = raw
            elif url.hostname == "cdn.jsdelivr.net" and cdn is not None:
                body = cdn
            else:
                raise OSError("Origin unavailable")
            return Reply(request.full_url, body)

        with patch.object(release_origin, "urlopen", side_effect=respond), patch("time.time", return_value=NOW):
            return release_origin.resolve()

    def test_agreeing_git_refs_and_matching_raw_fingerprint(self):
        self.assertEqual(self.resolve(), (HEAD, hashlib.sha256(RAW).hexdigest()))

    def test_conflicting_git_refs_do_not_fall_back_to_raw(self):
        with self.assertRaises(RuntimeError):
            self.resolve(git="b" * 40)

    def test_raw_fingerprint_when_git_origins_are_unavailable(self):
        self.assertEqual(self.resolve(rest=None, git=None), ("", hashlib.sha256(RAW).hexdigest()))

    def test_cdn_alone_cannot_confirm_the_latest_release(self):
        with self.assertRaises(RuntimeError):
            self.resolve(rest=None, git=None, raw=None, cdn=b"older InRelease")

    def test_stale_http_date_or_age_is_rejected(self):
        url = "https://raw.githubusercontent.com/example/release?check=one"
        for headers in ({"timestamp": NOW - 3600}, {"age": 900}):
            with self.subTest(headers=headers), patch("time.time", return_value=NOW), patch.object(
                    release_origin, "urlopen", return_value=Reply(url, RAW, **headers)):
                with self.assertRaises(ValueError):
                    release_origin.fresh_get(url, 65536)


if __name__ == "__main__":
    unittest.main()
