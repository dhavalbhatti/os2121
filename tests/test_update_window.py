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
                     "auto_button", "refresh_automatic", "number", "heading", "stage", "list_title", "scroller"):
            setattr(self.window, name, Mock())
        self.window.token = "previous-plan"
        self.window.percent = None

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
                self.assertIn(reason, str(self.window.detail.get_buffer().method_calls))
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

    def test_signed_split_sources_show_readable_updates_and_keep_versions(self):
        items = [{"name": "apt:arm64", "installed": "1", "candidate": "2"},
                 {"name": "os2121-updates", "installed": "0.3.3-1", "candidate": "0.4.8-1"}]
        result = self.result(items)
        result.update(channels=["Apps & desktop · signed"], verification_detail="Checked")
        self.window.finish("check", result, None)
        self.window.heading.set_text.assert_called_with("Updates available")
        self.window.stage.set_text.assert_called_with("CHECK COMPLETE")
        self.window.progress.set_fraction.assert_called_with(1.0)
        self.window.list_title.set_text.assert_called_with("AVAILABLE UPDATES  /  2")
        writes = self.window.detail.get_buffer().insert_with_tags_by_name.call_args_list
        self.assertEqual([c.args[1] for c in writes[:4]],
                         ["System Updates\n", "0.3.3-1  →  0.4.8-1\n", "apt:arm64\n", "1  →  2\n"])
        self.assertEqual(writes[-1].args[1], "Checked")

    def test_incomplete_check_never_reports_success(self):
        for missing in (True, False):
            result = self.result([])
            result.update(channels=["Debian · signed index checked"], partial=missing,
                          upgrade_verified=False, release_state="mirror-match")
            if not missing:
                result.update(published="0.2.0-1")
            self.window.finish("check", result, None)
            self.window.apply.set_sensitive.assert_called_with(False)
            self.assertIsNone(self.window.percent)
            self.assertNotEqual("Up to date", self.window.heading.set_text.call_args.args[0])

    def test_install_success_and_cancellation(self):
        result = self.result([])
        result.update(installed=2, session=True, restart=True, channels=["Apps & desktop · signed"])
        with patch.dict(Updates.finish.__globals__, installed_release=lambda: "0.1.9-1"):
            self.window.finish("apply", result, None)
            self.assertIn("applied successfully", self.window.status.set_text.call_args.args[0])
            self.assertIn("Restart", self.window.status.set_text.call_args.args[0])
            self.assertEqual(100, self.window.percent)
            self.window.finish("apply", None, "Cancelled")
            self.window.heading.set_text.assert_called_with("Install incomplete")
            self.window.detail.get_buffer().set_text.assert_called_with("Cancelled")
            self.assertIsNone(self.window.percent)
            self.assertIsNone(self.window.token)
            self.window.apply.set_sensitive.assert_called_with(False)

    def test_progress_coalesces_repeated_samples_and_reserves_100_for_finish(self):
        self.window.busy = True
        self.window.last_sample = None
        self.window.schedule_poll = Mock()
        record = dict(mode="apply", pid=10, stage="Installing packages", percent=67.1)
        with patch.dict(Updates.poll_progress.__globals__, live_progress=lambda: record):
            for _ in range(20):
                self.window.poll_progress()
            self.window.status.set_text.assert_called_once_with("Installing packages")
            self.window.progress.set_fraction.assert_called_once()
            self.assertAlmostEqual(self.window.percent, 67.1)
            record["percent"] = 67.7
            self.window.poll_progress()
            self.window.number.set_markup.assert_called_once()
            record["percent"] = 100
            self.window.poll_progress()
            self.assertEqual(self.window.percent, 99)
        self.window.detail.get_buffer.assert_not_called()

    def test_geometry_respects_logical_work_area(self):
        geometry = Updates.fit.__globals__["window_geometry"]
        for width, height, dpi in [(800, 495, 96), (1280, 690, 120), (1920, 960, 144),
                                    (2560, 1280, 96), (3440, 1300, 168)]:
            w, h, scale = geometry(width, height, dpi)
            self.assertLess(w, width)
            self.assertLess(h, height)
            self.assertLessEqual(scale, dpi/96)


class CheckAuthorizationTests(unittest.TestCase):
    def test_only_the_separate_check_executable_has_active_session_permission(self):
        from xml.etree import ElementTree
        policy = path.parents[1] / "share/polkit-1/actions/com.os2121.updates.policy"
        actions = ElementTree.parse(policy).findall("action")
        configured = {}
        for action in actions:
            self.assertEqual(action.findtext("defaults/allow_any"), "no")
            self.assertEqual(action.findtext("defaults/allow_inactive"), "no")
            program = action.find("annotate[@key='org.freedesktop.policykit.exec.path']").text
            configured[program] = action.findtext("defaults/allow_active")
        self.assertEqual(configured, {"/usr/lib/os2121/check-updates": "yes",
                                      "/usr/lib/os2121/apt-update": "auth_admin_keep"})
        command = Updates.start.__globals__["command"]
        self.assertEqual(command("check", "ignored"),
                         ["/usr/bin/pkexec", "--disable-internal-agent", "/usr/lib/os2121/check-updates"])
        for operation in ("auto-on", "auto-off", "apply"):
            args = command(operation, "a"*64)
            self.assertEqual(args[:3], ["/usr/bin/pkexec", "/usr/lib/os2121/apt-update", operation])
            self.assertEqual(args[3:], ["a"*64] if operation == "apply" else [])
        for invalid in ("auto-run", "apply", "unknown"):
            with self.assertRaises(ValueError):
                command(invalid, None)

    def test_check_entry_point_rejects_arguments_and_forwards_only_check(self):
        import subprocess
        import tempfile
        wrapper = path.parents[1] / "lib/os2121/check-updates"
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "capture"
            stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            stub.chmod(0o755)
            text = wrapper.read_text().replace("/usr/lib/os2121/apt-update", str(stub))
            for args in ([], ["apply", "a"*64], ["auto-run"], ["auto-on"], ["auto-off"], ["check"]):
                proc = subprocess.run(["/bin/sh", "-c", text, "check-updates", *args],
                                      capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 2 if args else 0)
                self.assertEqual(proc.stdout, "" if args else "check\n")


if __name__ == "__main__":
    unittest.main()
