"""Revert-and-rerun (spec P1-6): the status table, the test-file rule, and the drill on a scratch repository."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/review-loop/templates/scripts/mutation_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import mutation_check  # noqa: E402


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class StatusTests(unittest.TestCase):
    def test_the_status_table(self):
        # (spine, test command, non-test files, reverse patch applied, tests passed): status
        table = [
            (False, "make test", ["db/schema.sql"], True, False, "skipped"),
            (True, "", ["db/schema.sql"], True, False, "no_drill"),
            (True, "make test", [], True, False, "no_drill"),
            (True, "make test", ["db/schema.sql"], False, False, "skipped"),
            (True, "make test", ["db/schema.sql"], True, False, "pinned"),
            (True, "make test", ["db/schema.sql"], True, True, "unpinned"),
        ]
        for spine, command, files, applied, passed, expected in table:
            with self.subTest(spine=spine, command=command, files=files, applied=applied, passed=passed):
                self.assertEqual(mutation_check.status(spine=spine, test_cmd=command, non_test=files, applied=applied,
                                                       passed=passed), expected)

    def test_test_files_are_found_by_their_path(self):
        for path, expected in (("tests/test_score.py", True), ("Tests/ScoreTests.swift", True), ("App/ScoreTests/Helpers.swift", True),
                               ("src/score.test.ts", True), ("pkg/score_test.go", True), ("app/src/test/ScoreTest.kt", True),
                               ("db/schema.sql", False), ("App/Score.swift", False), ("contests/rules.py", False),
                               ("docs/agent/BEHAVIORS.md", False)):
            with self.subTest(path):
                self.assertEqual(mutation_check.is_test(path), expected)


class DrillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "repo"
        self.repo.mkdir()
        sh(self.repo, "git", "init", "-q", "-b", "main")
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")
        (self.repo / "README.md").write_text("demo\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "base")
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        (self.repo / "db").mkdir()
        (self.repo / "db/schema.sql").write_text("create table score (value int);\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests/check.sh").write_text("grep -q score db/schema.sql\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "a schema and its test")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def drill(self, command: str, base: str = "main") -> dict:
        done = subprocess.run([sys.executable, str(SCRIPT), "--base", base, "--head", "HEAD", "--test-cmd", command],
                              cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        store = Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/mutation"
        record = json.loads((store / f"{self.head}.json").read_text())
        self.assertEqual(record, json.loads(done.stdout))
        return record

    def test_a_test_that_fails_with_the_change_reverted_pins_it(self):
        record = self.drill("sh tests/check.sh")
        self.assertEqual((record["status"], record["reverted"]), ("pinned", ["db/schema.sql"]))

    def test_tests_that_still_pass_leave_it_unpinned(self):
        self.assertEqual(self.drill("true")["status"], "unpinned")

    def test_no_test_command_or_only_tests_changed_is_no_drill(self):
        self.assertEqual(self.drill("")["status"], "no_drill")
        (self.repo / "tests/check.sh").write_text("grep -q value db/schema.sql\n")
        sh(self.repo, "git", "commit", "-q", "-am", "only the test")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        record = self.drill("sh tests/check.sh", base="HEAD~1")
        self.assertEqual(record["status"], "no_drill")
        self.assertIn("no part outside the tests", record["reason"])

    def test_a_range_git_cannot_diff_is_skipped(self):
        self.assertEqual(self.drill("true", base="no-such-branch")["status"], "skipped")

    def test_the_working_tree_is_never_touched(self):
        (self.repo / "notes.txt").write_text("mine\n")  # an untracked file of the builder's
        self.drill("sh tests/check.sh")
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain"), "?? notes.txt")
        self.assertTrue((self.repo / "db/schema.sql").is_file())
        self.assertEqual(len(sh(self.repo, "git", "worktree", "list").splitlines()), 1, "the temporary worktree is removed")


if __name__ == "__main__":
    unittest.main()
