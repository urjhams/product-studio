"""The bundle passes its own checks, and the installer for other hosts puts five skills side by side."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ["graduate", "ideation-lab", "product-studio", "review-loop", "team-forge"]


def script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], capture_output=True, text=True)


class BundleTests(unittest.TestCase):
    def test_the_bundle_validates(self):
        done = script("validate_bundle.py", "--report")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("bundle ok: 5 skills", done.stdout)
        for name in SKILLS:
            self.assertIn(f"| {name} |", done.stdout)

    def test_every_trigger_case_has_a_grader_and_every_skill_has_sixteen(self):
        cases = sorted(path.name for path in (ROOT / "evals/triggers").iterdir() if path.is_dir())
        for name in SKILLS:
            self.assertEqual(len([case for case in cases if case.startswith(f"{name}-yes-")]), 8, name)
            self.assertEqual(len([case for case in cases if case.startswith(f"{name}-no-")]), 8, name)
        for case in cases:
            self.assertTrue((ROOT / "evals/triggers" / case / "prompt.md").is_file(), case)
            self.assertTrue(list((ROOT / "evals/triggers" / case / "graders").glob("*.md")), case)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destination = Path(self.tmp.name) / "skills"

    def install(self, *args: str) -> subprocess.CompletedProcess[str]:
        return script("install.py", "--target", "project", "--destination", str(self.destination), *args)

    def test_a_dry_run_writes_nothing(self):
        done = self.install("--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(self.destination.exists())

    def test_five_skills_land_side_by_side_and_reach_each_other(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(sorted(path.name for path in self.destination.iterdir()), SKILLS)
        self.assertTrue((self.destination / "ideation-lab/../product-studio/scripts/studio.py").is_file())
        self.assertTrue((self.destination / "team-forge/../review-loop/templates/module.json").is_file())
        self.assertFalse(list(self.destination.rglob("__pycache__")))

    def test_nothing_is_overwritten_and_an_uninstall_removes_only_its_own(self):
        self.destination.mkdir(parents=True)
        (self.destination / "graduate").mkdir()
        (self.destination / "graduate/SKILL.md").write_text("someone else's skill\n")
        refused = self.install()
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(sorted(path.name for path in self.destination.iterdir()), ["graduate"])
        self.install("--uninstall")
        self.assertEqual((self.destination / "graduate/SKILL.md").read_text(), "someone else's skill\n")

    def test_a_copy_is_removed_again(self):
        self.install()
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_a_linked_install_points_at_this_checkout(self):
        self.assertEqual(self.install("--symlink").returncode, 0)
        self.assertTrue((self.destination / "review-loop").is_symlink())
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(list(self.destination.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
