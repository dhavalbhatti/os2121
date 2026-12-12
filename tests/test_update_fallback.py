"""Exercise the updater's public check, apply and automatic operations without networking."""
from contextlib import contextmanager, ExitStack
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "packages/updates/usr/lib/os2121/apt-update"
loader = importlib.machinery.SourceFileLoader("fallback_helper", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
helper = importlib.util.module_from_spec(spec)
loader.exec_module(helper)

DESKTOP = "os2121-desktop"


def feed_url(feed):
    arg = next(part for part in feed if part.startswith("Dir::Etc::sourcelist="))
    for line in Path(arg.split("=", 1)[1]).read_text().splitlines():
        if line.startswith("URIs:"):
            return line.split()[1]
    raise ValueError("Missing test source URI")


class FallbackTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        # Exercise the combined archive recovery path independently of split sources.
        stack.enter_context(patch.object(helper, "verified", helper.legacy_verified))
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        sources = tmp / "sources"
        sources.mkdir()
        self.state = tmp / "state"
        self.state.mkdir()
        self.installed = dict.fromkeys(helper.COMPONENTS, "1")
        self.versions = {**self.installed, DESKTOP: "2"}
        self.date = time.time() - 60
        self.digest = "a" * 64
        self.hold = ""
        self.additional_plan = []
        self.staged = []
        self.commits = []
        self.progress = Mock()
        stack.enter_context(patch.object(helper, "SOURCE_PARTS", sources))
        stack.enter_context(patch.object(helper, "STATE", self.state))
        stack.enter_context(patch.object(helper, "current_versions", side_effect=lambda: self.installed.copy()))
        self.resolve = stack.enter_context(patch.object(helper, "resolve", side_effect=RuntimeError("Unreachable")))
        self.indexes = stack.enter_context(patch.object(helper, "authoritative_indexes",
                                                      side_effect=lambda *args: (self.versions.copy(), self.digest, self.date)))
        stack.enter_context(patch.object(helper, "run", side_effect=self.run_apt))
        stack.enter_context(patch.object(helper, "archives_from", self.archives))

    @contextmanager
    def archives(self, feed, targets, progress):
        self.staged.append(targets.copy())
        yield [f"/stage/{name}_{version}_all.deb" for name, version in targets.items()]

    def run_apt(self, args, **kwargs):
        if "showhold" in args:
            return self.hold
        if "--simulate" in args:
            rows = self.additional_plan.copy()
            if any(arg == f"{DESKTOP}=2" or arg.endswith(f"/{DESKTOP}_2_all.deb") for arg in args):
                rows.append(f"Inst {DESKTOP} [1] (2 OS2121:stable [all])")
            return "\n".join(rows)
        if "-y" in args:
            self.commits.append(args)
            self.installed[DESKTOP] = "2"
        return ""

    def check(self):
        return helper.action(["check"], self.progress)

    def test_newer_signed_release_can_be_reviewed_and_applied(self):
        check = self.check()
        self.assertEqual(check["release_state"], "newer-signed")
        self.assertFalse(check["release_verified"])
        self.assertEqual(check["packages"], [{"name": DESKTOP, "installed": "1", "candidate": "2"}])
        self.assertFalse(self.commits)
        helper.action(["apply", check["plan"]], self.progress)
        self.assertEqual(self.staged, [{DESKTOP: "2"}])
        self.assertEqual(len(self.commits), 1)
        self.assertIn(f"/stage/{DESKTOP}_2_all.deb", self.commits[0])

    def test_older_or_expired_mirrors_are_refused(self):
        for version, age_days in (("0", 1), ("2", 100)):
            with self.subTest(version=version, age=age_days):
                self.versions[DESKTOP] = version
                self.date = time.time() - age_days * 86400
                with self.assertRaises(RuntimeError):
                    self.check()
        self.assertFalse(self.commits)

    def test_search_continues_past_equal_mirror_to_newer_signed_release(self):
        def signed_index(feed, expected):
            if feed_url(feed) == helper.CDN + "main/apt":
                return self.installed.copy(), "0" * 64, self.date - 1
            return self.versions.copy(), self.digest, self.date

        self.indexes.side_effect = signed_index
        check = self.check()
        self.assertGreaterEqual(self.indexes.call_count, 2)
        self.assertEqual(check["release_state"], "newer-signed")
        self.assertEqual(check["packages"][0]["candidate"], "2")

    def test_selects_newest_coherent_signed_fallback_before_offering_install(self):
        self.installed[DESKTOP] = "0.1.9-1"
        first = ({**self.installed, DESKTOP: "0.1.10-1"}, "a" * 64, self.date - 60)
        newest = ({**self.installed, DESKTOP: "0.1.11-1"}, "b" * 64, self.date)
        seen = []

        def signed_index(feed, expected):
            url = feed_url(feed)
            seen.append(url)
            result = newest if url == helper.RAW + "refs/heads/main/apt" else first
            if expected and expected != result[1]:
                raise RuntimeError("Selected mirror changed")
            return result

        self.indexes.side_effect = signed_index
        with helper.verified(self.progress) as (_, feed, _, targets, record, _):
            self.assertEqual(targets, {DESKTOP: "0.1.11-1"})
            self.assertEqual(record["sha256"], newest[1])
            self.assertEqual(record["release_state"], "newer-signed")
            self.assertEqual(signed_index(feed, record["sha256"]), newest)
        self.assertGreater(len(set(seen)), 1)

    def test_equal_mirrors_report_what_matched_and_keep_debian_updates_reviewable(self):
        self.versions = self.installed.copy()
        self.additional_plan = ["Inst bash [5.2-1] (5.2-2 Debian:stable [arm64])"]
        check = self.check()
        self.assertGreater(self.indexes.call_count, 1)
        self.assertEqual(check["release_state"], "mirror-match")
        self.assertFalse(check["release_verified"])
        self.assertFalse(check["upgrade_verified"])
        self.assertEqual(check["installed_release"], check["published"])
        self.assertTrue(check["catalog_date"])
        self.assertTrue(check["verification_detail"])
        self.assertEqual([item["name"] for item in check["packages"]], ["bash"])
        self.assertFalse(self.commits)

    def test_equal_mirror_preserves_previous_authoritative_record(self):
        self.versions = self.installed.copy()
        verified = {"date": self.date, "versions": self.versions.copy(), "sha256": self.digest,
                    "commit": "e" * 40, "release_verified": True}
        history = self.state / helper.STATE_FILE
        history.write_text(json.dumps(verified))
        self.assertEqual(self.check()["release_state"], "mirror-match")
        self.assertEqual(json.loads(history.read_text()), verified)

    def test_equal_mirror_cannot_authorize_unsourced_os_upgrade(self):
        self.versions = self.installed.copy()
        self.additional_plan = ["Inst os2121-shell [1] (3 Unexpected:stable [all])"]
        with self.assertRaises(RuntimeError):
            self.check()
        self.assertFalse(self.commits)

    def test_rechecks_conflicting_origins_before_offering_latest(self):
        commit = "f" * 40
        self.resolve.side_effect = [(commit, "b" * 64), (commit, self.digest)]
        check = self.check()
        self.assertEqual(self.resolve.call_count, 2)
        self.assertTrue(check["release_verified"])
        self.assertEqual(check["release_state"], "latest")
        self.assertEqual(check["commit"], commit)

    def test_persistently_conflicting_origins_cannot_attest_latest(self):
        witnesses = ("f" * 40, "b" * 64)
        self.resolve.side_effect = [witnesses, witnesses]
        check = self.check()
        self.assertEqual(self.resolve.call_count, 2)
        self.assertFalse(check["release_verified"])
        self.assertEqual(check["release_state"], "newer-signed")
        self.assertTrue(check["verification_detail"])

    def test_known_origin_digest_disagreement_rejects_an_otherwise_newer_candidate(self):
        self.resolve.side_effect = None
        self.resolve.return_value = ("", "b" * 64)
        with self.assertRaises(RuntimeError):
            self.check()
        self.assertFalse(self.commits)

    def test_held_package_stops_manual_and_automatic_install(self):
        self.hold = DESKTOP + "\n"
        with self.assertRaisesRegex(RuntimeError, "held"):
            self.check()
        with self.assertRaisesRegex(RuntimeError, "held"):
            helper.automatic(self.progress)
        self.assertFalse(self.staged)
        self.assertFalse(self.commits)

    def test_apply_rechecks_exact_signed_bytes_even_when_versions_match(self):
        check = self.check()
        self.digest = "b" * 64
        with self.assertRaises(RuntimeError):
            helper.action(["apply", check["plan"]], self.progress)
        self.assertFalse(self.staged)
        self.assertFalse(self.commits)

    def test_signed_index_rollback_after_check_prevents_apply(self):
        check = self.check()
        self.date -= 3600
        with self.assertRaises(RuntimeError):
            helper.action(["apply", check["plan"]], self.progress)
        self.assertFalse(self.commits)

    def test_background_can_install_newer_but_cannot_claim_latest(self):
        helper.automatic(self.progress)
        record = json.loads((self.state / "automatic.json").read_text())
        self.assertEqual(record["last_success"], record["checked"])
        self.assertGreater(record["checked"], 0)
        self.assertEqual(record["installed"], 1)
        self.assertFalse(record["release_verified"])
        self.assertEqual(self.staged, [{DESKTOP: "2"}])
        self.assertEqual(len(self.commits), 1)
        self.resolve.reset_mock()
        with patch("time.time", return_value=record["checked"] + 3600):
            helper.automatic(self.progress)
        self.resolve.assert_called()
        self.assertEqual(len(self.commits), 1)


if __name__ == "__main__":
    unittest.main()
