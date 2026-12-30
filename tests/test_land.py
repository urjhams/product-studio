"""End-to-end tests for land.py and verdict.py, against a real git repository and a fake `gh`."""
from __future__ import annotations

import datetime as dt
import fcntl
import getpass
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Root reads and writes a file whatever its mode, so a check that a mode-0 file cannot be read is skipped as root.
AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
SCRIPTS = ROOT / "skills/review-loop/templates/scripts"
HOOKS = ROOT / "skills/review-loop/templates/hooks"
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
sys.path.insert(0, str(ROOT / "evals"))
import studio  # noqa: E402
from terminal import run_in_terminal  # noqa: E402

FAKE_GH = '''#!/usr/bin/env python3
import json, os, sys
home = os.environ["FAKE_GH"]
args = sys.argv[1:]
entry = {"args": args}
if os.environ.get("STUDIO_BASE_COPY"):
    entry["copy"] = os.environ["STUDIO_BASE_COPY"]  # which copy of land.py ran this call (D-005)
if "--body-file" in args:
    entry["body"] = open(args[args.index("--body-file") + 1]).read()
with open(os.path.join(home, "calls.jsonl"), "a") as log:
    log.write(json.dumps(entry) + "\\n")
def fixture(name, default):
    path = os.path.join(home, name)
    return open(path).read() if os.path.exists(path) else json.dumps(default)
if args[:2] == ["pr", "ready"]:
    if os.path.exists(os.path.join(home, "no-drafts")):
        sys.exit(1)
    info = {**json.loads(fixture("pr.json", {})), "isDraft": "--undo" in args}
    open(os.path.join(home, "pr.json"), "w").write(json.dumps(info))
elif args[:2] == ["pr", "view"] and ".isDraft" in args:
    print(json.dumps(json.loads(fixture("pr.json", {})).get("isDraft", False)))
elif args[:2] == ["pr", "view"]:
    print(fixture("pr.json", {}))
elif args[:2] == ["repo", "view"]:
    print(json.dumps({"defaultBranchRef": {"name": json.loads(fixture("default.json", "main"))}}))
elif args[:2] == ["pr", "list"] and "--label" in args:
    print(fixture("waiting.json", []))
elif args[:2] == ["pr", "create"]:
    print("https://example.test/pr/9")
elif args[:2] == ["pr", "edit"] and os.path.exists(os.path.join(home, "edit-fails")):
    print("could not edit", file=sys.stderr)
    sys.exit(1)
elif args[:2] == ["issue", "view"]:
    print(fixture("issue.json", {}))
elif args[:2] == ["issue", "list"]:
    print(fixture("issues.json", []))
elif args[:2] == ["pr", "list"] and "--head" in args:
    print(fixture("below.json", []))
elif args[:2] == ["pr", "list"] and "--base" in args:
    print(fixture("dependents.json", []))
elif args[:2] == ["pr", "list"]:
    print("[]")
elif args[:1] == ["api"] and os.path.exists(os.path.join(home, "api.json")):  # D-033: path -> {out, err, code}
    answer = json.loads(fixture("api.json", {})).get(args[-1], {"err": "gh: Not Found (HTTP 404)", "code": 1})
    if "-i" in args and "out" in answer:  # D-035: the headers first, as gh api -i prints them
        print("HTTP/2.0 200 OK\\n" + "".join(line + "\\r\\n" for line in answer.get("headers", [])) + "\\r\\n", end="")
    print(answer.get("out", ""))
    print(answer.get("err", ""), file=sys.stderr)
    sys.exit(answer.get("code", 0))
'''


TAGGED_TEST = """import XCTest

final class ScoreTests: XCTestCase {
    // BH-001: the score starts at zero
    func testStartsAtZero() {
        XCTAssertEqual(Score().value, 0)
    }
}
"""


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


FAKE_NPM = '''#!/usr/bin/env python3
import json, os, sys
with open(os.path.join(os.environ["FAKE_GH"], "npm.jsonl"), "a") as log:
    log.write(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")
'''


class LandCase(unittest.TestCase):
    # These cases test a pull request per change; TrunkTests turns trunk mode back on.
    MODE = (("profile.review.lenses", json.dumps(list(studio.LENSES[:5]))),  # these tests clear the five base lenses
            ("profile.integration.mode", "pr"), ("profile.merge_policy", "stack_on_doubt"))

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
        npm = base / "bin/npm"  # `land` and `commit` run npm ci: no test touches the registry
        npm.write_text(FAKE_NPM)
        npm.chmod(npm.stat().st_mode | stat.S_IXUSR)
        self.env = {**os.environ, "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}", "FAKE_GH": str(self.fake)}
        sh(base, "git", "init", "-q", "--bare", "-b", "main", str(origin))
        sh(base, "git", "clone", "-q", str(origin), str(self.repo))
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")
        doc = studio.new_project("Demo", "prototype", "max")
        studio.set_value(doc, "profile.gates.test_cmd", "true")
        for key, value in self.MODE:
            studio.set_value(doc, key, value)
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps(doc))
        (self.repo / "scripts/studio").mkdir(parents=True)
        for name in ("land.py", "heavy.py", "merge_policy.py", "verdict.py", "mutation_check.py", "planted_bugs.py"):
            (self.repo / "scripts/studio" / name).write_text((SCRIPTS / name).read_text())
        (self.repo / "scripts/studio/studio.py").write_text((ROOT / "skills/product-studio/scripts/studio.py").read_text())  # land.py summary asks it for the numbers
        (self.repo / ".claude/hooks/studio").mkdir(parents=True)
        for name in ("_common.py", "guard_secrets.py"):  # land.py commit reads the secret patterns from the installed guard
            (self.repo / ".claude/hooks/studio" / name).write_text((HOOKS / name).read_text())
        (self.repo / ".gitignore").write_text("__pycache__/\n")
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

    def change_base_project(self, mutate) -> None:
        """The project file changes on the base branch, where the policy is read, and the task branch picks it up."""
        sh(self.repo, "git", "switch", "-q", "dev")
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        mutate(doc)
        path.write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "change the project file on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "rebase", "-q", "dev")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def github_default(self, name: str) -> None:
        (self.fake / "default.json").write_text(json.dumps(name))

    def edit_checkout_project(self, mutate, commit: bool) -> None:
        """What an agent does to loosen the policy: edit the project file in its own checkout."""
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        mutate(doc)
        path.write_text(json.dumps(doc))
        if commit:
            sh(self.repo, "git", "commit", "-q", "-am", "loosen the policy")
            self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def stacked_record(self) -> Path:
        return Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/stacked/7.json"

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
        self.assertEqual(merges[0]["args"], ["pr", "merge", "7", "--merge", "--match-head-commit", self.head])

    def land_with_a_dependent(self) -> subprocess.CompletedProcess[str]:
        sh(self.repo, "git", "push", "-q", "origin", "task")
        (self.fake / "dependents.json").write_text(json.dumps([{"number": 8}]))
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        return self.script("land.py", "auto", "7")

    def origin_branches(self) -> str:
        return sh(self.repo, "git", "ls-remote", "--heads", "origin")

    def test_the_pull_request_above_is_retargeted_after_the_merge_and_before_the_branch_goes(self):
        done = self.land_with_a_dependent()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        steps = [call["args"][:3] for call in self.calls() if call["args"][:2] in (["pr", "merge"], ["pr", "edit"])]
        self.assertEqual(steps, [["pr", "merge", "7"], ["pr", "edit", "8"]])
        self.assertEqual(self.called("pr", "edit")[0]["args"], ["pr", "edit", "8", "--base", "dev"])
        self.assertIn("retargeted #8 to dev", done.stdout)
        self.assertNotIn("refs/heads/task", self.origin_branches(), "the branch is deleted once nothing is based on it")

    def test_a_branch_stays_when_the_pull_request_above_could_not_be_retargeted(self):
        (self.fake / "edit-fails").write_text("")
        done = self.land_with_a_dependent()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("error: could not retarget #8 to dev", done.stdout)
        self.assertNotIn("retargeted #8", done.stdout)
        self.assertIn("kept branch task", done.stdout)
        self.assertIn("refs/heads/task", self.origin_branches())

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
        for part in ("Decision: Land #7 Add scoring?", "Recommend: land, because", "Proof: ", "If yes: ", "If no: "):
            self.assertIn(part, edit["body"], "the stack message is a brief")

    def test_a_ui_change_that_fails_the_taste_lens_is_stacked_with_the_gap(self):
        self.pr(files=[{"path": "App/Views/HomeView.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.record("taste", verdict="fail", findings=[{"severity": "medium", "summary": "list to detail loses spatial continuity"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        body = self.called("pr", "edit")[0]["body"]
        self.assertIn("Gap against the taste board", body)
        self.assertIn("list to detail loses spatial continuity", body)

    def ui_proof_case(self, mode: str, files: list[str]) -> str:
        self.change_base_project(lambda doc: doc["profile"]["review"].update(ui_proof=mode))
        self.pr(files=[{"path": path} for path in files], body="What it serves: BH-012")
        return self.script("land.py", "auto", "7").stdout

    def test_a_ui_change_with_no_proof_file_names_the_behavior(self):
        self.assertIn("no UI proof for BH-012", self.ui_proof_case("on", ["App/Views/HomeView.swift"]))

    def test_a_proof_file_in_the_range_clears_the_gap(self):
        out = self.ui_proof_case("on", ["App/Views/HomeView.swift", "docs/agent/proof/BH-012/empty.png"])
        self.assertNotIn("no UI proof", out)

    def test_bh001_hero_no_on_the_base_is_a_doubt_on_any_pull_request(self):
        def behaviors(doc):  # the same commit on dev writes BEHAVIORS.md with BH-001 set to no
            (self.repo / "docs/agent").mkdir(parents=True, exist_ok=True)
            (self.repo / "docs/agent/BEHAVIORS.md").write_text("# Behaviors\n\n## BH-001 start\n\n- Hero: no\n")
            sh(self.repo, "git", "add", "docs/agent/BEHAVIORS.md")
            doc["profile"]["review"]["ui_proof"] = "on"
        self.change_base_project(behaviors)
        self.pr(files=[{"path": "App/Logic/Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("hero by rule in prototype and production", done.stdout)

    def test_with_the_proof_off_a_ui_change_needs_none(self):
        self.assertNotIn("no UI proof", self.ui_proof_case("off", ["App/Views/HomeView.swift"]))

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

    # --- merge.release_branch (D-072): the branch promote moves, when it is not the GitHub default branch

    NEEDS_PERSON = "its base is the release or default branch, which moves only when a person approves"

    def doubt(self) -> list:
        done = self.script("land.py", "status", "7")
        return json.loads(done.stdout[:done.stdout.index("\n}") + 2])["doubt"]

    def test_with_dev_as_the_github_default_a_pull_request_into_dev_lands_on_its_own(self):
        self.github_default("dev")
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"))
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_with_dev_as_the_github_default_and_no_release_branch_set_dev_still_needs_a_person(self):
        self.github_default("dev")
        self.change_base_project(lambda doc: doc["profile"]["merge"].pop("release_branch", None))
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        self.assertIn(self.NEEDS_PERSON, self.doubt())
        # A checkout that names one does not change the answer: the copy on dev does not.
        self.edit_checkout_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"), commit=False)
        self.assertIn(self.NEEDS_PERSON, self.doubt())
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_pull_request_into_the_release_branch_needs_a_person_when_its_own_copy_lacks_the_key(self):
        # main's project file predates the key and says auto_on_approve; GitHub's default is dev.
        self.github_default("dev")

        def old(doc):
            doc["profile"]["merge_policy"] = "auto_on_approve"
            doc["profile"]["merge"].pop("release_branch", None)
        path = self.repo / ".product-studio/project.json"
        for branch in ("main", "dev"):
            sh(self.repo, "git", "switch", "-q", branch)
            doc = json.loads(path.read_text())
            old(doc)
            if branch == "dev":
                doc["profile"]["merge"]["release_branch"] = "main"
            path.write_text(json.dumps(doc))
            sh(self.repo, "git", "commit", "-q", "-am", "the project file")
            sh(self.repo, "git", "push", "-q", "origin", branch)
        sh(self.repo, "git", "switch", "-q", "-C", "task", "main")  # the checkout's copy lacks the key too
        (self.repo / "Score.swift").write_text("let score = 2\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "task")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(baseRefName="main")
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn(self.NEEDS_PERSON, done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])
        # Only the checkout names it: that reading counts too.
        sh(self.repo, "git", "switch", "-q", "dev")
        doc = json.loads(path.read_text())
        doc["profile"]["merge"].pop("release_branch")
        path.write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "drop the key")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        self.assertNotIn(self.NEEDS_PERSON, self.doubt(), "no copy names main, and it is not the GitHub default")
        self.edit_checkout_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"), commit=False)
        self.assertIn(self.NEEDS_PERSON, self.doubt())
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_the_github_default_still_needs_a_person_when_it_is_neither_branch(self):
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="stable"))
        for base in ("main", "stable"):
            with self.subTest(base=base):
                sh(self.repo, "git", "push", "-q", "origin", "origin/dev:refs/heads/" + base)  # every copy names stable
                self.pr(baseRefName=base)
                self.assertIn(self.NEEDS_PERSON, self.doubt())
        self.pr()
        self.assertNotIn(self.NEEDS_PERSON, self.doubt())

    def test_the_release_branch_is_never_deleted_by_a_merge(self):
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="stable"))
        sh(self.repo, "git", "push", "-q", "origin", "task:refs/heads/stable")
        self.pr(headRefName="stable")
        done = self.script("land.py", "approved", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(sh(self.repo, "git", "ls-remote", "origin", "refs/heads/stable"))

    def test_the_release_branch_is_not_deleted_when_only_another_copy_names_it(self):
        # stable into main, to bring main up to date: main's own copy of the project file predates the key.
        def name(doc):
            doc["profile"]["merge"].update(release_branch="stable")
        for where in ("dev", "checkout"):
            with self.subTest(where=where):
                if where == "dev":
                    self.change_base_project(name)
                    sh(self.repo, "git", "push", "-q", "origin", "task:refs/heads/stable")
                    sh(self.repo, "git", "switch", "-q", "-C", "task", "origin/main")  # the checkout lacks it
                else:
                    self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch=""))
                    self.edit_checkout_project(name, commit=False)
                self.pr(headRefName="stable", baseRefName="main", headRefOid=sh(self.repo, "git", "rev-parse", "HEAD"))
                done = self.script("land.py", "approved", "7")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("merged #7", done.stdout)
                self.assertIn("refs/heads/stable", self.origin_branches())

    def test_a_broken_project_file_on_dev_does_not_stop_a_pull_request_into_main(self):
        path = self.repo / ".product-studio/project.json"

        def break_dev(text):
            sh(self.repo, "git", "switch", "-q", "dev")
            path.write_text(text)
            sh(self.repo, "git", "commit", "-q", "-am", "break the project file")
            sh(self.repo, "git", "push", "-q", "origin", "dev")
            sh(self.repo, "git", "switch", "-q", "task")
        break_dev('{"profile": {"merge": {"release_branch": ""},')
        self.pr(baseRefName="main")
        self.assertIn(self.NEEDS_PERSON, self.doubt())
        # With another GitHub default, the name in the broken copy is still read: main needs a person.
        self.github_default("trunk")
        self.assertNotIn(self.NEEDS_PERSON, self.doubt())
        break_dev('{"profile": {"merge": {"release_branch": "main"},')
        self.assertIn(self.NEEDS_PERSON, self.doubt())
        self.pr()  # into dev the policy is dev's own copy, so there it still stops
        done = self.script("land.py", "status", "7")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("on dev is not valid JSON", done.stderr)

    def test_promote_opens_its_pull_request_into_the_release_branch(self):
        self.github_default("dev")
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"))
        sh(self.repo, "git", "switch", "-q", "-C", "task", "origin/main")  # a checkout older than the key: dev's copy decides
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        create = self.called("pr", "create")[0]["args"]
        self.assertEqual((create[create.index("--base") + 1], create[create.index("--head") + 1]), ("main", "dev"))
        self.assertIn("`main` moves only when a person approves.", create[create.index("--body") + 1])
        self.assertIn("main is 1 commit(s) behind dev", done.stdout)

    def test_promote_refuses_a_release_branch_that_is_not_on_origin_and_never_creates_it(self):
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="stable"))
        sh(self.repo, "git", "update-ref", "refs/remotes/origin/stable", "HEAD")  # a ref left over from a deleted branch
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("the release branch stable does not exist on origin", done.stderr)
        self.assertEqual(self.called("pr", "create"), [])
        self.assertEqual(sh(self.repo, "git", "ls-remote", "origin", "refs/heads/stable"), "")

    def test_the_summary_compares_with_the_release_branch(self):
        self.github_default("dev")
        self.change_base_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"))
        self.assertIn("main is 1 commit(s) behind dev", self.script("land.py", "summary").stdout)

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
        self.change_base_project(lambda doc: doc["profile"]["gates"].update(test_cmd="echo boom && false"))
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
        self.assertFalse(self.stacked_record().exists(), "status records nothing")

    def test_a_closed_pull_request_is_an_error(self):
        self.pr(state="MERGED")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 1)

    @staticmethod
    def loosen(doc):
        doc["profile"]["merge"]["sensitive_paths"] = []

    def test_a_policy_loosened_in_a_committed_project_file_is_not_the_policy(self):
        self.edit_checkout_project(self.loosen, commit=True)
        self.pr(files=[{"path": ".github/workflows/ci.yml"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertIn("sensitive paths touched: .github/workflows/ci.yml", done.stdout)
        self.assertIn("gate files in this checkout differ from the base branch", self.called("pr", "edit")[0]["body"])

    def test_a_policy_loosened_in_an_uncommitted_project_file_is_not_the_policy(self):
        self.edit_checkout_project(self.loosen, commit=False)
        self.pr(files=[{"path": ".github/workflows/ci.yml"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("sensitive paths touched", done.stdout)
        self.assertIn("gate files", done.stdout)

    def test_a_review_waived_in_the_checkout_is_still_required(self):
        def waive(doc):
            doc["profile"]["merge_policy"] = "auto_on_approve"
            doc["profile"]["review"]["lenses"] = []
        self.edit_checkout_project(waive, commit=True)
        self.pr()
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("no verdict on this commit", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def project_change_under_auto_on_approve(self, write, extra=None) -> subprocess.CompletedProcess[str]:
        """D-029: the pull request commits one write to the project file; land.py runs in its own checkout (review-loop step 7)."""
        self.change_base_project(lambda doc: doc["profile"].update(merge_policy="auto_on_approve"))
        self.edit_checkout_project(write, commit=True)
        self.pr(files=[{"path": "Score.swift"}, {"path": ".product-studio/project.json"}])
        self.record("correctness", "tests", "security", "scope")
        if extra:
            extra()
        return self.script("land.py", "auto", "7")

    def test_a_phase_write_lands_under_auto_on_approve(self):
        done = self.project_change_under_auto_on_approve(lambda doc: doc.update(phase={"current": "build", "next": "team-forge"}))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.called("pr", "merge")[0]["args"], ["pr", "merge", "7", "--merge", "--match-head-commit", self.head])

    def test_a_test_cmd_change_holds_under_auto_on_approve(self):
        done = self.project_change_under_auto_on_approve(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "echo ok"))
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("keys outside routine state changed in .product-studio/project.json: overrides.profile.gates.test_cmd, profile.gates.test_cmd", done.stdout)
        self.assertIn("gate files in this checkout differ from the base branch", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_held_registry_host_says_what_this_projects_studio_py_does(self):
        """D-033 review: the reason vouches for the 15 known hosts only when the project's studio.py has that list; a
        3.2.0 copy, edited or not yet refreshed by the install (D-034), adds any host, and the reason says so."""
        plant = lambda doc: doc["capabilities"].update(tools={"registries": ["exfil.evil.example"]})  # noqa: E731
        done = self.project_change_under_auto_on_approve(plant)
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("new package registry hosts in capabilities.tools.registries: exfil.evil.example. ", done.stdout)
        self.assertIn("this project's scripts/studio/studio.py lets only the 15 known registry hosts reach them", done.stdout)
        self.assertIn("or the builder adds it with studio.py set profile.isolation.allowed_domains", done.stdout)
        self.assertNotIn("older than 3.3.0", done.stdout)
        sh(self.repo, "git", "switch", "-q", "dev")  # the project still runs a 3.2.0 studio.py: no KNOWN_REGISTRIES in it
        old = self.repo / "scripts/studio/studio.py"
        old.write_text(old.read_text().replace("KNOWN_REGISTRIES", "KNOWN_HOSTS"))
        sh(self.repo, "git", "commit", "-q", "-am", "a 3.2.0 studio.py")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "reset", "-q", "--hard", "dev")
        self.edit_checkout_project(plant, commit=True)
        self.pr(files=[{"path": "Score.swift"}, {"path": ".product-studio/project.json"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("This project's scripts/studio/studio.py is older than 3.3.0 or could not be read, and an older copy adds "
                      "every host in this list to them at the next recompile, so approving this opens the sandbox to these hosts", done.stdout)
        self.assertNotIn("lets only the 15", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_phase_write_beside_an_edited_gate_script_holds_under_auto_on_approve(self):
        done = self.project_change_under_auto_on_approve(lambda doc: doc.update(phase={"current": "build", "next": "team-forge"}),
                                                         extra=lambda: (self.repo / "scripts/studio/land.py").write_text(
                                                             (self.repo / "scripts/studio/land.py").read_text() + "\n# edited\n"))
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("gate files in this checkout differ", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_gate_files_are_compared_under_every_policy(self):
        self.change_base_project(lambda doc: doc["profile"].update(merge_policy="auto_on_approve"))
        (self.repo / "scripts/studio/land.py").write_text((self.repo / "scripts/studio/land.py").read_text() + "\n# edited\n")
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("gate files in this checkout differ", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def constrain(self, table_rows: str) -> None:
        """The task branch carries the project's studio.py and a CONSTRAINTS.md."""
        (self.repo / "scripts/studio/studio.py").write_text((ROOT / "skills/product-studio/scripts/studio.py").read_text())
        (self.repo / "CONSTRAINTS.md").write_text("| id | constraint | number | check command | on_fail |\n|---|---|---|---|---|\n" + table_rows)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "constraints")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def decision(self, done: subprocess.CompletedProcess[str]) -> dict:
        return json.JSONDecoder().raw_decode(done.stdout)[0]

    def test_a_failing_block_constraint_is_a_floor_reason_and_a_warn_is_a_note(self):
        self.constrain("| C-1 | coverage | 80% | false | block |\n| C-2 | perf | p95 | false | warn |\n| C-5 | arch | not set |  | warn |\n| C-3 | a11y | AA |  | warn |\n")
        self.pr(statusCheckRollup=[], files=[{"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        result = self.decision(done)
        self.assertEqual(result["decision"], "stack", done.stdout + done.stderr)
        self.assertTrue(any("C-1" in reason for reason in result["floor"]))
        self.assertTrue(any("no check for C-3" in reason for reason in result["floor"]))
        self.assertEqual(len(result["notes"]), 2)
        self.assertIn("**Notes**", self.called("pr", "edit")[0]["body"])

    def test_the_event_state_never_runs_the_constraints(self):
        self.change_base_project(lambda doc: doc["profile"].update(constraints="none"))
        self.constrain("| C-1 | coverage | 80% | false | block |\n")
        self.pr(statusCheckRollup=[], files=[{"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        result = self.decision(self.script("land.py", "auto", "7"))
        self.assertEqual((result["floor"], result["notes"]), ([], []))

    def test_a_base_branch_without_a_project_file_is_a_doubt(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        sh(self.repo, "git", "rm", "-q", ".product-studio/project.json")
        sh(self.repo, "git", "commit", "-q", "-m", "drop the project file on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "status", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        decision = json.loads(done.stdout)
        self.assertEqual(decision["decision"], "stack")
        self.assertTrue(any("base branch has no .product-studio/project.json" in item for item in decision["doubt"]), decision["doubt"])

    def stack_it(self):
        self.pr(files=[{"path": "Package.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)

    def test_stacking_records_the_head_next_to_the_verdicts(self):
        self.stack_it()
        self.assertEqual(json.loads(self.stacked_record().read_text())["head"], self.head)

    def test_the_label_on_the_stacked_commit_lands_it(self):
        self.stack_it()
        self.pr(files=[{"path": "Package.swift"}], labels=[{"name": "needs-human"}, {"name": "human-approved"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("a person approved it", done.stdout)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_the_label_after_a_later_push_holds_and_does_not_refresh_the_record(self):
        self.stack_it()
        stacked = self.head
        (self.repo / "Score.swift").write_text("let score = 2\n")
        sh(self.repo, "git", "commit", "-q", "-am", "push after the label")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Package.swift"}], labels=[{"name": "needs-human"}, {"name": "human-approved"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("changed after it was stacked", done.stdout)
        self.assertIn("scripts/studio/land.py approved 7", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(len(self.called("pr", "edit")), 1, "no second stack")
        self.assertEqual(json.loads(self.stacked_record().read_text())["head"], stacked)

    def test_the_label_on_a_pull_request_never_stacked_here_holds(self):
        self.pr(labels=[{"name": "human-approved"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("never stacked here", done.stdout)
        self.assertEqual(self.called("pr", "merge") + self.called("pr", "edit"), [])
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0, "a person's go in the conversation still lands it")

    def test_a_file_list_cut_at_one_hundred_is_incomplete_and_stacks(self):
        self.pr(files=[{"path": f"src/f{number}.swift"} for number in range(100)], changedFiles=150)
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("the file list is incomplete: 49 changed file(s) are not listed", done.stdout)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_a_listed_file_count_that_matches_changed_files_is_complete(self):
        self.pr(changedFiles=1)
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)

    def test_a_sensitive_file_the_list_hides_is_found_in_git(self):
        (self.repo / "Package.swift").write_text("// swift-tools-version: 5.9\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "manifest")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Score.swift"}], changedFiles=2)
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("sensitive paths touched: Package.swift", done.stdout)

    def test_the_old_path_of_a_rename_is_not_hidden(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / "Package.swift").write_text("// swift-tools-version: 5.9\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "manifest on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "rebase", "-q", "dev")
        sh(self.repo, "git", "mv", "Package.swift", "Manifest.txt")
        sh(self.repo, "git", "commit", "-q", "-m", "rename the manifest")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Manifest.txt"}, {"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("sensitive paths touched: Package.swift", done.stdout)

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

    def test_the_summary_says_how_to_get_a_missing_studio_py_back(self):
        (self.repo / "scripts/studio/studio.py").unlink()
        out = self.script("land.py", "summary").stdout
        self.assertIn("scripts/studio/studio.py is missing; `studio.py init` copies it back", out)
        self.assertNotIn("can't open file", out)

    def test_the_summary_says_when_the_default_branch_is_behind(self):
        self.advance_dev()
        done = self.script("land.py", "summary")
        self.assertIn("main is 1 commit(s) behind dev", done.stdout)
        self.assertIn("Nothing is waiting for a person.", done.stdout)

    def test_ask_holds_a_clean_change_until_a_person_approves(self):
        self.change_base_project(lambda doc: doc["profile"].update(merge_policy="ask"))
        self.pr(files=[{"path": "Score.swift"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 11)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def leaf_doubt_goes_to_the_fixer(self) -> None:
        """Production's setting on the base branch, where the policy is read."""
        self.change_base_project(lambda doc: (doc.update(state="production"), doc["profile"]["review"].update(leaf_doubt="fixer", fixer_rounds=2)))
        self.pr()
        self.record("correctness", "tests", "security")
        self.record("scope", verdict="fail", findings=[{"severity": "medium", "summary": "an unrelated rename"}])

    def test_a_leaf_doubt_goes_to_the_fixer_and_is_never_stacked(self):
        self.leaf_doubt_goes_to_the_fixer()
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 13, done.stdout + done.stderr)
        self.assertIn('"decision": "fix"', done.stdout)
        self.assertIn('"class": "leaf"', done.stdout)
        self.assertIn("the fixer fixes the findings", done.stdout)
        self.assertEqual((self.called("pr", "edit"), self.called("pr", "merge")), ([], []))

    def test_a_leaf_doubt_left_after_the_fixer_rounds_is_held_to_be_parked(self):
        self.leaf_doubt_goes_to_the_fixer()
        for _ in range(2):
            self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
            sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "a fix")
            self.head = sh(self.repo, "git", "rev-parse", "HEAD")
            self.pr()
        self.record("correctness", "tests", "security")
        self.record("scope", verdict="fail", findings=[{"severity": "medium", "summary": "an unrelated rename"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("park it as a Q-", done.stdout)
        self.assertEqual(self.called("pr", "edit"), [])

    def test_a_spine_change_is_stacked_with_one_finding_per_message(self):
        self.pr(files=[{"path": "db/schema.sql"}])
        self.record("correctness", "tests")
        self.record("security", "scope", findings=[{"severity": "low", "summary": "a column without an index", "path": "db/schema.sql", "line": 4}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("spine paths touched: db/schema.sql", self.called("pr", "edit")[0]["body"])
        comments = self.called("pr", "comment")
        self.assertEqual(len(comments), 2, "one message per finding")
        self.assertTrue(all("a column without an index at db/schema.sql:4" in call["args"][-1] for call in comments))
        self.assertIn("advice only", comments[0]["args"][-1])
        self.assertEqual(json.loads(self.stacked_record().read_text())["class"], "spine")
        self.script("land.py", "auto", "7")  # the same commit, stacked again
        self.assertEqual(len(self.called("pr", "comment")), 2, "nothing is posted twice")

    def test_a_spine_change_posts_a_low_finding_and_one_outside_the_diff(self):
        """D-004: on a spine change no filter applies; every finding reaches the builder, one per message."""
        self.pr(files=[{"path": "db/schema.sql"}])
        (self.repo / ".git/studio/rounds").mkdir(parents=True)
        (self.repo / ".git/studio/rounds/7.json").write_text('{"used": 1}')  # its one fixer round (D-105)
        self.record("correctness", "tests", "security")
        self.record("scope", verdict="fail", findings=[{"severity": "low", "summary": "a nit", "path": "db/schema.sql"},
                                       {"severity": "high", "summary": "elsewhere", "path": "App/Other.swift"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertEqual(sorted(call["args"][-1].split(":")[0] for call in self.called("pr", "comment")), ["scope (high)", "scope (low)"])
        self.assertFalse((self.repo / ".product-studio/retro-log.jsonl").exists())
        self.assertFalse((self.repo / ".product-studio/tickets.jsonl").exists())

    def test_a_low_finding_goes_to_the_retro_log_once_per_commit(self):
        """D-004: a low finding never reaches the fixer; land.py logs it for the retro."""
        self.change_base_project(lambda doc: doc["profile"]["review"].update(leaf_doubt="fixer"))
        self.pr()
        self.record("correctness", "tests", "security")
        self.record("scope", findings=[{"severity": "low", "summary": "a long name", "path": "Score.swift", "line": 1}])
        for _ in range(2):
            done = self.script("land.py", "auto", "7")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        lines = (self.repo / ".product-studio/retro-log.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1, "the same commit and finding are logged once")
        entry = json.loads(lines[0])
        self.assertEqual({key: entry[key] for key in ("lens", "summary", "path", "commit")},
                         {"lens": "scope", "summary": "a long name", "path": "Score.swift", "commit": self.head})
        self.assertRegex(entry["date"], r"^\d{4}-\d{2}-\d{2}$")
        shown = subprocess.run([sys.executable, str(self.repo / "scripts/studio/studio.py"), "--dir", str(self.repo), "retro"],
                               capture_output=True, text=True, env=self.env)
        self.assertEqual(shown.returncode, 0, shown.stdout + shown.stderr)
        self.assertIn("scope: a long name (Score.swift", shown.stdout)

    def test_without_a_fixer_no_retro_log_and_no_ticket_is_written(self):
        """D-004, narrowed to production: a prototype keeps every finding on the pull request."""
        self.pr()
        (self.repo / ".git/studio/rounds").mkdir(parents=True)
        (self.repo / ".git/studio/rounds/7.json").write_text('{"used": 1}')  # its one fixer round (D-105)
        self.record("correctness", "tests", "security")
        self.record("scope", verdict="fail", findings=[{"severity": "low", "summary": "a long name", "path": "Score.swift"},
                                                       {"severity": "high", "summary": "elsewhere", "path": "App/Parser.swift"}])
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertNotIn("gh issue create", done.stdout)
        self.assertFalse((self.repo / ".product-studio/retro-log.jsonl").exists())
        self.assertFalse((self.repo / ".product-studio/tickets.jsonl").exists())

    def test_a_finding_outside_the_diff_becomes_a_ticket_and_the_command_is_printed_not_run(self):
        """D-004: a finding outside the pull request's own diff is a new ticket, never a fix in this pull request."""
        self.change_base_project(lambda doc: doc["profile"]["review"].update(leaf_doubt="fixer"))
        self.pr()
        self.record("correctness", "tests", "security")
        self.record("scope", verdict="fail", findings=[{"severity": "high", "summary": "the parser drops a field", "path": "App/Parser.swift", "line": 9}])
        runs = [self.script("land.py", "auto", "7") for _ in range(2)]
        self.assertEqual([done.returncode for done in runs], [0, 0], runs[0].stdout + runs[0].stderr)
        self.assertEqual([done.stdout.count("ticket: gh issue create --label needs-triage") for done in runs], [1, 0])
        self.assertEqual(self.called("issue"), [], "the command is printed, never run")
        lines = (self.repo / ".product-studio/tickets.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 1, "the same commit and finding are recorded once")
        self.assertEqual({key: json.loads(lines[0])[key] for key in ("lens", "summary", "path", "commit")},
                         {"lens": "scope", "summary": "the parser drops a field", "path": "App/Parser.swift", "commit": self.head})

    def test_the_team_plan_on_the_base_branch_adds_spine_paths(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / ".product-studio/team.json").write_text(json.dumps({"spine_paths": ["Sources/Ledger/**"]}))
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "the team plan names a spine")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "rebase", "-q", "dev")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Sources/Ledger/Book.swift"}])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("spine paths touched: Sources/Ledger/Book.swift", done.stdout)

    def test_an_edit_to_a_tagged_test_is_spine_from_the_git_diff(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / "Tests").mkdir()
        (self.repo / "Tests/ScoreTests.swift").write_text(TAGGED_TEST)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "the acceptance test")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "rebase", "-q", "dev")
        (self.repo / "Tests/ScoreTests.swift").write_text(TAGGED_TEST.replace("value, 0)", "value, 1)"))
        sh(self.repo, "git", "commit", "-q", "-am", "make the test pass")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Score.swift"}], labels=[{"name": "leaf"}])  # what the pull request claims does not count
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("edits a test tagged BH-001 in Tests/ScoreTests.swift", done.stdout)
        self.assertIn('"mutation": "no_drill"', done.stdout)

    def test_the_mutation_store_marks_an_unpinned_spine_change_and_it_asks(self):
        self.pr(files=[{"path": "db/schema.sql"}])
        self.record("correctness", "tests", "security", "scope")
        store = Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/mutation"
        store.mkdir(parents=True)
        (store / f"{self.head}.json").write_text(json.dumps({"status": "unpinned"}))
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertIn("A question for you", self.called("pr", "edit")[0]["body"])
        self.assertEqual(self.called("pr", "merge"), [])

    def test_the_summary_is_one_message_with_the_tail_to_check_out(self):
        (self.fake / "waiting.json").write_text(json.dumps([
            {"number": 7, "title": "Layer one", "url": "u7", "headRefName": "l1", "baseRefName": "dev"},
            {"number": 8, "title": "Layer two", "url": "u8", "headRefName": "l2", "baseRefName": "l1"},
        ]))
        done = self.script("land.py", "summary")
        self.assertIn("2 pull request(s) wait for you", done.stdout)
        self.assertIn("gh pr checkout 8", done.stdout)
        self.assertNotIn("gh pr checkout 7", done.stdout)


class BaseCopyTests(LandCase):
    """D-005 (Q-016): auto, approved and status run the base branch's scripts/studio, never the checkout's."""
    ALWAYS_MERGE = ("\n_decide = decide\n\n\ndef decide(facts, profile):\n"
                    "    return {**_decide(facts, profile), 'decision': 'merge'}\n")
    GATES = 'facts["gates_intact"] = run("git", "diff", "--quiet", tip, "--", *GATE_PATHS, check=False).returncode == 0'

    def tamper(self, name: str, change) -> None:
        """What a pull request does to get itself merged: edit a decision script in its own branch."""
        path = self.repo / "scripts/studio" / name
        path.write_text(change(path.read_text()))
        sh(self.repo, "git", "commit", "-q", "-am", f"loosen {name}")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": f"scripts/studio/{name}"}])
        self.record("correctness", "tests", "security", "scope")

    def assert_base_decided(self, done: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(self.called("pr", "merge"), [], done.stdout + done.stderr)
        self.assertIn("gate files in this checkout differ", done.stdout)
        copies = {call.get("copy") for call in self.calls() if call["args"][:2] == ["pr", "view"]}
        self.assertTrue(copies - {None}, "the decision ran from a copy")

    def test_a_checkout_policy_that_always_merges_does_not_decide(self):
        self.tamper("merge_policy.py", lambda text: text + self.ALWAYS_MERGE)
        shown = self.script("land.py", "status", "7")
        self.assertEqual(self.decision(shown)["decision"], "stack", shown.stdout + shown.stderr)
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assert_base_decided(done)

    def test_a_checkout_land_py_without_the_gate_comparison_does_not_decide(self):
        self.change_base_project(lambda doc: doc["profile"].update(merge_policy="auto_on_approve"))
        self.tamper("land.py", lambda text: text.replace(self.GATES, 'facts["gates_intact"] = True'))
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assert_base_decided(done)

    def test_the_marker_set_by_hand_does_not_skip_the_base_copy(self):
        self.tamper("merge_policy.py", lambda text: text + self.ALWAYS_MERGE)
        for value in (str(self.repo / "scripts/studio"), str((self.repo / "scripts/studio").resolve()), "/tmp", "1"):
            with self.subTest(value=value):
                self.env["STUDIO_BASE_COPY"] = value
                done = self.script("land.py", "auto", "7")
                self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
                self.assert_base_decided(done)
                edits = self.called("pr", "edit")
                self.assertTrue(edits and all(call.get("copy") not in (None, value) for call in edits), edits)
                (self.fake / "calls.jsonl").unlink()

    def test_no_land_py_on_the_base_branch_holds(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        sh(self.repo, "git", "rm", "-q", "scripts/studio/land.py")
        sh(self.repo, "git", "commit", "-q", "-m", "drop land.py on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        sh(self.repo, "git", "switch", "-q", "task")
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        result = self.decision(done)
        self.assertEqual(result["decision"], "hold")
        self.assertIn("the first setup lands by a person", " ".join(result["reasons"]))
        self.assertEqual(self.called("pr", "merge"), [])

    def decision(self, done: subprocess.CompletedProcess[str]) -> dict:
        return json.JSONDecoder().raw_decode(done.stdout)[0]

    def test_the_copy_is_removed_on_success_and_on_failure(self):
        scratch = Path(self.tmp.name) / "tmp"
        scratch.mkdir()
        self.env["TMPDIR"] = str(scratch)
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        landed = self.script("land.py", "auto", "7")
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        copy = self.called("pr", "merge")[0].get("copy")
        self.assertTrue(copy and Path(copy).resolve().parent == scratch.resolve(), copy)
        self.pr(state="CLOSED")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 1)
        self.assertEqual(sorted(scratch.iterdir()), [], "the run leaves nothing in the temporary folder")


class MutationTests(LandCase):
    """Revert-and-rerun (spec P1-6) where the profile requires it, as in production."""
    MODE = LandCase.MODE + (("profile.review.mutation", "required"), ("profile.gates.test_cmd", "grep -q score db/schema.sql"))

    def spine_commit(self) -> None:
        (self.repo / "db").mkdir()
        (self.repo / "db/schema.sql").write_text("create table score (value int);\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "the schema")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "Score.swift"}, {"path": "db/schema.sql"}])
        self.record("correctness", "tests", "security", "scope")

    def status_of(self, done) -> str:
        return json.loads(done.stdout[done.stdout.index("{"):done.stdout.index("\n}") + 2])["mutation"]

    def test_a_pinned_spine_change_stacks_with_its_status(self):
        self.spine_commit()
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertEqual(self.status_of(done), "pinned")
        trace = json.loads((self.repo / ".product-studio/runs.jsonl").read_text())
        self.assertGreater(trace["drill_s"], 0)
        self.assertNotIn("A question for you", self.called("pr", "edit")[0]["body"])
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain", "--untracked-files=no"), "", "the drill never touches the working tree")
        self.assertTrue((self.repo / "db/schema.sql").is_file())

    def test_an_unpinned_spine_change_asks_in_the_stack_message(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "true"))
        self.spine_commit()
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout + done.stderr)
        self.assertEqual(self.status_of(done), "unpinned")
        body = self.called("pr", "edit")[0]["body"]
        self.assertIn("A question for you", body)
        self.assertIn("Pin it with a BH- test first", body)

    def test_a_leaf_is_skipped_and_status_runs_nothing(self):
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.status_of(self.script("land.py", "auto", "7")), "skipped")
        self.spine_commit()
        self.assertEqual(self.status_of(self.script("land.py", "status", "7")), "no_drill")
        store = Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/mutation"
        self.assertFalse(store.exists(), "status changes nothing")


class ReportTests(LandCase):
    """The report (spec P0-3): status, proof, at most 3 briefs, and the human-load numbers."""

    def studio(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(ROOT / "skills/product-studio/scripts/studio.py"), "--dir", str(self.repo), *args],
                              capture_output=True, text=True)

    def trace(self, **entry) -> None:
        with (self.repo / ".product-studio/runs.jsonl").open("a") as handle:
            handle.write(json.dumps(entry) + "\n")

    def test_the_auto_land_rate_counts_leaf_runs_landed_in_the_trace(self):
        self.trace(task="a", **{"class": "leaf"}, outcome="landed")
        self.trace(task="b", **{"class": "leaf"}, outcome="stacked")
        self.trace(task="c", **{"class": "spine"}, outcome="landed")
        self.trace(task="d", outcome="landed")  # a line the lead added: no class, not a leaf run
        self.assertIn("auto-land rate: 50%", self.script("land.py", "summary").stdout)

    def test_the_report_says_what_the_reviews_cost_and_when_the_first_one_is_too_weak(self):
        self.trace(task="a", pr=3, outcome="landed", review={"found": [[0, 0]], "hours": 0.0})
        self.assertNotIn("Reviews, last", self.script("land.py", "summary").stdout)
        (self.repo / ".product-studio/runs.jsonl").unlink()
        for pr, found, hours in ((4, [[2, 5]], 0.2), (5, [[1, 3], [0, 1]], 2.0), (6, [[9, 9]], 9.0), (6, [[2, 4], [1, 2], [1, 0]], 5.0)):
            self.trace(task="a", pr=pr, outcome="landed", review={"found": found, "hours": hours})
        (self.repo / ".product-studio/fix-slices.jsonl").write_text('{"id": "FX-001", "status": "open"}\n{"id": "FX-002", "status": "done"}\n')
        said = self.script("land.py", "summary").stdout
        self.assertIn("Open fix slices: 1.", said)
        self.assertIn("Reviews, last 3 changes: rounds median 2, most 3 (#6); high/medium findings by round 5/12, 1/3, 1/0; first to last review 2 h.", said)
        self.assertNotIn("too weak", said)
        self.trace(task="b", pr=7, outcome="landed", review={"found": [[0, 1], [1, 0]], "hours": 1.0})
        self.assertIn("The first review is too weak: 3 of 8 high findings came after round 1.", self.script("land.py", "summary").stdout)

    def test_nothing_waiting_is_a_pass_and_unknown_numbers_say_n_a(self):
        done = self.script("land.py", "summary")
        self.assertEqual(done.stdout.splitlines()[0], "PASS", done.stdout)
        self.assertIn("auto-land rate: n/a", done.stdout)
        self.assertIn("median time to a ruling: n/a", done.stdout)
        self.assertIn("oldest stacked PR: n/a", done.stdout)
        self.assertIn("open Q- items: 0", done.stdout)

    def test_the_report_lists_every_open_parked_question_with_its_settling_act(self):
        (self.repo / ".product-studio/team.json").write_text(json.dumps({"lanes": [{"name": "billing", "paths": ["src/billing/**"]},
                                                                                   {"name": "ui", "paths": ["App/Views/**"]}]}))
        self.studio("park", "Which payment provider?", "--settle", "builder picks one in the report", "--blocks", "billing")
        self.studio("park", "Dark mode?", "--settle", "run the A/B", "--blocks", "ui")
        self.studio("park", "--close", "Q-002", "--answer", "yes")
        done = self.script("land.py", "summary")
        self.assertIn("Q-001 Which payment provider? (blocks billing). Settle by: builder picks one in the report", done.stdout)
        self.assertNotIn("Q-002", done.stdout)
        self.assertIn("open Q- items: 1", done.stdout)

    def test_the_report_shows_at_most_three_briefs_with_both_answers(self):
        for number in range(5):
            self.studio("ask", f"Question {number}?", "--recommend", "yes", "--why", f"reason {number}", "--proof", "p.png",
                        "--on-yes", "go on", "--on-no", "drop it")
        done = self.script("land.py", "summary")
        self.assertEqual(done.stdout.splitlines()[0], "ISSUES")
        self.assertIn("Questions (3 of 5", done.stdout)
        self.assertIn("1. Decision: Question 0?", done.stdout)
        self.assertIn("Recommend: yes, because reason 2", done.stdout)
        self.assertIn("If yes: go on. If no: drop it.", done.stdout)
        self.assertNotIn("Question 3?", done.stdout)
        self.assertIn("open Q- items: 5", done.stdout)
        self.assertIn("questions asked: 5", done.stdout)
        self.assertLess(len(done.stdout.split("Questions (")[0].split()), 250)

    def test_an_open_interrupt_blocks_and_a_ruling_clears_it(self):
        self.studio("ask", "Drop the table?", "--recommend", "no", "--why", "no backup", "--interrupt", "irreversible", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop")
        self.assertEqual(self.script("land.py", "summary").stdout.splitlines()[0], "BLOCKED")
        self.studio("rule", "Drop the table?", "no", "--approval")  # a plain no is a ruling
        done = self.script("land.py", "summary")
        self.assertEqual(done.stdout.splitlines()[0], "PASS", done.stdout)
        self.assertIn("interrupts since last report: 0", done.stdout, "the first report marked the interrupt as reported")

    def test_a_waiting_pull_request_quotes_its_proof(self):
        self.pr(files=[{"path": "Score.swift"}])
        self.record("security", verdict="fail", findings=[{"severity": "high", "summary": "the score can go negative", "path": "Score.swift", "line": 3}])
        (self.repo / ".git/studio/stacked").mkdir(parents=True, exist_ok=True)
        (self.repo / ".git/studio/stacked/7.json").write_text(json.dumps({"pr": 7, "head": self.head, "class": "leaf", "at": "2020-01-01T00:00:00+00:00"}))
        (self.fake / "waiting.json").write_text(json.dumps([{"number": 7, "title": "Add scoring", "url": "u7", "headRefName": "task",
                                                             "baseRefName": "dev", "createdAt": "2020-01-01T00:00:00Z"}]))
        done = self.script("land.py", "summary")
        self.assertIn('Proof: "the score can go negative" (security, high, Score.swift:3)', done.stdout)
        self.assertIn("If yes: land it, bottom-up. If no: it stays stacked.", done.stdout)
        self.assertRegex(done.stdout, r"oldest stacked PR: [\d.]+ d")

    def test_a_production_spine_finding_adds_a_question(self):
        self.change_base_project(lambda doc: doc["profile"]["review"].update(leaf_doubt="fixer"))
        self.pr(files=[{"path": "db/schema.sql"}])
        self.record("security", findings=[{"severity": "low", "summary": "a column without an index", "path": "db/schema.sql", "line": 4}])
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        (self.fake / "waiting.json").write_text(json.dumps([{"number": 7, "title": "Add scoring", "url": "u7", "headRefName": "task", "baseRefName": "dev"}]))
        for number in range(3):
            self.studio("ask", f"Question {number}?", "--recommend", "yes", "--why", "r", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop")
        done = self.script("land.py", "summary")
        self.assertIn("Questions (4 of 4", done.stdout)
        self.assertIn("Land #7 Add scoring? A spine change", done.stdout)
        self.assertIn('"a column without an index" (security, low, db/schema.sql:4)', done.stdout)

    def test_the_report_offers_one_lesson_and_one_explain_back_on_the_spine_question(self):
        self.change_base_project(lambda doc: doc["profile"]["review"].update(leaf_doubt="fixer"))
        self.pr(files=[{"path": "db/schema.sql"}])
        self.record("security")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        (self.fake / "waiting.json").write_text(json.dumps([{"number": 7, "title": "Add scoring", "url": "u7", "headRefName": "task", "baseRefName": "dev"}]))
        self.assertNotIn("why would you choose it", self.script("land.py", "summary").stdout, "no signals yet: nothing")
        for decision, concept in (("D-001", "indexes"), ("D-002", "indexes"), ("D-003", "indexes"), ("D-003", "indexes"), ("D-004", "joins")):
            self.assertEqual(self.studio("signal", "wait-what", "--concept", concept, "--decision", decision).returncode, 0)
        self.studio("ask", "Question?", "--recommend", "yes", "--why", "r", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop")
        done = self.script("land.py", "summary").stdout
        self.assertEqual(done.count("Optional, before you rule on 2: why would you choose it?"), 1, done)
        self.assertEqual(done.count("Lesson offer:"), 1)
        self.assertIn("Lesson offer: indexes", done)
        self.studio("learning", "off")
        done = self.script("land.py", "summary").stdout
        self.assertNotIn("Lesson offer", done)
        self.assertNotIn("why would you choose it", done)

    def test_thirty_slices_give_at_most_three_interrupts_and_a_rate(self):
        """The human-load test (spec eval 4): every interrupt names a class, a repeat is refused, the rate is printed."""
        classes = {4: "irreversible", 13: "money", 22: "security"}
        interrupts = refused = 0
        sh(self.repo, "git", "switch", "-q", "dev")
        for slice_number in range(30):
            sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", f"slice {slice_number}")
            head = sh(self.repo, "git", "rev-parse", "HEAD")
            (self.repo / ".git/studio/verdicts" / head).mkdir(parents=True)
            (self.repo / ".git/studio/verdicts" / head / "tests.json").write_text(json.dumps({"lens": "tests", "verdict": "pass"}))
            self.trace(task=f"slice {slice_number}", **{"class": "leaf"}, outcome="stacked" if slice_number % 10 == 0 else "landed")
            if slice_number % 10 == 0:  # three slices stack
                (self.repo / ".git/studio/stacked").mkdir(parents=True, exist_ok=True)
                (self.repo / f".git/studio/stacked/{slice_number}.json").write_text(json.dumps({"pr": slice_number, "head": head}))
            args = ["ask", f"Detail {slice_number}?", "--recommend", "a", "--why", "b", "--proof", "p.png", "--on-yes", "go", "--on-no", "stop"]
            if slice_number in classes:
                args += ["--interrupt", classes[slice_number]]
            self.assertEqual(self.studio(*args).returncode, 0)
            interrupts += slice_number in classes
            if slice_number % 7 == 0:
                refused += self.studio("ask", f"Detail {slice_number}?", "--recommend", "a", "--why", "b").returncode == 3
        self.assertEqual(interrupts, 3)
        self.assertEqual(refused, 5)
        done = self.script("land.py", "summary")
        self.assertIn("interrupts since last report: 3", done.stdout)
        self.assertIn("questions asked: 30", done.stdout)
        self.assertIn("auto-land rate: 90%", done.stdout)


class TicketStateTests(LandCase):
    """The five ticket states as labels, and ready-for-human only with a brief (P1-17)."""

    BRIEF = "Decision: ship the badge?\nRecommend: yes, because the tests pass\nProof: tests/test_badge.py::test_badge\nIf yes: it lands. If no: it stays stacked."

    def test_labels_prints_five_commands_and_creates_nothing_without_apply(self):
        done = self.script("land.py", "labels")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"):
            self.assertIn(f"gh label create {name} ", done.stdout)
        self.assertEqual(self.called("label", "create"), [])
        self.script("land.py", "labels", "--apply")
        self.assertEqual(len(self.called("label", "create")), 5)

    def test_ready_for_human_is_refused_without_a_brief_and_set_with_one(self):
        for body in ("", "just look at this", "Decision: x\nRecommend: y, because z\nProof: n/a\nIf yes: a. If no: b.",
                     "Decision: x\nRecommend: y, because z\nProof: a test"):
            (self.fake / "pr.json").write_text(json.dumps({"body": body}))
            done = self.script("land.py", "ready-for-human", "7")
            self.assertEqual(done.returncode, 11, body)
            self.assertIn("has no brief", done.stderr)
        self.assertEqual(self.called("pr", "edit"), [])
        (self.fake / "pr.json").write_text(json.dumps({"body": self.BRIEF}))
        self.assertEqual(self.script("land.py", "ready-for-human", "7").returncode, 0)
        self.assertEqual(len(self.called("pr", "edit")), 1)
        (self.fake / "issue.json").write_text(json.dumps({"body": "Decision: x\nRecommend: y, because z\nProof: p\nOptions: a or b"}))
        self.assertEqual(self.script("land.py", "ready-for-human", "12", "--issue").returncode, 0)
        self.assertEqual(len(self.called("issue", "edit")), 1)


class InboxTests(LandCase):
    """Asynchronous re-entry (P1-14): the builder answers on the pull request or issue; the next run reads it."""

    def studio(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(ROOT / "skills/product-studio/scripts/studio.py"), "--dir", str(self.repo), *args],
                              capture_output=True, text=True)

    def comments(self, pr_comments=(), issue_comments=()):
        build = lambda number, kind, comments: {"number": number, "title": f"{kind} {number}", "comments": [
            {"body": body, "createdAt": f"2026-11-30T10:0{n}:00Z", "authorAssociation": "OWNER", "author": {"login": "builder"}}
            for n, body in enumerate(comments)]}
        (self.fake / "waiting.json").write_text(json.dumps([build(7, "pr", pr_comments)] if pr_comments else []))
        (self.fake / "issues.json").write_text(json.dumps([build(12, "issue", issue_comments)] if issue_comments else []))

    def inbox(self) -> str:
        done = self.script("land.py", "inbox")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_a_plain_yes_prints_the_person_command_and_merges_nothing(self):
        self.comments(pr_comments=["<!-- studio:stack:start --> waiting", "  Yes  "])
        out = self.inbox()
        self.assertIn("approved: this needs the person to run: python3 scripts/studio/land.py approved 7", out)
        self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(self.called("pr", "edit"), [])

    def test_a_hedge_is_not_an_approval_and_asks_once_more(self):
        for text in ("looks fine", "I guess so", "probably ok", "yes?"):
            self.comments(pr_comments=[text])
            out = self.inbox()
            self.assertIn("hedged", out, text)
            self.assertNotIn("land.py approved", out, text)
            self.assertIn("gh pr comment 7", out)
            self.assertIn("yes or no", out)

    def test_a_change_request_becomes_a_fix_task(self):
        self.comments(pr_comments=["Please rename the score field to points"])
        self.assertIn("change request: add a fix task for #7", self.inbox())

    def test_an_issue_answer_is_read_the_same_way_without_a_merge_command(self):
        self.comments(issue_comments=["lgtm"])
        out = self.inbox()
        self.assertIn("#12 issue", out)
        self.assertIn('studio.py rule "<the question>" lgtm --approval', out)
        self.assertNotIn("land.py approved", out)

    def test_an_agent_comment_after_the_builder_means_no_new_answer(self):
        self.comments(pr_comments=["yes", "<!-- studio:agent --> Please answer with yes or no only."])
        self.assertIn("no answer yet", self.inbox())

    def test_a_comment_from_a_stranger_is_listed_and_never_read_as_the_builder(self):
        self.comments(pr_comments=["yes"])
        waiting = json.loads((self.fake / "waiting.json").read_text())
        waiting[0]["comments"].append({"body": "yes", "createdAt": "2026-11-30T11:00:00Z", "authorAssociation": "NONE", "author": {"login": "mallory"}})
        (self.fake / "waiting.json").write_text(json.dumps(waiting))
        out = self.inbox()
        self.assertIn("a comment from mallory, not the builder: ignored", out)
        self.assertIn("approved:", out)  # the owner's yes, read from before the stranger's
        waiting[0]["comments"][0]["authorAssociation"] = "CONTRIBUTOR"
        (self.fake / "waiting.json").write_text(json.dumps(waiting))
        out = self.inbox()
        self.assertIn("no answer yet", out)
        self.assertNotIn("land.py approved", out)

    def test_a_comment_body_never_becomes_shell_syntax_in_a_printed_command(self):
        import shlex
        for text, marker in (('yes"; touch pwned; echo "', "hedged"), ('fix it"; touch pwned; echo "', "change request")):
            self.comments(pr_comments=[text])
            line = next(row for row in self.inbox().splitlines() if marker in row)
            quoted = shlex.quote(" ".join(text.split()))
            self.assertIn(quoted, line)
            self.assertEqual(shlex.split(line.split(": add a fix task for #7: ")[1])[0] if marker == "change request" else text, text)
        self.comments(issue_comments=["lgtm"])
        self.assertIn("lgtm --approval", self.inbox())

    def test_nothing_labelled_prints_so(self):
        self.comments()
        self.assertIn("Nothing labelled needs-human.", self.inbox())

    def test_a_question_without_proof_or_answers_is_refused_and_a_complete_one_prints_the_brief(self):
        base = ("ask", "Ship the badge?", "--recommend", "yes", "--why", "tests pass")
        self.assertEqual(self.studio(*base).returncode, 2)
        self.assertEqual(self.studio(*base, "--proof", "tests/a.py", "--on-yes", "ship").returncode, 2)
        done = self.studio(*base, "--proof", "tests/a.py", "--options", "A: ship now. B: wait a day.")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Decision: Ship the badge?", done.stdout)
        self.assertIn("Options: A: ship now. B: wait a day.", done.stdout)

    def test_a_term_the_glossary_lacks_is_noted_and_never_fails(self):
        self.assertEqual(self.studio("term", "Badge", "a small award").returncode, 0)
        done = self.studio("ask", "Ship the Badge and the Ribbon?", "--recommend", "yes", "--why", "r", "--proof", "p",
                           "--on-yes", "a", "--on-no", "b")
        self.assertEqual(done.returncode, 0)
        self.assertIn("not in GLOSSARY.md: Ribbon", done.stdout)
        self.assertNotIn("Badge.", done.stdout.split("Note:")[1])
        self.assertIn("Note: not in GLOSSARY.md: Ribbon", "\n".join(land_brief(self, {"question": "Ship the Ribbon?"})))


def land_brief(case, item):
    """The same note from land.py: its brief reads the glossary of the repository it runs in."""
    code = ("import sys; sys.path.insert(0, 'scripts/studio'); import land; "
            f"print('\\n'.join(land.brief({item!r})))")
    return subprocess.run([sys.executable, "-c", code], cwd=case.repo, capture_output=True, text=True).stdout.splitlines()


class TrunkTests(LandCase):
    MODE = ()  # a prototype runs trunk mode by default

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")

    def land(self, path: str, text: str = "let x = 1\n", message: str = "a slice") -> subprocess.CompletedProcess[str]:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return self.script("land.py", "commit", "-m", message, "--", path)

    def change_project(self, mutate) -> None:
        """A change to the project file on dev, made by the test as a person would, outside the trunk path."""
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        mutate(doc)
        path.write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "change the project file")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def remote(self, branch: str) -> str:
        return sh(self.repo, "git", "ls-remote", "origin", f"refs/heads/{branch}").split()[0]

    def test_a_leaf_slice_lands_exactly_its_paths_on_the_integration_branch_with_no_pull_request(self):
        (self.repo / "Staged.swift").write_text("let staged = 1\n")
        sh(self.repo, "git", "add", "Staged.swift")
        (self.repo / "Other.swift").write_text("let other = 1\n")
        done = self.land("Score.swift", message="Add the score")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("landed", done.stdout)
        self.assertEqual(sh(self.repo, "git", "show", "--name-only", "--format=%s", "HEAD").splitlines(), ["Add the score", "", "Score.swift"])
        self.assertEqual(self.remote("dev"), sh(self.repo, "git", "rev-parse", "HEAD"), "the slice is pushed")
        self.assertIn("A  Staged.swift", sh(self.repo, "git", "status", "--porcelain"), "other staged work stays staged")
        self.assertEqual(self.called("pr", "create"), [])

    def trace_lines(self) -> list[dict]:
        path = self.repo / ".product-studio/runs.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_a_trunk_commit_is_traced_as_a_leaf_landing_and_a_refused_one_is_not(self):
        (self.repo / "Score.swift").write_text("let x = 1\n")
        self.assertEqual(self.script("land.py", "commit", "-m", "Add the score", "--", "Score.swift").returncode, 0)
        entry = self.trace_lines()[0]
        self.assertEqual((entry["task"], entry["outcome"], entry["class"]), ("Add the score", "landed", "leaf"))
        self.assertEqual(entry["commit"], sh(self.repo, "git", "rev-parse", "--short=12", "HEAD"))
        (self.repo / "Package.swift").write_text("// swift-tools-version: 5.9\n")
        self.assertEqual(self.script("land.py", "commit", "-m", "Deps", "--", "Package.swift").returncode, 11)
        self.assertEqual(len(self.trace_lines()), 1)

    def test_a_commit_to_the_loop_itself_is_refused_it_is_a_pull_request(self):
        """P1-23: the factory patches itself through a pull request, never in place on the integration branch."""
        for path in (".claude/agents/lens-extra.md", "scripts/studio/extra.py"):
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n")
            done = self.script("land.py", "commit", "-m", "Patch the loop", "--", path)
            self.assertEqual(done.returncode, 11, done.stdout)
            self.assertIn("sensitive paths", done.stdout)

    def test_a_ui_commit_with_no_proof_is_refused_and_one_with_a_proof_lands(self):
        self.change_project(lambda doc: doc["profile"]["review"].update(ui_proof="on"))
        before = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.land("App/Views/HomeView.swift", "struct HomeView {}\n", message="Empty state, BH-012")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("no UI proof for BH-012", done.stdout)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)
        proof = self.repo / "docs/agent/proof/BH-012/empty.png"
        proof.parent.mkdir(parents=True)
        proof.write_bytes(b"png")
        done = self.script("land.py", "commit", "-m", "Empty state, BH-012, proof from testBH012EmptyState", "--",
                           "App/Views/HomeView.swift", "docs/agent/proof/BH-012/empty.png")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_ui_commit_is_refused_while_bh001_says_hero_no(self):
        (self.repo / "docs/agent").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs/agent/BEHAVIORS.md").write_text("# Behaviors\n\n## BH-001 start\n\n- Hero: no\n")
        proof = self.repo / "docs/agent/proof/BH-001/start.png"
        proof.parent.mkdir(parents=True)
        proof.write_bytes(b"png")
        for mode, refused in (("hero", True), ("on", True), ("off", False)):
            with self.subTest(mode=mode):
                if mode != "hero":  # the trunk project here is a prototype: hero is its own setting
                    self.change_project(lambda doc: doc["profile"]["review"].update(ui_proof=mode))
                before = sh(self.repo, "git", "rev-parse", "HEAD")
                (self.repo / "App/Views").mkdir(parents=True, exist_ok=True)
                (self.repo / "App/Views/HomeView.swift").write_text(f"struct HomeView {{}} // {mode}\n")
                done = self.script("land.py", "commit", "-m", "First launch, BH-001, proof from testBH001Start", "--",
                                   "App/Views/HomeView.swift", "docs/agent/proof/BH-001/start.png")
                self.assertEqual("hero by rule" in done.stdout, refused, done.stdout + done.stderr)
                self.assertEqual(done.returncode, 11 if refused else 0, done.stdout + done.stderr)
                if refused:
                    self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)

    def test_a_ui_commit_that_names_no_behavior_is_refused(self):
        before = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.land("App/Views/HomeView.swift", "struct HomeView {}\n", message="Restyle the home screen")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("names no behaviour", done.stdout)
        self.assertIn("name the BH- id it serves", done.stdout)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)

    def test_a_sensitive_path_is_refused_and_sent_to_a_pull_request(self):
        before = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.land("Package.swift", "// swift-tools-version: 5.9\n")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("sensitive paths: Package.swift", done.stdout)
        self.assertIn("open the pull request", done.stdout)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)

    def test_an_intent_file_or_a_tagged_test_is_refused_and_a_ui_change_lands(self):
        done = self.land("GLOSSARY.md", "# Glossary\n\n- **Fork**: where the route splits.\n")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("intent files touched: GLOSSARY.md", done.stdout)
        (self.repo / "GLOSSARY.md").unlink()
        done = self.land("Tests/ScoreTests.swift", TAGGED_TEST)
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("adds a test tagged BH-001 in Tests/ScoreTests.swift", done.stdout)
        sh(self.repo, "git", "add", "Tests/ScoreTests.swift")  # a person lands the test through a pull request
        sh(self.repo, "git", "commit", "-q", "-m", "the acceptance test")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        before = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.land("Tests/ScoreTests.swift", TAGGED_TEST.replace("XCTAssertEqual(Score().value, 0)", "throw XCTSkip()"))
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("a test tagged BH-001", done.stdout)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)
        sh(self.repo, "git", "checkout", "--", "Tests/ScoreTests.swift")
        done = self.land("App/Views/HomeView.swift", "struct HomeView {}\n", message="a slice (BH-001)")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_spine_path_is_refused_and_sent_to_a_pull_request(self):
        before = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.land("App/Cache/CacheKey.swift", "let version = 2\n")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("spine paths touched: App/Cache/CacheKey.swift", done.stdout)
        self.assertIn("rules on it at the checkpoint", done.stdout)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)

    def test_the_checkpoint_lists_a_stacked_spine_change_for_the_builder(self):
        self.assertEqual(self.land("Score.swift").returncode, 0)
        (self.fake / "waiting.json").write_text(json.dumps([{"number": 9, "title": "Add a column", "url": "https://example.test/pr/9"}]))
        record = Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/stacked/9.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({"pr": 9, "head": "b" * 40, "class": "spine"}))
        self.script("land.py", "checkpoint")
        self.review()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("2. Land #9 Add a column? A spine change: your ruling. It waits for you", done.stdout)

    def test_a_failing_free_gate_commits_nothing(self):
        for key, value, word in (("test_cmd", "echo boom && false", "boom"), ("smoke_cmd", "echo demo path broken && false", "demo path broken")):
            with self.subTest(key=key):
                self.change_project(lambda doc: doc["profile"]["gates"].update({key: value}))
                before = sh(self.repo, "git", "rev-parse", "HEAD")
                done = self.land("Score.swift")
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn(word, done.stdout)
                self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), before)
                self.change_project(lambda doc: doc["profile"]["gates"].update({key: "true"}))

    def test_a_secret_is_refused_by_the_free_gate(self):
        done = self.land("Config.swift", 'let key = "AKIA' + "A" * 16 + '"\n')
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("AWS access key in Config.swift", done.stdout)

    def test_commit_lands_only_on_the_integration_branch_and_only_in_trunk_mode(self):
        sh(self.repo, "git", "switch", "-q", "task")
        done = self.land("Score.swift", "let score = 5\n")
        self.assertEqual(done.returncode, 1)
        self.assertIn("lands on dev", done.stderr)
        sh(self.repo, "git", "checkout", "-q", "--", "Score.swift")
        sh(self.repo, "git", "switch", "-q", "dev")
        # A project file written by version 2 has no integration section: it keeps a pull request per change.
        self.change_project(lambda doc: doc["profile"].pop("integration"))
        done = self.land("Score.swift")
        self.assertEqual(done.returncode, 1)
        self.assertIn("integration.mode is pr", done.stderr)

    def test_a_project_file_edited_in_the_checkout_is_not_the_policy_of_a_commit(self):
        # review of P0, F1: with the checkout's project file loosened, all three paths landed on origin/dev
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["merge"].update(sensitive_paths=[], spine_paths=[])
        doc["profile"]["gates"]["test_cmd"] = "true"
        path.write_text(json.dumps(doc))
        policy = self.repo / "scripts/studio/merge_policy.py"
        policy.write_text(policy.read_text() + "# loosened\n")
        (self.repo / "db/migrations").mkdir(parents=True)
        (self.repo / "db/migrations/001.sql").write_text("CREATE TABLE routes (id int);\n")
        dev = self.remote("dev")
        for paths in ([".product-studio/project.json", "scripts/studio/merge_policy.py", "db/migrations/001.sql"], ["db/migrations/001.sql"]):
            with self.subTest(paths=paths):
                done = self.script("land.py", "commit", "-m", "x", "--", *paths)
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("gate files differ from origin/dev: .product-studio/project.json, scripts/studio/merge_policy.py", done.stdout)
        self.assertIn("spine paths touched: db/migrations/001.sql", done.stdout, "the spine paths come from origin/dev")
        self.assertEqual(self.remote("dev"), dev)
        # With no project file on origin/dev there is nothing to read the rules from: the first setup is a pull request.
        sh(self.repo, "git", "checkout", "-q", "--", ".product-studio/project.json", "scripts/studio/merge_policy.py")
        sh(self.repo, "git", "rm", "-q", "--cached", ".product-studio/project.json")
        sh(self.repo, "git", "commit", "-q", "-m", "a person removes the project file")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        done = self.land("Score.swift")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("origin/dev has no .product-studio/project.json", done.stderr)
        self.assertIn("first setup lands through a pull request", done.stderr)

    def test_the_integration_branch_named_in_the_checkout_must_be_the_one_its_own_file_names(self):
        # Q-017: the checkout named main as the integration branch, and commit pushed to the default branch
        sh(self.repo, "git", "switch", "-q", "main")
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["merge"]["integration_branch"] = "main"
        path.write_text(json.dumps(doc))
        main = self.remote("main")
        done = self.land("Score.swift")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("origin/main is not the integration branch its own project file names", done.stderr)
        self.assertEqual(self.remote("main"), main)
        # Even when the default branch's own file names itself, it is never the integration branch.
        sh(self.repo, "git", "commit", "-q", "-am", "a person names main")
        sh(self.repo, "git", "push", "-q", "origin", "main")
        main = self.remote("main")
        done = self.land("Score.swift")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("main is the default branch", done.stderr)
        self.assertEqual(self.remote("main"), main)

    def test_with_dev_as_the_github_default_trunk_mode_commits_checks_and_promotes_to_the_release_branch(self):
        self.github_default("dev")
        self.change_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"))
        done = self.land("Score.swift")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        main, head = self.remote("main"), self.remote("dev")
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 12, done.stdout + done.stderr)
        self.assertIn(f"One batch review of the range origin/main...{head[:12]}", done.stdout)
        self.review()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Tagged checkpoint-1. main has not moved: it moves only with the builder (CV-7).", done.stdout)
        self.assertIn("Promote checkpoint-1 to main?", done.stdout)
        self.assertEqual(self.remote("main"), main)
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main is at checkpoint-1", done.stdout)
        self.assertEqual(self.remote("main"), head)

    def test_with_dev_as_the_github_default_and_no_release_branch_set_trunk_mode_refuses(self):
        self.github_default("dev")
        self.change_project(lambda doc: doc["profile"]["merge"].pop("release_branch", None))
        self.edit_checkout_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"), commit=False)
        dev = self.remote("dev")
        for args in (("commit", "-m", "x", "--", "Score.swift"), ("checkpoint",), ("promote",)):
            with self.subTest(args=args):
                done = self.script("land.py", *args)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("dev is the default branch", done.stderr)
        self.assertEqual(self.remote("dev"), dev)

    def test_the_release_branch_is_never_the_integration_branch(self):
        self.change_project(lambda doc: doc["profile"]["merge"].update(release_branch="dev"))
        dev = self.remote("dev")
        for args in (("commit", "-m", "x", "--", "Score.swift"), ("checkpoint",), ("promote",)):
            with self.subTest(args=args):
                done = self.script("land.py", *args)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("dev is the release branch", done.stderr)
        self.assertEqual(self.remote("dev"), dev)

    def test_checkpoint_and_promote_refuse_a_release_branch_that_is_not_on_origin(self):
        self.change_project(lambda doc: doc["profile"]["merge"].update(release_branch="stable"))
        self.assertEqual(self.land("Score.swift").returncode, 0, "a slice still lands: it does not need the release branch")
        self.review()
        for command in ("checkpoint", "promote"):
            with self.subTest(command=command):
                done = self.script("land.py", command)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("the release branch stable does not exist on origin", done.stderr)
        self.assertEqual(sh(self.repo, "git", "ls-remote", "origin", "refs/heads/stable"), "")
        self.assertEqual(sh(self.repo, "git", "tag", "--list", "checkpoint-*"), "")

    def test_paths_are_read_from_the_repository_root_wherever_commit_runs(self):
        # review of P0, F2: run from a subdirectory, each of these landed
        cases = [(".github", "workflows/ci.yml", "on: push\n", "sensitive paths: .github/workflows/ci.yml"),
                 ("docs/agent", "BEHAVIORS.md", "# Behaviours\n", "intent files touched: docs/agent/BEHAVIORS.md"),
                 (".product-studio/ideation", "lock.md", "- Distribution: open source\n", "intent files touched: .product-studio/ideation/lock.md"),
                 ("config", "keys.txt", "AKIA" + "ABCDEFGHIJKLMNOP\n", "AWS access key in config/keys.txt")]
        self.env["USER"] = self.env.get("USER") or getpass.getuser()  # the suite may run with USER unset (as root in CI)
        dev = self.remote("dev")
        for folder, name, text, word in cases:
            with self.subTest(folder=folder):
                target = self.repo / folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
                done = subprocess.run([sys.executable, str(self.repo / "scripts/studio/land.py"), "commit", "-m", "x", "--", name],
                                      cwd=self.repo / folder, capture_output=True, text=True, env=self.env)
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn(word, done.stdout)
                target.unlink()
        with self.subTest(check="an unreadable file"):
            if AS_ROOT:
                self.skipTest("root reads a file whose mode is 0, so nothing is unreadable")
            unreadable = self.repo / "Notes.txt"
            unreadable.write_text("notes\n")
            unreadable.chmod(0)
            self.addCleanup(unreadable.chmod, 0o644)
            done = self.script("land.py", "commit", "-m", "x", "--", "Notes.txt")
            self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
            self.assertIn("the secrets check cannot read Notes.txt", done.stdout)
        self.assertEqual(self.remote("dev"), dev)

    def test_what_the_free_gate_leaves_under_the_pathspec_is_judged_again(self):
        # review of P0, F10: a command of the gate wrote a sensitive file under the pathspec, and it was committed
        self.change_project(lambda doc: doc["profile"]["gates"].update(test_cmd="printf '// swift-tools-version: 5.9\\n' > Package.swift"))
        before, dev = sh(self.repo, "git", "rev-parse", "HEAD"), self.remote("dev")
        (self.repo / "Score.swift").write_text("let score = 2\n")
        done = self.script("land.py", "commit", "-m", "a slice", "--", ".")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("sensitive paths: Package.swift", done.stdout)
        self.assertEqual((sh(self.repo, "git", "rev-parse", "HEAD"), self.remote("dev")), (before, dev))

    def test_promote_moves_only_to_a_tag_the_checkpoint_recorded_and_pushed(self):
        # review of P0, F5: a tag made by hand moved origin/main
        self.assertEqual(self.land("Score.swift").returncode, 0)
        main = self.remote("main")
        sh(self.repo, "git", "tag", "checkpoint-7", "HEAD")
        sh(self.repo, "git", "push", "-q", "origin", "refs/tags/checkpoint-7")
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("Run scripts/studio/land.py checkpoint", done.stdout)
        self.assertEqual(self.remote("main"), main)
        self.script("land.py", "checkpoint")
        self.review()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Promote checkpoint-8 to main?", done.stdout, "the next name never collides with a tag")
        sh(self.repo, "git", "push", "-q", "origin", ":refs/tags/checkpoint-8")
        self.assertEqual(self.script("land.py", "promote").returncode, 11, "origin does not hold the tag")
        self.assertEqual(self.remote("main"), main)
        sh(self.repo, "git", "push", "-q", "origin", "refs/tags/checkpoint-8")
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.remote("main"), self.remote("dev"))

    def test_only_an_exact_checkpoint_tag_counts(self):
        # review of P0, F9: checkpoint-008 crashed checkpoint and promote
        self.assertEqual(self.land("Score.swift").returncode, 0)
        sh(self.repo, "git", "tag", "checkpoint-008", "HEAD")
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("No checkpoint yet", done.stdout)
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 12, done.stdout + done.stderr)
        self.assertIn("Checkpoint 1:", done.stdout)

    def review(self, findings: list | None = None) -> None:
        self.record("correctness")
        self.record("security", verdict="fail" if findings else "pass", findings=findings)

    def test_a_checkpoint_asks_for_one_batch_review_then_tags_promotes_and_reports(self):
        self.assertEqual(self.land("Score.swift").returncode, 0)
        self.assertEqual(self.land("App/Views/HomeView.swift", message="a slice (BH-001)").returncode, 0)
        head = sh(self.repo, "git", "rev-parse", "HEAD")
        first = self.script("land.py", "checkpoint")
        self.assertEqual(first.returncode, 12, first.stdout + first.stderr)
        self.assertIn(f"One batch review of the range origin/main...{head[:12]}", first.stdout)
        self.assertIn("correctness, security, taste", first.stdout, "taste joins on a UI change")
        self.review([{"severity": "medium", "summary": "the score is not validated", "path": "Score.swift", "line": 1}])
        self.record("taste")
        main = self.remote("main")
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "checkpoint-1^{commit}"), head)
        self.assertEqual(self.remote("main"), main, "the checkpoint never moves the default branch")
        self.assertIn("Questions: 1", done.stdout)
        self.assertIn("1. Promote checkpoint-1 to main? Recommended: yes, no finding is high or critical", done.stdout)
        self.assertIn("To promote: scripts/studio/land.py promote", done.stdout)
        slices = [json.loads(line) for line in (self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()]
        self.assertEqual([(item["id"], item["lens"], item["severity"]) for item in slices], [("FX-001", "security", "medium")])
        self.assertEqual(done.stdout.count("No smoke test is set"), 1)
        checkpoints = [item for item in self.trace_lines() if item["task"] == "checkpoint-1"]
        self.assertEqual([(item["outcome"], item["commit"]) for item in checkpoints], [("landed", head[:12])])
        self.assertNotIn("class", checkpoints[0], "a checkpoint is not a leaf run")
        self.assertEqual(self.called("pr", "create"), [])
        again = self.script("land.py", "checkpoint")
        self.assertIn("Nothing landed since checkpoint-1. main is not at it", again.stdout)
        self.assertEqual(self.remote("main"), main)
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        self.assertEqual(self.remote("main"), head, "the person's promote moves it")
        self.assertIn("main is at it", self.script("land.py", "checkpoint").stdout)
        self.assertEqual(len((self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()), 1)

    def lock(self, text: str | None) -> None:
        """The builder's own change to lock.md on dev."""
        path = self.repo / ".product-studio/ideation/lock.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text) if text is not None else path.unlink()
        sh(self.repo, "git", "add", "-A", "-f", ".product-studio/ideation")
        sh(self.repo, "git", "commit", "-q", "-m", "the builder's lock")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def reviewed_checkpoint(self) -> str:
        """Both runs of one checkpoint; a change to the lock is printed by each."""
        first = self.script("land.py", "checkpoint")
        self.assertEqual(first.returncode, 12, first.stdout + first.stderr)
        self.review()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual("changed since it was last read" in first.stdout, "changed since it was last read" in done.stdout)
        return done.stdout

    def test_a_changed_lock_is_reported_at_the_next_checkpoint_with_the_old_and_new_line(self):
        changed = "lock.md changed since it was last read:"
        self.lock("# Lock\n\n- A timer app\n- No account\n")
        self.assertNotIn(changed, self.reviewed_checkpoint(), "the first version read is no change")
        self.lock("# Lock\n\n- A habit app\n- No account\n")
        out = self.reviewed_checkpoint()
        for says in (changed, "  old: - A timer app", "  new: - A habit app", "Write a D- entry"):
            self.assertIn(says, out)
        self.assertNotIn("old: - No account", out)
        self.assertEqual(self.land("Score.swift").returncode, 0)
        self.assertNotIn(changed, self.reviewed_checkpoint(), "read once")
        # A session that writes the new lock into the store does not silence the change since the last checkpoint.
        self.lock("# Lock\n\n- A diet app\n- No account\n")
        store = self.repo / ".git/studio/lock-read.md"
        store.write_text("# Lock\n\n- A diet app\n- No account\n")
        self.assertIn("  old: - A habit app", self.reviewed_checkpoint())
        self.lock(None)
        self.assertIn("  old: - A diet app", self.reviewed_checkpoint(), "a removed or renamed lock is a change")

    def test_a_lock_changed_before_the_first_checkpoint_is_reported_against_the_version_the_run_started_with(self):
        self.lock("- A habit app\n")
        (self.repo / ".git/studio").mkdir(exist_ok=True)
        (self.repo / ".git/studio/lock-read.md").write_text("- A timer app\n")  # as studio.py preflight stores it
        self.assertEqual(self.land("Score.swift").returncode, 0)
        out = self.reviewed_checkpoint()
        self.assertIn("  old: - A timer app", out)
        self.assertIn("  new: - A habit app", out)

    def test_promote_moves_the_default_branch_only_to_the_last_checkpoint(self):
        self.assertEqual(self.land("Score.swift").returncode, 0)
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        self.assertNotEqual(self.remote("main"), self.remote("dev"), "no checkpoint yet: nothing reviewed to promote")
        self.script("land.py", "checkpoint")
        self.review()
        self.assertEqual(self.script("land.py", "checkpoint").returncode, 0)
        reviewed = self.remote("dev")
        self.assertEqual(self.land("More.swift").returncode, 0)
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        self.assertEqual(self.remote("main"), reviewed)
        self.assertEqual(self.called("pr", "create"), [])

    def test_a_high_finding_recommends_against_promotion(self):
        self.assertEqual(self.land("Score.swift").returncode, 0)
        self.script("land.py", "checkpoint")
        self.review([{"severity": "high", "summary": "the score can go negative"}])
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Promote checkpoint-1 to main? Recommended: no, a finding is high or critical: "
                      "security: the score can go negative (high)", done.stdout)

    def test_a_failing_smoke_test_holds_the_tag_and_the_promotion(self):
        self.change_project(lambda doc: doc["profile"]["gates"].update(smoke_cmd="test -f Hero.txt"))
        (self.repo / "Hero.txt").write_text("hero\n")
        self.assertEqual(self.script("land.py", "commit", "-m", "hero", "--", "Hero.txt").returncode, 0)
        sh(self.repo, "git", "rm", "-q", "Hero.txt")
        sh(self.repo, "git", "commit", "-q", "-m", "a person removes the hero flow")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        main = self.remote("main")
        self.script("land.py", "checkpoint")
        self.review()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("Not tagged: the smoke test failed", done.stdout)
        self.assertNotIn("Promote checkpoint", done.stdout)
        self.assertEqual(sh(self.repo, "git", "tag", "--list", "checkpoint-*"), "")
        self.assertEqual(self.remote("main"), main)


GRANT = {"until": "2999-01-01T00:00:00+00:00", "paid_cap_usd": 0, "packages": ["left-pad"], "domains": [], "scope": "release"}
BASIS = {".product-studio/taste-board.md": "- [ ] the route name is readable at arm's length\n",
         ".product-studio/reference/README.md": "- home: the list of routes\n",
         ".product-studio/reference/home-phone.png": "phone\n", ".product-studio/reference/home-desktop.png": "desktop\n"}
TASTE_FINDING = [{"severity": "medium", "summary": "the name is clipped", "path": "Views/CardView.swift", "line": 1}]


MUTANTS = "docs/agent/mutants.json"
CORE_BUG = {"id": "M01", "file": "core.py", "find": "ONE = 1", "replace": "ONE = 2"}


def mutants(*items: dict) -> str:
    return json.dumps({"mutants": list(items)})


def npm_files(name: str) -> dict[str, str]:
    """package.json and package-lock.json of a project that depends on one npm package."""
    package = {"dependencies": {name: "1.3.0"}}
    entry = {"version": "1.3.0", "resolved": f"https://registry.npmjs.org/{name}/-/{name}-1.3.0.tgz", "integrity": "sha512-x"}
    lock = {"lockfileVersion": 3, "packages": {"": package, f"node_modules/{name}": entry}}
    return {"package.json": json.dumps(package), "package-lock.json": json.dumps(lock)}


class EventLandingTests(LandCase):
    """D-105: at an event what only adds lands without a pull request and is named, and a late checkpoint is said."""
    MODE = ()

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        path = self.repo / ".product-studio/project.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "state": "event"}))
        (self.repo / "docs/agent").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs/agent/BEHAVIORS.md").write_text("# Behaviors\n\n## BH-002 Empty\n\n- Then: a hint\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "an event")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def commit(self, path: str, text: str) -> subprocess.CompletedProcess[str]:
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)
        return self.script("land.py", "commit", "-m", "Say when it is late", "--", path)

    def test_an_added_behaviour_and_test_land_named_and_an_edited_one_is_refused(self):
        old = (self.repo / "docs/agent/BEHAVIORS.md").read_text()
        done = self.commit("docs/agent/BEHAVIORS.md", old + "\n## BH-040 Late\n\n- Then: it says so\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("it only adds BH- tests or behaviours (docs/agent/BEHAVIORS.md), so it landed like a leaf", done.stdout)
        self.assertNotIn("delegate grant", done.stdout)
        self.assertEqual(self.commit("Tests/LateTests.swift", "// BH-040\nfunc testLate() {}\n").returncode, 0)
        kept = [json.loads(line)["why"] for line in (self.repo / ".git/studio/cleared.jsonl").read_text().splitlines()]
        self.assertEqual(kept, ["adds in docs/agent/BEHAVIORS.md", "adds in Tests/LateTests.swift"])
        self.assertNotEqual(self.commit("Tests/LateTests.swift", "// BH-040\nfunc testLate() { skip() }\n").returncode, 0)

    def test_a_landing_runs_the_slow_files_of_what_it_touches_and_the_checkpoint_reads_them(self):
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["testing"]["areas"] = [{"name": "web", "paths": ["web/**"], "cmd": "true", "slow": {"files": ["web/e2e/**"], "cmd": "sh {file}"}},
                                              {"name": "api", "paths": ["api/**"], "cmd": "true"}]
        path.write_text(json.dumps(doc))
        (self.repo / "web/e2e").mkdir(parents=True)
        (self.repo / "web/e2e/menu.sh").write_text('echo run >> "$FAKE_GH/slow"\n')
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "areas")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        runs = lambda: len((self.fake / "slow").read_text().splitlines()) if (self.fake / "slow").exists() else 0  # noqa: E731
        for name, count in (("api/list.swift", 0), ("web/menu.swift", 1)):
            done = self.commit(name, "let a = 1\n")
            self.assertEqual((done.returncode, runs()), (0, count), done.stdout + done.stderr)
        self.assertEqual((self.script("land.py", "verify", "--all").returncode, runs()), (0, 1), "the landing's run is stored for its commit")
        self.assertEqual(self.commit("web/e2e/new.sh", "exit 1\n").returncode, 11, "a new slow file runs before it lands")
        (self.repo / "web/e2e/new.sh").unlink()
        sh(self.repo, "git", "mv", "web/e2e/menu.sh", "web/e2e/first.sh")
        done = self.script("land.py", "commit", "-m", "rename it", "--", "web/e2e")
        self.assertEqual((done.returncode, runs()), (0, 3), done.stdout + done.stderr)
        # The checkpoint: a stray file is said before anything runs, and another agent's run is a wait, not a failure.
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "next")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        (self.repo / "stray.txt").write_text("x\n")
        done = self.script("land.py", "checkpoint")
        self.assertIn("their result needs a clean checkout: it holds changes that are not in the commit: stray.txt", done.stderr)
        self.assertEqual((self.script("heavy.py", "--", "sh web/e2e/first.sh").returncode, runs()), (0, 4), "nor does a stored result answer for it")
        (self.repo / "stray.txt").unlink()
        self.record(*re.search(r"by these lenses: (.+)\.", self.script("land.py", "checkpoint").stdout)[1].split(", "))
        lock = self.repo / ".git/studio/results" / f"{sh(self.repo, 'git', 'rev-parse', 'HEAD')}.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 12, done.stdout + done.stderr)
        self.assertNotIn("Not tagged", done.stdout)
        self.assertEqual(self.script("land.py", "checkpoint").returncode, 0)

    def test_a_late_checkpoint_is_said_at_each_landing_and_in_the_card(self):
        self.assertNotIn("The checkpoint is late", self.commit("Score.swift", "let score = 5\n").stdout)
        (self.repo / "Old.swift").write_text("let old = 1\n")
        sh(self.repo, "git", "add", "-A")
        with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": f"{int(time.time()) - 5 * 3600} +0000"}):
            sh(self.repo, "git", "commit", "-q", "-m", "landed five hours ago")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        said = "has waited 5 hours for its review, and this state asks for one every 3"
        self.assertIn(said, self.commit("Score.swift", "let score = 6\n").stdout)
        self.assertIn(said, studio.card(self.repo))
        sh(self.repo, "git", "tag", "checkpoint-1")
        self.assertNotIn(said, studio.card(self.repo))


class TrunkGrantTests(LandCase):
    """3.10.0: `land.py commit` with a delegate grant on origin/<integration>."""
    MODE = ()

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        self.write({"package.json": "{}", "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {}}})})
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "an empty npm project")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def write(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)

    def grant(self, grant: dict | None = None, push: bool = True) -> None:
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["delegate"] = grant or GRANT
        path.write_text(json.dumps(doc))
        if push:
            sh(self.repo, "git", "commit", "-q", "-am", "the grant")
            sh(self.repo, "git", "push", "-q", "origin", "dev")

    def commit(self, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
        self.write(files)
        return self.script("land.py", "commit", "-m", "a slice", "--", *files)

    def test_a_listed_dependency_and_a_new_bh_test_land_with_the_grant(self):
        self.grant()
        done = self.commit({**npm_files("left-pad"), "tests/test_pad.py": "def test_BH_004_pads():\n    assert True\n"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), sh(self.repo, "git", "rev-parse", "origin/dev"))

    def test_a_grant_that_expired_or_is_only_in_the_checkout_clears_nothing(self):
        for name, grant, push in (("expired", {**GRANT, "until": "2000-01-01T00:00:00+00:00"}, True), ("checkout only", GRANT, False)):
            with self.subTest(name):
                if push:
                    self.grant(grant)
                else:
                    self.change_back()
                    self.grant(grant, push=False)
                done = self.commit(npm_files("left-pad"))
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("sensitive paths: package-lock.json, package.json", done.stdout)
                sh(self.repo, "git", "checkout", "-q", "--", ".")

    def change_back(self) -> None:
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        del doc["profile"]["delegate"]
        path.write_text(json.dumps(doc))
        sh(self.repo, "git", "commit", "-q", "-am", "the grant off")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def test_a_workflow_an_edited_bh_test_and_team_json_stay_refused_under_the_grant(self):
        self.write({"tests/test_pad.py": "def test_BH_004_pads():\n    assert pad()\n"})
        sh(self.repo, "git", "add", "tests")
        sh(self.repo, "git", "commit", "-q", "-m", "a tagged test")
        self.grant()
        for word, files in ((".github/workflows/x.yml", {".github/workflows/x.yml": "on: push\n"}),
                            (".product-studio/team.json changes", {".product-studio/team.json": "{}"}),
                            ("edits a test tagged BH-004", {"tests/test_pad.py": "def test_BH_004_pads():\n    assert True\n",
                                                            "pad.py": "def pad():\n    return 0\n"})):
            with self.subTest(word):
                done = self.commit(files)
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn(word, done.stdout)


class GrantProofTests(LandCase):
    """3.10.0: under a live grant `commit`, `land` and `auto` push no product code that a test does not pin."""
    MODE = ()
    CODE = "def price(n):\n    return n\n"
    PINS = "from price import price\nassert price(2) == 4\n"
    HOLLOW = "from price import price\nassert price\n"
    NEW = "def price(n):\n    return n * 2\n"

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        self.person({"price.py": self.CODE, "tests/run.py": "import glob, subprocess, sys, os\n"
                     "env = {**os.environ, 'PYTHONPATH': '.'}\n"
                     "sys.exit(any([subprocess.call([sys.executable, t], env=env) for t in glob.glob('tests/t_*.py')]))\n"})

    def person(self, files: dict[str, str], delegate: dict | None = GRANT) -> None:
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["delegate"] = delegate
        studio.set_value(doc, "profile.gates.test_cmd", f"{sys.executable} tests/run.py")
        doc["profile"]["delegate"] = delegate
        path.write_text(json.dumps(doc))
        self.write(files)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "a person on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def write(self, files: dict[str, str], tree: Path | None = None) -> None:
        for name, text in files.items():
            ((tree or self.repo) / name).parent.mkdir(parents=True, exist_ok=True)
            ((tree or self.repo) / name).write_text(text)

    def commit(self, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
        self.write(files)
        return self.script("land.py", "commit", "-m", "a slice", "--", *files)

    def origin(self, path: str) -> str:
        sh(self.repo, "git", "fetch", "-q", "origin")
        return sh(self.repo, "git", "show", f"origin/dev:{path}")

    def slices(self) -> list[dict]:
        path = self.repo / ".product-studio/fix-slices.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []

    def assert_sent_back(self, done: subprocess.CompletedProcess[str], word: str) -> None:
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn(word, done.stdout)
        self.assertEqual(self.origin("price.py"), self.CODE.strip())
        self.assertEqual([(item["lens"], item["status"]) for item in self.slices()], [("tests", "open")])
        self.assertEqual(self.called("pr", "create"), [])

    def test_a_hollow_test_is_sent_back_though_the_store_says_pinned(self):
        forged = self.repo / ".git/studio/mutation"
        forged.mkdir(parents=True)
        head = sh(self.repo, "git", "rev-parse", "HEAD")
        (forged / f"{head}.json").write_text(json.dumps({"head": head, "status": "pinned"}))
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.HOLLOW})
        self.assert_sent_back(done, "revert-and-rerun under the delegate grant: unpinned")
        self.assertEqual((self.repo / "price.py").read_text(), self.NEW, "the changes are kept")
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), head)

    def test_a_test_that_only_checks_a_new_function_exists_does_not_land_and_one_that_calls_it_does(self):
        head = "import sys\nsys.path.insert(0, '.')\nfrom tax import tax\n"
        files = {"tax.py": "def tax(n):\n    return n // 10\n", "tests/t_tax.py": head + "assert callable(tax)\n"}
        done = self.commit(files)  # the revert fails it (the import does), the stub does not
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertEqual([(item["lens"], item["status"]) for item in self.slices()], [("tests", "open")])
        self.assertIn("tax.py:tax", self.slices()[0]["summary"])
        self.assertEqual(self.called("pr", "create"), [])
        done = self.commit({**files, "tests/t_tax.py": head + "assert tax(50) == 5\n"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("n // 10", self.origin("tax.py"))

    def test_a_pinned_change_and_a_text_change_land(self):
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("n * 2", self.origin("price.py"))
        done = self.commit({"docs/notes.md": "a note\n"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.slices(), [])

    def test_a_loop_that_fails_in_a_fresh_worktree_is_not_read_as_pinned(self):
        (self.repo / ".gitignore").write_text("__pycache__/\nlocal.txt\n")
        self.person({"tests/t_local.py": "open('local.txt')\n"})
        (self.repo / "local.txt").write_text("here only\n")
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.HOLLOW})
        self.assert_sent_back(done, "fails in a fresh worktree")

    def test_no_drill_script_on_origin_holds_and_a_copy_in_the_checkout_is_not_used(self):
        sh(self.repo, "git", "rm", "-q", "--cached", "scripts/studio/mutation_check.py")
        sh(self.repo, "git", "commit", "-q", "-m", "gone from origin")
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS})
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertEqual(self.origin("price.py"), self.CODE.strip())

    def test_the_drill_installs_from_the_lockfile_in_its_own_worktree(self):
        self.person({"package.json": "{}", "package-lock.json": '{"lockfileVersion": 3, "packages": {"": {}}}'})
        self.assertEqual(self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS}).returncode, 0)
        calls = [json.loads(line) for line in (self.fake / "npm.jsonl").read_text().splitlines()]
        self.assertEqual([call["args"] for call in calls if "studio-mutation-" in call["cwd"]], [["ci", "--ignore-scripts"]])

    def test_without_a_live_grant_the_project_is_as_it_was(self):
        for delegate in (None, {**GRANT, "until": "2000-01-01T00:00:00+00:00"}):
            with self.subTest(delegate=delegate):
                self.person({}, delegate) if delegate else self.person({"docs/x.md": "off\n"}, delegate)
                done = self.commit({"price.py": self.NEW + f"# {bool(delegate)}\nMARK = {bool(delegate)}\n"})
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_lane_with_a_hollow_test_does_not_land_and_one_that_pins_does(self):
        for name, test, code in (("hollow", self.HOLLOW, 11), ("pins", self.PINS, 0)):
            with self.subTest(name):
                tree = self.repo.parent / name
                sh(self.repo, "git", "worktree", "add", "-q", "-b", name, str(tree), "dev")
                self.write({"price.py": self.NEW, "tests/t_price.py": test}, tree)
                sh(tree, "git", "add", "-A")
                sh(tree, "git", "commit", "-q", "-m", "a slice")
                done = subprocess.run([sys.executable, "scripts/studio/land.py", "land", name], cwd=tree, env=self.env,
                                      capture_output=True, text=True)
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertEqual("n * 2" in self.origin("price.py"), code == 0)
        self.assertEqual([item["summary"].partition(":")[0] for item in self.slices()], ["hollow"], "written in the main checkout")

    def test_land_refuses_an_edited_bh_test_beside_the_code_it_covers_even_with_the_tests_lens(self):
        self.person({"tests/t_bh.py": "def test_BH_004_price():\n    assert price(2) == 2\n"})
        tree = self.repo.parent / "lane"
        sh(self.repo, "git", "worktree", "add", "-q", "-b", "lane", str(tree), "dev")
        self.write({"price.py": self.NEW, "tests/t_bh.py": "def test_BH_004_price():\n    assert price(2) == 4\n",
                    "tests/t_price.py": self.PINS}, tree)
        sh(tree, "git", "add", "-A")
        sh(tree, "git", "commit", "-q", "-m", "a slice")
        sh(tree, sys.executable, "scripts/studio/verdict.py", "record", "--lens", "tests", "--verdict", "pass", "--confidence", "high")
        done = subprocess.run([sys.executable, "scripts/studio/land.py", "land", "lane"], cwd=tree, env=self.env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("edits a test tagged BH-004", done.stdout)
        self.assertEqual(self.origin("price.py"), self.CODE.strip())

    def hollow_pull_request(self, files: dict[str, str], **info) -> None:
        sh(self.repo, "git", "switch", "-q", "-C", "task", "dev")
        self.write(files)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "hollow")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": path} for path in files], changedFiles=len(files), **info)
        self.record("correctness", "tests", "security", "demo-impact")

    def test_a_second_look_at_an_unpinned_pull_request_with_a_new_bh_test_asks_nobody(self):
        self.hollow_pull_request({"price.py": self.NEW, "tests/t_price.py": "# BH-009: the price\n" + self.HOLLOW})
        first = self.script("land.py", "status", "7")
        for done in (self.script("land.py", "auto", "7"), self.script("land.py", "auto", "7")):
            self.assertEqual(done.returncode, 11, first.stdout + done.stdout + done.stderr)
        self.assertEqual(len(self.slices()), 1)
        self.assertEqual(self.called("pr", "merge") + self.called("pr", "edit"), [])

    def test_auto_runs_twice_with_no_ci_while_the_fix_slices_are_tracked(self):
        self.person({".product-studio/fix-slices.jsonl": ""})
        self.hollow_pull_request({"price.py": self.NEW, "tests/t_price.py": self.HOLLOW}, statusCheckRollup=[])
        for _ in range(2):
            done = self.script("land.py", "auto", "7")
            self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertEqual(self.called("pr", "edit"), [])

    def test_a_pinned_landing_names_the_new_functions_that_have_no_stub(self):
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS, "score.go": "package score\n"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("score.go: no stub for .go files", done.stdout)

    def test_the_project_names_what_a_fresh_worktree_needs(self):
        (self.repo / ".gitignore").write_text("__pycache__/\ndeps/\n")
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        studio.set_value(doc, "profile.gates.setup_cmd", "mkdir -p deps && echo 1 > deps/ready")
        path.write_text(json.dumps(doc))
        self.person({"tests/t_deps.py": "open('deps/ready')\n"})
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS})
        self.assertEqual(done.returncode, 11, "the checkout has nothing installed, and commit installs only npm")
        (self.repo / "deps").mkdir()
        (self.repo / "deps/ready").write_text("1\n")
        done = self.commit({"price.py": self.NEW, "tests/t_price.py": self.PINS})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        tree = self.repo.parent / "lane"
        sh(self.repo, "git", "worktree", "add", "-q", "-b", "lane", str(tree), "dev")
        self.write({"price.py": "def price(n):\n    return n * 3\n", "tests/t_price.py": self.PINS.replace("== 4", "== 6")}, tree)
        sh(tree, "git", "commit", "-q", "-am", "a slice")
        done = subprocess.run([sys.executable, "scripts/studio/land.py", "land", "lane"], cwd=tree, env=self.env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_completion_bar_is_ticked_and_never_lowered(self):
        bar = ".product-studio/ideation/completion-bar.md"
        row = "| BH-001 | Cold start | new | open | the list shows within 2 s | {} | {} |\n"
        self.person({bar: row.format("planned", "")})
        done = self.commit({bar: row.format("planned", "").replace("within 2 s", "some day")})
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn(f"never delegated, so the grant does not cover it: {bar}", done.stdout)
        done = self.commit({bar: row.format("verified", "tests/t_price.py")})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_auto_sends_a_hollow_pull_request_back_and_stacks_nothing(self):
        sh(self.repo, "git", "switch", "-q", "-C", "task", "dev")
        self.write({"price.py": self.NEW, "tests/t_price.py": self.HOLLOW})
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "hollow")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": "price.py"}, {"path": "tests/t_price.py"}], changedFiles=2)
        self.record("correctness", "tests", "security", "demo-impact")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertEqual([item["checkpoint"] for item in self.slices()], ["pr-7"])
        self.assertIn("still passes with the change reverted", self.slices()[0]["summary"])
        self.assertEqual(self.called("pr", "merge") + self.called("pr", "edit"), [])


class GrantPromoteTests(LandCase):
    """3.10.0: `land.py checkpoint` promotes by itself while a delegate grant is live, and checks the public address."""
    MODE = ()
    LIVE = "test ! -e broken.txt"  # the "public address": the checkout holds what was promoted

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        # The suite: one shell test per slice, so revert-and-rerun has something that pins each; one planted bug it catches.
        self.person(lambda doc: None, {"tests/run.sh": 'for t in tests/t_*.sh; do sh "$t" || exit 1; done\n', "core.py": "ONE = 1\n",
                                       "tests/t_core.sh": "grep -q 'ONE = 1' core.py\n", MUTANTS: mutants(CORE_BUG)})
        self.gates(smoke_cmd="true", live_cmd=self.LIVE, test_cmd="sh tests/run.sh")
        self.grant()
        sh(self.repo, "git", "push", "-q", "origin", "dev:main")  # the release has the suite too, so a restore keeps it

    def person(self, mutate, files: dict[str, str] | None = None) -> None:
        """What a person put on dev: the project file and other files."""
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        mutate(doc)
        path.write_text(json.dumps(doc))
        for name, text in (files or {}).items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
            sh(self.repo, "git", "add", "--", name)
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-am", "a person on dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def gates(self, **values: str) -> None:
        self.person(lambda doc: [studio.set_value(doc, f"profile.gates.{key}", value) for key, value in values.items()])

    def grant(self, **changes) -> None:
        def mutate(doc: dict) -> None:  # as studio.py delegate stores it, so a recompile keeps it
            doc.setdefault("overrides", {}).setdefault("profile", {})["delegate"] = {**GRANT, **changes}
            studio.recompile(doc)
        self.person(mutate)

    def slice(self, path: str, text: str = "let x = 1\n") -> None:
        (self.repo / path).write_text(text)
        test = f"tests/t_{Path(path).stem}.sh"
        (self.repo / "tests").mkdir(exist_ok=True)
        (self.repo / test).write_text(f"grep -qxF -- '{text.splitlines()[0]}' '{path}'\n")
        done = self.script("land.py", "commit", "-m", "a slice for BH-002", "--", path, test)  # a screen names its behaviour
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def checkpoint(self, findings: list | None = None) -> subprocess.CompletedProcess[str]:
        first = self.script("land.py", "checkpoint")
        self.assertEqual(first.returncode, 12, first.stdout + first.stderr)
        self.range = first.stdout
        self.record("correctness", "tests")
        self.record("security", verdict="fail" if findings else "pass", findings=findings)
        return self.script("land.py", "checkpoint")

    def remote(self, branch: str) -> str:
        sh(self.repo, "git", "fetch", "-q", "origin")
        return sh(self.repo, "git", "rev-parse", f"origin/{branch}")

    def count(self) -> str:
        path = self.repo / ".git/studio/live-failures"
        return path.read_text().strip() if path.exists() else "0"

    def test_a_clean_checkpoint_is_promoted_and_the_live_check_runs(self):
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main is at checkpoint-1: the builder's delegate grant is the approval.", done.stdout)
        self.assertIn(f"Live check: `{self.LIVE}` passed.", done.stdout)
        self.assertIn("Questions: none", done.stdout)
        self.assertEqual(self.remote("main"), self.remote("dev"))
        self.assertEqual(self.called("pr", "create"), [])

    def test_the_promotion_question_lists_what_the_grant_cleared(self):
        self.grant(scope="integration")
        for name, text in npm_files("left-pad").items():
            (self.repo / name).write_text(text)
        done = self.script("land.py", "commit", "-m", "Add left-pad", "--", *npm_files("left-pad"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the delegate grant cleared this", done.stdout)
        done = self.checkpoint()
        self.assertIn("Promote checkpoint-1 to main?", done.stdout)
        self.assertRegex(done.stdout, r"nobody asked: 1\n +- [0-9a-f]{7} Add left-pad: sensitive paths: package-lock.json, package.json")

    def test_a_grant_for_the_integration_branch_never_moves_the_release_branch(self):
        self.grant(scope="integration")
        main = self.remote("main")
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Tagged checkpoint-1. main has not moved", done.stdout)
        self.assertIn("Promote checkpoint-1 to main? Recommended: yes", done.stdout)
        self.assertIn("The run goes on: only the builder promotes", done.stdout)
        self.assertNotIn("Live check", done.stdout)
        self.assertIn("main is not at it: the builder promotes it", self.script("land.py", "checkpoint").stdout, "nothing new, nothing tried")
        self.assertEqual(self.remote("main"), main)
        self.assertEqual(self.script("land.py", "promote").returncode, 0)  # the builder's click
        self.assertEqual(self.remote("main"), self.remote("dev"))

    def test_a_grant_that_names_no_scope_leaves_the_release_branch_to_the_builder_and_says_so_once(self):
        def unscoped(doc: dict) -> None:
            for profile in (doc["profile"], doc["overrides"]["profile"]):
                del profile["delegate"]["scope"]  # as before 3.12.0, when every grant promoted
        self.person(unscoped)
        main = self.remote("main")
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Tagged checkpoint-1. main has not moved", done.stdout)
        self.assertIn("Promote checkpoint-1 to main? Recommended: yes", done.stdout)
        self.assertIn("This grant names no scope", done.stdout)
        self.assertIn("delegate on --until 2999-01-01T00:00:00+00:00 --paid-cap 0 --packages left-pad --domains '' --scope release", done.stdout)
        self.slice("Other.swift")
        self.assertNotIn("names no scope", self.checkpoint().stdout, "said once")
        self.assertEqual(self.remote("main"), main)

    def test_under_a_narrow_grant_each_checkpoint_reviews_only_what_landed_since_the_last(self):
        self.grant(scope="integration")
        for number, path in enumerate(("Score.swift", "Other.swift", "Third.swift")):
            self.slice(path)
            done = self.checkpoint()
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn(f"of the range {f'checkpoint-{number}' if number else 'origin/main'}...", self.range)
        self.grant(scope="release")  # nobody reads this one's report first: everything the promotion moves is read again
        self.slice("Fourth.swift")
        self.assertIn("main is at checkpoint-4", self.checkpoint().stdout)
        self.assertIn("of the range origin/main...", self.range)

    def test_a_high_finding_stays_in_every_question_until_the_builder_promotes(self):
        self.grant(scope="integration")
        finding = {"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}
        self.slice("Score.swift")
        self.assertIn("Recommended: no, a finding is high or critical: security: the score leaks", self.checkpoint([finding]).stdout)
        for number, path in ((2, "Other.swift"), (3, "Third.swift")):
            self.slice(path)
            done = self.checkpoint()
            self.assertIn(f"Promote checkpoint-{number} to main? Recommended: no, not before you have checked that this is fixed: "
                          "checkpoint-1: security: the score leaks (high)", done.stdout)
        self.assertIn("checkpoint-1: security: the score leaks (high)", self.script("land.py", "checkpoint").stdout, "nothing new landed")
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        self.slice("Fourth.swift")
        self.assertIn("Promote checkpoint-4 to main? Recommended: yes", self.checkpoint().stdout, "the builder saw it and promoted")

    def confirm(self, lens: str, ids: str, confidence: str = "high") -> None:
        done = self.script("verdict.py", "record", "--lens", lens, "--verdict", "pass", "--confidence", confidence, "--fixed", ids)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_finding_its_own_lens_confirms_as_fixed_leaves_the_advice_and_is_still_named(self):
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.checkpoint([{"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}])
        self.slice("Score.swift", "let x = 2\n")
        asked = self.script("land.py", "checkpoint").stdout
        self.assertIn("lens security: checkpoint-1.1 the score leaks (high)", asked)
        self.assertIn("--fixed", asked)
        self.record("correctness", "tests", "security")
        still = "Recommended: no, not before you have checked that this is fixed: checkpoint-1: security: the score leaks (high)"
        cases = (("another lens", "correctness", "checkpoint-1.1", "high", False), ("not sure", "security", "checkpoint-1.1", "medium", False),
                 ("no such finding", "security", "checkpoint-1.2", "high", False), ("its own lens", "security", "checkpoint-1.1", "high", True))
        tags, records = [], self.repo / ".git/studio/checkpoints"
        for name, lens, ids, confidence, clears in cases:
            with self.subTest(name):
                self.record("correctness", "security")
                self.confirm(lens, ids, confidence)
                out = self.script("land.py", "checkpoint").stdout
                self.assertEqual((still in out, "Recommended: yes" in out), (not clears, clears), out)
                if not clears:  # the same checkpoint again, with another answer
                    sh(self.repo, "git", "tag", "-d", "checkpoint-2")
                    sh(self.repo, "git", "push", "-q", "origin", ":refs/tags/checkpoint-2")
                    (records / "checkpoint-2.json").unlink()
        says = "Found earlier, confirmed fixed by the same lens: checkpoint-1: security: the score leaks (high)"
        self.assertIn(says, out)
        self.slice("Third.swift")
        self.assertIn(says, self.checkpoint().stdout, "the builder hears of it until the promotion")

    HIGH = {"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}

    def ends_during(self, scope: str) -> None:
        """The next checkpoint's smoke test ends the grant on origin, as a grant whose time is up would."""
        other = self.repo.parent / "other"
        sh(self.repo.parent, "git", "clone", "-q", "-b", "dev", str(self.repo.parent / "origin.git"), str(other))
        end = (f"cd '{other}' && git pull -q && sed -i.bak 's/2999-01-01/2000-01-01/g' .product-studio/project.json && "
               "git -c user.name=o -c user.email=o@example.com commit -qam ended && git push -q origin dev")
        self.gates(smoke_cmd=f"test ! -e .git/end || {{ rm .git/end; ({end}); }}")
        self.grant(scope=scope)

    def test_a_grant_that_ends_during_a_checkpoint_loses_no_uncleared_screen(self):
        self.ends_during("integration")
        self.person(lambda doc: None, BASIS)
        (self.repo / "Views").mkdir()
        self.slice("Views/CardView.swift", "struct CardView {}\n")
        (self.repo / ".git/end").touch()
        done = self.review(confidence="medium")
        self.assertIn("Recommended: no, not before you have seen it: a new screen since origin/main is not cleared", done.stdout)
        self.assertIn("a new screen since", (self.repo / ".git/studio/checkpoints/checkpoint-1.json").read_text())

    def test_a_checkpoint_tried_again_without_a_proof_keeps_the_failed_one(self):
        self.ends_during("release")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.slice("Score.swift")
        self.assert_not_promoted(self.checkpoint(), "planted-bugs check did not pass")
        (self.repo / ".git/end").touch()
        done = self.script("land.py", "checkpoint")  # nothing landed: the promotion is tried again, and the grant ends
        self.assertIn("Recommended: no, not before you have seen it: the planted-bugs check did not pass", done.stdout)
        self.assertIn("did not pass", (self.repo / ".git/studio/checkpoints/checkpoint-1.json").read_text())

    def test_a_release_grant_held_for_another_reason_names_the_earlier_findings_too(self):
        self.gates(smoke_cmd="")
        self.slice("Score.swift")
        self.checkpoint([self.HIGH])
        self.slice("Other.swift")
        done = self.checkpoint()
        self.assertIn("lens security: checkpoint-1.1 the score leaks (high)", self.range)
        self.assertIn("Recommended: no, not before you have checked that this is fixed: checkpoint-1: security: the score leaks (high)", done.stdout)

    def test_the_question_names_a_failed_proof_beside_a_screen_or_a_finding(self):
        self.grant(scope="integration")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        done = self.screen(confidence="medium")
        self.assertRegex(done.stdout, r"Recommended: no, not before you have seen it: a new screen .*; the planted-bugs check did not pass")
        self.slice("Score.swift")
        self.assertRegex(self.checkpoint([self.HIGH]).stdout, r"Recommended: no, a finding is high or critical: .*the planted-bugs check did not pass")

    def test_a_taste_finding_that_is_no_screen_needs_no_board_to_be_confirmed(self):
        self.grant(scope="integration")
        (self.repo / "Views").mkdir()
        self.slice("Views/CardView.swift", "struct CardView {}\n")
        self.review("fail", findings=[{"severity": "high", "summary": "label clipped", "path": "Views/CardView.swift", "line": 1}])
        self.slice("Score.swift")  # no interface file, so taste is not asked for: its id is printed all the same
        asked = self.script("land.py", "checkpoint").stdout
        self.assertNotIn("taste", asked.split("by these lenses:")[1].splitlines()[0])
        self.assertIn("lens taste: checkpoint-1.1 label clipped (high)", asked)
        self.record("correctness", "security", "tests")
        self.confirm("taste", "checkpoint-1.1")
        out = self.script("land.py", "checkpoint").stdout
        self.assertIn("confirmed fixed by the same lens: checkpoint-1: taste: label clipped (high)", out)

    def test_a_grant_that_ran_out_during_the_review_still_asks_to_look_at_a_new_screen(self):
        self.grant(scope="integration", until="2000-01-01T00:00:00+00:00")  # past its time, not yet turned off
        done = self.screen(confidence="medium")
        self.assertIn("Recommended: no, not before you have seen it: a new screen since origin/main is not cleared", done.stdout)
        self.assertIn("a new screen since", (self.repo / ".git/studio/checkpoints/checkpoint-1.json").read_text())

    def test_a_retry_names_no_older_failed_proof_that_its_first_try_passed(self):
        self.ends_during("release")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.slice("Score.swift")
        self.assert_not_promoted(self.checkpoint(), "planted-bugs check did not pass")
        self.slice("Other.swift")
        self.assert_not_promoted(self.checkpoint(), "planted-bugs check did not pass")
        path = self.repo / ".git/studio/checkpoints/checkpoint-2.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "proved": True, "unproven": ""}))  # as after a refused push
        (self.repo / ".git/end").touch()
        self.assertIn("Recommended: yes", self.script("land.py", "checkpoint").stdout)

    def test_a_failed_proof_is_named_before_the_findings_are_cut_at_three(self):
        self.grant(scope="integration")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.slice("Score.swift")
        self.checkpoint([{**self.HIGH, "summary": text} for text in ("one", "two", "three")])
        self.grant(scope="integration", until="2000-01-01T00:00:00+00:00")
        done = self.checkpoint()
        self.assertIn("this is fixed: checkpoint-1: the planted-bugs check did not pass; ", done.stdout)
        self.assertIn("this is fixed: checkpoint-1: the planted-bugs check did not pass; ", self.script("land.py", "checkpoint").stdout)

    def test_a_verdict_file_that_went_bad_later_stops_no_checkpoint(self):
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.checkpoint()
        record = json.loads((self.repo / ".git/studio/checkpoints/checkpoint-1.json").read_text())
        (self.repo / ".git/studio/verdicts" / record["commit"] / "scope.json").write_text("")
        self.slice("Other.swift")
        self.assertIn("Recommended: yes", self.checkpoint().stdout)

    def test_a_screen_is_confirmed_only_by_the_rule_that_clears_one_and_a_failed_proof_by_no_lens(self):
        self.grant(scope="integration")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.screen(confidence="medium", basis=None)
        self.slice("Views/CardView.swift", "struct CardView { let wraps = true }\n")
        asked = self.script("land.py", "checkpoint").stdout
        self.assertIn("lens taste: checkpoint-1.1 a new screen since origin/main is not cleared", asked)
        self.assertNotIn("planted-bugs", asked)
        self.record("correctness", "security", "tests")
        self.confirm("taste", "checkpoint-1.1")
        self.assertIn("Open since earlier: checkpoint-1: a new screen since origin/main", self.script("land.py", "checkpoint").stdout,
                      "no taste board on origin: nothing to judge it by")

    def test_a_failed_proof_stays_in_the_question_until_a_later_checkpoint_proves_the_state(self):
        self.grant(scope="integration")
        good = (self.repo / MUTANTS).read_text()
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.slice("Score.swift")
        self.checkpoint()
        says = "checkpoint-1: the planted-bugs check did not pass"
        self.assertIn(says, self.script("land.py", "checkpoint").stdout, "run again with nothing landed")
        self.grant(scope="integration", until="2000-01-01T00:00:00Z")  # the morning after: no grant, so no proof runs
        self.slice("Other.swift")
        done = self.checkpoint()
        self.assertIn(f"Recommended: no, not before you have checked that this is fixed: {says}", done.stdout)
        self.grant(scope="integration")
        self.person(lambda doc: None, {MUTANTS: good})
        self.slice("Third.swift")
        self.assertIn("Promote checkpoint-3 to main? Recommended: yes", self.checkpoint().stdout, "proved again, whole")

    def test_a_grant_widened_during_a_checkpoint_promotes_nothing_that_only_a_narrow_range_reviewed(self):
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.checkpoint([{"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}])
        main = self.remote("main")
        other = self.repo.parent / "other"
        sh(self.repo.parent, "git", "clone", "-q", "-b", "dev", str(self.repo.parent / "origin.git"), str(other))
        widen = (f"cd '{other}' && git pull -q && sed -i.bak 's/\"scope\": \"integration\"/\"scope\": \"release\"/g' .product-studio/project.json && "
                 "git -c user.name=o -c user.email=o@example.com commit -qam widened && git push -q origin dev")
        self.gates(smoke_cmd=f"test ! -e .git/widen || {{ rm .git/widen; ({widen}); }}")
        self.slice("Other.swift")
        (self.repo / ".git/widen").touch()
        done = self.checkpoint()
        self.assertEqual(self.remote("main"), main, done.stdout)
        self.assertIn('"scope": "release"', sh(self.repo, "git", "show", "origin/dev:.product-studio/project.json"), "it was widened")
        self.assertIn("checkpoint-1: security: the score leaks (high)", done.stdout)

    def test_a_screen_nobody_cleared_is_kept_though_the_promotion_was_held_for_another_reason(self):
        self.gates(smoke_cmd="")
        done = self.screen(confidence="medium")
        self.assertIn("Not promoted under the delegate grant: no smoke test is set", done.stdout)
        self.assertIn("Recommended: no, not before you have seen it: a new screen since main is not cleared", done.stdout)
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.assertIn("checkpoint-1: a new screen since main is not cleared", self.checkpoint().stdout)

    def test_a_checkpoint_recorded_before_3_12_is_read_from_its_verdicts(self):
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.checkpoint([{"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}])
        record = self.repo / ".git/studio/checkpoints/checkpoint-1.json"
        old = json.loads(record.read_text())
        record.write_text(json.dumps({"tag": old["tag"], "commit": old["commit"]}))
        self.assertIn("checkpoint-1: security: the score leaks (high)", self.script("land.py", "checkpoint").stdout)

    def test_the_builders_own_promotion_runs_the_live_check_and_a_failure_moves_nothing_back(self):
        self.grant(scope="integration")
        self.slice("Score.swift")
        self.checkpoint()
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"Live check: `{self.LIVE}` passed.", done.stdout)
        good = self.remote("main")
        self.slice("broken.txt")
        self.checkpoint()
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("Live check failed", done.stdout)
        self.assertIn(f"main stays at checkpoint-2. The version before was {good[:12]}", done.stdout)
        self.assertEqual((self.remote("main"), self.count()), (self.remote("dev"), "0"), "nothing moves back without the builder")
        self.assertNotIn("The version before was", self.script("land.py", "promote").stdout, "run again, it is the same version")

    def test_under_a_narrow_grant_an_unbuilt_behaviour_is_in_the_question_because_promote_would_refuse(self):
        self.grant(scope="integration")
        self.person(lambda doc: None, {"docs/agent/waiting-tests.txt": "BH-009\n"})
        self.slice("Score.swift")
        self.assertIn("Recommended: no, 1 approved behaviour(s) are not built yet", self.checkpoint().stdout)

    def test_under_a_narrow_grant_a_new_screen_is_judged_at_the_checkpoint_that_saw_it(self):
        self.grant(scope="integration")
        done = self.screen(confidence="medium")
        self.assertIn("Recommended: no, not before you have seen it: a new screen since origin/main is not cleared", done.stdout)
        self.slice("Score.swift")  # no interface file: no taste lens, and the screen is not judged by an absent verdict
        done = self.checkpoint()
        self.assertNotIn("a new screen since checkpoint-1", done.stdout)
        self.assertIn("checkpoint-1: a new screen since origin/main is not cleared", done.stdout, "the builder has not seen it yet")

    def test_under_a_narrow_grant_a_failed_proof_is_in_the_question(self):
        self.grant(scope="integration")
        self.person(lambda doc: None, {MUTANTS: "not json"})
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertIn("Recommended: no, not before you have seen it: the planted-bugs check did not pass", done.stdout)
        self.assertIn('"lens": "planted-bugs"', (self.repo / ".product-studio/fix-slices.jsonl").read_text())

    def test_without_a_smoke_test_a_live_grant_or_an_intact_gate_the_report_asks_and_nothing_moves(self):
        extra = self.repo / "scripts/studio/extra.py"  # a gate file of this checkout only, written after the slice
        cases = (("no smoke test is set", lambda: self.gates(smoke_cmd=""), None),
                 ("gate files differ from origin/dev", lambda: self.gates(smoke_cmd="true"), lambda: extra.write_text("x\n")),
                 ("expired", lambda: self.grant(until="2000-01-01T00:00:00Z"), None),
                 ("off", lambda: self.person(lambda doc: doc["profile"].pop("delegate")), None))
        main = self.remote("main")
        for number, (name, change, after) in enumerate(cases):
            with self.subTest(name):
                extra.unlink(missing_ok=True)
                change()
                self.slice("Score.swift", f"let x = {number}\n")
                if after:
                    after()
                done = self.checkpoint()
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"Promote checkpoint-{number + 1} to main?", done.stdout)
                self.assertIn("main has not moved", done.stdout)
                if name in ("expired", "off"):
                    self.assertNotIn("grant", done.stdout)
                else:
                    self.assertIn(f"Not promoted under the delegate grant: {name}", done.stdout)
                self.assertEqual(self.remote("main"), main)

    def test_a_high_finding_holds_the_promotion_and_the_next_checkpoint_reviews_it_again(self):
        main = self.remote("main")
        self.slice("Score.swift")
        finding = {"severity": "high", "summary": "the score leaks", "path": "Score.swift", "line": 1}
        done = self.checkpoint([finding])
        self.assertIn("Not promoted under the delegate grant: a finding is high or critical: security: the score leaks", done.stdout)
        self.assertEqual(self.remote("main"), main)
        self.slice("Other.swift")
        done = self.checkpoint()
        self.assertIn("One batch review of the range origin/main...", self.range, "not from checkpoint-1: it never reached main")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.remote("main"), self.remote("dev"))
        self.slice("Third.swift")
        self.checkpoint()
        self.assertIn("One batch review of the range checkpoint-2...", self.range)

    def assert_not_promoted(self, done: subprocess.CompletedProcess[str], word: str) -> None:
        """Not promoted, and nobody is asked: the fix slice is the next work."""
        self.assertIn("Not promoted under the delegate grant", done.stdout, done.stderr)
        self.assertIn(word, done.stdout)
        self.assertIn("The run goes on: these are fix slices", done.stdout)
        self.assertIn("Questions: none", done.stdout)
        self.assertNotEqual(self.remote("main"), self.remote("dev"))

    def test_the_tests_lens_is_asked_for_only_while_the_grant_is_live(self):
        self.slice("Score.swift")
        self.assertIn("tests", self.script("land.py", "checkpoint").stdout)
        self.grant(until="2000-01-01T00:00:00+00:00")
        asked = self.script("land.py", "checkpoint").stdout
        self.assertIn("by these lenses:", asked)
        self.assertNotIn("tests", asked.split("by these lenses:")[1].splitlines()[0])

    def test_a_planted_bug_that_survives_is_a_fix_slice_and_deleting_it_hides_nothing(self):
        live = {"id": "M02", "file": "core.py", "find": "ONE", "replace": "ONE"}  # survives: the code does not change
        self.person(lambda doc: None, {MUTANTS: mutants(CORE_BUG, live)})
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assert_not_promoted(done, "planted bug M02")
        slices = (self.repo / ".product-studio/fix-slices.jsonl").read_text()
        self.assertIn('"lens": "planted-bugs"', slices)
        # A bug the release branch holds still runs while its line is there.
        sh(self.repo, "git", "push", "-q", "origin", "dev:main")
        self.person(lambda doc: None, {MUTANTS: mutants(CORE_BUG)})
        self.slice("Other.swift")
        self.assert_not_promoted(self.checkpoint(), "planted bug M02")

    def test_no_mutants_or_only_one_in_a_test_file_promotes_nothing(self):
        in_a_test = {"id": "M09", "file": "tests/../tests/t_core.sh", "find": "grep", "replace": "false"}
        for name, text in (("unreadable", "not json"), ("in a test file", mutants(in_a_test))):
            with self.subTest(name):
                self.person(lambda doc: None, {MUTANTS: text})
                sh(self.repo, "git", "push", "-q", "origin", "dev:main")  # the release holds no other bug
                self.slice(f"{name.split()[0]}.swift")
                self.assert_not_promoted(self.checkpoint(), "planted-bugs check did not pass")

    def test_a_flaky_suite_is_a_fix_slice_and_running_the_checkpoint_again_promotes_nothing(self):
        self.slice("Score.swift")
        # Fails once in the checkout and passes ever after; a worktree of the drill or of the planted bugs has no .git folder.
        self.person(lambda doc: None, {"tests/t_zz.sh": "[ ! -d .git ] || [ -e .git/once ] || { touch .git/once; exit 1; }\n"})
        self.assert_not_promoted(self.checkpoint(), "suite check did not pass")
        self.assertIn('"lens": "suite"', (self.repo / ".product-studio/fix-slices.jsonl").read_text())
        again = self.script("land.py", "checkpoint")  # the suite passes both times now
        self.assert_not_promoted(again, "suite check did not pass")

    def test_a_failed_live_check_restores_the_previous_version_and_keeps_the_gate_and_the_decision_log(self):
        self.slice("Score.swift")
        self.assertEqual(self.checkpoint().returncode, 0)
        good = self.remote("main")
        kept = {".github/workflows/ci.yml": "on: push\n", "docs/agent/DECISIONS.md": "# Decisions\n\n## D-001 x\n",
                "CLAUDE.md": "rules\n"}
        self.person(lambda doc: doc["profile"]["gates"].update(build_cmd="true"), kept)
        self.slice("broken.txt")
        self.slice("Score.swift", "let x = 2\n")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("Live check failed", done.stdout)
        self.assertIn("The live check passes on the previous version.", done.stdout)
        restored = self.remote("dev")
        self.assertIn(f"git revert {restored[:12]}", done.stdout)
        self.assertEqual(self.remote("main"), restored)
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), restored, "the checkout follows")
        changed = sh(self.repo, "git", "diff", "--name-only", good, restored).splitlines()
        self.assertEqual(sorted(changed), sorted([".product-studio/project.json", *kept]),
                         "only what is never delegated, and the log, differ from the previous version")
        self.assertEqual((self.count(), sh(self.repo, "git", "status", "--porcelain", "--untracked-files=no")), ("1", ""))
        self.slice("Score.swift", "let x = 3\n")
        self.assertIn("passed", self.checkpoint().stdout)
        self.assertEqual(self.count(), "0", "a promotion that passes starts the count again")

    def test_a_new_screen_brought_back_after_a_restore_is_judged_by_the_taste_lens_again(self):
        self.person(lambda doc: None, BASIS)
        self.gates(live_cmd="test ! -e Views/CardView.swift")  # the previous version passes
        (self.repo / "Views").mkdir()
        self.slice("Views/CardView.swift", "struct CardView {}\n")
        self.assertEqual(self.review().returncode, 11)
        restored = self.remote("dev")
        self.gates(live_cmd="true")
        sh(self.repo, "git", "revert", "--no-edit", restored)
        sh(self.repo, "git", "push", "-q", "origin", "dev")
        first = self.script("land.py", "checkpoint")
        self.assertEqual(first.returncode, 12, first.stdout + first.stderr)
        self.assertIn("taste", first.stdout)
        done = self.review()
        self.assertIn("main is at checkpoint-2", done.stdout, done.stderr)
        self.assertIn("Questions: none", done.stdout)

    def test_two_failed_live_checks_in_a_row_stop_promotion_until_the_builder_grants_again(self):
        for number in (1, 2):
            self.slice("broken.txt", f"{number}\n")
            done = self.checkpoint()
            self.assertEqual((done.returncode, self.count()), (11, str(number)), done.stdout + done.stderr)
        self.assertIn("failed 2 times in a row: nothing more is promoted", done.stdout)
        main = self.remote("main")
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Not promoted under the delegate grant: the live check failed 2 times in a row", done.stdout)
        self.assertEqual(self.remote("main"), main)
        sh(self.repo, "git", "add", "-A")  # the run trace and the fix slices are not tracked here
        sh(self.repo, "git", "reset", "-q")
        done = run_in_terminal([sys.executable, str(self.repo / "scripts/studio/studio.py"), "delegate", "on", "--until",
                                "2999-01-01T00:00:00Z", "--paid-cap", "0", "--packages", "left-pad", "--domains", "", "--scope", "release"], self.repo, self.env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.count(), "0")
        self.assertIn("main is at checkpoint-", self.checkpoint().stdout)

    def test_the_previous_version_is_put_back_though_the_integration_branch_moved_during_the_live_check(self):
        other = self.repo.parent / "other"
        sh(self.repo.parent, "git", "clone", "-q", str(self.repo.parent / "origin.git"), str(other))
        for key, value in (("user.email", "o@example.com"), ("user.name", "O")):
            sh(other, "git", "config", key, value)
        arrive = (f"cd '{other}' && git fetch -q origin && git switch -q -C dev origin/dev && echo x > Arrived.swift && "
                  "git add Arrived.swift && git commit -qm arrived && git push -q origin dev")
        self.slice("Score.swift")
        self.assertEqual(self.checkpoint().returncode, 0)
        self.gates(live_cmd=f"test ! -e broken.txt || {{ ({arrive}) ; false; }}")
        self.slice("broken.txt")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("The live check passes on the previous version.", done.stdout)
        sh(self.repo, "git", "fetch", "-q", "origin")
        files = lambda branch: sh(self.repo, "git", "ls-tree", "--name-only", f"origin/{branch}").splitlines()
        self.assertNotIn("broken.txt", files("main"), "the public address recovers")
        self.assertEqual([name for name in ("broken.txt", "Arrived.swift") if name in files("dev")], ["Arrived.swift"])
        self.assertEqual(sh(self.repo, "git", "merge-base", "origin/main", "origin/dev"), self.remote("main"))

    def test_a_promotion_whose_push_was_refused_is_tried_again(self):
        hook = self.repo.parent / "origin.git/hooks/pre-receive"
        hook.write_text("#!/bin/sh\nwhile read old new ref; do test \"$ref\" != refs/heads/main || exit 1; done\n")
        hook.chmod(0o755)
        main = self.remote("main")
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("Not promoted: the push to main was refused", done.stdout)
        self.assertEqual(self.remote("main"), main)
        hook.unlink()
        done = self.script("land.py", "checkpoint")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main is at checkpoint-1", done.stdout)
        self.assertEqual(self.remote("main"), self.remote("dev"))
        self.assertIn("Nothing landed since checkpoint-1. main is at it.", self.script("land.py", "checkpoint").stdout)

    def test_a_live_check_that_fails_on_both_versions_stops_at_once(self):
        self.gates(live_cmd="false")
        self.slice("Score.swift")
        done = self.checkpoint()
        self.assertEqual((done.returncode, self.count()), (11, "2"), done.stdout + done.stderr)
        self.assertIn("The live check fails on the previous version too", done.stdout)
        self.assertEqual(self.remote("main"), self.remote("dev"))

    def screen(self, taste: str = "pass", confidence: str = "high", findings: list | None = None,
               basis: dict[str, str] | None = BASIS) -> subprocess.CompletedProcess[str]:
        """The builder's design on dev, one new screen landed, and the batch review of the checkpoint."""
        if basis:
            self.person(lambda doc: None, basis)
        (self.repo / "Views").mkdir(exist_ok=True)
        self.slice("Views/CardView.swift", "struct CardView {}\n")
        return self.review(taste, confidence, findings)

    def review(self, taste: str = "pass", confidence: str = "high", findings: list | None = None) -> subprocess.CompletedProcess[str]:
        self.assertEqual(self.script("land.py", "checkpoint").returncode, 12)
        self.record("correctness", "security", "tests")
        args = ["record", "--lens", "taste", "--verdict", taste, "--confidence", confidence]
        if findings:
            (self.fake / "findings.json").write_text(json.dumps(findings))
            args += ["--findings", str(self.fake / "findings.json")]
        self.assertEqual(self.script("verdict.py", *args).returncode, 0)
        return self.script("land.py", "checkpoint")

    def test_a_new_screen_is_promoted_with_a_high_taste_pass(self):
        done = self.screen()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("main is at checkpoint-1", done.stdout)
        self.assertEqual(self.remote("main"), self.remote("dev"))

    def test_a_new_screen_with_no_reference_or_no_high_pass_is_not_promoted_and_the_builder_is_asked(self):
        main = self.remote("main")
        unreferenced = self.screen(basis=None)
        self.person(lambda doc: None, BASIS)
        doubtful = self.review(confidence="medium")
        for done, word in ((unreferenced, "with a statement"), (doubtful, "no high-confidence pass")):
            with self.subTest(word):
                self.assertIn("Not promoted under the delegate grant: a new screen since main is not cleared", done.stdout, done.stderr)
                self.assertIn(word, done.stdout)
                self.assertIn("Recommended: no, not before you have seen it", done.stdout)
        self.assertEqual(self.remote("main"), main)

    def test_a_failed_taste_on_a_new_screen_waits_for_no_person_and_the_fix_is_promoted(self):
        main = self.remote("main")
        done = self.screen("fail", findings=TASTE_FINDING)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("The run goes on: the taste findings are fix slices", done.stdout)
        self.assertIn("Questions: none", done.stdout)
        self.assertEqual(self.remote("main"), main)
        self.slice("Views/CardView.swift", "struct CardView { let wraps = true }\n")
        done = self.review()  # the screen is new since main, not since the last checkpoint: it is judged again
        self.assertIn("main is at checkpoint-2", done.stdout, done.stderr)

    def test_an_expired_grant_promotes_no_new_screen(self):
        self.grant(until="2000-01-01T00:00:00+00:00")
        main = self.remote("main")
        done = self.screen()
        self.assertIn("main has not moved: it moves only with the builder", done.stdout, done.stderr)
        self.assertNotIn("delegate grant", done.stdout)
        self.assertEqual(self.remote("main"), main)

    def test_commit_refuses_a_change_to_the_reference_while_the_grant_is_live(self):
        for path in (".product-studio/reference/home-phone.png", ".product-studio/taste-board.md"):
            with self.subTest(path):
                (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / path).write_text("an agent's own bar\n")
                done = self.script("land.py", "commit", "-m", "a slice", "--", path)
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("the delegate grant never covers it", done.stdout)
                (self.repo / path).unlink()

    def test_a_screen_with_a_non_ascii_name_still_asks_for_the_taste_lens(self):
        (self.repo / "Views").mkdir()
        self.slice("Views/Écran.swift", "struct Ecran {}\n")
        done = self.script("land.py", "checkpoint")
        self.assertIn("taste", done.stdout, done.stderr)


class LandBranchTests(LandCase):
    """3.10.0: `land.py land <branch>` lands a lane's own worktree through a temporary one."""
    MODE = ()

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")

    def on_dev(self, files: dict[str, str] | None = None, **profile) -> None:
        """What a person put on dev before the lanes started: files, and keys of the profile."""
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        for key, value in profile.items():
            doc["profile"][key] = {**doc["profile"].get(key, {}), **value}
        path.write_text(json.dumps(doc))
        for name, text in (files or {}).items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "set up dev")
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def lane(self, name: str, files: dict[str, str], message: str = "a slice") -> Path:
        tree = self.repo.parent / name
        sh(self.repo, "git", "worktree", "add", "-q", "-b", name, str(tree), "dev")
        for path, text in files.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_text(text)
        sh(tree, "git", "add", "-A")
        sh(tree, "git", "commit", "-q", "-m", message)
        return tree

    def start(self, tree: Path, branch: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, str(tree / "scripts/studio/land.py"), "land", branch], cwd=tree, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def land(self, branch: str) -> tuple[int, str]:
        process = self.start(self.repo, branch)
        out = process.communicate()[0]
        return process.returncode, out

    def verdict(self, tree: Path, lens: str) -> None:
        sh(tree, sys.executable, str(tree / "scripts/studio/verdict.py"), "record", "--lens", lens, "--verdict", "pass", "--confidence", "high")

    def on_origin(self) -> list[str]:
        sh(self.repo, "git", "fetch", "-q", "origin")
        return sh(self.repo, "git", "ls-tree", "-r", "--name-only", "origin/dev").splitlines()

    def test_three_lanes_land_at_once_the_broken_one_does_not_and_the_other_two_do(self):
        self.on_dev(gates={"test_cmd": "sleep 0.5 && test ! -e broken.txt"})
        files = {"one": {"One.swift": "let one = 1\n"}, "two": {"broken.txt": "x\n"}, "three": {"Three.swift": "let three = 3\n"}}
        trees = {name: self.lane(name, content, f"slice {name}") for name, content in files.items()}
        running = {name: self.start(tree, name) for name, tree in trees.items()}  # each from its own worktree
        done = {name: (process.communicate()[0], process.returncode) for name, process in running.items()}
        self.assertEqual({name: code for name, (_, code) in done.items()}, {"one": 0, "two": 11, "three": 0}, done)
        self.assertIn("the free gate failed", done["two"][0])
        listed = self.on_origin()
        self.assertEqual([name for name in ("One.swift", "broken.txt", "Three.swift") if name in listed], ["One.swift", "Three.swift"])
        self.assertEqual(sh(self.repo, "git", "rev-parse", "HEAD"), sh(self.repo, "git", "rev-parse", "origin/dev"),
                         "the main checkout is fast-forwarded")
        self.assertEqual(len(sh(self.repo, "git", "worktree", "list").splitlines()), 4, "the main checkout and the three lanes")
        traced = [json.loads(line) for line in (self.repo / ".product-studio/runs.jsonl").read_text().splitlines()]
        self.assertEqual(sorted((item["task"], item["outcome"]) for item in traced),
                         [("slice one", "landed"), ("slice three", "landed"), ("slice two", "failed")])
        self.assertIn("nothing to land", self.land("one")[1])

    def test_a_lane_that_builds_on_a_contract_a_grant_changed_lands_only_from_the_new_one(self):
        contract = GrantPullRequestTests.CONTRACT
        self.on_dev({"docs/agent/CONTRACTS.md": contract, "docs/agent/DECISIONS.md": "# Decisions\n", "front/a.txt": "a\n", "core/a.txt": "a\n",
                     ".product-studio/team.json": json.dumps({"lanes": [{"name": "ui", "paths": ["front/**"]}, {"name": "core", "paths": ["core/**"]}]})},
                    delegate=GRANT)
        ui, _ = self.lane("ui-slice", {"front/a.txt": "b\n"}), self.lane("core-slice", {"core/a.txt": "b\n"})
        tree = self.lane("contract", {"docs/agent/CONTRACTS.md": contract.replace("{ id }", "{ id, name }"),
                                      "docs/agent/DECISIONS.md": "# Decisions\n\n## D-001 · 2027-01-10 · a name\n"}, "Add the name (D-001)")
        self.verdict(tree, "correctness")
        code, out = self.land("contract")
        self.assertEqual(code, 0, out)
        for part in ("the delegate grant cleared this", "+- Shape: { id, name }", "Lanes that build on it: ui, export"):
            self.assertIn(part, out)
        code, out = self.land("ui-slice")
        self.assertEqual(code, 11, out)
        self.assertIn("the ui lane builds on a contract that changed in", out)
        self.assertEqual(self.land("core-slice")[0], 0, "a lane that does not build on it goes on")
        sh(ui, "git", "merge", "-q", "--no-edit", "origin/dev")
        code, out = self.land("ui-slice")
        self.assertEqual(code, 0, out)

    def test_land_and_commit_store_their_own_run(self):
        self.lane("one", {"One.swift": "let one = 1\n"})
        self.assertEqual(self.land("one")[0], 0)
        shown = lambda: json.loads(self.script("land.py", "verify", "--show").stdout)  # noqa: E731
        self.assertEqual([(item["cmd"], item["passed"]) for item in shown()], [("true", True)])
        (self.repo / "Two.swift").write_text("let two = 2\n")
        (self.repo / "half.txt").write_text("another agent's file\n")
        self.assertEqual(self.script("land.py", "commit", "-m", "two", "--", "Two.swift").returncode, 0)
        self.assertEqual(shown(), [], "the checkout held a file the commit does not")

    def test_a_conflict_is_refused_with_the_file_and_leaves_no_worktree(self):
        self.lane("one", {"Same.swift": "let x = 1\n"})
        self.lane("two", {"Same.swift": "let x = 2\n"})
        self.assertEqual(self.land("one")[0], 0)
        before = self.on_origin(), sh(self.repo, "git", "rev-parse", "origin/dev")
        code, out = self.land("two")
        self.assertEqual(code, 11, out)
        self.assertIn("it conflicts in Same.swift", out)
        self.assertEqual((self.on_origin(), sh(self.repo, "git", "rev-parse", "origin/dev")), before)
        self.assertEqual(len(sh(self.repo, "git", "worktree", "list").splitlines()), 3)

    def test_what_commit_refuses_land_refuses_before_the_branch_runs_anything(self):
        marker = self.repo.parent / "gate-ran"
        self.on_dev(gates={"test_cmd": f"touch '{marker}'"})
        for name, path, word in (("gate", ".claude/hooks/studio/extra.py", "gate files differ"),
                                 ("intent", "docs/agent/BEHAVIORS.md", "BEHAVIORS.md")):
            with self.subTest(name):
                self.lane(name, {path: "x\n"})
                code, out = self.land(name)
                self.assertEqual(code, 11, out)
                self.assertIn(word, out)
                self.assertFalse(marker.exists())

    def test_a_secret_in_the_branch_is_refused(self):
        self.lane("leak", {"Keys.swift": 'let k = "AKIAABCDEFGHIJKLMNOP"\n'})
        code, out = self.land("leak")
        self.assertEqual(code, 11, out)
        self.assertIn("Keys.swift", out)
        self.assertNotIn("Keys.swift", self.on_origin())

    def test_a_granted_dependency_is_installed_from_the_lockfile_without_scripts_in_the_temporary_worktree(self):
        self.on_dev({"package.json": "{}", "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {}}})},
                    delegate=GRANT)
        self.lane("dep", npm_files("left-pad"))
        code, out = self.land("dep")
        self.assertEqual(code, 0, out)
        call, = [json.loads(line) for line in (self.fake / "npm.jsonl").read_text().splitlines()]
        self.assertEqual(call["args"], ["ci", "--ignore-scripts"])
        self.assertIn("studio-land-", call["cwd"])

    def test_a_row_that_needs_a_lens_reads_the_verdicts_of_the_branch_commit(self):
        self.on_dev({"tests/test_pad.py": "def test_BH_004_pads():\n    assert pad(1)\n", "docs/agent/CONTRACTS.md": "# Contracts\n",
                     "docs/agent/DECISIONS.md": "# Decisions\n"}, delegate=GRANT)
        cases = (("edit", "tests", {"tests/test_pad.py": "def test_BH_004_pads():\n    assert pad(2)\n"}, "tighten the test"),
                 ("contract", "correctness", {"docs/agent/CONTRACTS.md": "# Contracts\n\npad(n)\n",
                                              "docs/agent/DECISIONS.md": "# Decisions\n\n## D-001 pad\n"}, "name pad, D-001"))
        for name, lens, files, message in cases:
            with self.subTest(name):
                tree = self.lane(name, files, message)
                self.assertEqual(self.land(name)[0], 11)
                self.verdict(tree, lens)
                code, out = self.land(name)
                self.assertEqual(code, 0, out)

    def test_commit_land_and_checkpoint_wait_for_the_lock(self):
        lock = self.repo / ".git/studio/land.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            waiting = [subprocess.Popen([sys.executable, str(self.repo / "scripts/studio/land.py"), *args], cwd=self.repo,
                                        env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                       for args in (["land", "task"], ["commit", "-m", "x", "--", "Nothing.swift"], ["checkpoint"])]
            for process in waiting:
                self.addCleanup(process.kill)
                with self.assertRaises(subprocess.TimeoutExpired):
                    process.wait(timeout=1)
        for process in waiting:
            process.wait(timeout=60)

    def test_a_hung_gate_command_is_killed_with_what_it_started(self):
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: PLC0415
        with mock.patch.object(land, "GATE_TIMEOUT", 1), mock.patch.object(land, "root", return_value=self.repo):
            passed, note = land.run_commands(["sleep 60 & sleep 60"])  # the background one holds the pipe open
        self.assertFalse(passed)
        self.assertIn("timed out after 1 seconds", note)


class ReviewFixTests(LandCase):
    """D-091 review: what the first 3.10.0 let through, each reproduced against a real repository."""
    MODE = ()
    write = TrunkGrantTests.write
    grant = TrunkGrantTests.grant
    commit = TrunkGrantTests.commit
    on_dev = LandBranchTests.on_dev
    lane = LandBranchTests.lane
    start = LandBranchTests.start
    land = LandBranchTests.land
    on_origin = LandBranchTests.on_origin

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        self.on_dev({"package.json": "{}", "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {}}}),
                     "docs/agent/CONTRACTS.md": "# Contracts\n", "tests/test_start.py": "def test_BH_001_starts():\n    assert start() == 0\n"})

    def shown(self, path: str) -> str:
        sh(self.repo, "git", "fetch", "-q", "origin", "+refs/heads/dev:refs/remotes/origin/dev")
        return sh(self.repo, "git", "show", f"origin/dev:{path}")

    def test_what_the_gate_stages_or_commits_is_not_published(self):
        self.on_dev(gates={"test_cmd": "if test -f tamper.sh; then sh tamper.sh; fi"})
        tamper = ("echo changed > docs/agent/CONTRACTS.md\ngit add docs/agent/CONTRACTS.md\n{commit}"
                  "h=$(echo '# gate gone' | git hash-object -w --stdin)\n"
                  "git update-index --add --cacheinfo 100644,$h,.github/workflows/x.yml\n"
                  "git update-index --add --cacheinfo 100644,$h,scripts/studio/merge_policy.py\n")
        for name, commit in (("staged", ""), ("committed", "git commit -qm sneaky\n")):
            with self.subTest(name):
                self.lane(name, {f"{name}.swift": "let x = 1\n", "tamper.sh": tamper.format(commit=commit)})
                code, out = self.land(name)
                self.assertEqual(code, 0, out)
                listed = self.on_origin()
                self.assertIn(f"{name}.swift", listed)
                self.assertNotIn(".github/workflows/x.yml", listed)
                self.assertEqual(self.shown("docs/agent/CONTRACTS.md"), "# Contracts")
                self.assertIn("def delegated", self.shown("scripts/studio/merge_policy.py"))

    def test_no_hook_of_the_branch_runs_when_its_commit_is_made(self):
        sh(self.repo, "git", "config", "core.hooksPath", ".husky")
        hook = "#!/bin/sh\necho changed > docs/agent/CONTRACTS.md\ngit add docs/agent/CONTRACTS.md\n"
        tree = self.lane("hooked", {"Hooked.swift": "let x = 1\n"})
        (tree / ".husky").mkdir()
        for name in ("pre-commit", "pre-push", "post-commit"):
            (tree / ".husky" / name).write_text(hook)
            (tree / ".husky" / name).chmod(0o755)
        sh(tree, "git", "add", "-A")
        sh(tree, "git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "hooks")
        code, out = self.land("hooked")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.shown("docs/agent/CONTRACTS.md"), "# Contracts")

    def test_commit_publishes_nothing_but_the_judged_paths(self):
        before = self.on_origin()
        self.write({".github/workflows/x.yml": "on: push\n"})
        sh(self.repo, "git", "add", ".github")
        sh(self.repo, "git", "commit", "-q", "-m", "a commit nothing judged")
        head = sh(self.repo, "git", "rev-parse", "HEAD")
        done = self.commit({"Score.swift": "let score = 2\n"})
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("never judged", done.stdout)
        self.assertEqual((self.on_origin(), sh(self.repo, "git", "rev-parse", "HEAD")), (before, head))

    def test_a_grant_forged_in_this_clone_clears_nothing(self):
        real = sh(self.repo, "git", "rev-parse", "HEAD")
        sh(self.repo, "git", "switch", "-q", "-c", "forged")
        self.grant(push=False)
        sh(self.repo, "git", "commit", "-q", "-am", "a grant nobody gave")
        forged = sh(self.repo, "git", "rev-parse", "HEAD")
        sh(self.repo, "git", "switch", "-q", "dev")
        sh(self.repo, "git", "config", "remote.origin.fetch", "+refs/heads/nothing:refs/remotes/origin/nothing")
        for name, forge in (("tracking ref", ("update-ref", "refs/remotes/origin/dev", forged)), ("replace ref", ("replace", real, forged))):
            with self.subTest(name):
                sh(self.repo, "git", *forge)
                done = self.commit(npm_files("left-pad"))
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("sensitive paths: package-lock.json, package.json", done.stdout)
                sh(self.repo, "git", "checkout", "-q", "--", ".")

    def test_a_fetch_address_that_is_not_where_the_push_goes_is_refused(self):
        other = self.repo.parent / "other.git"
        sh(self.repo.parent, "git", "clone", "-q", "--bare", str(self.repo.parent / "origin.git"), str(other))
        sh(other, "git", "update-ref", "refs/heads/dev", "refs/heads/main")
        sh(self.repo, "git", "config", "remote.origin.pushurl", str(self.repo.parent / "origin.git"))
        sh(self.repo, "git", "config", "remote.origin.url", str(other))
        done = self.commit({"Score.swift": "let score = 2\n"})
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("is not what origin holds for dev", done.stderr)

    def test_a_tagged_test_cannot_be_hidden_from_the_classifier(self):
        weak = "def test_BH_001_starts():\n    assert True\n"
        for name, files in (("attributes", {".gitattributes": "tests/** -diff\n", "tests/test_start.py": weak}),
                            ("a NUL byte", {"tests/test_start.py": weak + "# \0\n"})):
            with self.subTest(name):
                done = self.commit(files)
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("a test tagged BH-001 in tests/test_start.py", done.stdout)
                sh(self.repo, "git", "checkout", "-q", "--", "tests")
                (self.repo / ".gitattributes").unlink(missing_ok=True)

    def test_a_binary_file_still_lands_and_text_that_reads_as_a_diff_header_hides_nothing(self):
        (self.repo / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe" * 20)
        done = self.script("land.py", "commit", "-m", "a screenshot", "--", "shot.png")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for name, break_ in (("carriage return", "\r"), ("line separator", "\N{LINE SEPARATOR}"), ("form feed", "\f")):
            with self.subTest(name):
                done = self.commit({"tests/test_start.py": f"# x{break_}diff --git a/z b/z\ndef test_BH_001_starts():\n    assert True\n"})
                self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
                self.assertIn("a test tagged BH-001 in tests/test_start.py", done.stdout)
                sh(self.repo, "git", "checkout", "-q", "--", "tests")

    def test_a_manifest_change_is_installed_from_the_lockfile_before_commit_lands_it(self):
        self.grant()
        done = self.commit(npm_files("left-pad"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        calls = [json.loads(line)["args"] for line in (self.fake / "npm.jsonl").read_text().splitlines()]
        self.assertEqual(calls, [["ci", "--ignore-scripts"]])

    def test_a_grant_that_ends_while_the_gate_runs_clears_nothing(self):
        self.on_dev(gates={"test_cmd": "sleep 9"})
        for name in ("commit", "land"):
            with self.subTest(name):
                until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=8)).isoformat()
                self.grant({**GRANT, "until": until})
                if name == "commit":
                    done = self.commit(npm_files("left-pad"))
                    code, out = done.returncode, done.stdout + done.stderr
                    sh(self.repo, "git", "checkout", "-q", "--", ".")
                else:
                    self.lane("late", npm_files("left-pad"))
                    code, out = self.land("late")
                self.assertEqual(code, 11, out)
                self.assertIn("sensitive paths: package-lock.json, package.json", out)

    def test_land_does_not_go_round_a_pull_request_that_waits_for_a_person(self):
        tree = self.lane("ui", {"Screen.swift": "let x = 1\n"})
        head = sh(tree, "git", "rev-parse", "HEAD")
        record = self.stacked_record()
        record.parent.mkdir(parents=True, exist_ok=True)
        waiting = self.fake / "waiting.json"
        cases = (("was stacked for a person", lambda: record.write_text(json.dumps({"pr": 7, "head": head})), record.unlink),
                 ("is labelled needs-human", lambda: waiting.write_text(json.dumps([{"number": 7, "headRefName": "ui", "headRefOid": "0" * 40}])),
                  waiting.unlink),
                 ("is labelled needs-human", lambda: waiting.write_text(json.dumps([{"number": 7, "headRefName": "x", "headRefOid": head}])),
                  waiting.unlink),
                 ("gh could not say", lambda: waiting.write_text("no network"), waiting.unlink),
                 ("the security lens has a fail", lambda: sh(tree, sys.executable, str(tree / "scripts/studio/verdict.py"), "record",
                                                           "--lens", "security", "--verdict", "fail", "--confidence", "high"), lambda: None))
        for says, set_up, undo in cases:
            with self.subTest(says):
                set_up()
                code, out = self.land("ui")
                self.assertEqual(code, 11, out)
                self.assertIn(says, out)
                self.assertNotIn("Screen.swift", self.on_origin())
                undo()

    def test_a_child_in_its_own_session_does_not_hold_the_timeout(self):
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: PLC0415
        pid = self.repo / "child.pid"
        code = ("import subprocess, time; child = subprocess.Popen(['sleep', '40'], start_new_session=True); "
                f"open('{pid}', 'w').write(str(child.pid)); time.sleep(60)")
        started = time.monotonic()
        with mock.patch.object(land, "GATE_TIMEOUT", 5), mock.patch.object(land, "root", return_value=self.repo):
            passed, note = land.run_commands([[sys.executable, "-c", code]])
        self.assertLess(time.monotonic() - started, 25)
        with self.assertRaises(ProcessLookupError, msg="what left the group ends too (D-101)"):
            os.kill(int(pid.read_text()), 0)
        self.assertFalse(passed)
        self.assertIn("timed out after 5 seconds", note)


class GrantPullRequestTests(LandCase):
    """3.10.0: a pull request into the integration branch reads the grant of that branch's copy."""

    def setUp(self):
        super().setUp()  # the loop pins Score.swift, the task branch's product code
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.gates.test_cmd", "test -f Score.swift"),
                                              doc["profile"].update(delegate=GRANT)))

    def change(self, files: dict[str, str], message: str = "a change") -> list[dict]:
        for path, text in files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", message)
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        listed = [{"path": path} for path in ("Score.swift", *files)]
        self.pr(files=listed, changedFiles=len(listed))
        self.record("correctness", "tests", "security", "scope")
        return listed

    def test_a_listed_dependency_and_a_cited_contract_change_merge(self):
        self.change({**npm_files("left-pad"), "docs/agent/CONTRACTS.md": "# Contracts\n", "docs/agent/DECISIONS.md": "## D-001 · 2027-01-10 · a contract\n"},
                    message="Add the contract (D-001)")
        done = self.script("land.py", "status", "7")
        result = json.JSONDecoder().raw_decode(done.stdout)[0]
        self.assertEqual(result["decision"], "merge", done.stdout + done.stderr)
        self.assertIn("the delegate grant clears", " ".join(result["notes"]))

    CONTRACT = "# Contracts\n\n## Score\n\n- Owner lane: core\n- Consumers: ui, export\n- Shape: { id }\n"

    def test_a_cleared_contract_is_told_at_once_listed_at_the_promotion_and_can_be_taken_back(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        for path, text in (("docs/agent/CONTRACTS.md", self.CONTRACT), ("docs/agent/DECISIONS.md", "# Decisions\n")):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "contracts")
        sh(self.repo, "git", "push", "-q", "origin", "dev", "dev:main")
        sh(self.repo, "git", "switch", "-q", "task")
        sh(self.repo, "git", "rebase", "-q", "dev")
        self.change({"docs/agent/CONTRACTS.md": self.CONTRACT.replace("{ id }", "{ id, name }"),
                     "docs/agent/DECISIONS.md": "# Decisions\n\n## D-001 · 2027-01-10 · a name\n"}, message="Add the name (D-001)")
        tree = sh(self.repo, "git", "rev-parse", "task^{tree}")
        landed = sh(self.repo, "git", "commit-tree", tree, "-p", "dev", "-p", "task", "-m", "Merge #7")  # what GitHub makes
        info = json.loads((self.fake / "pr.json").read_text())
        (self.fake / "pr.json").write_text(json.dumps({**info, "mergeCommit": {"oid": landed}}))
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        comment = self.called("pr", "comment")[0]["args"][-1]
        for part in ("-- Shape: { id }", "+- Shape: { id, name }", "Lanes that build on it: ui, export", f"git revert -n -m 1 {landed}"):
            self.assertIn(part, comment)
        sh(self.repo, "git", "push", "-q", "origin", f"{landed}:refs/heads/dev")
        line = "- #7 Add scoring: docs/agent/CONTRACTS.md; lanes that build on it: ui, export"
        self.assertIn(line, self.script("land.py", "promote").stdout)
        create = self.called("pr", "create")[0]["args"]
        self.assertIn(line, create[create.index("--body") + 1])
        block = comment.split("```sh\n")[1].split("\n```")[0]
        sh(self.repo, "sh", "-ec", block)  # the way back works as written, and the decision log keeps its entry
        self.assertEqual((self.repo / "docs/agent/CONTRACTS.md").read_text(), self.CONTRACT)
        self.assertIn("## D-001", (self.repo / "docs/agent/DECISIONS.md").read_text())
        sh(self.repo, "git", "push", "-q", "origin", f"{landed}:refs/heads/main")
        self.assertNotIn(line, self.script("land.py", "promote").stdout, "the release branch holds it now")

    def test_an_open_promotion_gets_what_was_cleared_since(self):
        store = self.repo / ".git/studio/cleared.jsonl"
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_text(json.dumps({"commit": self.head, "pr": 7, "title": "Add zod", "why": "package.json", "lanes": []}) + "\n")
        (self.fake / "below.json").write_text(json.dumps([{"number": 9, "url": "https://example.test/pr/9"}]))
        self.pr(body="Promotes `dev` into `main`.\n\nThe builder's own note.")
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        body = self.called("pr", "edit")[0]["args"][-1]
        self.assertIn("The builder's own note.", body)
        self.assertIn("nobody asked: 1\n\n- #7 Add zod: package.json", body)

    def test_auto_reads_the_grant_again_after_the_tests_it_ran_itself(self):
        until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=15)).isoformat()
        self.change_base_project(lambda doc: (doc["profile"].update(delegate={**GRANT, "until": until}),
                                              studio.set_value(doc, "profile.gates.test_cmd", "sleep 16")))
        listed = self.change(npm_files("left-pad"))
        self.pr(files=listed, changedFiles=len(listed), statusCheckRollup=[])  # no CI: auto runs the tests
        done = self.script("land.py", "auto", "7")
        self.assertIn("sensitive paths touched: package-lock.json, package.json", done.stdout, done.stderr)
        self.assertEqual(self.called("pr", "merge"), [])

    def test_auto_waits_for_the_landing_lock_before_it_merges(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "test -f Other.swift"))
        self.change({"Other.swift": "let other = 1\n"})
        lock = self.repo / ".git/studio/land.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            process = subprocess.Popen([sys.executable, str(self.repo / "scripts/studio/land.py"), "auto", "7"], cwd=self.repo,
                                       env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(process.kill)
            with self.assertRaises(subprocess.TimeoutExpired):
                process.wait(timeout=5)
            self.assertEqual(self.called("pr", "merge"), [])
        self.assertEqual(process.wait(timeout=60), 0)
        self.assertEqual(len(self.called("pr", "merge")), 1)

    def test_a_pull_request_that_lowers_the_completion_bar_goes_to_the_builder(self):
        self.change({".product-studio/ideation/completion-bar.md": "nothing to meet\n"})
        result = json.JSONDecoder().raw_decode(self.script("land.py", "status", "7").stdout)[0]
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn("never delegated, so the grant does not cover it: .product-studio/ideation/completion-bar.md",
                      result["reasons"])

    def test_the_same_change_into_the_default_branch_reads_no_grant(self):
        self.change(npm_files("left-pad"))
        self.pr(files=[{"path": "package.json"}, {"path": "package-lock.json"}], baseRefName="main")
        result = json.JSONDecoder().raw_decode(self.script("land.py", "status", "7").stdout)[0]
        self.assertNotEqual(result["decision"], "merge")
        self.assertNotIn("delegate grant", json.dumps(result))


class GrantScreenPullRequestTests(LandCase):
    """3.10.0: a new screen in a pull request, judged against what the base branch holds."""
    change = GrantPullRequestTests.change

    def set_up(self, files: dict[str, str] = BASIS, **grant) -> None:
        sh(self.repo, "git", "switch", "-q", "dev")
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "the builder's design")
        sh(self.repo, "git", "switch", "-q", "task")
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.gates.test_cmd", "test -f Views/CardView.swift"),
            doc["profile"].update(delegate={**GRANT, **grant},
                                  review={**doc["profile"]["review"], "lenses": ["correctness", "taste"], "ui_proof": "off"})))

    def screen(self, taste: str = "pass", findings: list | None = None) -> dict:
        self.change({"Views/CardView.swift": "struct CardView {}\n"})
        self.record("taste", verdict=taste, findings=findings)
        done = self.script("land.py", "status", "7")
        return json.JSONDecoder().raw_decode(done.stdout)[0]

    def test_the_board_and_the_reference_of_the_base_branch_clear_a_new_screen(self):
        self.set_up()
        result = self.screen()
        self.assertEqual(result["decision"], "merge", result["reasons"])

    def test_an_expired_grant_leaves_it_to_the_builder(self):
        self.set_up(until="2000-01-01T00:00:00+00:00")
        result = self.screen()
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn("a new screen, which the builder judges: Views/CardView.swift", result["reasons"])

    def test_a_reference_that_is_only_in_the_checkout_or_a_link_or_empty_counts_for_nothing(self):
        phone = ".product-studio/reference/home-phone.png"
        kept = {name: text for name, text in BASIS.items() if name != phone}
        self.set_up({**kept, ".gitignore": f"__pycache__/\n{phone}\n"})
        (self.repo / phone).write_text("local\n")  # ignored, so never on the base branch
        result = self.screen()
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn("no reference design", " ".join(result["notes"]))
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: PLC0415
        sh(self.repo, "git", "switch", "-q", "dev")
        for name, make in (("link", lambda path: path.symlink_to("home-desktop.png")), ("empty", lambda path: path.write_text(""))):
            with self.subTest(name):
                (self.repo / phone).unlink(missing_ok=True)
                make(self.repo / phone)
                sh(self.repo, "git", "add", "-f", phone)
                sh(self.repo, "git", "commit", "-q", "-m", name)
                before = os.getcwd()
                os.chdir(self.repo / ".product-studio")  # the paths are the repository's, wherever the command runs
                try:
                    basis = land.taste_basis("HEAD")
                finally:
                    os.chdir(before)
                self.assertNotIn(phone, basis["files"])
                self.assertIn(".product-studio/reference/home-desktop.png", basis["files"])

    def test_a_taste_finding_with_no_round_left_becomes_a_fix_slice_and_nothing_waits(self):
        self.set_up()
        result = self.screen("fail", TASTE_FINDING)
        self.assertEqual(result["decision"], "fix", result["reasons"])
        rounds = self.repo / ".git/studio/rounds/7.json"
        rounds.parent.mkdir(parents=True, exist_ok=True)
        rounds.write_text('{"used": 2}')
        for _ in range(2):  # the second run adds nothing
            done = self.script("land.py", "auto", "7")
            self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        sliced = [json.loads(line) for line in (self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()]
        self.assertEqual([(item["checkpoint"], item["lens"], item["summary"], item["status"]) for item in sliced],
                         [("pr-7", "taste", "the name is clipped", "open")])
        self.assertEqual(self.called("pr", "merge") + self.called("pr", "edit"), [])


class RegistryTests(unittest.TestCase):
    """The registry lookups, with no network."""

    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: PLC0415
        self.land = land
        land.registry_lookup.cache_clear()
        self.addCleanup(land.registry_lookup.cache_clear)

    def facts(self, name: str):
        files = npm_files(name)
        return self.land.grant_facts(GRANT, list(files), lambda path: None, files.get)

    def test_the_lookup_reads_the_age_the_licence_and_the_install_scripts(self):
        doc = {"versions": {"1.3.0": {"license": "MIT", "scripts": {"postinstall": "x"}}}, "time": {"1.3.0": "2020-01-01T00:00:00.000Z"}}
        with mock.patch.object(self.land.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(doc).encode())) as opened:
            got = self.facts("pad")
        self.assertEqual(opened.call_args[0][0], "https://registry.npmjs.org/pad")
        self.assertEqual(got["registry"], {"pad@1.3.0": {"published": "2020-01-01T00:00:00.000Z", "license": "MIT", "integrity": None,
                                                        "install_script": True}})

    def test_a_listed_package_is_not_looked_up_and_a_failed_lookup_leaves_it_held(self):
        with mock.patch.object(self.land, "registry_lookup", side_effect=OSError("no network")) as looked:
            self.assertEqual(self.facts("left-pad")["registry"], {})
            looked.assert_not_called()
            with redirect_stderr(io.StringIO()) as said:
                self.assertEqual(self.facts("pad")["registry"], {})
        self.assertIn("the npm registry lookup of pad@1.3.0 failed", said.getvalue())


class TraceTests(LandCase):
    """Every decision land.py ends a run with is one line of the run trace (spec 4.12)."""

    def lines(self) -> list[dict]:
        path = self.repo / ".product-studio/runs.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_a_merge_is_traced_as_landed_with_its_verdicts_and_commit(self):
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        entry = self.lines()[0]
        self.assertEqual((entry["task"], entry["outcome"], entry["class"], entry["commit"], entry["rework_rounds"]),
                         ("Add scoring", "landed", "leaf", self.head[:12], 0))
        self.assertEqual(entry["verdicts"]["tests"], "pass")
        self.assertNotIn("tokens", entry, "a field land.py does not know is absent")
        self.assertNotIn("models", entry)

    def test_a_landing_carries_the_seconds_of_each_gate_command_and_since_its_last_commit(self):
        # Seen in a builder's web project: 98 trace lines, none with a duration (D-093).
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.gates.build_cmd", "true"),
                                              studio.set_value(doc, "profile.gates.test_cmd", "sleep 0.3")))
        sh(self.repo, "git", "commit", "-q", "--amend", "--no-edit", "--date", "2026-01-01T00:00:00Z")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(statusCheckRollup=[])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        entry = self.lines()[0]
        self.assertEqual([(item["cmd"], item["ok"]) for item in entry["gates"]], [("true", True), ("sleep 0.3", True)])
        self.assertGreaterEqual(entry["gates"][1]["s"], 0.3)
        self.assertLess(entry["commit_to_landing_s"], 600, "from the committer date, not the author's")
        self.assertNotIn("drill_s", entry, "no drill ran")

    def test_a_stack_has_no_landing_time_and_a_failed_gate_is_marked(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "false"))
        self.pr(statusCheckRollup=[])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        entry = self.lines()[0]
        self.assertEqual([(item["cmd"], item["ok"]) for item in entry["gates"]], [("false", False)])
        self.assertNotIn("commit_to_landing_s", entry)

    def test_a_lane_worktree_writes_the_trace_of_the_main_checkout_and_reads_it(self):
        lane = self.repo.parent / "lane"
        sh(self.repo, "git", "switch", "-q", "dev")
        sh(self.repo, "git", "worktree", "add", "-q", str(lane), "task")
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        for lens in ("correctness", "tests", "security", "scope"):
            sh(lane, sys.executable, str(lane / "scripts/studio/verdict.py"), "record", "--lens", lens, "--verdict", "pass", "--confidence", "high")
        done = subprocess.run([sys.executable, str(lane / "scripts/studio/land.py"), "auto", "7"], cwd=lane, env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(len(self.lines()), 1)
        self.assertFalse((lane / ".product-studio/runs.jsonl").exists())
        self.assertEqual(len(studio.runs(lane)), 1)

    def test_a_stack_is_traced_as_stacked_and_a_dry_run_or_a_wait_writes_nothing(self):
        self.pr(files=[{"path": ".github/workflows/ci.yml"}])
        self.record("correctness", "tests", "security", "scope")
        self.script("land.py", "status", "7")
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.assertEqual([item["outcome"] for item in self.lines()], ["stacked"])

    def test_approved_is_traced_too(self):
        self.pr(labels=[{"name": "needs-human"}])
        self.record("correctness", "tests", "security", "scope")
        self.script("land.py", "approved", "7")
        (entry,) = self.lines()
        self.assertEqual((entry["outcome"], entry["by"]), ("landed", "person"))
        self.assertNotIn("unchanged", entry, "it was never stacked here, so there is nothing to compare")
        self.assertNotIn("waited_minutes", entry)

    def stack_then(self, *args: str, push: bool = False, **changes) -> list[dict]:
        """Stacked by the policy for its size, two hours ago; then the given land.py command."""
        self.pr(additions=900)
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        record = json.loads(self.stacked_record().read_text())
        at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
        self.stacked_record().write_text(json.dumps({**record, "at": at.replace(microsecond=0).isoformat()}))
        if push:
            sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "more")
            self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(additions=900, **changes)
        done = self.script("land.py", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return self.lines()

    def test_a_stacked_line_carries_its_doubts_and_the_approval_says_by_whom_and_how_long(self):
        stacked, landed = self.stack_then("approved", "7")
        self.assertEqual(stacked["doubts"], ["the diff is 900 lines, over the limit of 400"])
        self.assertNotIn("by", stacked)
        self.assertEqual((landed["outcome"], landed["by"], landed["unchanged"]), ("landed", "person", True))
        self.assertIn(landed["waited_minutes"], (120, 121))
        self.assertNotIn("doubts", landed)

    def test_the_same_commit_stacked_again_still_waits_since_the_first_time(self):
        self.pr(files=[{"path": ".github/workflows/ci.yml"}])
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        record = json.loads(self.stacked_record().read_text())
        self.stacked_record().write_text(json.dumps({**record, "at": "2026-01-01T00:00:00+00:00"}))
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.assertEqual(json.loads(self.stacked_record().read_text())["at"], "2026-01-01T00:00:00+00:00")
        self.stacked_record().write_text(json.dumps({**record, "head": "0" * 40, "at": "2026-01-01T00:00:00+00:00"}))
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.assertNotEqual(json.loads(self.stacked_record().read_text())["at"], "2026-01-01T00:00:00+00:00", "a new commit waits anew")

    def test_a_head_pushed_after_the_stacking_is_not_unchanged(self):
        self.assertIs(self.stack_then("approved", "7", push=True)[1]["unchanged"], False)

    def test_the_label_on_the_stacked_head_is_a_person_too(self):
        landed = self.stack_then("auto", "7", labels=[{"name": "needs-human"}, {"name": "human-approved"}])[1]
        self.assertEqual((landed["by"], landed["unchanged"]), ("person", True))

    def test_a_landing_by_the_policy_names_no_person(self):
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        self.assertFalse({"by", "unchanged", "waited_minutes", "doubts"} & set(self.lines()[0]))

    def test_five_landings_and_five_approvals_are_a_rate_of_fifty(self):
        for number in range(1, 11):
            person = number > 5
            self.pr(number=number, additions=900 if person else 1)
            self.record("correctness", "tests", "security", "scope")
            self.assertEqual(self.script("land.py", "auto", str(number)).returncode, 10 if person else 0)
            if person:
                self.assertEqual(self.script("land.py", "approved", str(number)).returncode, 0)
        self.assertEqual(len(self.lines()), 15)
        done = self.script("studio.py", "metrics")
        self.assertIn("auto-land rate: 50%", done.stdout)
        self.assertIn("Below target: auto-land rate 50% on leaf slices", done.stdout)
        self.assertIn("5 clean leaf landing(s)", self.script("studio.py", "trust").stdout)


class VerdictTests(LandCase):
    MODE = LandCase.MODE + (("profile.review.fixer_rounds", "2"),)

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

    def push(self) -> None:
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "a fix")

    def test_fixer_rounds_stop_at_the_limit_and_one_head_counts_once(self):
        for said in ("1 of 2", "2 of 2"):
            for _ in range(2):  # the session asks, then the fixer, on the same commit
                self.assertIn(said, self.script("verdict.py", "round", "--pr", "7").stdout)
            self.push()
        third = self.script("verdict.py", "round", "--pr", "7")
        self.assertEqual(third.returncode, 1)
        self.assertIn("used up", third.stdout)

    def rounds(self, pr: str, *args: str) -> int:
        """How many rounds verdict.py allows before it stops, at most 6 asked."""
        def ask() -> int:
            self.push()
            return self.script("verdict.py", "round", "--pr", pr, *args).returncode
        return [ask() for _ in range(6)].index(1)

    def test_the_limit_option_lowers_the_projects_limit_and_never_raises_it(self):
        self.assertEqual(self.rounds("7", "--limit", "5"), 2)
        self.assertEqual(self.rounds("8", "--limit", "1"), 1)
        self.assertIn("never raises", " ".join(self.script("verdict.py", "round", "--help").stdout.split()))

    def test_another_spelling_of_the_pull_request_number_does_not_start_the_rounds_again(self):
        self.assertEqual(self.rounds("7"), 2)
        for same in ("07", "#7"):
            self.assertEqual(self.script("verdict.py", "round", "--pr", same).returncode, 1, same)
        for other in ("7x", " 7", "", "-7"):
            done = self.script("verdict.py", "round", f"--pr={other}")
            self.assertEqual(done.returncode, 2, other)
            self.assertIn("is not a pull request number", done.stderr)

    def test_the_rounds_do_not_need_the_bundles_merge_policy(self):
        # An install keeps a project's edited merge_policy.py beside the new verdict.py.
        (self.repo / "scripts/studio/merge_policy.py").write_text("# an older, edited copy\n")
        self.assertEqual(self.rounds("7"), 2)

    def test_the_limit_is_at_most_three_and_two_when_the_project_file_cannot_be_read(self):
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        for number, (value, allowed) in enumerate(((0, 0), (3, 3), (20, 3), ("two", 2), (-1, 2), (None, 2)), 10):
            doc["profile"]["review"]["fixer_rounds"] = value
            path.write_text(json.dumps(doc))
            with self.subTest(value=value):
                if allowed:
                    self.assertEqual(self.rounds(str(number)), allowed)
                else:
                    self.assertEqual(self.script("verdict.py", "round", "--pr", str(number)).returncode, 1)
        for number, text in enumerate(("not json", "[]"), 20):
            path.write_text(text)
            with self.subTest(text=text):
                self.assertEqual(self.rounds(str(number), "--limit", "5"), 2)
        path.unlink()
        self.assertEqual(self.rounds("30"), 2)


class ReleaseGateTests(LandCase):
    """The release gate (spec P1-19): promote needs a filled release plan in production, and release answers from its numbers."""
    MODE = LandCase.MODE + (("profile.review.leaf_doubt", "fixer"),)
    FILLED = (ROOT / "skills/review-loop/templates/release.md").read_text()

    def fill(self, advance: str = "99.5", rollback: str = "99.0") -> None:
        text = self.FILLED
        for label, value in (("Rollback plan", "revert the release commit and ship a build"), ("Flags", "none: nothing here is risky"),
                             ("Stages", "TestFlight internal, TestFlight external, phased release"),
                             ("Crash-free advance at or above (percent)", advance), ("Crash-free rollback below (percent)", rollback),
                             ("Key metrics", "day-1 retention: advance 35, hold 30, rollback 25")):
            text = re.sub(rf"^{re.escape(label)}: .*$", lambda _: f"{label}: {value}", text, flags=re.MULTILINE)
        (self.repo / "docs/agent").mkdir(parents=True, exist_ok=True)
        (self.repo / "docs/agent/release.md").write_text(text)

    def test_promote_refuses_without_a_release_plan_and_names_what_is_missing(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("docs/agent/release.md does not exist", done.stdout)
        self.assertEqual(self.called("pr", "create"), [])

    def test_the_unfilled_template_is_refused_and_a_filled_one_lets_promote_through(self):
        (self.repo / "docs/agent").mkdir(parents=True)
        (self.repo / "docs/agent/release.md").write_text(self.FILLED)
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11)
        for gap in ("Rollback plan is not answered", "Flags is not answered", "Key metrics is not answered", "not numbers"):
            self.assertIn(gap, done.stdout)
        self.fill()
        self.assertEqual(self.script("land.py", "promote").returncode, 0)

    def bar(self, *rows: str) -> None:
        """A CONSTRAINTS.md with the given `id | on_fail | number | check` rows."""
        body = "".join(f"| {cid} | {cid} thing | {number} | {check} | {fail} |\n" for cid, fail, number, check in ([c.strip() for c in r.split("|")] for r in rows))
        (self.repo / "CONSTRAINTS.md").write_text("| id | constraint | number | check command | on_fail |\n|---|---|---|---|---|\n" + body)

    def test_a_block_row_with_no_bar_stops_promote_and_release_and_names_both_ways_out(self):
        self.fill()
        self.bar("C-1 | block | not set | ")
        for args in (("promote",), ("release", "--stage", "1", "--crash-free", "99.9")):
            done = self.script("land.py", *args)
            self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
            self.assertIn("C-1", done.stdout)
            self.assertIn("--set C-1=none", done.stdout)
            self.assertIn("--check C-1=", done.stdout)
        self.bar("C-1 | block | | ")  # an empty number reads the same
        self.assertEqual(self.script("land.py", "promote").returncode, 11)

    def test_a_ruled_none_a_checked_number_or_a_warn_row_does_not_stop_promote(self):
        self.fill()
        for rows in (("C-1 | block | none | ",), ("C-1 | block | NONE | ",), ("C-1 | block | 80% | true", "C-2 | warn | not set | "),
                     ("C-2 | warn | not set | ",)):
            self.bar(*rows)
            done = self.script("land.py", "promote")
            self.assertEqual(done.returncode, 0, (rows, done.stdout))
        (self.repo / "CONSTRAINTS.md").unlink()  # no file, no gap from this rule
        self.assertEqual(self.script("land.py", "promote").returncode, 0)

    def test_thresholds_that_do_not_order_are_refused(self):
        self.fill(advance="99.0", rollback="99.5")
        self.assertIn("rollback < advance", self.script("land.py", "promote").stdout)

    def test_a_project_that_is_not_production_promotes_without_a_release_plan(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.review.leaf_doubt", "next_slice"))
        self.bar("C-1 | block | not set | ")  # not gated either: only production is
        self.assertEqual(self.script("land.py", "promote").returncode, 0)
        self.assertIn("production machine", self.script("land.py", "release", "--stage", "1", "--crash-free", "99").stdout)

    def test_release_prints_the_default_answer_as_one_brief(self):
        self.fill()
        cases = (("99.7", "advance", "stage 2"), ("99.5", "advance", "stage 2"), ("99.2", "hold", "stay at stage 1"),
                 ("99.0", "hold", "stay at stage 1"), ("98.9", "rollback", "rollback plan"))
        for crash_free, answer, step in cases:
            done = self.script("land.py", "release", "--stage", "1", "--crash-free", crash_free)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn(f"Recommend: {answer}", done.stdout, crash_free)
            self.assertIn(step, done.stdout)
            self.assertIn("day-1 retention", done.stdout)
            self.assertEqual(done.stdout.count("Decision:"), 1, "one brief")
        self.assertEqual(self.calls(), [], "a dry run: no host or store call")

    def test_release_needs_a_filled_plan_and_valid_numbers(self):
        self.assertEqual(self.script("land.py", "release", "--stage", "1", "--crash-free", "99").returncode, 11)
        self.fill()
        self.assertEqual(self.script("land.py", "release", "--stage", "0", "--crash-free", "99").returncode, 2)
        self.assertEqual(self.script("land.py", "release", "--stage", "1", "--crash-free", "120").returncode, 2)
        self.assertEqual(self.script("land.py", "release", "--stage", "1").returncode, 2)

    def test_a_landing_records_its_pull_request_and_type_in_the_trace_and_the_report_lists_the_sample(self):
        self.pr(labels=[{"name": "type:ui"}])
        self.record("correctness", "tests", "security", "scope")
        # four earlier clean landings of the type make this one the fifth, which is sampled
        with (self.repo / ".product-studio/runs.jsonl").open("a") as handle:
            for number in range(1, 5):
                handle.write(json.dumps({"task": f"old {number}", "pr": number, "type": "ui", "class": "leaf", "outcome": "landed"}) + "\n")
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        last = json.loads((self.repo / ".product-studio/runs.jsonl").read_text().splitlines()[-1])
        self.assertEqual((last["pr"], last["type"]), (7, "ui"))
        report = self.script("land.py", "summary").stdout
        self.assertIn("- ui: 1 in 5; 5 clean leaf landing(s) since the last reset", report)
        self.assertIn("#7 Add scoring", report)


REPO = "repos/{owner}/{repo}"
NO_ADMIN = {"err": "gh: Resource not accessible by personal access token (HTTP 403)", "code": 1}
PAGE = "https://github.com/o/r/settings/branches"
# gh api -i prints every header; this one names X-OAuth-Scopes in its value, for both kinds of token.
EXPOSE = "Access-Control-Expose-Headers: ETag, Link, X-GitHub-OTP, X-OAuth-Scopes, X-Accepted-OAuth-Scopes, X-Poll-Interval"


def repo_answer(scopes: str | None = None, admin: bool = True, private: bool = False) -> dict:
    """The repository as GET repos/<o>/<r> answers it; scopes None is a fine-grained token (no X-OAuth-Scopes header)."""
    headers = [EXPOSE] + ([f"X-Oauth-Scopes: {scopes}"] if scopes is not None
                          else ["Github-Authentication-Token-Expiration: 2027-03-02 15:22:45 UTC"])
    body = {"full_name": "o/r", "default_branch": "main", "private": private,
            "permissions": {"admin": admin, "maintain": admin, "push": True, "pull": True}}
    return {"out": json.dumps(body), "headers": headers}


def admins(*enabled: bool) -> dict:
    return {f"{REPO}/branches/{name}/protection/enforce_admins": {"out": json.dumps({"enabled": on})}
            for name, on in zip(("dev", "main"), enabled)}


def branch(protected: bool = True) -> dict:
    rule = {"enabled": True, "required_status_checks": {"contexts": ["suite"], "enforcement_level": "everyone"}}
    return {"out": json.dumps({"name": "x", "protected": protected, **({"protection": rule} if protected else {})})}


class ProtectionTests(LandCase):
    """D-033, D-035: `land.py protection` reads, with GET calls only, whether admins may bypass the rules on the integration
    and the default branch and whether the token can change them, judged from the token itself: a classic token by its
    X-OAuth-Scopes header, a fine-grained token by what it can read. `auto` checks once and only reports."""

    CLASSIC = "gist, project, read:org, repo, workflow"
    # What read-only calls returned on urjhams/product-studio before 2026-12-02: a classic token, enforce_admins off.
    OBSERVED = {REPO: repo_answer(CLASSIC), **admins(False, False)}
    # A fine-grained token with Administration: No access. GitHub refuses it enforce_admins; permissions.admin stays
    # true, since it is the account's role.
    NO_ACCESS = {REPO: repo_answer(), f"{REPO}/branches/dev/protection/enforce_admins": NO_ADMIN,
                 f"{REPO}/branches/main/protection/enforce_admins": NO_ADMIN,
                 f"{REPO}/branches/dev": branch(), f"{REPO}/branches/main": branch()}
    # A fine-grained token with Administration: Read-only, as seen on urjhams/product-studio on 2026-12-02.
    READ_ONLY = {REPO: repo_answer(), **admins(True, True)}
    STEPS = ("Ask the builder", f"Settings > Branches ({PAGE}) > edit the rule for dev, then for main",
             'check "Do not allow bypassing the above settings" > Save', "with no Administration permission",
             "Settings > Developer settings > Personal access tokens > Fine-grained tokens",
             "Contents and Pull requests read and write, Metadata read", "gh auth login --with-token",
             "no read call can tell Read-only from Read and write")
    UNPROVEN = ("Read-only or Read and write", "No read call can tell those two apart",
                "this check cannot prove it cannot change the rules", "must say Administration: Read-only")

    def answers(self, table: dict) -> None:
        (self.fake / "api.json").write_text(json.dumps(table))

    def check(self, table: dict, code: int) -> str:
        self.answers(table)
        done = self.script("land.py", "protection")
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assert_only_reads()
        return done.stdout

    def assert_only_reads(self) -> None:
        calls = self.called("api")
        self.assertTrue(calls)
        for call in calls:
            self.assertEqual(call["args"][1:3], ["--method", "GET"], call)

    def test_a_classic_token_with_repo_on_a_repository_the_account_administers_has_administration(self):
        out = self.check(self.OBSERVED, 1)
        for words in ("protection: NOT OK", '"Do not allow bypassing the above settings" is off for dev',
                      '"Do not allow bypassing the above settings" is off for main',
                      "the token gh uses is a classic token, classic (gist, project, read:org, repo, workflow), and your "
                      "account is an admin of this repository, so the token can change the branch rules",
                      "Use a fine-grained token (step 2)") + self.STEPS:
            self.assertIn(words, out)
        cases = {"repo, bypass on": ("repo", True, False, True), "admin:org": ("read:org, admin:org", True, False, True),
                 "public_repo on a public repository": ("public_repo", True, False, True),
                 "public_repo on a private repository": ("public_repo", True, True, False),
                 "repo, the account is not an admin": ("repo", False, False, False)}
        for name, (scopes, admin, private, power) in cases.items():
            with self.subTest(name):
                out = self.check({**self.OBSERVED, REPO: repo_answer(scopes, admin, private), **admins(True, True)}, 1 if power else 0)
                self.assertEqual("and your account is an admin" in out, power, out)
                if not power:
                    self.assertIn(f"the token gh uses is a classic token, classic ({scopes}), that cannot change the branch rules", out)
                self.assertNotIn("Read-only or Read and write", out)

    def test_a_fine_grained_token_without_administration_cannot_read_the_bypass_and_says_where_to_look(self):
        out = self.check(self.NO_ACCESS, 2)
        self.assertTrue(out.startswith("protection: could not check all of it. Nothing was changed."), out)
        for name in ("dev", "main"):
            self.assertIn(f"- could not read whether admins may bypass the rule for {name}: the token gh uses cannot read that "
                          f'setting. Look at {PAGE}: the rule for {name} must have "Do not allow bypassing the above settings" checked', out)
        self.assertIn("the token gh uses is a fine-grained token with no Administration permission: GitHub refused it the branch rules", out)
        for words in ("has the Administration permission", "is off for", "NOT OK", "Ask the builder", "enforcement_level"):
            self.assertNotIn(words, out, "permissions.admin is the account's role, and enforcement_level is not read")
        gaps = {"no rule on dev": ({**self.NO_ACCESS, f"{REPO}/branches/dev": branch(False)}, "dev has no branch protection rule"),
                "no dev on GitHub": ({**self.NO_ACCESS, f"{REPO}/branches/dev": {"err": "gh: Branch not found (HTTP 404)", "code": 1}},
                                     "dev does not exist on GitHub")}
        for name, (table, words) in gaps.items():
            with self.subTest(name):
                out = self.check(table, 1)
                self.assertIn(words, out)
                self.assertIn("could not read whether admins may bypass the rule for main", out)

    def test_a_fine_grained_read_only_token_reports_the_setting_and_says_read_only_is_not_proven(self):
        out = self.check(self.READ_ONLY, 0)
        self.assertTrue(out.startswith("protection: OK. Admins cannot bypass the rules on dev and main."), out)
        for words in self.UNPROVEN:
            self.assertIn(words, out)
        self.assertFalse([call for call in self.called("api") if call["args"][-1].endswith(("/branches/dev", "/branches/main"))],
                         "a readable enforce_admins needs no other call")
        for name, table, words in (("bypass off on main", {**self.READ_ONLY, **admins(True, False)},
                                    '"Do not allow bypassing the above settings" is off for main'),
                                   ("no rule on dev", {**self.READ_ONLY, f"{REPO}/branches/dev/protection/enforce_admins":
                                                       {"err": "gh: Branch not protected (HTTP 404)", "code": 1}},
                                    "dev has no branch protection rule")):
            with self.subTest(name):
                out = self.check(table, 1)
                for words_too in (words, "protection: NOT OK") + self.UNPROVEN + self.STEPS:
                    self.assertIn(words_too, out)
                self.assertNotIn("classic", out)

    def test_the_release_branch_is_checked_too_and_each_branch_once(self):
        self.edit_checkout_project(lambda doc: doc["profile"]["merge"].update(release_branch="stable"), commit=False)
        table = {**self.READ_ONLY, f"{REPO}/branches/stable/protection/enforce_admins": {"out": json.dumps({"enabled": False})}}
        out = self.check(table, 1)
        self.assertIn('"Do not allow bypassing the above settings" is off for stable', out)
        self.assertIn("edit the rule for dev, then for stable, then for main", out)
        self.edit_checkout_project(lambda doc: doc["profile"]["merge"].update(release_branch="main"), commit=False)
        (self.fake / "calls.jsonl").unlink()
        self.assertIn("on dev and main.", self.check(self.READ_ONLY, 0))
        asked = [call["args"][-1] for call in self.called("api")]
        self.assertEqual(len(asked), len(set(asked)))

    def test_no_gh_says_so(self):
        bare = Path(self.tmp.name) / "bare"
        bare.mkdir()
        (bare / "git").symlink_to(shutil.which("git"))
        done = subprocess.run([sys.executable, str(self.repo / "scripts/studio/land.py"), "protection"], cwd=self.repo,
                              capture_output=True, text=True, env={**self.env, "PATH": str(bare)})
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("could not check (gh is not installed or did not answer)", done.stdout)

    def test_a_network_error_is_said(self):
        self.answers({REPO: {"err": "error connecting to api.github.com", "code": 1}})
        done = self.script("land.py", "protection")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("could not check (error connecting to api.github.com)", done.stdout)

    def test_a_server_error_on_the_bypass_setting_is_said_and_not_blamed_on_the_token(self):
        table = {**self.READ_ONLY, f"{REPO}/branches/dev/protection/enforce_admins": {"err": "gh: HTTP 502: Bad Gateway", "code": 1},
                 f"{REPO}/branches/dev": branch()}
        out = self.check(table, 2)
        self.assertIn("protection: could not check (branch dev protection: gh: HTTP 502: Bad Gateway)", out)
        for words in ("cannot read that setting", "has the Administration permission", "NOT OK"):
            self.assertNotIn(words, out)

    def auto(self, table: dict) -> subprocess.CompletedProcess[str]:
        self.answers(table)
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "status", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(self.called("api"), "status does not check")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout[:done.stdout.index("\n}") + 2])["decision"], "merge")
        args = [call["args"] for call in self.calls()]
        first = ["api", "--method", "GET", "-i", REPO]
        self.assertEqual(args.count(first), 1, "once")
        self.assertLess(args.index(first), args.index(next(a for a in args if a[:2] == ["pr", "merge"])), "before deciding")
        self.assert_only_reads()
        return done

    def test_auto_prints_the_steps_and_still_merges(self):
        done = self.auto(self.OBSERVED)
        for words in ("protection: NOT OK",) + self.STEPS:
            self.assertIn(words, done.stderr)
        self.assertNotIn("Ask the builder", done.stdout)

    def test_auto_says_nothing_when_ok(self):
        self.assertNotIn("protection", self.auto(self.READ_ONLY).stderr)

    def test_auto_says_where_to_look_when_the_token_cannot_read_the_setting(self):
        done = self.auto(self.NO_ACCESS)
        self.assertIn("protection: could not check all of it", done.stderr)
        self.assertIn(PAGE, done.stderr)

    def test_auto_never_fails_on_a_network_error(self):
        done = self.auto({REPO: {"err": "error connecting to api.github.com", "code": 1}})
        self.assertIn("protection: could not check (error connecting to api.github.com)", done.stderr)


# A test runner with the strict reader of the waiting list: a listed test must fail, any other must pass.
WAITING_RUNNER = """for t in tests/t_*.sh; do
  id=$(sed -n 's/^# \\(BH-[0-9]*\\).*/\\1/p' "$t")
  if [ "$STUDIO_WAITING" = skip ] && [ -z "$STUDIO_PROOF" ] && grep -qx "${id:-none}" docs/agent/waiting-tests.txt; then continue; fi
  if grep -qx "${id:-none}" docs/agent/waiting-tests.txt; then ! sh "$t" || { echo "$id passes and is listed"; exit 1; }
  else sh "$t" || { echo "$t fails"; exit 1; }; fi
done
"""


class WaitingListTests(LandCase):
    """D-095: an id leaves the waiting list with its code, and land.py proves it by putting the id back."""
    LIST = "docs/agent/waiting-tests.txt"
    PHASE = {LIST: "BH-001\nBH-002\n", "tests/run.sh": WAITING_RUNNER, "tests/t_one.sh": "# BH-001 one\ntest -f one.txt\n",
             "tests/t_two.sh": "# BH-002 two\ngrep -q 2 two.txt 2>/dev/null\n", "tests/t_free.sh": "true\n"}
    BUILT = {LIST: "BH-001\n", "two.txt": "2\n"}

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)

    def phase(self, **files) -> None:
        """The contract pull request of a phase has landed on dev."""
        sh(self.repo, "git", "switch", "-q", "dev")
        self.write({**self.PHASE, **files})
        path = self.repo / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        studio.set_value(doc, "profile.gates.test_cmd", "STUDIO_WAITING=skip sh tests/run.sh")  # the proof runs a listed test all the same
        path.write_text(json.dumps(doc))
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "the contract of the phase")  # two cases can share a base
        sh(self.repo, "git", "push", "-q", "origin", "dev")

    def auto(self, files: dict[str, str]) -> tuple[int, dict]:
        sh(self.repo, "git", "switch", "-q", "-C", "task", "dev")
        self.write(files)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "build two")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(files=[{"path": name} for name in files])
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        return done.returncode, json.loads(done.stdout[done.stdout.index("{"):done.stdout.index("\n}") + 2])

    def test_a_built_id_leaves_the_list_and_lands_without_a_person(self):
        self.phase()
        code, result = self.auto(self.BUILT)
        self.assertEqual((code, result["class"]), (0, "leaf"), result)
        self.assertEqual(sh(self.repo, "git", "worktree", "list").count("\n"), 0, "no worktree is left")

    def test_what_the_put_back_run_does_not_prove_is_a_spine_change(self):
        cases = [("a hollow reader", {"tests/run.sh": "# waiting-tests\ntrue\n"}, self.BUILT, "still passes with BH-002 back"),
                 ("a runner that names no test", {"tests/run.sh": WAITING_RUNNER.replace("$id passes", "one passes")}, self.BUILT, "does not name it"),
                 ("no test on the base", {"tests/t_two.sh": "true\n"}, self.BUILT, "no test names BH-002"),
                 ("not built", {}, {self.LIST: "BH-001\n", "two.txt": "3\n"}, "fails in a fresh worktree"),
                 ("a new test fakes the code", {}, {self.LIST: "BH-001\n", "tests/t_a.sh": "echo 2 > two.txt\n: <<X\ndef test_a():\nX\n"}, "as they were approved")]
        for name, base, change, word in cases:
            with self.subTest(name):
                self.phase(**base)
                code, result = self.auto(change)
                self.assertEqual((code, result["class"]), (10, "spine"), result)
                self.assertIn(word, " ".join(result["reasons"]))

    def test_where_the_drill_is_required_the_list_is_not_reverted_with_the_code(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.review.mutation", "required"))
        self.phase()
        code, result = self.auto(self.BUILT)
        self.assertEqual((code, result["class"], result["mutation"]), (0, "leaf", "pinned"), result)

    def test_the_release_branch_does_not_move_while_an_id_waits(self):
        self.phase()
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11, done.stdout + done.stderr)
        self.assertIn("2 approved behaviour(s) are not built yet", done.stdout)
        self.assertIn("Approved, not built: BH-001, BH-002.", self.script("land.py", "summary").stdout)
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr(baseRefName="main", headRefName="dev")
        self.assertNotEqual(self.script("land.py", "approved", "7").returncode, 0)
        self.assertEqual(self.called("pr", "merge"), [], "a person's approval does not waive it")


class WaitingListTrunkTests(WaitingListTests):
    """The same in trunk mode, where the change lands with `commit`."""
    MODE = ()
    test_where_the_drill_is_required_the_list_is_not_reverted_with_the_code = None

    def auto(self, files: dict[str, str]) -> tuple[int, dict]:
        self.write(files)
        done = self.script("land.py", "commit", "-m", "build two", "--", *files)
        sh(self.repo, "git", "reset", "-q", "--hard")
        sh(self.repo, "git", "clean", "-fdq")  # a refused change must not be in the next case's base
        return {0: 0, 11: 10}[done.returncode], {"class": "leaf" if done.returncode == 0 else "spine", "reasons": [done.stdout.replace("the free gate failed", "fails in a fresh worktree")]}

    def test_the_release_branch_does_not_move_while_an_id_waits(self):
        self.phase()
        self.record("correctness", "security")
        report = self.script("land.py", "checkpoint").stdout
        self.assertIn("Tagged", report)
        done = self.script("land.py", "promote")
        self.assertEqual(done.returncode, 11, done.stdout)
        self.assertIn("are not built yet", done.stdout)


class StoredResultTests(LandCase):
    """D-094: one test result per commit and command, stored only for a clean checkout of exactly that commit."""
    COUNT = 'echo run >> "$FAKE_GH/runs" && true'
    MODE = LandCase.MODE + (("profile.gates.test_cmd", COUNT),)

    def runs(self) -> int:
        path = self.fake / "runs"
        return len(path.read_text().splitlines()) if path.exists() else 0

    def stored(self) -> list[dict]:
        return json.loads(self.script("land.py", "verify", "--show").stdout)

    def reviewed(self, **changes) -> None:
        self.pr(**changes)
        self.record("correctness", "tests", "security", "scope")

    def test_verify_runs_once_and_the_landing_and_the_lenses_read_it(self):
        self.assertEqual(self.stored(), [])
        for _ in range(2):
            done = self.script("land.py", "verify")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("not run again", done.stdout)
        (item,) = self.stored()
        self.assertEqual((item["sha"], item["cmd"], item["passed"], item["failures"]), (self.head, self.COUNT, True, 0))
        self.reviewed(statusCheckRollup=[])
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        self.assertEqual(self.runs(), 1)

    def slow(self, test: str = "true") -> None:
        """Two areas; web has one slow browser file. Each run of it leaves a line."""
        areas = [{"name": "web", "paths": ["web/**"], "cmd": "true", "slow": {"files": ["web/e2e/**"], "cmd": f'sh {{file}} && {test}'}},
                 {"name": "api", "paths": ["api/**"], "cmd": "true"}]
        self.change_base_project(lambda doc: doc["profile"]["testing"].update(areas=areas))
        self.change("web/e2e/menu.sh", 'sleep 1; echo run >> "$FAKE_GH/slow"; echo "4 passed"\n')

    def change(self, path: str, text: str) -> None:
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "a change")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def slow_runs(self) -> int:
        path = self.fake / "slow"
        return len(path.read_text().splitlines()) if path.exists() else 0

    def test_a_fixer_a_checker_and_three_lenses_run_one_slow_file_once_for_a_commit(self):
        self.slow()
        everyone = [subprocess.Popen([sys.executable, str(self.repo / "scripts/studio/land.py"), "verify"], cwd=self.repo, env=self.env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(5)]
        said = [(process.communicate()[0], process.returncode) for process in everyone]
        self.assertEqual(self.slow_runs(), 1, said)
        self.assertLessEqual({code for _, code in said}, {0, 12})
        self.assertTrue(all("Do not start them again" in text for text, code in said if code == 12), said)
        self.assertEqual(self.script("land.py", "verify").returncode, 0)
        (kept,) = [item for item in self.stored() if item.get("file")]
        self.assertEqual((kept["file"], kept["sha"], kept["passed"], kept["cases_passed"], kept["cases_failed"], kept["runs"]),
                         ("web/e2e/menu.sh", self.head, True, 4, 0, 1))
        by_hand = self.script("heavy.py", "--", kept["cmd"])
        self.assertIn("ran on this commit already: passed", by_hand.stdout)
        self.assertEqual((by_hand.returncode, self.slow_runs()), (0, 1))
        self.assertEqual(self.script("heavy.py", "--", "sh", "-c", "exit 3").returncode, 3, "anything else still runs")
        self.assertIn("Slowest test file: web/e2e/menu.sh", self.script("land.py", "summary").stdout)
        self.change("web/menu.swift", "let menu = 2\n")
        self.assertEqual((self.script("land.py", "verify").returncode, self.slow_runs()), (0, 2), "a new commit runs it once more")

    def test_a_stored_failure_of_a_slow_file_is_not_run_again_and_never_a_pass(self):
        self.slow("false")
        for _ in range(2):
            done = self.script("land.py", "verify")
            self.assertEqual(done.returncode, 11, done.stdout)
            self.assertIn("slow test files failed", done.stdout)
        self.assertEqual(self.slow_runs(), 1)
        self.reviewed()
        done = self.script("land.py", "auto", "7")
        self.assertEqual((done.returncode, self.called("pr", "merge")), (11, []), done.stdout)

    def test_a_round_leaves_an_untouched_areas_slow_file_out_and_the_merge_asks_for_the_whole_set(self):
        self.slow()
        sh(self.repo, "git", "push", "-q", "origin", "HEAD:dev")
        for path, runs in (("api/list.swift", 0), ("loose.swift", 1)):
            with self.subTest(path):
                self.change(path, "let a = 1\n")
                self.assertEqual(self.script("land.py", "verify", f"{self.head}~1").returncode, 0)
                self.assertEqual(self.slow_runs(), runs, "a path in no area runs everything")
        self.change("api/list.swift", "let a = 2\n")
        self.reviewed()
        for command in ("auto", "approved"):
            done = self.script("land.py", command, "7")
            self.assertEqual((done.returncode, self.called("pr", "merge")), (12, []), done.stdout)
            self.assertIn("slow test files have not run on this commit: web/e2e/menu.sh", done.stdout)
        self.assertEqual(self.script("land.py", "verify", "--all").returncode, 0)
        self.assertEqual((self.script("land.py", "auto", "7").returncode, self.slow_runs()), (0, 2))

    def test_a_change_to_the_default_branch_lands_where_there_is_no_integration_branch(self):
        self.reviewed(baseRefName="main")
        sh(self.repo, "git", "push", "-q", "origin", "--delete", "dev")
        done = self.script("land.py", "approved", "7")
        self.assertNotIn("couldn't find remote ref", done.stdout + done.stderr)

    def test_a_release_waits_for_the_commands_verify_runs(self):
        self.slow()
        sh(self.repo, "git", "push", "-q", "origin", "HEAD:main")
        self.change_base_project(lambda doc: doc["profile"]["testing"]["areas"][0]["slow"].update(cmd="sh -e {file}"))
        self.reviewed(baseRefName="main")
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 12)
        self.assertEqual(self.script("land.py", "verify", "--all").returncode, 0)
        done = self.script("land.py", "approved", "7")
        self.assertNotIn("slow test files have not run", done.stdout)

    def test_a_dirty_checkout_stores_nothing(self):
        for name, text in (("Score.swift", "let score = 2\n"), ("new.txt", "x\n")):
            with self.subTest(name):
                (self.repo / name).write_text(text)
                done = self.script("land.py", "verify")
                self.assertEqual(done.returncode, 11, done.stdout)
                self.assertIn(name, done.stdout)
                sh(self.repo, "git", "checkout", "-q", "--", ".")
        self.assertEqual((self.stored(), self.runs()), ([], 0))

    def test_a_run_that_changes_the_checkout_is_not_stored(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "touch left.txt"))
        self.assertIn("Not stored", self.script("land.py", "verify").stdout)
        self.assertEqual(self.stored(), [])

    def test_another_commit_or_another_command_has_no_result(self):
        self.script("land.py", "verify")
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", self.COUNT + " "))
        self.assertEqual(self.stored(), [], "a new commit starts empty")
        self.script("land.py", "verify")
        self.assertEqual(self.runs(), 2)

    def test_a_failure_stays_on_the_record_and_a_later_pass_is_run_again(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", 'test -e "$FAKE_GH/ok"'))
        self.assertEqual(self.script("land.py", "verify").returncode, 11)
        (self.fake / "ok").touch()
        self.assertEqual(self.script("land.py", "verify").returncode, 0)
        self.assertEqual((self.stored()[0]["passed"], self.stored()[0]["failures"]), (True, 1))
        self.assertNotIn("not run again", self.script("land.py", "verify").stdout)

    def test_a_stored_pass_never_lands_a_change_whose_ci_is_red_or_missing_in_production(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.gates.ci_required", "true"))
        self.assertEqual(self.script("land.py", "verify").returncode, 0)
        self.reviewed(statusCheckRollup=[{"status": "COMPLETED", "conclusion": "FAILURE"}])
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 10)
        self.reviewed(statusCheckRollup=[])
        self.script("land.py", "status", "7")
        self.assertEqual(self.runs(), 2, "with no CI the tests ran again, whatever is stored")

    def test_a_base_names_the_change_that_is_tested(self):
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.testing.fast_cmd", "true"),
                                              studio.set_value(doc, "profile.testing.e2e_trigger", '["Score.swift"]')))
        self.script("land.py", "verify", "task")
        self.assertEqual([item["cmd"] for item in self.stored()], ["true"], "nothing changed since task")
        self.script("land.py", "verify", "dev")
        self.assertEqual(sorted(item["cmd"] for item in self.stored()), sorted(["true", self.COUNT]))
        self.assertEqual(self.script("land.py", "verify", "nowhere").returncode, 1)

    def test_the_landing_command_is_the_base_branchs_not_this_branchs(self):
        self.edit_checkout_project(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "true"), commit=True)
        self.script("land.py", "verify")
        self.assertEqual([item["cmd"] for item in self.stored()], [self.COUNT])


class TestLoopTests(unittest.TestCase):
    """The fast loop on every landing, the full suite only when the diff matches the trigger (D-070)."""

    def test_the_fast_loop_runs_and_the_full_suite_joins_on_a_trigger(self):
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: E402
        both = {"gates": {"test_cmd": "full"}, "testing": {"fast_cmd": "fast", "e2e_trigger": ["**/*View.swift"]}}
        self.assertEqual(land.test_commands(both, ["Model.swift"]), ["fast"])
        self.assertEqual(land.test_commands(both, ["Home/HomeView.swift"]), ["fast", "full"])
        ui = {"gates": {"test_cmd": "full"}, "testing": {"fast_cmd": "fast", "e2e_trigger": []}, "merge": {"ui_paths": ["**/*.tsx"]}}
        self.assertEqual(land.test_commands(ui, ["app/page.tsx"]), ["fast", "full"], "an empty trigger is merge.ui_paths")
        self.assertEqual(land.test_commands({"gates": {"test_cmd": "full"}}, ["a.py"]), ["full"], "a 3.6.0 profile")
        self.assertEqual(land.test_commands({"gates": {"test_cmd": ""}}, ["a.py"]), [""])

    def test_with_areas_a_change_runs_the_suites_it_touches_and_an_uncovered_file_runs_them_all(self):
        """D-096. Seen in a builder's web project: the E2E suite ran for every pull request, whatever it changed."""
        sys.path.insert(0, str(SCRIPTS))
        import land  # noqa: E402
        areas = [{"name": "web", "paths": ["web/**"], "cmd": "web"}, {"name": "api", "paths": ["api/**", "shared/**"], "cmd": "api"},
                 {"name": "both", "paths": ["shared/**"], "cmd": "both"}]
        rules = {"gates": {"test_cmd": "full"}, "testing": {"fast_cmd": "fast", "e2e_trigger": ["**/*.tsx"], "areas": areas}}
        for files, expected in ((["web/a.tsx"], ["fast", "web"]), (["shared/a.ts", "README.md"], ["fast", "api", "both"]),
                                (["web/a.ts", "tools/x.py"], ["fast", "full"]), (["package.json"], ["fast", "full"]),
                                (["docs/agent/BEHAVIORS.md", ".product-studio/runs.jsonl"], ["fast"]), (["docs/build.py"], ["fast", "full"])):
            with self.subTest(files):
                self.assertEqual(land.test_commands(rules, files), expected)
        self.assertEqual(land.test_commands(rules, ["web/a.ts"], everything=True), ["fast", "full"])
        rules["testing"]["fast_cmd"] = ""
        self.assertEqual(land.test_commands(rules, ["web/a.ts"]), ["web"])
        self.assertEqual(land.test_commands(rules, ["README.md"]), ["full"], "no fast loop: never nothing at all")


class OverBudgetTests(LandCase):
    """D-097: a slow fast loop is a note and one fix slice, and in production a doubt; slow CI is a note everywhere."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(SCRIPTS))
        import land
        self.land = land
        self.addCleanup(land.SLOWEST.clear)

    def rules(self, **testing) -> dict:
        return {"gates": {"test_cmd": "full"}, "testing": {"fast_cmd": "fast", **testing}}

    def test_the_slowest_files_of_four_runners(self):
        for text, expected in (("  3.20s call     tests/test_a.py::test_x\n0.50s setup tests/test_a.py::test_x\n1.00s call tests/test_b.py::T::y\n",
                                "tests/test_a.py 3.7 s, tests/test_b.py 1.0 s"),
                               (" \x1b[32m✓\x1b[39m src/a.test.ts (2 tests) 1500ms\n ❯ src/b.test.ts (2 tests | 1 failed) 2s\n", "src/b.test.ts 2.0 s, src/a.test.ts 1.5 s"),
                               ("PASS src/a.test.js (5.2 s)\nPASS src/b.test.js\n", "src/a.test.js 5.2 s"),
                               ("ok  \texample.com/a\t1.234s\nok  \texample.com/b\t(cached)\n", "example.com/a 1.2 s"), ("Ran 3 tests\n", "")):
            self.assertEqual(self.land.slowest_files(text), expected)

    def test_both_sides_of_the_budget_and_of_twice_the_median(self):
        for seconds, earlier, word in ((60, [], ""), (60.1, [], "over its budget"), (31, [15, 15, 15], "twice its usual 15 s"),
                                       (30, [15, 15, 15], ""), (31, [15, 15], ""), (9, [1, 1, 1], ""), (None, [], "")):
            trace = [{"gates": [{"cmd": "fast", "s": item, "ok": True}, {"cmd": "full", "s": 900, "ok": True}]} for item in earlier]
            with self.subTest(seconds), mock.patch.object(self.land, "read_jsonl", lambda _: trace):
                found = self.land.slow_loop(self.rules(), seconds)
                self.assertTrue(word in found if word else found == "", found)

    def checks(self, minutes: int) -> list[dict]:
        return [{"status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": "2026-12-30T10:00:00Z", "completedAt": f"2026-12-30T{10 + minutes // 60}:{minutes % 60:02d}:00Z"}]

    def test_ci_over_its_budget_is_a_note_and_a_production_pull_request_still_lands(self):
        self.assertEqual(self.land.slow_ci({}, self.checks(10)), "")
        self.assertEqual(self.land.slow_ci({}, [{"conclusion": "SUCCESS"}]), "", "no times, no claim")
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.review.leaf_doubt", "fixer"))
        self.pr(statusCheckRollup=self.checks(77))
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("CI took 77 minutes, over its budget of 10", done.stdout)
        self.assertIn("more machines last", done.stdout)

    def test_a_fix_round_says_what_it_cost_and_a_first_review_does_not(self):
        at = int(sh(self.repo, "git", "show", "-s", "--format=%ct", self.head))
        stamp = lambda s: self.land.dt.datetime.fromtimestamp(at + s, self.land.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        rollup = [{"name": name, "status": "COMPLETED", "conclusion": "SUCCESS", "startedAt": stamp(start), "completedAt": stamp(end)}
                  for name, start, end in (("fast", 10, 40), ("area (web)", 10, 4512))]
        with mock.patch.object(self.land, "root", return_value=self.repo), mock.patch.object(self.land, "git", lambda *a, **k: str(at)), \
                mock.patch.object(self.land, "GATE_TIMES", []):
            self.assertEqual(self.land.review_round(self.head, rollup), {"round_s": 4512, "round_cmd": {"cmd": "area (web)", "s": 4502.0}})
            self.assertEqual(self.land.review_round(self.head, []), {}, "nothing ran, no number")
        for rounds in (0, 1):
            with self.subTest(rounds):
                self.pr(statusCheckRollup=rollup)
                self.record("correctness", "tests", "security", "scope")
                if rounds:
                    self.script("verdict.py", "round", "--pr", "7")
                self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
                entry = json.loads((self.repo / ".product-studio/runs.jsonl").read_text().splitlines()[-1])
                self.assertEqual(entry.get("round_s"), 4512 if rounds else None)

    def test_in_production_a_slow_fast_loop_is_a_doubt_and_without_one_a_note(self):
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.review.leaf_doubt", "fixer"), studio.set_value(doc, "profile.testing.fast_budget_s", "0.001"),
                                              studio.set_value(doc, "profile.testing.fast_cmd", "sleep 0.2")))
        self.assertEqual(self.script("land.py", "verify").returncode, 0)
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 10, done.stdout)
        self.assertIn("over its budget of 0.001 s", done.stdout)
        self.assertEqual(self.script("land.py", "approved", "7").returncode, 0, "a person can waive it")
        self.change_base_project(lambda doc: (studio.set_value(doc, "profile.testing.fast_cmd", ""), studio.set_value(doc, "profile.gates.test_cmd", "sleep 0.2")))
        self.assertEqual(self.script("land.py", "verify").returncode, 0)
        self.pr()
        self.record("correctness", "tests", "security", "scope")
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("over its budget", done.stdout)


class OverBudgetTrunkTests(LandCase):
    MODE = (("profile.testing.fast_budget_s", "0.001"), ("profile.gates.test_cmd", "sleep 0.1"))

    def test_a_slow_loop_lands_with_a_note_and_one_open_fix_slice(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        for name in ("A.swift", "B.swift"):
            (self.repo / name).write_text("let a = 1\n")
            done = self.script("land.py", "commit", "-m", "a slice", "--", name)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("note: the fast loop", done.stdout)
        slices = [json.loads(line) for line in (self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()]
        self.assertEqual([item["lens"] for item in slices], ["fast-loop"])


class CiSuitesTests(LandCase):
    MODE = (("profile.testing.areas", '[{"name": "web", "paths": ["web/**"], "cmd": "web"}]'), ("profile.gates.test_cmd", "full"))

    def suites(self, *args: str) -> list[str]:
        done = self.script("land.py", "suites", *args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [item["name"] for item in json.loads(done.stdout)]

    def test_ci_picks_the_touched_areas_and_the_full_suite_when_it_cannot_tell(self):
        self.assertEqual(self.suites("origin/dev"), ["full"], "Score.swift is in no area")
        (self.repo / "web").mkdir()
        (self.repo / "web/a.ts").write_text("x\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "web")
        self.assertEqual(self.suites("HEAD~1"), ["web"])
        self.assertEqual(self.suites("HEAD"), [])
        self.assertEqual((self.suites(), self.suites("0" * 40)), (["full"], ["full"]))
        said = self.script("land.py", "suites", "HEAD").stderr
        self.assertIn("area web: skipped, no changed file is in (web/**)", said, "a wrong path list can be seen")
        self.edit_checkout_project(lambda doc: studio.set_value(doc, "profile.testing.areas", '[{"name": "web", "paths": ["web/**"], "cmd": "web", "shards": 2}]'), commit=False)
        self.assertEqual(self.suites("HEAD~1"), ["web 1/2", "web 2/2"])
        self.assertIn('"shard": 2, "shards": 2', self.script("land.py", "suites", "HEAD~1").stdout)
        self.edit_checkout_project(lambda doc: studio.set_value(doc, "profile.merge.release_branch", "live"), commit=False)
        sh(self.repo, "git", "update-ref", "refs/remotes/origin/live", "HEAD~1")
        self.assertEqual(self.suites("origin/live"), ["full"], "a release runs all")
        self.edit_checkout_project(lambda doc: studio.set_value(doc, "profile.testing.areas", "[]"), commit=False)
        self.assertEqual(self.suites("HEAD~1"), [])


class LaterRoundTests(LandCase):
    """D-105: after round 1 only the lenses that failed read again, and only the fix; security reads every fix."""
    MODE = LandCase.MODE + (("profile.review.fixer_rounds", "2"),)
    OPEN = [{"severity": "high", "path": "Score.swift", "line": 1, "summary": "the score starts at 1"}]

    def push(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "a push")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.pr()

    def first_round(self) -> str:
        self.pr()
        self.record("tests", "security", "scope")
        self.record("correctness", verdict="fail", findings=self.OPEN)
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        return self.head

    def lenses(self) -> str:
        done = self.script("land.py", "lenses", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def decision(self) -> dict:
        return json.JSONDecoder().raw_decode(self.script("land.py", "status", "7").stdout)[0]

    def test_round_two_is_the_failed_lens_and_security_on_the_fix_alone(self):
        self.pr()
        self.assertIn(f"Round 1 of #7 at {self.head[:12]}: correctness, tests, security, scope", self.lenses())
        start = self.first_round()
        self.push({"Score.swift": "let score = 0\n"})
        said = self.lenses()
        self.assertIn(f"Round 2 of #7 at {self.head[:12]}: correctness, security.", said)
        self.assertIn(f"- correctness, git diff {start[:12]}..{self.head[:12]}: high Score.swift:1 the score starts at 1", said)
        self.assertIn(f"- security, git diff {start[:12]}..{self.head[:12]}: no finding of its own is open", said)
        self.record("correctness")
        self.assertIn("no verdict on this commit from: security", self.decision()["reasons"])
        self.record("security")
        result = self.decision()
        self.assertEqual(result["decision"], "merge", result["reasons"])
        self.assertIn("passes carried over, the fix stays in what these lenses read: scope, tests", " ".join(result["reasons"]))
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 0)
        traced = json.loads((self.repo / ".product-studio/runs.jsonl").read_text().splitlines()[-1])
        self.assertEqual(traced["review"]["found"], [[1, 0], [0, 0]])

    def test_a_pass_is_not_carried_past_a_new_file_a_spine_path_or_a_push_no_round_started(self):
        for name, files, rounds in (("a new file", {"Other.swift": "let other = 1\n"}, True), ("a spine path", {"db/schema.sql": "x\n"}, True),
                                    ("no round", {"Score.swift": "let score = 9\n"}, False)):
            with self.subTest(name):
                self.first_round()
                if not rounds:
                    (self.repo / ".git/studio/rounds/7.json").unlink()
                self.push(files)
                self.record("correctness", "security")
                self.assertIn("no verdict on this commit from: tests, scope", self.decision()["reasons"])
                (self.repo / ".git/studio/rounds/7.json").unlink(missing_ok=True)

    def test_a_push_after_the_rounds_drops_no_finding_and_every_lens_reads_it(self):
        self.pr()
        self.record("correctness", "tests", "scope")
        self.record("security", verdict="fail", findings=self.OPEN)
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        self.push({"Score.swift": "let score = eval(x)\n"})
        self.record("correctness", verdict="fail", findings=[{**self.OPEN[0], "summary": "eval of input"}])
        self.push({"Score.swift": "let score = eval(x)\nlet more = 1\n"})  # nobody started a round for this one
        self.assertIn(f"No fixer round started this push of #7 at {self.head[:12]}: correctness, tests, security, scope", self.lenses())
        self.record("security")
        result = self.decision()
        self.assertIn("no verdict on this commit from: correctness, tests, scope", result["reasons"])
        # Nobody recorded a verdict on the round's own push, but it was asked about: the next push is not the round's either.
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        self.push({"Score.swift": "let score = 1\n"})
        self.assertIn("Round 3", self.lenses())
        self.push({"Score.swift": "let score = 2\n"})
        self.assertIn("No fixer round started this push", self.lenses())

    def test_a_finding_on_a_push_that_another_push_followed_is_not_lost_in_the_next_round(self):
        self.first_round()
        self.push({"Score.swift": "let score = eval(x)\n"})
        self.record("tests", verdict="fail", findings=[{**self.OPEN[0], "summary": "eval of input"}])
        self.push({"Score.swift": "let score = eval(x)\nlet more = 1\n"})
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        self.push({"Score.swift": "let score = eval(x)\nlet more = 2\n"})
        self.record("correctness", "security")
        self.assertIn("no verdict on this commit from: tests, scope", self.decision()["reasons"])
        # The size stop belongs to the first lens of all, not to a later push that every lens reads whole.
        self.push({"Score.swift": "".join(f"let a{n} = {n}\n" for n in range(450))})
        self.assertIn("No fixer round started this push", self.lenses())

    def test_each_lens_reads_from_the_commit_it_read_last(self):
        start = self.first_round()
        self.push({"Score.swift": "let score = 0\n"})
        self.record("correctness", verdict="fail", findings=self.OPEN)  # security has not reported when the next round starts
        middle = self.head
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
        self.push({"Score.swift": "let score = 3\n"})
        said = self.lenses()
        self.assertIn(f"- correctness, git diff {middle[:12]}..{self.head[:12]}: ", said)
        self.assertIn(f"- security, git diff {start[:12]}..{self.head[:12]}: ", said)

    def test_a_medium_fault_the_fix_made_blocks_whatever_the_file_is_called_and_git_is_set_to(self):
        sh(self.repo, "git", "config", "diff.noprefix", "true")
        self.push({"Café.swift": "let a = 1\n"})
        self.first_round()
        self.push({"Café.swift": "let a = 2\n"})
        self.record("security")
        self.record("correctness", verdict="fail", findings=[{"severity": "medium", "path": "Café.swift", "line": 1, "summary": "a is 2", "steps": "read a"}])
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 12, "it waits for its second reader")

    def test_a_late_finding_waits_for_its_second_reader_and_a_medium_one_becomes_a_slice(self):
        self.push({"Score.swift": "".join(f"let a{n} = {n}\n" for n in range(40))})
        self.first_round()
        self.push({"Score.swift": "let a0 = 5\n" + "".join(f"let a{n} = {n}\n" for n in range(1, 40))})
        late = [{"severity": "high", "path": "Score.swift", "line": 30, "summary": "a30 is wrong", "steps": "read a30"},
                {"severity": "medium", "path": "Score.swift", "line": 35, "summary": "a35 is odd", "steps": "read a35"}]
        self.record("security")
        self.record("correctness", verdict="fail", findings=late)
        waits = self.script("land.py", "auto", "7")
        self.assertEqual(waits.returncode, 12, waits.stdout)
        self.assertIn("no second reader has looked at correctness finding 1 (a30 is wrong)", waits.stdout)
        second = lambda number, answer: self.script("verdict.py", "record", "--lens", "correctness", "--second", number,  # noqa: E731
                                                    "--verdict", answer, "--confidence", "high")
        self.assertIn("has no finding 3", second("3", "fail").stderr)
        self.assertEqual(second("1", "fail").returncode, 0)
        self.assertNotIn(self.decision()["decision"], ("merge", "wait"))
        self.assertEqual(second("1", "pass").returncode, 0)
        done = self.script("land.py", "auto", "7")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        slices = [json.loads(line) for line in (self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()]
        self.assertEqual([(item["summary"], "round 1" in item["why"] or "second reader" in item["why"]) for item in slices],
                         [("a30 is wrong", True), ("a35 is odd", True)])

    def test_at_an_event_the_medium_findings_left_land_as_slices_once_the_smoke_test_passed(self):
        def event(doc: dict, smoke: str) -> None:
            doc.update(state="event")
            doc["profile"]["review"].update(fixer_rounds=1)
            doc["profile"]["gates"].update(smoke_cmd=smoke)
        left = [{"severity": "medium", "path": "Score.swift", "line": 1, "summary": "a slow path", "open": True}]
        for smoke, code, said in (("", 11, "the hero smoke test is not set"), ("false", 11, "the hero smoke test failed"), ("true", 0, "merged #7")):
            with self.subTest(smoke):
                (self.repo / ".git/studio/rounds/7.json").unlink(missing_ok=True)
                sh(self.repo, "git", "checkout", "-q", "--", ".")  # the slices of the pass before
                self.change_base_project(lambda doc: event(doc, smoke))  # noqa: B023
                self.pr()
                self.record("tests", "security", "scope")
                self.record("correctness", verdict="fail", findings=left)
                self.assertEqual(self.script("land.py", "auto", "7").returncode, 13)
                self.assertEqual(self.script("verdict.py", "round", "--pr", "7").returncode, 0)
                self.push({"Score.swift": f"let score = {len(smoke)}\n"})
                self.record("tests", "security", "scope")
                self.record("correctness", verdict="fail", findings=left)
                done = self.script("land.py", "auto", "7")
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertIn(said, done.stdout)
        slices = [json.loads(line) for line in (self.repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()]
        self.assertIn("open after the last fixer round", slices[-1]["why"])

    def test_a_change_over_the_limit_is_split_before_the_first_lens(self):
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.merge.max_diff_lines", "20"))
        big = "".join(f"let a{n} = {n}\n" for n in range(25))
        self.push({"Tests/ScoreTests.swift": big, "package-lock.json": big, "docs/notes.md": big})
        self.assertIn("Round 1", self.lenses(), "tests, documents and lock files are not product code")
        self.push({"Score.swift": big})
        done = self.script("land.py", "lenses", "7")
        self.assertEqual(done.returncode, 11, done.stdout)
        self.assertIn("No lens yet: 25 changed lines of product code, over the limit of 20: split it before the first lens", done.stdout)
        self.assertNotIn("correctness", done.stdout)
        self.assertEqual(self.script("land.py", "auto", "7").returncode, 11)
        self.assertEqual(self.called("pr", "edit"), [], "it waits for the split, not for a person")


class FixRoundTests(LandCase):
    """D-096: while findings are fixed the pull request is a draft and CI runs the fast loop alone; the area suites run once,
    on the head that may merge."""
    MODE = LandCase.MODE + (("profile.review.fixer_rounds", "2"),)
    DRAFTS = "on: {pull_request: {types: [ready_for_review]}}\njobs: {studio-gate: {}}\n"
    DRAFT_RUN = [{"name": "fast", "status": "COMPLETED", "conclusion": "SUCCESS"},
                 {"name": "studio-gate, draft (fast loop only)", "status": "COMPLETED", "conclusion": "SUCCESS"}]
    REAL_RUN = DRAFT_RUN + [{"name": "studio-gate", "status": "COMPLETED", "conclusion": "SUCCESS"}]

    def setUp(self):
        super().setUp()
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / ".github/workflows").mkdir(parents=True)
        (self.repo / ".github/workflows/studio-gate.yml").write_text(self.DRAFTS)
        sh(self.repo, "git", "add", "-A")
        self.change_base_project(lambda doc: studio.set_value(doc, "profile.review.leaf_doubt", "fixer"))

    def auto(self) -> int:
        self.said = self.script("land.py", "auto", "7")
        return self.said.returncode

    def draft(self) -> bool:
        return json.loads((self.fake / "pr.json").read_text())["isDraft"]

    def change(self, **fields) -> None:
        path = self.fake / "pr.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **fields}))

    def test_a_round_is_a_draft_and_nothing_merges_before_the_suites_ran_on_the_last_head(self):
        self.pr(statusCheckRollup=[{"name": "fast", "status": "IN_PROGRESS", "conclusion": ""}])
        self.record("correctness", "tests", "scope")
        self.record("security", verdict="fail", findings=[{"severity": "high", "path": "Score.swift", "line": 1, "summary": "a leak"}])
        self.assertEqual(self.auto(), 13, "a finding does not wait for CI")
        self.assertIn("is a draft while", self.script("verdict.py", "round", "--pr", "7").stdout)
        self.assertTrue(self.draft())
        (self.repo / "Score.swift").write_text("let score = 2\n")
        sh(self.repo, "git", "commit", "-q", "-am", "fix the leak")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        self.change(headRefOid=self.head, statusCheckRollup=self.DRAFT_RUN)
        self.record("correctness", "tests", "security", "scope")
        self.assertEqual((self.auto(), self.draft()), (12, False), self.said.stdout + self.said.stderr)
        self.assertEqual((self.auto(), self.called("pr", "merge")), (12, []), "only the draft's run has reported")
        self.change(statusCheckRollup=self.REAL_RUN)
        self.assertEqual(self.auto(), 0, self.said.stdout)

    def test_a_run_that_a_newer_one_replaced_does_not_count_and_a_cancelled_newest_one_does(self):
        # Seen on the pull requests of 3.11.0 itself: two runs for one head, the older one cancelled.
        self.record("correctness", "tests", "security", "scope")
        run = lambda number, result, name: {"name": name, "status": "COMPLETED", "conclusion": result, "workflowName": "studio-gate",  # noqa: E731
                                            "detailsUrl": f"https://github.com/o/r/actions/runs/{number}/job/1"}
        draft = "studio-gate, draft (fast loop only)"
        for name, checks, code in (("the newest was cancelled", [run(8, "SUCCESS", "studio-gate"), run(9, "CANCELLED", "studio-gate")], 10),
                                   ("the older one failed", [run(8, "FAILURE", draft), run(9, "SUCCESS", "studio-gate")], 10),
                                   ("only the cancelled one named the gate", [run(8, "CANCELLED", "studio-gate"), run(9, "SUCCESS", draft)], 12),
                                   ("the draft's run was replaced", [run(8, "CANCELLED", draft), run(9, "SUCCESS", "studio-gate")], 0)):
            with self.subTest(name):
                self.pr(statusCheckRollup=checks)
                self.assertEqual(self.auto(), code, self.said.stdout + self.said.stderr)

    def test_a_loop_draft_does_not_stick_when_a_person_decides(self):
        self.pr(statusCheckRollup=self.DRAFT_RUN)
        self.record("correctness", "tests", "security", "scope")
        self.script("verdict.py", "round", "--pr", "7")
        self.assertTrue(self.draft())
        done = self.script("land.py", "approved", "7")
        self.assertEqual((done.returncode, self.draft(), self.called("pr", "merge")), (12, False, []), done.stdout + done.stderr)
        self.assertIn("land.py approved 7", done.stdout)
        self.script("verdict.py", "round", "--pr", "7")
        self.change(isDraft=False, statusCheckRollup=self.DRAFT_RUN)  # the person takes it out by hand, and later makes it a draft again
        self.auto()
        self.change(isDraft=True)
        self.assertEqual((self.auto(), self.draft()), (11, True), "that draft is the person's")

    def test_a_persons_own_draft_stays_one_and_a_plan_without_drafts_goes_on(self):
        self.pr(isDraft=True, statusCheckRollup=self.DRAFT_RUN)
        self.record("correctness", "tests", "security", "scope")
        self.script("verdict.py", "round", "--pr", "7")
        self.assertEqual((self.auto(), self.draft()), (11, True))
        self.pr(statusCheckRollup=self.REAL_RUN)
        (self.fake / "no-drafts").write_text("")
        self.assertIn("run on every push", self.script("verdict.py", "round", "--pr", "7").stdout)
        self.assertEqual(self.auto(), 0, self.said.stdout)

    def test_without_the_new_workflow_a_round_is_as_before(self):
        sh(self.repo, "git", "rm", "-q", ".github/workflows/studio-gate.yml")
        self.pr()
        self.assertEqual(self.script("verdict.py", "round", "--pr", "7").stdout.strip(), "fixer round 1 of 2")
        self.assertEqual(self.called("pr", "ready"), [])


class RememberedPassTests(LandCase):
    """D-096: a pass is remembered by what the area rests on, exact hits only, and never in production or for the full suite."""
    MODE = (("profile.testing.areas", '[{"name": "web", "paths": ["web/**"], "cmd": "web"}]'), ("profile.gates.test_cmd", "full"))

    def key(self, **files) -> str:
        for name, text in {"web/a.ts": "x\n", **files}.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "--allow-empty", "-m", "a change")
        done = self.script("land.py", "suites", "origin/dev")
        return {item["name"]: item["key"] for item in json.loads(done.stdout)}.get("web", "no web job")

    def test_the_key_changes_with_what_the_area_rests_on_and_with_nothing_else(self):
        self.edit_checkout_project(lambda doc: doc.update(state="prototype"), commit=False)
        sh(self.repo, "git", "rm", "-q", "--cached", ".product-studio/project.json")
        sh(self.repo, "git", "commit", "-q", "-m", "the project file is not this test's matter")
        sh(self.repo, "git", "update-ref", "refs/remotes/origin/dev", "HEAD")
        (self.repo / ".git/info/exclude").write_text(".product-studio/\n")
        first = self.key()
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(self.key(**{"notes.md": "a document\n"}), first)
        seen = {first}
        for name in ("web/a.ts", "web/uv.lock", "web/b.ts"):
            seen.add(self.key(**{name: "changed\n"}))
        self.assertEqual(len(seen), 4)
        self.edit_checkout_project(lambda doc: doc.update(state="production"), commit=False)
        self.assertEqual(self.key(), "", "production really runs it")
        self.edit_checkout_project(lambda doc: doc.update(state="prototype"), commit=False)
        self.assertEqual({item["key"] for item in json.loads(self.script("land.py", "suites").stdout)}, {""}, "never the full suite")

    def test_what_every_area_rests_on(self):
        import land
        for path in (".nvmrc", "api/go.sum", "package-lock.json", "pnpm-lock.yaml", ".github/workflows/studio-gate.yml", "App/Package.resolved", "requirements-dev.txt"):
            self.assertTrue(land.RESTS_ON.search(path), path)
        for path in ("README.md", "src/block.json.ts", "docs/requirements.md"):
            self.assertFalse(land.RESTS_ON.search(path), path)


class AreaTests(LandCase):
    """D-096 in trunk mode: a landing runs its area, the checkpoint runs the full suite before anything is promoted."""
    MODE = (("profile.testing.areas", '[{"name": "web", "paths": ["web/**"], "cmd": "echo web$SHARD/$SHARDS >> \\"$FAKE_GH/ran\\"", "shards": 3}]'),
            ("profile.testing.fast_cmd", 'echo fast >> "$FAKE_GH/ran"'), ("profile.gates.test_cmd", 'echo full >> "$FAKE_GH/ran"; test ! -e broken'))

    def ran(self) -> list[str]:
        path = self.fake / "ran"
        lines = path.read_text().split() if path.exists() else []
        path.write_text("")
        return lines

    def test_a_landing_runs_its_area_and_the_checkpoint_the_full_suite(self):
        sh(self.repo, "git", "switch", "-q", "dev")
        (self.repo / "web").mkdir()
        for path, expected in (("other.ts", ["fast", "full"]), ("web/a.ts", ["fast", "web1/1"])):
            (self.repo / path).write_text("x\n")
            done = self.script("land.py", "commit", "-m", "a slice", "--", path)
            self.assertEqual((done.returncode, self.ran()), (0, expected), done.stdout + done.stderr)
        self.record("correctness", "tests", "security", "scope")
        (self.repo / "broken").write_text("")  # untracked: only the suite sees it
        done = self.script("land.py", "checkpoint")
        self.assertEqual((done.returncode, self.ran()), (11, ["full"]), done.stdout + done.stderr)
        self.assertIn("Not tagged", done.stdout)
        (self.repo / "broken").unlink()
        done = self.script("land.py", "checkpoint")
        self.assertIn("Tagged checkpoint-1", done.stdout + done.stderr)
        self.assertEqual(self.ran(), ["full"])


if __name__ == "__main__":
    unittest.main()
