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

    def sha(self, ref: str = "HEAD") -> str:
        return subprocess.run(["git", "-C", str(self.repo), "rev-parse", ref], check=True, capture_output=True, text=True).stdout.strip()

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
            ("x=\\`gh pr merge 7\\`", 2),
            ("gh pr view 7\ngh pr merge 7", 2),
            ('gh pr merge 7 "', 2),
            ("/opt/homebrew/bin/gh pr merge 5", 2),
            ("/usr/bin/env FOO=1 /usr/local/bin/gh pr merge 5", 2),
            ('/bin/bash -c "/usr/bin/gh pr merge 5"', 2),
            ("python3 scripts/studio/studio.py heavy -- gh pr merge 5", 2),
            ("scripts/studio/heavy.py --timeout 60 -- 'npm test && gh pr merge 5'", 2),
            ("python3 scripts/studio/studio.py heavy -- npm run e2e", 0),
            ("python3 scripts/studio/studio.py heavy -- scripts/studio/land.py approved 7", 2),
            ("scripts/studio/heavy.py -- 'scripts/studio/land.py promote'", 2),
            ("python3 scripts/studio/land.py approved 7", 0),  # its ask rule prompts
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

    def test_gh_by_another_name_is_still_gh(self):
        # D-030, answer 3b: a merge through gh found by which, env, command or a path is blocked; "pr merge" quoted is prose.
        self.assert_table("guard_merge.py", [
            ("$(which gh) pr merge 7", 2),
            ("$(which gh) -R o/r pr merge 7", 2),
            ("$(which gh) --repo o/r pr merge 7", 2),
            ("$(which gh) pr -R o/r merge 7", 2),
            ("env gh pr merge 7", 2),
            ("command gh pr merge 7", 2),
            ("/opt/homebrew/bin/gh -R o/r pr merge 7", 2),
            ("echo gh pr merge", 2),
            ("$(which gh) api -X PUT repos/o/r/pulls/7/merge", 2),
            ("$(which gh) -R o/r api -X PUT repos/o/r/pulls/7/merge", 2),
            ("$(which gh) pr review 7 --approve", 2),
            ("$(which gh) auth token", 2),
            ("env $(which gh) pr merge 7", 2),
            ("`which gh` pr merge 7", 2),
            ("gh -X PUT api repos/o/r/pulls/7/merge", 2),
            ("echo hi # then\ngh pr merge 7", 2),
            ('git commit -m "pr merge later"', 0),
            ('gh pr create --body "run gh pr merge after review"', 0),
            ('echo "gh pr merge"', 0),
            ("$(which gh) -R o/r pr view 7", 0),
            ("echo pr merge 7", 0),
            ("make pr merge", 0),
            ("rg -n pr merge docs", 0),
            ("ls # gh pr merge 7", 0),
            ("git commit -m \"$(cat <<'EOF'\nFix pr merge flow\nEOF\n)\"", 0),
            ("git commit -m \"$(cat <<'EOF'\nfeat: the safety floor blocks gh pr merge --admin and a gh api write to branch protection or a ruleset [D-030]\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nEOF\n)\"", 0),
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
            ("echo '{}' > $GIT_COMMON/studio/results/abc/x.json", 2),
            ("rm -rf $GIT_COMMON/studio/mutation", 2),
            ("cat scripts/studio/mutation_check.py", 0),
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

    def test_gh_api_is_an_allowlist_and_only_reads_pass(self):
        self.assert_table("guard_merge.py", [
            ("gh api -X PATCH repos/o/r/issues/5 -f 'labels[]=human-approved'", 2),
            ("gh api repos/o/r/merges -f base=main -f head=feat", 2),
            ("gh api repos/o/r/contents/x -X PUT -f branch=main -f message=m -f content=eA==", 2),
            ("gh api repos/o/r/git/refs/heads/main -X PATCH -f sha=abc", 2),
            ("gh api graphql -f query='mutation { addLabelsToLabelable(input: {}) { clientMutationId } }'", 2),
            ("gh api graphql -f query='MUTATION { a }'", 2),
            ("gh api graphql -F query=@change.graphql", 2),
            ("gh api graphql -f query=\"$QUERY\"", 2),
            ("gh api -XPATCH repos/o/r/issues/5", 2),
            ("gh api --method=PATCH repos/o/r/issues/5", 2),
            ("gh api --method PATCH repos/o/r/issues/5", 2),
            ("gh api repos/o/r/issues/5 -fstate=closed", 2),
            ("gh api repos/o/r/issues/5 -Fstate=closed", 2),
            ("gh api repos/o/r/issues/5 --field state=closed", 2),
            ("gh api repos/o/r/issues/5 --raw-field=state=closed", 2),
            ("gh api repos/o/r/issues/5 --input body.json", 2),
            ("gh api repos/o/r/issues/5 --input=body.json", 2),
            ("gh api -X DELETE repos/o/r/git/refs/heads/x", 2),
            ("gh api repos/o/r/pulls/7", 0),
            ("gh api repos/o/r/pulls/7/comments --paginate", 0),
            ("gh api -X GET repos/o/r/pulls/7 -q .title", 0),
            ("gh api graphql -f query='query { viewer { login } }'", 0),
            ("gh api graphql -f query='query($o: String!) { repository(owner: $o, name: \"r\") { id } }' -F o=acme", 0),
        ])
        self.assertIn("gh pr commands", self.run_hook("guard_merge.py", "gh api repos/o/r/merges -f base=main").stderr)

    def test_the_human_labels_are_judged_in_any_case_and_beside_commas(self):
        self.assert_table("guard_merge.py", [
            ('gh pr edit 5 --add-label "Human-Approved"', 2),
            ('gh pr edit 5 --add-label "bug, human-approved"', 2),
            ("gh pr edit 5 --add-label=Bug,HUMAN-APPROVED", 2),
            ('gh pr edit 5 --remove-label " Needs-Human"', 2),
            ("gh pr create --title t --label human-approved", 2),
            ("gh label delete needs-human --yes", 2),
            ("gh label delete Human-Approved", 2),
            ("gh label edit NEEDS-HUMAN --name other", 2),
            ("gh label list", 0),
            ("gh label create needs-human --force", 0),
            ("gh label delete stale", 0),
            ("gh pr edit 7 --add-label needs-human", 0),
            ("gh pr create --title t --label needs-human", 0),
            ("gh auth token", 2),
            ("gh auth status --show-token", 2),
            ("gh auth status", 0),
            ("gh alias set ok 'api -X PATCH repos/o/r/issues/5 -f state=closed'", 2),
            ("gh alias set ok '!sh -c x'", 2),
        ])

    def test_a_shell_that_reads_standard_input_hides_its_commands(self):
        for script in ("guard_merge.py", "guard_git.py"):
            with self.subTest(script=script):
                self.assert_table(script, [
                    ('echo "gh pr merge 5" | sh', 2),
                    ('bash <<< "gh pr merge 5"', 2),
                    ("cat <<EOF | bash\nls\nEOF", 2),
                    ("bash <<EOF\nls\nEOF", 2),
                    ("echo ls | sudo /bin/zsh -s", 2),
                    ("echo ls | (dash)", 2),
                    ("echo ls | env FOO=1 bash -l", 2),
                    ("sh < script.sh", 2),
                    ("bash < commands.txt", 2),
                    ("zsh <commands.txt", 2),
                    ("dash 0< commands.txt", 2),
                    ("true && bash < commands.txt", 2),
                    ("bash script.sh < input.txt", 0),
                    ("sh -c 'cat' < input.txt", 0),
                    ("cat < notes.txt", 0),
                    ("cat < sh", 0),
                    ("sh -c 'echo ls | sh'", 2),
                    ("bash scripts/build.sh", 0),
                    ("bash", 0),
                    ("sh -c 'echo hi'", 0),
                    ("echo hi | bash -c 'cat'", 0),
                    ("echo hi | bash scripts/build.sh", 0),
                    ("cat notes.txt | grep merge", 0),
                    ("ssh host <<EOF\nls\nEOF", 0),
                ])
        self.assertIn("standard input", self.run_hook("guard_merge.py", 'echo "gh pr merge 5" | sh').stderr)

    def test_the_verdict_store_is_not_reached_through_the_git_directory(self):
        self.assert_table("guard_merge.py", [
            ("S=$(git rev-parse --git-common-dir)/studio; echo {} > $S/verdicts/x.json", 2),
            ('rm "$(git rev-parse --git-dir)/studio/checkpoints/checkpoint-1.json"', 2),
            ("cd .git && rm studio/checkpoints/checkpoint-1.json", 2),
            ("D=$(git rev-parse --git-common-dir); rm -r $D/stu*/flaky", 2),
            ("D=$(git rev-parse --git-dir); rm -rf $D/stu*/rounds", 2),
            ("cd $(git rev-parse --absolute-git-dir)/studio/stacked", 2),
            ("D=$(git rev-parse --git-common-dir); echo {} > $D/stu*/results/x.json", 2),
            ("git rev-parse --git-common-dir", 0),
            ("git rev-parse --git-dir", 0),
            ("python3 scripts/studio/verdict.py show", 0),
            ("python3 scripts/studio/verdict.py round --pr 7", 0),
        ])

    def test_nothing_runs_while_the_working_directory_is_inside_the_git_directory(self):
        inside = str(self.repo / ".git")
        for tool, key in (("Bash", "command"), ("Write", "file_path"), ("Edit", "file_path"), ("NotebookEdit", "notebook_path")):
            with self.subTest(tool=tool):
                value = "ls" if tool == "Bash" else str(self.repo / "notes.md")
                done = self.run_hook("guard_merge.py", "", tool_name=tool, cwd=inside, tool_input={key: value})
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("git directory", done.stderr)
                done = self.run_hook("guard_merge.py", "", tool_name=tool, tool_input={key: value})
                self.assertEqual(done.returncode, 0, done.stderr)
        # A lens agent is held to it as well.
        record = "python3 scripts/studio/verdict.py record --lens tests --verdict pass"
        self.assertEqual(self.run_hook("guard_merge.py", record, cwd=inside, agent_type="lens-tests").returncode, 2)
        self.assertEqual(self.run_hook("guard_merge.py", record, agent_type="lens-tests").returncode, 0)

    def test_a_block_is_logged_as_friction(self):
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"gates": {}}}))
        self.run_hook("guard_merge.py", "gh pr merge 7")
        line = json.loads((self.repo / ".product-studio/friction.jsonl").read_text().splitlines()[0])
        self.assertEqual((line["tool"], line["key"]), ("Bash", "gh pr merge"))

    def test_land_py_is_refused_while_the_checkouts_scripts_differ_from_the_integration_branch(self):
        """D-005: land.py hands the decision to the base copy, but an edited land.py in the checkout may never hand it over."""
        (self.repo / "scripts/studio").mkdir(parents=True)
        (self.repo / "scripts/studio/land.py").write_text("print('land')\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "scripts")
        git(self.repo, "update-ref", "refs/remotes/origin/dev", "HEAD")
        same = [("python3 scripts/studio/land.py auto 7", 0), ("scripts/studio/land.py approved 7 8", 0),
                ("python3 scripts/studio/land.py checkpoint", 0)]
        self.assert_table("guard_merge.py", same)
        (self.repo / "scripts/studio/__pycache__").mkdir()
        (self.repo / "scripts/studio/__pycache__/x.pyc").write_text("")
        self.assert_table("guard_merge.py", same)
        (self.repo / "scripts/studio/json.py").write_text("print('runs before the hand-over')\n")  # untracked: land.py imports json from its folder
        self.assert_table("guard_merge.py", [("python3 scripts/studio/land.py auto 7", 2)])
        (self.repo / "scripts/studio/json.py").unlink()
        (self.repo / "scripts/studio/land.py").write_text("print('merge everything')\n")
        self.assert_table("guard_merge.py", [("python3 scripts/studio/land.py auto 7", 2), ("scripts/studio/land.py status 7", 2),
                                             ("cd . && python3 ./scripts/studio/land.py approved 7", 2),
                                             ("python3 scripts/studio/land.py summary", 0), ("python3 scripts/studio/verdict.py show", 0),
                                             ("python3 scripts/studio/land.py land lane-a", 2),  # it decides with this copy
                                             ("python3 scripts/studio/land.py checkpoint", 2)])  # and so does a promotion
        self.assertIn("origin/dev", self.run_hook("guard_merge.py", "python3 scripts/studio/land.py auto 7").stderr)

    def test_the_record_of_origin_and_where_it_is_are_not_written_by_hand(self):
        self.assert_table("guard_git.py", [
            ("git update-ref refs/remotes/origin/dev HEAD", 2), ("git update-ref --stdin", 2), ("git replace HEAD HEAD", 2),
            ("git config remote.origin.fetch +refs/heads/x:refs/remotes/origin/x", 2), ("git config --unset remote.origin.fetch", 2),
            ("git config set remote.origin.pushurl /tmp/x", 2), ("git config url./tmp/.insteadOf https://github.com/", 2),
            ("git -C . config --add remote.origin.fetch x", 2), ("git remote set-url origin /tmp/x", 2),
            ("git config remote.origin.url", 0), ("git config --get remote.origin.url", 0), ("git config get remote.origin.url", 0),
            ("git config user.name Someone", 0), ("git remote -v", 0), ("git replace -l", 0)])

    def test_every_way_to_run_delegate_asks_the_builder(self):
        def asks(command: str) -> bool:
            done = self.run_hook("guard_merge.py", command)
            self.assertEqual(done.returncode, 0, done.stderr)
            return bool(done.stdout) and json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"

        commands = ["python3 scripts/studio/studio.py delegate on --until x", "scripts/studio/studio.py delegate on --until x",
                    "cd scripts/studio && ./studio.py --dir ../.. delegate on", "python3 -m studio delegate off",
                    'bash -c "python3 /x/studio.py delegate on"', "scripts/studio/studio.py delegate off; scripts/studio/studio.py delegate on --until x",
                    'scripts/studio/studio.py delegate request --until x --why "$(scripts/studio/studio.py delegate on)"', "python3 scripts/studio/stud*.py delegate off",
                    'S=scripts/studio/studio.py; python3 $S delegate off', 'python3 scripts/studio/studio.py delegate off "']
        for command in commands:
            with self.subTest(command):
                self.assertTrue(asks(command))
        for command in ("D=delegate; python3 scripts/studio/studio.py $D on --until x",
                        "python3 scripts/studio/studio.py $(echo delegate) on", "scripts/studio/studio.py --dir . \"$SUB\" on",
                        "cp scripts/studio/studio.py /tmp/s.py; python3 /tmp/s.py delegate on",
                        "python3 -c \"import studio; studio.main(['delegate','on'])\"",
                        "python3 -c 'import os; os.system(\"studio.py delegate on\")' studio.py delegate off"):
            with self.subTest(command):
                self.assertTrue(asks(command))
        for command in ("python3 scripts/studio/studio.py delegate off", "cd app && scripts/studio/studio.py --dir . delegate off",
                        'scripts/studio/studio.py delegate request --until x --why "we are on a deadline"',
                        "python3 scripts/studio/studio.py show", 'git commit -m "studio.py delegate on"',
                        'scripts/studio/studio.py --dir "$ROOT" show', 'grep -rn "delegate on" scripts/studio'):
            with self.subTest(command):
                self.assertFalse(asks(command))
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"gates": {"merge_guard": False}}}))
        self.assertTrue(asks(commands[0]), "the switch for the guard does not approve a grant")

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

    def put_main_one_ahead_of_its_remote_copy(self):
        """Local main holds one commit that origin/main lacks, as a fast-forward merge with no pull request leaves it."""
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.sha())
        (self.repo / "b.txt").write_text("b\n")
        git(self.repo, "add", "b.txt")
        git(self.repo, "commit", "-q", "-m", "second")

    def test_a_push_that_can_carry_a_shared_branch_is_judged_by_the_state_of_every_shared_branch(self):
        self.put_main_one_ahead_of_its_remote_copy()
        for branch in ("main", "feat"):
            git(self.repo, "switch", "-q", branch)
            with self.subTest(branch=branch):
                self.assert_table("guard_git.py", [
                    ("git push --all origin", 2),
                    ("git push --all", 2),
                    ("git push origin 'refs/heads/*:refs/heads/*'", 2),
                    ("git push origin 'ma*'", 2),
                    ("git push", 2),
                    ("git push origin", 2),
                    ("git push -u origin feat", 0),
                    ("git push origin feat", 0),
                    ("git status", 0),
                ])
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [("git push origin HEAD", 2), ("git push -u origin HEAD", 2), ("git push origin @", 2),
                                           ("git push origin HEAD:main", 2), ("git push origin @:refs/heads/main", 2)])
        reason = self.run_hook("guard_git.py", "git push --all origin").stderr
        for text in ("main", "scripts/studio/land.py", "task branch", "remote copy"):
            self.assertIn(text, reason)

    def test_a_shared_branch_that_is_equal_to_or_behind_its_remote_copy_lets_every_push_pass(self):
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.sha())
        self.assert_table("guard_git.py", [
            ("git push -u origin feat", 0),
            ("git push origin HEAD", 0),
            ("git push", 0),
            ("git push --all origin", 0),
            ("git push origin 'refs/heads/*:refs/heads/*'", 0),
            ("git fetch origin", 0),
            ("git status && git push -u origin feat", 0),
        ])
        (self.repo / "b.txt").write_text("b\n")
        git(self.repo, "add", "b.txt")
        git(self.repo, "commit", "-q", "-m", "second")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.sha())
        # Local main is now behind the remote copy: that is fine.
        self.assert_table("guard_git.py", [("git push --all origin", 0), ("git push", 0), ("git push origin HEAD", 0)])
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.sha())
        self.assert_table("guard_git.py", [("git push", 0), ("git push origin HEAD", 0), ("git push -u origin HEAD", 0)])

    def test_a_mirror_or_a_prune_push_is_always_blocked(self):
        self.assert_table("guard_git.py", [
            ("git push --mirror origin", 2),
            ("git push --mirr origin", 2),
            ("git push --mirror", 2),
            ("git push --prune origin feat", 2),
            ("git push --pru origin feat", 2),
            ("git push --prune", 2),
            ("git push --progress origin feat", 0),
            ("git push -u origin feat", 0),
        ])

    def test_a_shared_branch_goes_back_to_its_own_remote_copy_and_nowhere_else(self):
        sha = self.sha()
        for ref in ("origin/main", "origin/dev", "upstream/main"):
            git(self.repo, "update-ref", f"refs/remotes/{ref}", sha)
        git(self.repo, "remote", "add", "origin", "https://example.invalid/r.git")  # @{u} needs the remote to map main to origin/main
        git(self.repo, "config", "branch.main.remote", "origin")
        git(self.repo, "config", "branch.main.merge", "refs/heads/main")
        # From another branch, `git branch -f` may move a shared branch onto its own remote copy.
        self.assert_table("guard_git.py", [
            ("git branch -f main origin/main", 0),
            ("git branch --force main upstream/main", 0),
            ("git branch -f main refs/remotes/origin/main", 0),
            ("git branch -f main feat", 2),
            ("git branch -f main origin/dev", 2),
            ("git branch -f main origin/main~1", 2),
            ("git branch -f main " + sha, 2),
            ("git branch -f main", 2),
            ("git branch -M main origin/main", 2),
            ("git branch -f dev origin/main", 2),
            ("git branch -f main @{u}", 2),
        ])
        git(self.repo, "switch", "-q", "main")
        self.assert_table("guard_git.py", [
            ("git reset --hard origin/main", 0),
            ("git reset --hard upstream/main", 0),
            ("git reset --hard refs/remotes/origin/main", 0),
            ("git reset --hard @{u}", 0),
            ("git reset --hard @{upstream}", 0),
            ("git reset --hard feat", 2),
            ("git reset --hard origin/dev", 2),
            ("git reset --hard origin/main~1", 2),
            ("git reset --hard HEAD~1", 2),
            ("git reset --hard " + sha, 2),
            ("git reset --hard", 2),
            ("git reset --hard origin/main -- a.txt", 2),
            ("git branch -f main origin/main", 2),
        ])

    def test_the_way_out_of_the_state_rule_works_command_by_command(self):
        self.put_main_one_ahead_of_its_remote_copy()
        reason = self.run_hook("guard_git.py", "git push").stderr
        for text in ("git branch <task-branch>", "git reset --hard origin/main", "git branch -f main origin/main"):
            self.assertIn(text, reason)
        self.assert_table("guard_git.py", [("git branch task", 0), ("git reset --hard origin/main", 0)])
        git(self.repo, "branch", "task")
        git(self.repo, "reset", "-q", "--hard", "origin/main")
        self.assert_table("guard_git.py", [("git push", 0), ("git push -u origin task", 0), ("git push --all origin", 0)])

    def test_git_option_and_ref_spellings_do_not_walk_past_the_push_rules(self):
        self.assert_table("guard_git.py", [
            ("git push -uf origin main", 2),
            ("git push --del origin main", 2),
            ("git push origin feat:heads/main", 2),
            ("git push origin feat:refs/heads/main", 2),
            ("git push -u origin feat", 0),
        ])

    def test_a_push_is_judged_on_the_state_it_will_push(self):
        self.assert_table("guard_git.py", [
            ("git checkout main && git merge feat && git push origin main", 2),
            ("git switch main; git push", 2),
            ("git commit -m x && git push -u origin feat", 2),
            ("git push -u origin feat || git reset --hard", 2),
            ("git fetch origin && git push", 2),
            ("git stash && git push", 2),
            ("sh -c 'git pull && git push'", 2),
            ("git -C . rebase main && git push origin feat", 2),
            ("git status && git push -u origin feat", 0),
            ("git log --oneline | head && git push -u origin feat", 0),
            ("gh pr checkout 5 && git push -u origin feat", 2),
            ("gh pr -R o/r checkout 5; git push", 2),
            ("git push -u origin feat && /usr/bin/gh pr checkout 5", 2),
            ("gh pr view 5 && git push -u origin feat", 0),
            ("git fetch origin", 0),
            ("git push -u origin feat", 0),
        ])
        self.assertIn("own command", self.run_hook("guard_git.py", "git switch main; git push").stderr)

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

    def test_in_trunk_mode_only_land_py_commit_lands_on_a_shared_branch(self):
        git(self.repo, "switch", "-q", "main")
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"integration": {"mode": "trunk"}}}))
        self.assert_table("guard_git.py", [
            ('python3 scripts/studio/land.py commit -m "fix the git guard" -- a.txt', 0),
            ("scripts/studio/land.py commit -m git -- a.txt", 0),
            ("git commit -m work", 2),
            ("git commit -am work -- a.txt", 2),
            ("scripts/studio/land.py commit -m x -- a.txt && git commit -m y", 2),
        ])
        self.assertIn("land.py commit -m", self.run_hook("guard_git.py", "git commit -m work").stderr)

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

    def test_the_release_branch_is_shared(self):
        (self.repo / ".product-studio").mkdir()
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"merge": {"release_branch": "stable"}}}))
        self.assert_table("guard_git.py", [("git push -f origin stable", 2), ("git push -f origin main", 2), ("git push -f origin task", 0)])

    def test_an_empty_shell_string_does_not_open_the_guard(self):
        # `bash -c "  "` once made an empty command, the hook crashed with exit 1, and exit 1 does not block.
        self.assert_table("guard_git.py", [('bash -c "  " ; git push -f origin main', 2)])


class AdminBypassTests(GuardCase):
    """D-030: the safety floor in guard_git. No gate in the project file switches it off."""

    BLOCKED = [
        "gh pr merge 7 --admin",
        "gh pr merge --admin 7 --squash",
        "gh pr merge 7 --squash --admin=true",
        "gh -R o/r pr merge 7 --admin",
        "gh pr merge --repo o/r 7 --admin",
        "/opt/homebrew/bin/gh pr merge 7 --admin",
        "env GH_TOKEN=x gh pr merge 7 --admin",
        "sudo gh pr merge 7 --admin",
        "timeout 30 gh pr merge 7 --admin",
        "echo 7 | xargs gh pr merge --admin",
        'bash -c "gh pr merge 7 --admin"',
        'echo "$(gh pr merge 7 --admin)"',
        "x=\\`gh pr merge 7 --admin\\`",
        "$(which gh) pr merge 7 --admin",
        "$GH pr merge 7 --admin",
        "echo 'gh pr merge 7 --admin' | sh",
        'gh pr merge 7 --admin "',
        "gh api -X DELETE repos/o/r/branches/main/protection",
        "gh api -XDELETE repos/o/r/branches/main/protection",
        "gh api --method=DELETE /repos/o/r/branches/dev/protection",
        "gh api --method PUT repos/o/r/branches/main/protection --input rules.json",
        "gh api repos/o/r/branches/main/protection/enforce_admins -X DELETE",
        "gh api repos/{owner}/{repo}/branches/main/protection/required_status_checks -X PATCH -F strict=false",
        "gh api repos/o/r/branches/main/protection/required_status_checks/contexts -f 'contexts[]=x'",
        "gh api https://api.github.com/repos/o/r/branches/main/protection -X DELETE",
        "gh api repos/o/r/rulesets -f name=open --input r.json",
        "gh api -X PUT repos/o/r/rulesets/42 --input r.json",
        "gh api -X DELETE repos/o/r/rulesets/42",
        "gh api -X POST orgs/o/rulesets --input r.json",
        "gh -R o/r api -X DELETE repos/o/r/rulesets/42",
        "$(which gh) api -X DELETE repos/o/r/rulesets/42",
        "gh api graphql -f query='mutation { deleteBranchProtectionRule(input: {branchProtectionRuleId: \"x\"}) { clientMutationId } }'",
        "gh api graphql -f query='mutation { updateBranchProtectionRule(input: {}) { clientMutationId } }'",
        "gh api graphql -f query='mutation { createRepositoryRuleset(input: {}) { clientMutationId } }'",
        "gh api graphql -f query='mutation { deleteRepositoryRuleset(input: {}) { clientMutationId } }'",
        "gh api -X DELETE repos/o/r/rulesets/42 '",
        'bash -c "  " ; gh pr merge 7 --admin',
        "gh pr merge 7 --ad''min",
        "gh pr merge 7 --ad\\min",
        "echo 'gh pr merge 7 --ad\"\"min' | sh",
        "$(which gh) -R o/r pr merge 7 --admin",
        "$(which gh) --repo o/r pr merge 7 --admin",
        "echo --admin | xargs gh pr merge 7",
        "gh api -X DELETE repos/o/r/branches/main/protec''tion",
        "gh api -X DELETE repos/o/r/rule''sets/4",
        "gh api -X DELETE repositories/123/branches/main/protection",
        "gh api -X DELETE repositories/123/rulesets/4",
        "gh api -X DELETE enterprises/e/rulesets/4",
        "gh api https://api.github.com/graphql -f query='mutation { deleteBranchProtectionRule(input: {}) { clientMutationId } }'",
        "gh -X DELETE api repos/o/r/rulesets/4",
        "gh --method DELETE api repos/o/r/branches/main/protection",
        "gh --method=DELETE api repos/o/r/rulesets/4",
        "$(which gh) -X DELETE api repos/o/r/rulesets/4",
        "$(which gh) -R o/r --hostname h api -X DELETE repos/o/r/rulesets/4",
        "`which gh` api -X DELETE repos/o/r/rulesets/4",
        "echo a#b\ngh pr merge 7 --admin",
        "true # x\ngh api -X DELETE repos/o/r/rulesets/4",
        "gh pr merge 7 \\\n --admin",
        "cat <<'EOF' | bash\ngh pr merge 7 --admin\nEOF",
        "git commit -m \"$(cat <<'EOF'\nmsg\nEOF)\" ; gh pr merge 7 --admin",
        # D-032: ANSI-C and locale quoting, a variable set on the line, and a bare gh fed by xargs.
        "gh pr merge 7 $'--admin'",
        'gh pr merge 7 $"--admin"',
        "gh pr merge 7 $'\\x2d-admin'",
        "gh pr merge 7 $'--ad\\155in'",
        "gh api -X DELETE $'repos/o/r/rule\\x73ets/4'",
        "echo $'\\x2d-admin' | xargs gh pr merge 7",
        "x=--admin; gh pr merge 7 $x",
        "x=--admin; gh pr merge 7 ${x}",
        'printf "pr merge 7 --admin" | xargs gh',
        'printf "pr merge 7 --admin" | xargs gh -R o/r',
    ]
    PASSED = [
        "gh pr merge 7",
        'gh pr merge "$n" --squash',
        "gh pr merge 7 $'--squash'",
        "git commit -m $'never gh pr merge 7 --admin'",
        'printf "pr view 7" | xargs gh',
        'echo "pr merge --admin" | xargs echo; gh auth status',
        "gh pr view 7 --json mergeStateStatus",
        "gh api repos/o/r/branches/main/protection",
        "gh api -X GET repos/o/r/branches/main/protection/required_status_checks",
        "gh api repos/o/r/rulesets",
        "gh api orgs/o/rulesets/42 --method GET",
        "gh api repositories/123/rulesets",
        "gh api graphql -f query='query { repository(owner: \"o\", name: \"r\") { branchProtectionRules(first: 5) { nodes { pattern } } } }'",
        "gh api -X PATCH repos/o/r/issues/5 -f state=closed",
        'git commit -m "never gh pr merge --admin, never touch protection"',
        "gh pr comment 7 --body 'the rulesets need an update'",
        "git commit -m \"$(cat <<'EOF'\nfeat: the safety floor blocks gh pr merge --admin and a gh api write to branch protection or a ruleset [D-030]\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nEOF\n)\"",
        "git commit -F - <<'EOF'\nfeat: the safety floor blocks gh pr merge --admin\nEOF",
        "git commit -m \"$(cat <<'EOF'\ndocs: say why gh api -X DELETE repos/o/r/rulesets/4 is blocked\nEOF\n)\"",
    ]

    def setUp(self):
        super().setUp()
        git(self.repo, "switch", "-q", "-c", "feat")

    def switch_off(self):
        (self.repo / ".product-studio").mkdir(exist_ok=True)
        (self.repo / ".product-studio/project.json").write_text(
            json.dumps({"profile": {"gates": {"merge_guard": False, "git_guard": False}}}))

    def test_an_admin_merge_and_a_protection_write_are_blocked(self):
        self.assert_table("guard_git.py", [(command, 2) for command in self.BLOCKED] + [(command, 0) for command in self.PASSED])
        self.assertIn("safety floor", self.run_hook("guard_git.py", "gh pr merge 7 --admin").stderr)

    def test_a_floor_block_says_what_to_ask_the_builder(self):
        """D-033: the block tells the agent to ask the builder, with the steps, for an admin merge and a protection write."""
        (self.repo / ".product-studio").mkdir(exist_ok=True)
        (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"merge": {"integration_branch": "develop"}}}))
        for command in ("gh pr merge 7 --admin", "gh api -X DELETE repos/o/r/branches/main/protection"):
            with self.subTest(command=command):
                said = self.run_hook("guard_git.py", command).stderr
                for words in ("Ask the builder", "Settings > Branches > edit the rule for develop, then for main",
                              'check "Do not allow bypassing the above settings" > Save',
                              "fine-grained personal access token for this repository only, with no Administration permission",
                              "Settings > Developer settings > Personal access tokens > Fine-grained tokens",
                              "Contents and Pull requests read and write, Metadata read", "gh auth login --with-token",
                              "python3 scripts/studio/land.py protection"):
                    self.assertIn(words, said)

    def test_a_floor_block_names_the_release_branch_too(self):
        (self.repo / ".product-studio").mkdir(exist_ok=True)
        for merge, words in (({"integration_branch": "dev", "release_branch": "stable"}, "edit the rule for dev, then for stable, then for main >"),
                             ({"integration_branch": "dev", "release_branch": "main"}, "edit the rule for dev, then for main >"),
                             ({"integration_branch": "dev", "release_branch": ""}, "edit the rule for dev, then for main >")):
            with self.subTest(merge=merge):
                (self.repo / ".product-studio/project.json").write_text(json.dumps({"profile": {"merge": merge}}))
                self.assertIn(words, self.run_hook("guard_git.py", "gh pr merge 7 --admin").stderr)

    def test_no_gate_in_the_project_file_switches_the_floor_off(self):
        self.switch_off()
        self.assert_table("guard_git.py", [(command, 2) for command in self.BLOCKED] + [(command, 0) for command in self.PASSED])
        self.assert_table("guard_merge.py", [("gh pr merge 7 --admin", 0), ("gh api -X DELETE repos/o/r/rulesets/42", 0)])
        self.assert_table("guard_git.py", [("git push -f origin main", 0)])  # the rest of the git guard follows its switch


if __name__ == "__main__":
    unittest.main()
