"""The landing script against real git merges: a local stand-in answers for GitHub, nothing is mocked below it."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/review-loop/templates/scripts"
LOCAL_GH = ROOT / "evals/loop"
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import studio  # noqa: E402


class LocalLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.origin, self.repo = base / "origin.git", base / "project"
        self.env = {**os.environ, "PATH": f"{LOCAL_GH}{os.pathsep}{os.environ['PATH']}"}
        self.env.pop("LOCAL_GH_STATE", None)
        self.sh(base, "git", "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.sh(base, "git", "clone", "-q", str(self.origin), str(self.repo))
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "T")
        doc = studio.new_project("Loop", "prototype", "max")
        studio.set_value(doc, "profile.review.lenses", json.dumps(list(studio.LENSES[:5])))  # these tests clear the five base lenses
        studio.set_value(doc, "profile.gates.test_cmd", "python3 -c 'import calc'")
        studio.set_value(doc, "profile.integration.mode", "pr")  # this loop is the pull request per change
        studio.set_value(doc, "profile.merge_policy", "stack_on_doubt")
        studio.save(self.repo, doc)
        (self.repo / "scripts/studio").mkdir(parents=True)
        for name in ("land.py", "heavy.py", "merge_policy.py", "verdict.py"):
            (self.repo / "scripts/studio" / name).write_text((SCRIPTS / name).read_text())
        (self.repo / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        (self.repo / ".gitignore").write_text("__pycache__/\n")
        self.commit("base")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "dev")
        self.git("push", "-q", "-u", "origin", "dev")

    def sh(self, cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=self.env)
        if check:
            self.assertEqual(done.returncode, 0, f"{' '.join(args)}\n{done.stdout}{done.stderr}")
        return done

    def git(self, *args: str) -> str:
        return self.sh(self.repo, "git", *args).stdout.strip()

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def task(self, branch: str, base: str, path: str, text: str, title: str) -> int:
        self.git("switch", "-q", "-c", branch, base)
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        self.commit(title)
        self.git("push", "-q", "-u", "origin", branch)
        url = self.sh(self.repo, "gh", "pr", "create", "--base", base, "--head", branch, "--title", title, "--body", f"What this does: {title}.").stdout.strip()
        return int(url.rsplit("/", 1)[-1])

    def review(self) -> None:
        for lens in ("correctness", "tests", "security", "scope"):
            self.sh(self.repo, sys.executable, "scripts/studio/verdict.py", "record", "--lens", lens, "--verdict", "pass", "--confidence", "high")

    def land(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.sh(self.repo, sys.executable, "scripts/studio/land.py", *args, check=False)

    def pr(self, number: int) -> dict:
        return json.loads(self.sh(self.repo, "gh", "pr", "view", str(number), "--json", "state,baseRefName,labels,body").stdout)

    def on_origin(self, branch: str) -> str:
        return self.sh(self.origin, "git", "log", "--format=%s", branch).stdout

    def test_one_full_loop_merges_stacks_lands_a_stack_and_promotes(self):
        # A clean task lands on the integration branch by itself.
        first = self.task("task-median", "dev", "calc.py", "def add(a, b):\n    return a + b\n\n\ndef double(a):\n    return a * 2\n", "Add double")
        self.review()
        done = self.land("auto", str(first))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.pr(first)["state"], "MERGED")
        self.assertIn("Add double", self.on_origin("dev"))
        self.assertNotIn("task-median", self.sh(self.origin, "git", "branch").stdout, "a landed task branch is removed")

        # A change to CI configuration is stacked, labelled, and explained.
        self.git("fetch", "-q", "origin")
        self.git("switch", "-q", "dev")
        self.git("merge", "-q", "--ff-only", "origin/dev")
        second = self.task("task-ci", "dev", ".github/workflows/test.yml", "on: push\n", "Run tests in CI")
        self.review()
        done = self.land("auto", str(second))
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        stacked = self.pr(second)
        self.assertEqual(stacked["state"], "OPEN")
        self.assertEqual([label["name"] for label in stacked["labels"]], ["needs-human"])
        self.assertIn("sensitive paths touched: .github/workflows/test.yml", stacked["body"])
        self.assertIn("What this does: Run tests in CI.", stacked["body"])

        # Work that builds on it joins the stack instead of landing.
        third = self.task("task-badge", "task-ci", "README.md", "Tests run in CI.\n", "Mention CI in the README")
        self.review()
        done = self.land("auto", str(third))
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("another open pull request", self.pr(third)["body"])
        summary = self.land("summary").stdout
        self.assertIn("2 pull request(s) wait for you", summary)
        self.assertIn(f"gh pr checkout {third}", summary)
        self.assertIn("main is", summary)

        # needs-human never lands through auto, and lands bottom-up once a person approved.
        self.git("switch", "-q", "task-ci")
        held = self.land("auto", str(second))
        self.assertEqual(held.returncode, 11, held.stdout + held.stderr)
        self.assertEqual(self.pr(second)["state"], "OPEN")
        done = self.land("approved", str(second))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        above = self.pr(third)
        self.assertEqual((above["state"], above["baseRefName"]), ("OPEN", "dev"), "the layer above is retargeted to the merged base, not closed")
        self.assertNotIn("task-ci", self.sh(self.origin, "git", "branch").stdout, "the landed branch is deleted after the retarget")
        self.git("switch", "-q", "task-badge")
        done = self.land("approved", str(third))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Mention CI in the README", self.on_origin("dev"))

        # The default branch moves in one step, when a person approves, and the integration branch stays.
        self.assertNotIn("Add double", self.on_origin("main"))
        promoted = self.land("promote")
        self.assertEqual(promoted.returncode, 0, promoted.stdout + promoted.stderr)
        number = promoted.stdout.split("Pull request #", 1)[1].split(" ", 1)[0]
        self.assertEqual(self.land("auto", number).returncode, 10, "the default branch never moves on its own")
        self.git("switch", "-q", "dev")
        self.git("pull", "-q", "--ff-only")
        done = self.land("approved", number)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Add double", self.on_origin("main"))
        self.assertIn("dev", self.sh(self.origin, "git", "branch").stdout, "the integration branch outlives its promotion")
        self.assertIn("nothing to promote", self.land("promote").stdout)

    def gh(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.sh(self.repo, "gh", *args, check=False)

    def test_the_stand_in_reports_the_changed_file_count(self):
        number = self.task("task-count", "dev", "docs/a.md", "a\n", "Add a doc")
        shown = json.loads(self.gh("pr", "view", str(number), "--json", "files,changedFiles").stdout)
        self.assertEqual((shown["changedFiles"], [item["path"] for item in shown["files"]]), (1, ["docs/a.md"]))

    def test_the_stand_in_closes_a_dependent_pull_request_when_a_merge_deletes_its_base(self):
        lower = self.task("task-lower", "dev", "docs/a.md", "a\n", "Add a doc")
        upper = self.task("task-upper", "task-lower", "docs/b.md", "b\n", "Add another doc")
        self.assertEqual(self.gh("pr", "merge", str(lower), "--merge", "--delete-branch").returncode, 0)
        self.assertEqual(self.pr(upper)["state"], "CLOSED")
        self.assertEqual(self.pr(upper)["baseRefName"], "task-lower", "GitHub left the base pointing at the deleted branch")
        again = self.gh("pr", "edit", str(upper), "--base", "dev")
        self.assertEqual(again.returncode, 1)
        self.assertIn("not open", again.stderr)

    def test_the_stand_in_reports_a_pull_request_closed_when_its_base_was_deleted_with_git(self):
        lower = self.task("task-lower", "dev", "docs/a.md", "a\n", "Add a doc")
        upper = self.task("task-upper", "task-lower", "docs/b.md", "b\n", "Add another doc")
        self.assertEqual(self.pr(upper)["state"], "OPEN")
        self.git("push", "-q", "origin", "--delete", "task-lower")
        self.assertEqual(self.pr(upper)["state"], "CLOSED")
        self.assertEqual(self.pr(lower)["state"], "OPEN", "only the pull requests based on it close")

    def test_the_stand_in_refuses_a_merge_on_a_stale_head(self):
        number = self.task("task-stale", "dev", "docs/a.md", "a\n", "Add a doc")
        done = self.gh("pr", "merge", str(number), "--merge", "--match-head-commit", "0" * 40)
        self.assertEqual(done.returncode, 1)
        self.assertIn("the pull request changed", done.stderr)
        self.assertEqual(self.pr(number)["state"], "OPEN")

    def test_the_stand_in_refuses_a_pull_request_for_a_branch_that_was_not_pushed(self):
        self.git("switch", "-q", "-c", "local-only", "dev")
        done = self.gh("pr", "create", "--base", "dev", "--head", "local-only", "--title", "t", "--body", "b")
        self.assertEqual(done.returncode, 1)
        self.assertIn("push local-only first", done.stderr)

    def test_the_stand_in_refuses_a_second_pull_request_for_the_same_branch(self):
        self.task("task-twice", "dev", "docs/a.md", "a\n", "Add a doc")
        done = self.gh("pr", "create", "--base", "dev", "--head", "task-twice", "--title", "t", "--body", "b")
        self.assertEqual(done.returncode, 1)
        self.assertIn("already open", done.stderr)

    def test_the_stand_in_refuses_to_merge_a_pull_request_that_is_not_open(self):
        number = self.task("task-once", "dev", "docs/a.md", "a\n", "Add a doc")
        self.assertEqual(self.gh("pr", "merge", str(number), "--merge").returncode, 0)
        again = self.gh("pr", "merge", str(number), "--merge")
        self.assertEqual(again.returncode, 1)
        self.assertIn("is merged, not open", again.stderr)

    def test_the_stand_in_does_not_support_rebase(self):
        number = self.task("task-rebase", "dev", "docs/a.md", "a\n", "Add a doc")
        done = self.gh("pr", "merge", str(number), "--rebase")
        self.assertEqual(done.returncode, 1)
        self.assertIn("--rebase is not supported", done.stderr)
        self.assertEqual(self.pr(number)["state"], "OPEN")

    def test_a_merge_stops_when_the_pull_request_changed_under_it(self):
        number = self.task("task-x", "dev", "calc.py", "def add(a, b):\n    return a + b\n# x\n", "Touch calc")
        self.review()
        (self.repo / "calc.py").write_text("def add(a, b):\n    return a + b\n# y\n")
        self.commit("late change")
        self.git("push", "-q", "origin", "task-x")
        done = self.land("auto", str(number))
        self.assertEqual(done.returncode, 10, "new commits have no verdicts")
        self.assertIn("no verdict on this commit", done.stdout)


if __name__ == "__main__":
    unittest.main()
