"""End-to-end tests for land.py and verdict.py, against a real git repository and a fake `gh`."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/review-loop/templates/scripts"
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import studio  # noqa: E402

FAKE_GH = '''#!/usr/bin/env python3
import json, os, sys
home = os.environ["FAKE_GH"]
args = sys.argv[1:]
entry = {"args": args}
if "--body-file" in args:
    entry["body"] = open(args[args.index("--body-file") + 1]).read()
with open(os.path.join(home, "calls.jsonl"), "a") as log:
    log.write(json.dumps(entry) + "\\n")
def fixture(name, default):
    path = os.path.join(home, name)
    return open(path).read() if os.path.exists(path) else json.dumps(default)
if args[:2] == ["pr", "view"]:
    print(fixture("pr.json", {}))
elif args[:2] == ["repo", "view"]:
    print(json.dumps({"defaultBranchRef": {"name": "main"}}))
elif args[:2] == ["pr", "list"] and "--label" in args:
    print(fixture("waiting.json", []))
elif args[:2] == ["pr", "create"]:
    print("https://example.test/pr/9")
elif args[:2] == ["pr", "list"] and "--head" in args:
    print(fixture("below.json", []))
elif args[:2] == ["pr", "list"]:
    print("[]")
'''


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class LandCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        origin, self.repo, self.fake = base / "origin.git", base / "repo", base / "fake"
        self.fake.mkdir()
        gh = base / "bin/gh"
        gh.parent.mkdir()
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        self.env = {**os.environ, "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}", "FAKE_GH": str(self.fake)}
        sh(base, "git", "init", "-q", "--bare", "-b", "main", str(origin))
        sh(base, "git", "clone", "-q", str(origin), str(self.repo))
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")
        doc = studio.new_project("Demo", "mvp", "max")
        studio.set_value(doc, "profile.gates.test_cmd", "true")
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps(doc))
        (self.repo / "scripts/studio").mkdir(parents=True)
        for name in ("land.py", "merge_policy.py", "verdict.py"):
            (self.repo / "scripts/studio" / name).write_text((SCRIPTS / name).read_text())
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "base")
        sh(self.repo, "git", "push", "-q", "origin", "main")
        sh(self.repo, "git", "switch", "-q", "-c", "dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        (self.repo / "Score.swift").write_text("let score = 1\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "task")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def pr(self, **changes):
        info = {
            "number": 7, "title": "Add scoring", "url": "https://example.test/pr/7", "body": "What it does: scoring.",
            "state": "OPEN", "headRefOid": self.head, "headRefName": "task", "baseRefName": "dev", "isDraft": False,
            "labels": [], "files": [{"path": "Score.swift"}], "additions": 1, "deletions": 0,
            "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"}],
        }
        info.update(changes)
        (self.fake / "pr.json").write_text(json.dumps(info))

    def script(self, name: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(self.repo / "scripts/studio" / name), *args], cwd=self.repo,
                              capture_output=True, text=True, env=self.env)

    def record(self, *lenses: str, verdict: str = "pass", findings: list | None = None):
        for lens in lenses:
            args = ["record", "--lens", lens, "--verdict", verdict, "--confidence", "high"]
            if findings is not None:
                (self.fake / "findings.json").write_text(json.dumps(findings))
                args += ["--findings", str(self.fake / "findings.json")]
            done = self.script("verdict.py", *args)
            self.assertEqual(done.returncode, 0, done.stderr)

    def calls(self) -> list[dict]:
        log = self.fake / "calls.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def called(self, *prefix: str) -> list[dict]:
        return [call for call in self.calls() if call["args"][:len(prefix)] == list(prefix)]


class LandTests(LandCase):
    def test_a_clean_change_merges_into_the_integration_branch_on_its_exact_commit(self):
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        merges = self.called("pr", "merge")
        self.assertEqual(merges[0]["args"], ["pr", "merge", "7", "--merge", "--match-head-commit", self.head, "--delete-branch"])

    def test_a_change_to_ci_config_is_stacked_and_says_why(self):
        self.pr(files=[{"path": ".github/workflows/ci.yml"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertEqual(self.called("pr", "merge"), [])
        edit = self.called("pr", "edit")[0]
        self.assertIn("needs-human", edit["args"])
        self.assertIn("sensitive paths touched: .github/workflows/ci.yml", edit["body"])
        self.assertIn("gh pr checkout 7", edit["body"])
        self.assertIn("What it does: scoring.", edit["body"])

    def test_a_ui_change_that_fails_the_taste_lens_is_stacked_with_the_gap(self):
        self.pr(files=[{"path": "App/Views/HomeView.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.record("taste", verdict="fail", findings=[{"severity": "medium", "summary": "list to detail loses spatial continuity"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        body = self.called("pr", "edit")[0]["body"]
        self.assertIn("Gap against the taste board", body)
        self.assertIn("list to detail loses spatial continuity", body)

    def test_stacking_twice_keeps_one_block_in_the_body(self):
        self.pr(files=[{"path": "Package.swift"}], body="Text.\n\n<!-- studio:stack:start -->\nold\n<!-- studio:stack:end -->\n")
        self.record("correctness", "tests", "security", "scope")
        self.script("land.py", "auto", "7")
        body = self.called("pr", "edit")[0]["body"]
        self.assertEqual(body.count("studio:stack:start"), 1)
        self.assertNotIn("\nold\n", body)

    def test_the_default_branch_moves_only_with_a_person(self):
        self.pr(baseRefName="main")
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_needs_human_is_not_merged_by_auto_and_is_merged_once_a_person_approves(self):
        self.pr(labels=[{"name": "needs-human"}], files=[{"path": "Package.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 11)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_approval_never_merges_a_failing_check(self):
        self.pr(statusCheckRollup=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 10)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_running_checks_mean_wait(self):
        self.pr(statusCheckRollup=[{"status": "IN_PROGRESS", "conclusion": ""}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 12)
        self.assertEqual(self.called("pr", "edit") + self.called("pr", "merge"), [])

    def test_without_ci_the_tests_run_here_on_the_exact_commit(self):
        self.pr(statusCheckRollup=[])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_without_ci_a_failing_test_command_stacks(self):
        doc = json.loads((self.repo / ".product-studio/project.json").read_text())
        doc["profile"]["gates"]["test_cmd"] = "echo boom && false"
        (self.repo / ".product-studio/project.json").write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "break tests")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(statusCheckRollup=[], files=[{"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("boom", done.stdout)

    def test_a_verdict_from_an_earlier_commit_does_not_count(self):
        self.record("correctness", "tests", "security", "scope")
        (self.repo / "Score.swift").write_text("let score = 2\n")
        sh(self.repo, "git", "commit", "-q", "-am", "fix")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr()
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10)
        self.assertIn("no verdict on this commit", done.stdout)

    def test_without_ci_a_dirty_tree_is_named_and_nothing_merges(self):
        self.pr(statusCheckRollup=[])
        self.record("correctness", "tests", "security", "scope")
        (self.repo / "Score.swift").write_text("let score = 99\n")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("uncommitted changes, so the tests would not test the commit: Score.swift", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_status_changes_nothing(self):
        self.pr(files=[{"path": "Package.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "status", "7")
        self.assertEqual(done.returncode, 0)
        self.assertIn('"decision": "stack"', done.stdout)
        self.assertEqual(self.called("pr", "edit") + self.called("pr", "merge") + self.called("label"), [])

    def test_a_closed_pull_request_is_an_error(self):
        self.pr(state="MERGED")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 1)

    def advance_dev(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / "More.swift").write_text("let more = 1\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "landed work")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def test_a_promotion_never_deletes_the_integration_branch(self):
        self.pr(baseRefName="main", headRefName="dev")
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertNotIn("--delete-branch", self.called("pr", "merge")[0]["args"])

    def test_promote_opens_one_pull_request_into_the_default_branch(self):
        self.advance_dev()
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        create = self.called("pr", "create")[0]["args"]
        self.assertEqual((create[create.index("--base") + 1], create[create.index("--head") + 1]), ("main", "dev"))
        self.assertIn("main is 1 commit(s) behind dev", done.stdout)
        self.assertIn("land.py approved 9", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [], "promote opens the pull request; a person lands it")
        (self.fake / "below.json").write_text(json.dumps([{"number": 9, "url": "https://example.test/pr/9"}]))
        again = self.script("land.py", "promote")
        self.assertIn("#9", again.stdout)
        self.assertEqual(len(self.called("pr", "create")), 1, "an open promotion is reused")

    def test_promote_says_so_when_the_default_branch_is_current(self):
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("nothing to promote", done.stdout)
        self.assertEqual(self.called("pr", "create"), [])

    def test_the_summary_says_when_the_default_branch_is_behind(self):
        self.advance_dev()
        done = self.script("land.py", "summary")
        self.assertIn("main is 1 commit(s) behind dev", done.stdout)
        self.assertIn("Nothing is waiting for a person.", done.stdout)

    def test_ask_holds_a_clean_change_until_a_person_approves(self):
        doc = json.loads((self.repo / ".product-studio/project.json").read_text())
        doc["profile"]["merge_policy"] = "ask"
        (self.repo / ".product-studio/project.json").write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "ask first")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 11)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_the_summary_is_one_message_with_the_tail_to_check_out(self):
        (self.fake / "waiting.json").write_text(json.dumps([
            {"number": 7, "title": "Layer one", "url": "u7", "headRefName": "l1", "baseRefName": "dev"},
            {"number": 8, "title": "Layer two", "url": "u8", "headRefName": "l2", "baseRefName": "l1"},
        ]))
        done = self.script("land.py", "summary")
        self.assertIn("2 pull request(s) wait for you", done.stdout)
        self.assertIn("gh pr checkout 8", done.stdout)
        self.assertNotIn("gh pr checkout 7", done.stdout)


class VerdictTests(LandCase):
    def test_a_pass_cannot_carry_a_blocking_finding(self):
        (self.fake / "f.json").write_text(json.dumps([{"severity": "high", "summary": "unchecked input"}]))
        done = self.script("verdict.py", "record", "--lens", "security", "--verdict", "pass", "--confidence", "high", "--findings", str(self.fake / "f.json"))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("pass cannot carry", done.stderr)

    def test_a_verdict_is_stored_outside_the_working_tree_under_its_commit(self):
        self.record("tests")
        shown = json.loads(self.script("verdict.py", "show").stdout)
        self.assertEqual((shown[0]["lens"], shown[0]["sha"]), ("tests", self.head))
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain"), "")

    def test_fixer_rounds_stop_at_the_limit(self):
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        third = self.script("verdict.py", "round", "--pr", "7")
        self.assertEqual(third.returncode, 1)
        self.assertIn("used up", third.stdout)


if __name__ == "__main__":
    unittest.main()
