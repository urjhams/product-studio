"""Tests for the two Bash guards: destructive git, and the single way to merge.

Each case is one command the way an agent would write it. A guard that misses a
spelling is not a guard, and one that fires on prose stops honest work.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "skills/review-loop/templates/hooks"


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class GuardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "T")
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "first")

    def run_hook(self, script: str, command: str, **extra) -> subprocess.CompletedProcess[str]:
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(self.repo), "tool_input": {"command": command}, **extra}
        return subprocess.run([sys.executable, str(HOOKS / script)], input=json.dumps(payload), text=True,
                              capture_output=True, env={**os.environ, "PYTHONPATH": str(HOOKS)})

    def assert_table(self, script: str, table: list[tuple[str, int]]):
        for command, expected in table:
            with self.subTest(command=command):
                done = self.run_hook(script, command)
                self.assertEqual(done.returncode, expected, done.stderr)
                if expected == 2:
                    self.assertTrue(done.stderr.strip(), "a block must say why")
                else:
                    self.assertEqual(done.stderr, "")


class MergeGuardTests(GuardCase):
    def test_every_spelling_of_a_direct_merge_is_blocked(self):
        self.assert_table("guard_merge.py", [
            ("gh pr merge 7", 2),
            ("gh pr merge", 2),
            ("gh pr merge 7 --squash --admin", 2),
            ("PAGER=cat gh pr merge 7", 2),
            ("true && gh pr merge 7", 2),
            ("true&&gh pr merge 7", 2),
            ("(gh pr merge 7)", 2),
            ("sudo gh pr merge 7", 2),
            ("env -i GH_TOKEN=x gh pr merge 7", 2),
            ("timeout 30 gh pr merge 7", 2),
            ("echo 7 | xargs gh pr merge", 2),
            ('bash -c "gh pr merge 7"', 2),
            ('echo "$(gh pr merge 7)"', 2),
            ("x=\`gh pr merge 7\`", 2),
            ("gh pr view 7\ngh pr merge 7", 2),
            ('gh pr merge 7 "', 2),
            ("/opt/homebrew/bin/gh pr merge 5", 2),
            ("/usr/bin/env FOO=1 /usr/local/bin/gh pr merge 5", 2),
            ('/bin/bash -c "/usr/bin/gh pr merge 5"', 2),
            ("gh pr -R o/r merge 5", 2),
            ("gh -R o/r pr merge 5", 2),
            ("gh --repo o/r pr merge 5", 2),
            ("gh --repo=o/r pr merge 5", 2),
            ("gh --hostname h.example pr merge 5", 2),
            ("$GH pr merge 5", 2),
            ('"$(which gh)" pr merge 5', 2),
            ("$(which gh) pr merge 5", 2),
        ])

    def test_a_merge_named_in_prose_is_not_a_merge(self):
        self.assert_table("guard_merge.py", [
            ('git commit -m "never run gh pr merge by hand"', 0),
            ("gh pr create --title t --body 'land.py replaces gh pr merge'", 0),
            ("gh pr comment 3 --body \"it's ready; don't gh pr merge yet, it isn't reviewed\"", 0),
            ("gh pr view 7 --json headRefOid", 0),
            ("gh pr checks 7 --watch", 0),
            ("/opt/homebrew/bin/gh pr view 7 --json state", 0),
            ("gh -R o/r pr view 7", 0),
            ("gh pr -R o/r comment 7 --body 'merge later'", 0),
            ("echo $HOME", 0),
            ("scripts/studio/land.py auto 7", 0),
            ("python3 scripts/studio/land.py auto 7", 0),
            ("ls", 0),
        ])

    def test_approvals_and_the_two_human_labels_belong_to_a_person(self):
        self.assert_table("guard_merge.py", [
            ("gh pr review 7 --approve", 2),
            ("gh pr review 7 -a -b fine", 2),
            ("gh pr review 7 --comment -b 'one question'", 0),
            ("gh --repo o/r pr review 7 --approve", 2),
            ("/usr/bin/gh -R o/r pr edit 7 --add-label human-approved", 2),
            ("gh -R o/r api repos/o/r/pulls/5/merge -X PUT", 2),
            ("gh -R o/r api repos/o/r/pulls/5", 0),
            ("gh pr edit 7 --add-label human-approved", 2),
            ("gh pr edit 7 --add-label=bug,human-approved", 2),
            ("gh pr edit 7 --remove-label needs-human", 2),
            ("gh pr edit 7 --add-label needs-human", 0),
            ("gh pr edit 7 --add-label ui", 0),
            ("gh api repos/o/r/pulls/7/merge -X PUT", 2),
            ("gh api graphql -f query='mutation { mergePullRequest(input: {}) { clientMutationId } }'", 2),
            ("gh api repos/o/r/issues/7/labels/needs-human -X DELETE", 2),
            ("gh api repos/o/r/pulls/7", 0),
            ("gh alias set mrg 'pr merge'", 2),
            ("gh alias set mrg 'api -X PUT repos/o/r/pulls/{1}/merge'", 2),
            ("gh alias set mrg 'api -X PUT repos/o/r/PULLS/{1}/x'", 2),
            ("gh alias set co 'pr checkout'", 0),
            ("gh alias list", 0),
        ])

    def test_only_a_lens_records_a_verdict(self):
        record = "python3 scripts/studio/verdict.py record --lens tests --verdict pass --confidence high"
        for agent, expected in ((None, 2), ("general-purpose", 2), ("builder-ui", 2), ("fixer", 2),
                                ("lens-tests", 0), ("lens-correctness-tests", 0), ("product-studio:lens-tests", 0)):
            with self.subTest(agent=agent):
                extra = {"agent_type": agent} if agent else {}
                self.assertEqual(self.run_hook("guard_merge.py", record, **extra).returncode, expected)
        self.assertEqual(self.run_hook("guard_merge.py", 'true && scripts/studio/verdict.py record --lens tests "').returncode, 2)
        # Reading verdicts and counting fixer rounds is open to everyone.
        self.assert_table("guard_merge.py", [
            ("python3 scripts/studio/verdict.py show", 0),
            ("python3 scripts/studio/verd*.py record --lens tests --verdict pass", 2),
            ("python3 scripts/studio/ver[d]ict.py record --lens tests --verdict pass", 2),
            ("python3 scripts/studio/*.py record --lens tests --verdict pass", 2),
            ("python3 scripts/studio/VERDICT.py record --lens tests", 2),
            ("python3 scripts/studio/verdict.py round --pr 7", 0),
            ('git commit -m "record the verdict.py change"', 0),
        ])

    def test_nothing_touches_the_verdict_store_directly(self):
        self.assert_table("guard_merge.py", [
            ("rm -rf .git/studio/verdicts", 2),
            ("echo '{}' > .git/studio/verdicts/abc/tests.json", 2),
            ("rm .git/studio/rounds/7.json", 2),
            ("cd .git/studio", 2),
            ("echo '{}' > .git/studio/stacked/7.json", 2),
            ("rm -rf .git/studio/stacked", 2),
            ("ls scripts/studio", 0),
        ])
        for tool, key in (("Write", "file_path"), ("Edit", "file_path"), ("NotebookEdit", "notebook_path")):
            for stored in (".git/studio/verdicts/abc/tests.json", ".git/studio/stacked/7.json", ".git/studio/x.json"):
                with self.subTest(tool=tool, stored=stored):
                    payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(self.repo),
                               "tool_input": {key: str(self.repo / stored), "content": "{}"}}
                    done = subprocess.run([sys.executable, str(HOOKS / "guard_merge.py")], input=json.dumps(payload), text=True,
                                          capture_output=True, env={**os.environ, "PYTHONPATH": str(HOOKS)})
                    self.assertEqual(done.returncode, 2, done.stderr)
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(self.repo),
                   "tool_input": {"file_path": str(self.repo / "scripts/studio/notes.md"), "content": "x"}}
        done = subprocess.run([sys.executable, str(HOOKS / "guard_merge.py")], input=json.dumps(payload), text=True,
                              capture_output=True, env={**os.environ, "PYTHONPATH": str(HOOKS)})
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_block_is_logged_as_friction(self):
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"gates": {}}}))
        self.run_hook("guard_merge.py", "gh pr merge 7")
        line = json.loads((self.repo / ".product-studio/friction.jsonl").read_text().splitlines()[0])
        self.assertEqual((line["tool"], line["key"]), ("Bash", "gh pr merge"))

    def test_the_guard_can_be_switched_off_only_in_the_project_file(self):
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"gates": {"merge_guard": False}}}))
        self.assertEqual(self.run_hook("guard_merge.py", "gh pr merge 7").returncode, 0)


class GitGuardTests(GuardCase):
    def setUp(self):
        super().setUp()
        git(self.repo, "switch", "-q", "-c", "feat")

    def test_on_a_feature_branch(self):
        self.assert_table("guard_git.py", [
            ("git push --force-with-lease origin feat", 0),
            ("git push -u origin feat", 0),
            ("git push", 0),
            ("git push -f origin main", 2),
            ("git push --force origin feat:main", 2),
            ("git push origin +main", 2),
            ("git push origin feat:main", 2),
            ("git push origin HEAD:refs/heads/dev", 2),
            ("git push --mirror --force", 2),
            ("git push origin --delete feat", 2),
            ("git push origin :feat", 2),
            ("git -C /tmp push -f origin main", 2),
            ("timeout 60 git push -f origin main", 2),
            ('sh -c "git push -f origin main"', 2),
            ("git reset --hard HEAD~1", 0),
            ("git branch -D old", 2),
            ("git branch -d old", 0),
            ("git branch -d main", 2),
            ("git branch -f main HEAD", 2),
            ("git checkout -B main origin/feat", 2),
            ("git update-ref -d refs/heads/main", 2),
            ('git commit -m "git push --force origin main is how history gets lost"', 0),
            ("git log --oneline -5", 0),
            ("/usr/bin/git push --force origin main", 2),
            ("/usr/bin/git push origin feat:main", 2),
            ("/usr/bin/git branch -D old", 2),
            ("/usr/bin/git status", 0),
            ("/usr/bin/git push -u origin feat", 0),
            ("git rebase main", 0),
        ])

    def test_work_never_happens_on_a_shared_branch(self):
        self.assert_table("guard_git.py", [("git commit -m work", 0), ("git merge main", 0), ("git cherry-pick abc", 0)])
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [
            ("git commit -m work", 2),
            ("git commit --amend --no-edit", 2),
            ("git merge feat", 2),
            ("git cherry-pick abc", 2),
            ("git revert HEAD", 2),
            ("git merge --ff-only origin/main", 0),
            ("git pull --ff-only", 0),
            ("git status", 0),
        ])

    def test_a_shared_branch_moves_on_the_remote_only_through_land(self):
        git(self.repo, "switch", "-q", "main")
        sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        git(self.repo, "update-ref", "refs/remotes/origin/main", sha)
        git(self.repo, "branch", "dev")
        # Nothing to land: the push changes nothing.
        self.assert_table("guard_git.py", [("git push", 0), ("git push origin main", 0), ("git push origin HEAD:main", 0),
                                           ("git push -u origin dev", 0)])
        # A local fast-forward moved main with no pull request, as git merge --ff-only task would.
        git(self.repo, "merge", "-q", "--ff-only", "feat")
        (self.repo / "b.txt").write_text("b\n")
        git(self.repo, "add", "b.txt")
        git(self.repo, "commit", "-q", "-m", "second")
        self.assert_table("guard_git.py", [
            ("git push", 2),
            ("git push origin main", 2),
            ("git push origin HEAD:main", 2),
            ("git push origin main:main", 2),
            ("/usr/bin/git push origin main", 2),
            ("git push -u origin dev", 0),
            ("git push origin feat", 0),
        ])
        self.assertIn("land.py", self.run_hook("guard_git.py", "git push").stderr)

    def test_a_remote_given_as_a_url_or_a_path_is_judged_by_every_tracking_ref(self):
        git(self.repo, "switch", "-q", "main")
        sha = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        git(self.repo, "update-ref", "refs/remotes/origin/main", sha)
        urls = ("git push https://github.com/o/r.git main", "git push ../other.git main", "git push ../other.git HEAD:main")
        self.assert_table("guard_git.py", [(command, 0) for command in urls])
        (self.repo / "b.txt").write_text("b\n")
        git(self.repo, "add", "b.txt")
        git(self.repo, "commit", "-q", "-m", "second")
        self.assert_table("guard_git.py", [(command, 2) for command in urls])

    def test_a_first_push_of_a_shared_branch_has_no_tracking_ref_and_stays_allowed(self):
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [("git push -u origin main", 0), ("git push", 0)])

    def test_rebase_is_blocked_on_a_shared_branch_only(self):
        self.assert_table("guard_git.py", [("git rebase main", 0), ("git rebase --abort", 0)])
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [("git rebase feat", 2), ("git rebase -i HEAD~2", 2), ("git rebase --abort", 2)])

    def test_git_dash_c_is_judged_by_the_checkout_it_names(self):
        other = Path(self.tmp.name) / "other"
        other.mkdir()
        git(other, "init", "-q", "-b", "main")
        git(other, "config", "user.email", "t@example.com")
        git(other, "config", "user.name", "T")
        (other / "a.txt").write_text("a\n")
        git(other, "add", "a.txt")
        git(other, "commit", "-q", "-m", "first")
        # This checkout is on a feature branch, the other one is on main.
        self.assert_table("guard_git.py", [
            ("git -C ../other commit -m work", 2),
            (f"git -C {other} commit -m work", 2),
            ("git -C ../other status", 0),
            ("git -C . commit -m work", 0),
        ])
        git(self.repo, "switch", "-q", "main")
        git(other, "switch", "-q", "-c", "task")
        self.assert_table("guard_git.py", [("git -C ../other commit -m work", 0), ("git commit -m work", 2)])

    def test_the_first_commit_of_a_new_repository_is_allowed(self):
        fresh = Path(self.tmp.name) / "fresh"
        fresh.mkdir()
        git(fresh, "init", "-q", "-b", "main")
        self.repo = fresh
        self.assert_table("guard_git.py", [("git commit -m first", 0)])

    def test_branch_first_can_be_switched_off_in_the_project_file(self):
        git(self.repo, "switch", "-q", "main")
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"gates": {"branch_first": False}}}))
        self.assert_table("guard_git.py", [("git commit -m work", 0), ("git reset --hard HEAD~1", 2)])

    def test_on_a_shared_branch(self):
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [
            ("git reset --hard HEAD~1", 2),
            ("git reset --soft HEAD~1", 0),
            ("git push --force", 2),
            ("git push", 0),
            ("git push origin main", 0),
            ("git push origin HEAD:main", 0),
        ])

    def test_extra_shared_branches_come_from_the_project_file(self):
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"merge": {"protected_branches": ["main", "release"]}}}))
        self.assert_table("guard_git.py", [("git push -f origin release", 2), ("git push -f origin dev", 0)])


if __name__ == "__main__":
    unittest.main()
