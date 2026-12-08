"""Exercise the manual System Updates results without starting a graphical session."""
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "packages/updates/usr/bin/os2121-updates"
toolkit = SimpleNamespace(Gtk=SimpleNamespace(Window=object), Gdk=None,
                          GLib=SimpleNamespace(SOURCE_REMOVE=False))
with patch.dict(sys.modules, {"gi": Mock(), "gi.repository": toolkit}):
    Updates = runpy.run_path(str(path), run_name="os2121_gui_tests")["Updates"]


class UpdateWindowTests(unittest.TestCase):
    def setUp(self):
        self.window = Updates.__new__(Updates)
        for name in ("status", "detail", "release", "progress", "check", "apply",
                     "auto_button", "refresh_automatic"):
            setattr(self.window, name, Mock())
        self.window.token = "previous-plan"

    def result(self, items, latest=False):
        return {"installed_release": "0.1.9-1", "published": "0.1.9-1", "packages": items,
                "restart": False, "release_verified": latest, "upgrade_verified": True,
                "release_state": "latest" if latest else "newer-signed", "plan": "reviewed-plan"}

    def test_verified_equal_is_current(self):
        self.window.finish("check", self.result([], latest=True), None)
        self.assertIn("matches the stable release", self.window.status.set_text.call_args.args[0])
        self.assertIsNone(self.window.token)

    def test_newer_signed_desktop_or_component_enables_reviewed_install(self):
        for name in ("os2121-desktop:arm64", "os2121-shell"):
            with self.subTest(name=name):
                items = [{"name": name, "installed": "0.1.9-1", "candidate": "0.1.10-1"}]
                result = self.result(items)
                if name.startswith("os2121-desktop"):
                    result["published"] = "0.1.10-1"
                self.window.finish("check", result, None)
                self.assertEqual(self.window.token, "reviewed-plan")
                self.window.apply.set_sensitive.assert_called_with(True)
                self.assertIn("Signed catalog", self.window.release.set_text.call_args.args[0])
                self.assertIn("later releases", self.window.status.set_text.call_args.args[0])

    def test_incomplete_latest_check_never_calls_equal_current_or_installs_unrelated_update(self):
        unrelated = [{"name": "apt", "installed": "1", "candidate": "2"}]
        for items in ([], unrelated):
            with self.subTest(items=items):
                self.window.finish("check", self.result(items), None)
                self.assertIsNone(self.window.token)
                self.window.apply.set_sensitive.assert_called_with(False)
                self.assertIn("Check for updates again", self.window.status.set_text.call_args.args[0])

    def test_matching_mirror_shows_signed_date_and_allows_system_updates_only(self):
        system = {"name": "apt:arm64", "installed": "1", "candidate": "2"}
        magnesium = {"name": "os2121-shell", "installed": "1", "candidate": "2"}
        reason = "The live release server could not be reached."
        for items, install, phrase in (([], False, "Signed mirror checked"),
                                       ([system], True, "1 system package update available"),
                                       ([system, magnesium], False, "Check for updates again")):
            with self.subTest(items=items):
                result = self.result(items)
                result.update(release_state="mirror-match", upgrade_verified=False,
                              catalog_date=1767225600, verification_detail=reason)
                self.window.finish("check", result, None)
                self.assertIn("01 Jan 2026, 00:00 UTC", self.window.release.set_text.call_args.args[0])
                self.assertIn(phrase, self.window.status.set_text.call_args.args[0])
                self.assertNotIn("matches the stable release", self.window.status.set_text.call_args.args[0])
                self.assertIn(reason, self.window.detail.get_buffer().set_text.call_args.args[0])
                self.window.apply.set_sensitive.assert_called_with(install)
                self.window.check.set_sensitive.assert_called_with(True)

    def test_failed_check_keeps_reason_and_retry_in_same_window(self):
        error = "No signed Magnesium mirror could be reached."
        with patch.dict(Updates.finish.__globals__, installed_release=lambda: "0.1.9-1"):
            self.window.finish("check", None, error)
        self.window.detail.get_buffer().set_text.assert_called_with(error)
        self.window.check.set_sensitive.assert_called_with(True)
        self.window.apply.set_sensitive.assert_called_with(False)
        self.assertNotIn("matches the stable release", self.window.status.set_text.call_args.args[0])

    def test_install_result_uses_new_proof(self):
        result = self.result([])
        result.update(installed=2, session=True, published="0.1.10-1")
        with patch.dict(Updates.finish.__globals__, installed_release=lambda: "0.1.10-1"):
            self.window.finish("apply", result, None)
        self.assertIn("Latest stable release   Could not verify", self.window.release.set_text.call_args.args[0])
        self.assertIn("Installed 2", self.window.status.set_text.call_args.args[0])
        self.assertIn("Check again", self.window.status.set_text.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
