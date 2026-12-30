from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/review-loop/templates/scripts/planted_bugs.py"


def sh(cwd: Path, *args: str) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class PlantedBugsTests(unittest.TestCase):
    """D-070: every planted bug must fail the fast loop; the working tree is never touched."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        sh(self.repo, "git", "init", "-q")
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")
        (self.repo / "cart.py").write_text("def total(xs):\n    return sum(xs)\n\nLIMIT = 3\n")
        (self.repo / "test_cart.py").write_text("from cart import total\nassert total([1, 2]) == 3\n")
        (self.repo / "docs/agent").mkdir(parents=True)
        mutants = {"broken": "SyntaxError", "mutants": [
            {"id": "M01", "file": "cart.py", "find": "sum(xs)", "replace": "sum(xs) + 1"},
            {"id": "M02", "file": "cart.py", "find": "LIMIT = 3", "replace": "LIMIT = 2"},
            {"id": "M03", "file": "cart.py", "find": "not there", "replace": "x"},
            {"id": "M04", "file": "cart.py", "find": "return sum(xs)", "replace": "return sum(xs"},
            {"id": "M05", "file": str(self.repo / "cart.py"), "find": "LIMIT = 3", "replace": "LIMIT = 4"}]}
        (self.repo / "docs/agent/mutants.json").write_text(json.dumps(mutants))
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "base")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_it(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), "--cmd", f"{sys.executable} -B test_cart.py", *args],
                              cwd=self.repo, capture_output=True, text=True)

    def test_each_mutant_gets_its_status_and_the_tree_is_untouched(self):
        before = (self.repo / "cart.py").read_text()
        done = self.run_it()
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"M01": "killed", "M02": "survived", "M03": "stale", "M04": "broken", "M05": "stale"})
        self.assertEqual((self.repo / "cart.py").read_text(), before)
        self.assertNotIn("tree", subprocess.run(["git", "worktree", "list"], cwd=self.repo, capture_output=True, text=True).stdout.split("\n", 1)[-1])

    def test_a_bug_for_an_invariant_counts_only_when_its_own_test_fails(self):
        (self.repo / "test_limit.py").write_text("from cart import LIMIT\nassert LIMIT < 4\n")
        bug = {"file": "cart.py", "find": "sum(xs)", "replace": "sum(xs) + 1", "invariant": "INV-001"}
        alone = lambda name: f"{sys.executable} -B {name}"  # noqa: E731
        (self.repo / "docs/agent/mutants.json").write_text(json.dumps([
            {**bug, "id": "M01", "test": alone("test_cart.py")}, {**bug, "id": "M02", "test": alone("test_limit.py")},
            {**bug, "id": "M03", "test": alone("no_such_test.py")}]))
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "invariants")
        self.assertEqual(json.loads(self.run_it().stdout), {"M01": "killed", "M02": "survived", "M03": "broken"})
        (self.repo / "docs/agent/mutants.json").write_text(json.dumps([{**bug, "id": "M01"}]))
        self.assertIn("needs test", self.run_it().stderr)

    def test_all_killed_exits_zero_and_a_red_suite_refuses(self):
        done = self.run_it("M01")
        self.assertEqual((done.returncode, json.loads(done.stdout)), (0, {"M01": "killed"}))
        (self.repo / "test_cart.py").write_text("assert False\n")
        sh(self.repo, "git", "commit", "-qam", "red")
        done = self.run_it("M01")
        self.assertEqual(done.returncode, 1)
        self.assertIn("fail on the unmutated code", done.stderr)
        (self.repo / "docs/agent/mutants.json").write_text('[{"id": "M01"}]')
        done = self.run_it()
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
