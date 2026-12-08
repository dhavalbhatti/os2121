"""Regression cases for signed releases that an installed client cannot apply."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest


path = Path(__file__).resolve().parents[1] / "packages/updates/usr/lib/os2121/apt-update"
loader = importlib.machinery.SourceFileLoader("update_helper", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
helper = importlib.util.module_from_spec(spec)
loader.exec_module(helper)


class UpdatePlanTests(unittest.TestCase):
    def test_empty_or_outdated_solver_plan_is_rejected(self):
        targets = {"os2121-desktop": "0.1.9-1"}
        older = {"name": "os2121-desktop", "candidate": "0.1.8-1"}
        for packages in ([], [older]):
            with self.subTest(packages=packages), self.assertRaises(RuntimeError):
                helper.ensure_coverage(packages, targets)

    def test_architecture_qualified_package_matches_target(self):
        packages = [{"name": "os2121-desktop:arm64", "candidate": "0.1.9-1"}]
        helper.ensure_coverage(packages, {"os2121-desktop": "0.1.9-1"})

    def test_signed_release_cannot_rewind_past_last_seen_or_installed(self):
        name = "os2121-updates"
        old = {"date": 100, "versions": {name: "0.1.10-1"}}
        for date, version, installed in (
            (99, "0.1.10-1", "0.1.8-1"),
            (101, "0.1.9-1", "0.1.8-1"),
            (101, "0.1.10-1", "0.1.11-1"),
        ):
            with self.subTest(date=date, version=version, installed=installed), self.assertRaises(RuntimeError):
                helper.check_history(old, {name: version}, date, {name: installed})
        helper.check_history(old, {name: "0.1.10-1"}, 100, {name: "0.1.8-1"})


if __name__ == "__main__":
    unittest.main()
