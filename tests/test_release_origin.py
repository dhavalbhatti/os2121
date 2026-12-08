"""Run with python3 -B tests/test_release_origin.py from the repository root."""
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/updates/usr/lib/os2121"))
import release_origin as origin

HEAD = "a" * 40
RAW = b"-----BEGIN PGP SIGNED MESSAGE-----\n\nfixture\n-----BEGIN PGP SIGNATURE-----\n"
HASH = hashlib.sha256(RAW).hexdigest()


def packet(data):
    return f"{len(data) + 4:04x}".encode() + data


class Reply(io.BytesIO):
    status = 200

    def __init__(self, url, body, **headers):
        super().__init__(body)
        self.url = url
        self.headers = headers

    def geturl(self):
        return self.url


class ReleaseOriginTests(unittest.TestCase):
    def resolve(self, rest=HEAD, git=HEAD, atom=HEAD, raw=RAW, headers=None):
        def respond(req, timeout):
            url = urlsplit(req.full_url)
            query = parse_qs(url.query)
            self.assertGreater(timeout, 0)
            if url.path.endswith("/info/refs"):
                self.assertEqual(query, {"service": ["git-upload-pack"]})
                self.assertEqual(req.get_header("Git-protocol"), "version=2")
                if git is None:
                    raise OSError("unreachable")
                body = packet(b"version 2\n") + packet(b"agent=git/test\n") + packet(b"ls-refs=unborn\n") + b"0000"
                # Cached capabilities alone say nothing about the branch head.
                return Reply(req.full_url, body, Age="500")
            if url.path.endswith("/git-upload-pack"):
                self.assertEqual(query, {})
                self.assertEqual(req.get_method(), "POST")
                lines = list(origin.packet_lines(req.data))
                self.assertIn(b"command=ls-refs", lines)
                self.assertIn(b"ref-prefix refs/heads/main", lines)
                self.assertTrue(any(line.startswith(b"agent=os2121/") for line in lines))
                body = packet(f"{git} refs/heads/main\n".encode()) + b"0000"
            else:
                self.assertRegex(query["check"][0], r"^[0-9a-f]{32}$")
                if url.hostname == "api.github.com" and rest is not None:
                    body = json.dumps({"ref": "refs/heads/main", "object": {"type": "commit", "sha": rest}}).encode()
                elif url.hostname == "github.com" and url.path.endswith("/commits/main.atom") and atom is not None:
                    body = (f'<feed xmlns="http://www.w3.org/2005/Atom"><id>tag:github.com,2008:/{origin.REPO}/commits/main</id>'
                            f'<entry><id>tag:github.com,2008:Grit::Commit/{atom}</id><link rel="alternate" '
                            f'href="{origin.GITHUB}/commit/{atom}"/></entry></feed>').encode()
                elif url.hostname == "raw.githubusercontent.com" and raw is not None:
                    body = raw
                else:
                    raise OSError("unreachable")
            return Reply(req.full_url, body, **(headers or {}))

        with patch.object(origin, "urlopen", side_effect=respond):
            return origin.resolve()

    def test_agreeing_refs_and_raw_fingerprint_with_skewed_guest_clock(self):
        with patch("time.time", return_value=0):
            self.assertEqual(self.resolve(headers={"Date": "Tue, 08 Dec 2026 15:15:27 GMT", "X-Cache": "MISS"}),
                             (HEAD, HASH))

    def test_git_alone_uses_canonical_advertisement_and_fresh_post(self):
        self.assertEqual(self.resolve(rest=None, atom=None, raw=None), (HEAD, ""))

    def test_public_website_feed_works_without_api_git_or_raw(self):
        self.assertEqual(self.resolve(rest=None, git=None, raw=None), (HEAD, ""))

    def test_raw_fingerprint_when_refs_unavailable(self):
        self.assertEqual(self.resolve(rest=None, git=None, atom=None), ("", HASH))

    def test_conflicting_refs_never_fall_back_to_raw(self):
        with self.assertRaisesRegex(RuntimeError, "disagree"):
            self.resolve(git="b" * 40)

    def test_downgraded_conflicting_witnesses_do_not_confirm_current(self):
        with (patch.object(origin, "rest_head", side_effect=[HEAD, OSError()]),
              patch.object(origin, "git_head", side_effect=["b" * 40, OSError()]),
              patch.object(origin, "atom_head", side_effect=OSError()),
              patch.object(origin, "raw_release", return_value=HASH)):
            with self.assertRaisesRegex(RuntimeError, "disagree"):
                origin.resolve()

    def test_transient_failures_retry_with_a_new_nonce(self):
        with (patch.object(origin, "rest_head", side_effect=[OSError(), HEAD]) as rest,
              patch.object(origin, "git_head", side_effect=OSError()),
              patch.object(origin, "atom_head", side_effect=OSError()),
              patch.object(origin, "raw_release", side_effect=OSError())):
            self.assertEqual(origin.resolve(), (HEAD, ""))
            self.assertNotEqual(rest.call_args_list[0].args[0], rest.call_args_list[1].args[0])

    def test_cached_and_malformed_sources_cannot_confirm_current(self):
        for headers in ({"Age": "42"}, {"Age": "0", "X-Cache": "MISS, HIT"}, {"CF-Cache-Status": "HIT"}):
            with self.subTest(headers=headers), self.assertRaisesRegex(RuntimeError, "could not be verified"):
                self.resolve(headers=headers)
        with self.assertRaisesRegex(RuntimeError, "could not be verified"):
            self.resolve(rest=None, git=None, atom=None, raw=b"<html>Captive portal</html>")

    def test_redirect_and_broken_git_packets_rejected(self):
        with patch.object(origin, "urlopen", return_value=Reply("https://other.invalid", RAW)):
            with self.assertRaises(ValueError):
                origin.request("https://github.com/example", 65536, time.monotonic() + 1)
        for value in (b"0030short", b"000", b"0003", b"zzzz"):
            with self.assertRaises(ValueError):
                list(origin.packet_lines(value))


if __name__ == "__main__":
    unittest.main()
