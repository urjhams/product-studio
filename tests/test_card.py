"""Tests for the session card: silent outside a studio project, short inside one."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "skills/product-studio/scripts/studio.py"


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class CardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()

    def studio(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(STUDIO), "--dir", str(self.root), *args], capture_output=True, text=True,
                              env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "STUDIO_HOME": str(self.base / "home")})

    def test_it_says_nothing_outside_a_studio_project(self):
        done = self.studio("card")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_it_says_nothing_about_a_project_file_it_cannot_read(self):
        (self.root / ".product-studio").mkdir()
        (self.root / ".product-studio/project.json").write_text('{"version": "something-else"}')
        done = self.studio("card")
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_it_names_the_state_the_phase_and_what_is_due(self):
        self.assertEqual(self.studio("init", "Demo", "--state", "mvp", "--plan", "pro").returncode, 0)
        self.studio("phase", "ideation-lab", "--next", "team-forge")
        card = self.studio("card").stdout
        self.assertIn("State prototype, plan profile pro, merge policy trunk_gate. Phase: ideation-lab, next: team-forge.", card)
        self.assertEqual(len(card.strip().splitlines()), 1)
        self.studio("set", "state=production")
        log = self.root / ".product-studio/friction.jsonl"
        log.write_text("".join(json.dumps({"tool": "Bash", "key": "gh pr merge", "reason": "blocked"}) + "\n" for _ in range(2)))
        card = self.studio("card").stdout
        self.assertIn("An audit round is due", card)
        self.assertIn("1 block(s) happened more than once", card)

    def test_a_project_file_with_missing_keys_prints_nothing_and_exits_0(self):
        (self.root / ".product-studio").mkdir()
        (self.root / ".product-studio/project.json").write_text('{"version": "product-studio/v2"}')
        done = self.studio("card")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_a_value_with_a_newline_is_one_short_line(self):
        self.studio("init", "Demo", "--state", "mvp", "--plan", "pro")
        self.studio("phase", "ideation\n## Injected", "--next", "y" * 300)
        card = self.studio("card").stdout.strip()
        self.assertEqual(len(card.splitlines()), 1)
        self.assertIn("Phase: ideation ## Injected, next: " + "y" * 120 + ".", card)

    def test_the_machine_local_files_are_ignored_by_git(self):
        self.studio("init", "Demo", "--state", "mvp", "--plan", "pro")
        self.assertEqual((self.root / ".product-studio/.gitignore").read_text(), "friction.jsonl\nruns.jsonl\nretro.json\nlearning/\n")

    def test_an_event_is_told_when_the_default_branch_is_behind(self):
        origin = self.base / "origin.git"
        sh(self.base, "git", "init", "-q", "--bare", "-b", "main", str(origin))
        sh(self.base, "git", "clone", "-q", str(origin), str(self.root))
        sh(self.root, "git", "config", "user.email", "t@example.com")
        sh(self.root, "git", "config", "user.name", "T")
        self.studio("init", "Demo", "--state", "event", "--plan", "max")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "base")
        sh(self.root, "git", "push", "-q", "origin", "main")
        sh(self.root, "git", "switch", "-q", "-c", "dev")
        sh(self.root, "git", "push", "-q", "origin", "dev")
        self.assertNotIn("behind", self.studio("card").stdout)
        (self.root / "work.txt").write_text("landed\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "landed work")
        sh(self.root, "git", "push", "-q", "origin", "dev")
        card = self.studio("card").stdout
        self.assertIn("main is 1 commit(s) behind dev", card)
        self.assertIn("land.py promote", card)
        # D-072: GitHub's default is dev, and the release branch is the one judges get.
        sh(self.root, "git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/dev")
        self.assertNotIn("behind", self.studio("card").stdout)
        self.assertEqual(self.studio("set", "profile.merge.release_branch=main").returncode, 0)
        self.assertIn("main is 1 commit(s) behind dev", self.studio("card").stdout)
        self.studio("set", "state=mvp")
        self.assertNotIn("behind", self.studio("card").stdout, "the reminder at every session start is for an event")


if __name__ == "__main__":
    unittest.main()
