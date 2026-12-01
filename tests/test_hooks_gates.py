"""Tests for the review-loop gate hooks: format, friction_log, guard_secrets, guard_search,
verify_on_stop, budget_guard and usage_statusline. Each test runs the script against a temporary git repo.
"""
import datetime as dt
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATES = ROOT / "skills/review-loop/templates/hooks"
TEAM = ROOT / "skills/team-forge/templates/hooks"


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def make_repo(testcase):
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    repo = Path(tmp.name).resolve()
    sh(repo, "git", "init", "-q")
    sh(repo, "git", "config", "user.name", "Test")
    sh(repo, "git", "config", "user.email", "test@example.com")
    (repo / "seed.txt").write_text("seed\n")
    commit(repo)
    return repo


def commit(repo, message="change"):
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", message)


def write(repo, relative, content):
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def project(repo, gates=None, **extra):
    write(repo, ".product-studio/project.json", {"state": "mvp", "profile": {"gates": gates or {}}, **extra})


def run_hook(script, payload, repo, **env_extra):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    env.update({"PYTHONPATH": str(GATES), "STUDIO_CLAUDE_JSON": str(repo / "no-such-claude.json"), **env_extra})
    if not isinstance(payload, str):
        payload = json.dumps({"cwd": str(repo), **payload})
    return subprocess.run([sys.executable, str(script)], input=payload,
                          text=True, capture_output=True, env=env)


def friction(repo):
    path = repo / ".product-studio/friction.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def hook(name):
    return GATES / name


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)
        self.cmd = f"{shlex.quote(sys.executable)} -c \"import sys; open(sys.argv[1], 'a').write('X')\" {{file}}"
        self.target = write(self.repo, "a.txt", "a")

    def fire(self, path=None):
        return run_hook(hook("format.py"), {"tool_name": "Write", "tool_input": {"file_path": str(path or self.target)}}, self.repo)

    def test_runs_formatter_on_file(self):
        project(self.repo, {"format": True, "format_cmd": self.cmd})
        done = self.fire()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.target.read_text(), "aX")

    def test_gate_off_does_nothing(self):
        project(self.repo, {"format": False, "format_cmd": self.cmd})
        self.assertEqual(self.fire().returncode, 0)
        self.assertEqual(self.target.read_text(), "a")

    def test_missing_project_file_is_a_noop(self):
        self.assertEqual(self.fire().returncode, 0)
        self.assertEqual(self.target.read_text(), "a")

    def test_skips_file_outside_root_and_missing_file(self):
        project(self.repo, {"format": True, "format_cmd": self.cmd})
        outside = self.repo.parent / "outside-format-test.txt"
        outside.write_text("o")
        self.addCleanup(outside.unlink)
        self.assertEqual(self.fire(outside).returncode, 0)
        self.assertEqual(outside.read_text(), "o")
        self.assertEqual(self.fire(self.repo / "nope.txt").returncode, 0)

    def test_failing_formatter_still_exits_zero(self):
        project(self.repo, {"format": True, "format_cmd": "definitely-not-a-command {file}"})
        self.assertEqual(self.fire().returncode, 0)


class FrictionLogTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def test_bash_permission_request_logged_by_command_key(self):
        project(self.repo, {"friction_log": True})
        done = run_hook(hook("friction_log.py"), {"hook_event_name": "PermissionRequest", "tool_name": "Bash",
                        "tool_input": {"command": "npm run build --flag"}}, self.repo)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        entry = friction(self.repo)[0]
        self.assertEqual((entry["tool"], entry["key"], entry["event"]), ("Bash", "npm run build", "PermissionRequest"))

    def test_failure_reason_is_collapsed_and_cut(self):
        project(self.repo, {"friction_log": True})
        run_hook(hook("friction_log.py"), {"hook_event_name": "PostToolUseFailure", "tool_name": "Edit",
                 "tool_input": {}, "error": "boom\n\n  bad " + "x" * 400}, self.repo)
        entry = friction(self.repo)[0]
        self.assertEqual(entry["key"], "Edit")
        self.assertTrue(entry["reason"].startswith("PostToolUseFailure: boom bad"))
        self.assertLessEqual(len(entry["reason"]), 300)

    def test_gate_off_is_a_noop(self):
        project(self.repo, {"friction_log": False})
        run_hook(hook("friction_log.py"), {"hook_event_name": "PermissionDenied", "tool_name": "Bash",
                 "tool_input": {"command": "rm -rf x"}}, self.repo)
        self.assertEqual(friction(self.repo), [])

    def test_missing_project_file_still_exits_zero(self):
        done = run_hook(hook("friction_log.py"), {"hook_event_name": "PermissionDenied", "tool_name": "Read"}, self.repo)
        self.assertEqual(done.returncode, 0)


class GuardSecretsTests(unittest.TestCase):
    AWS = "AKIA" + "ABCDEFGHIJKLMNOP"

    def setUp(self):
        self.repo = make_repo(self)
        write(self.repo, ".gitignore", "keys.env\nprivate/\n")

    def fire(self, path, tool_input=None, tool="Write"):
        tool_input = {"file_path": str(self.repo / path), **(tool_input or {})}
        return run_hook(hook("guard_secrets.py"), {"tool_name": tool, "tool_input": tool_input}, self.repo)

    def test_blocks_key_in_tracked_file_without_echoing_it(self):
        done = self.fire("src/config.py", {"content": f"KEY = '{self.AWS}'"})
        self.assertEqual(done.returncode, 2)
        self.assertIn("AWS access key", done.stderr)
        self.assertIn("src/config.py", done.stderr)
        self.assertIn("git-ignored file", done.stderr)
        self.assertNotIn(self.AWS, done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "guard_secrets")

    def test_allows_secret_in_git_ignored_file(self):
        for path in ("keys.env", "private/notes.txt"):
            done = self.fire(path, {"content": f"KEY={self.AWS}"})
            self.assertEqual((done.returncode, done.stderr), (0, ""), path)

    def test_catches_each_edit_and_other_patterns(self):
        edits = {"edits": [{"new_string": "fine"}, {"new_string": "-----BEGIN RSA PRIVATE KEY-----"}]}
        done = self.fire("a.py", edits, tool="MultiEdit")
        self.assertEqual(done.returncode, 2)
        self.assertIn("private key block", done.stderr)
        value = "password = \"" + "a1" * 14 + "\""
        self.assertIn("hard-coded credential", self.fire("b.py", {"new_string": value}, tool="Edit").stderr)
        self.assertEqual(self.fire("n.ipynb", {"new_source": "t = 'sk-" + "z" * 24 + "'"}, tool="NotebookEdit").returncode, 2)

    def test_secret_shaped_names(self):
        for name in (".env", ".env.local", ".env.example", ".env.sample", "deploy/cert.pem", "AuthKey.p8", "credentials.json"):
            done = self.fire(name, {"content": "x=1"})
            self.assertEqual(done.returncode, 2, name)
            self.assertIn("secret-shaped file name", done.stderr)
        for name in ("env.example", "readme.md"):
            self.assertEqual(self.fire(name, {"content": "x=1"}).returncode, 0, name)

    def test_clean_text_allowed_and_gate_off(self):
        self.assertEqual(self.fire("a.py", {"content": "print('hi')"}).returncode, 0)
        project(self.repo, {"secrets_guard": False})
        self.assertEqual(self.fire("a.py", {"content": self.AWS}).returncode, 0)


class GuardSearchTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def fire(self):
        return run_hook(hook("guard_search.py"), {"tool_name": "WebSearch", "tool_input": {"query": "x"}}, self.repo)

    def set_provider(self, provider):
        write(self.repo, ".product-studio/project.json", {"state": "mvp", "capabilities": {"research": {"provider": provider}}})

    def test_missing_project_file_and_builtin_allow(self):
        self.assertEqual(self.fire().returncode, 0)
        self.set_provider("builtin")
        self.assertEqual(self.fire().returncode, 0)

    def test_unconfigured_provider_allows(self):
        self.set_provider("exa")
        write(self.repo, ".mcp.json", {"mcpServers": {"other": {}}})
        self.assertEqual(self.fire().returncode, 0)

    def test_provider_in_project_mcp_json_blocks(self):
        self.set_provider("exa")
        write(self.repo, ".mcp.json", {"mcpServers": {"exa": {"command": "secret-token-path"}}})
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("mcp__exa__*", done.stderr)
        self.assertIn("studio.py set research=builtin", done.stderr)
        self.assertNotIn("secret-token-path", done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "guard_search")

    def test_provider_in_user_claude_json_blocks(self):
        self.set_provider("exa")
        user = write(self.repo, "user-claude.json", {"projects": {"/x": {"mcpServers": {"exa": {}}}}})
        done = run_hook(hook("guard_search.py"), {"tool_name": "WebSearch"}, self.repo, STUDIO_CLAUDE_JSON=str(user))
        self.assertEqual(done.returncode, 2)
        user.write_text(json.dumps({"mcpServers": {"exa": {}}}))
        self.assertEqual(run_hook(hook("guard_search.py"), {"tool_name": "WebSearch"}, self.repo, STUDIO_CLAUDE_JSON=str(user)).returncode, 2)


class VerifyOnStopTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def gates(self, **gates):
        project(self.repo, {"verify_on_stop": True, **gates})

    def fire(self, **payload):
        return run_hook(hook("verify_on_stop.py"), {"hook_event_name": "Stop", **payload}, self.repo)

    def test_missing_project_file_and_missing_test_cmd_allow(self):
        write(self.repo, "a.py", "x")
        self.assertEqual(self.fire().returncode, 0)
        self.gates(test_cmd="")
        self.assertEqual(self.fire().returncode, 0)

    def test_failing_tests_block_with_output_tail(self):
        write(self.repo, "a.py", "x")
        py = shlex.quote(sys.executable)
        self.gates(test_cmd=f"{py} -c \"print(chr(10).join(f'line{{i}}' for i in range(1, 61))); raise SystemExit(1)\"")
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("Command:", done.stderr)
        self.assertIn("line60", done.stderr)
        self.assertIn("line21", done.stderr)
        self.assertNotIn("line20\n", done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "verify_on_stop")

    def test_an_unresolved_citation_blocks_when_the_profile_says_all(self):
        write(self.repo, "a.py", "# (D-012)\n")
        script = (ROOT / "skills/review-loop/templates/scripts/citation_check.py").read_text()
        write(self.repo, "scripts/studio/citation_check.py", script)
        self.gates(test_cmd="true", citations="all")
        sh(self.repo, "git", "add", "-A")  # the check reads tracked files; the index is enough
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("a.py: D-012", done.stderr)
        write(self.repo, "a.py", "# no citation\n")
        self.assertEqual(self.fire().returncode, 0)

    def test_stop_hook_active_prevents_second_block(self):
        write(self.repo, "a.py", "x")
        self.gates(test_cmd="exit 1")
        self.assertEqual(self.fire().returncode, 2)
        self.assertEqual(self.fire(stop_hook_active=True).returncode, 0)

    def test_gate_off_allows(self):
        write(self.repo, "a.py", "x")
        project(self.repo, {"verify_on_stop": False, "test_cmd": "exit 1"})
        self.assertEqual(self.fire().returncode, 0)

    def test_docs_only_change_skips_verification(self):
        write(self.repo, "docs/notes.md", "hello")
        write(self.repo, "seed.txt", "seed\n")
        self.gates(test_cmd="exit 1")
        self.assertEqual(self.fire().returncode, 0)

    def test_build_failure_blocks_before_tests(self):
        write(self.repo, "a.py", "x")
        self.gates(build_cmd="echo BUILDBROKEN; exit 1", test_cmd="echo tests-ran")
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("BUILDBROKEN", done.stderr)
        self.assertNotIn("tests-ran", done.stderr)

    def test_pass_is_remembered_by_fingerprint(self):
        write(self.repo, "a.py", "x")
        self.gates(test_cmd="echo ok")
        self.assertEqual(self.fire().returncode, 0)
        state = self.repo / ".git/studio/verify.json"
        self.assertEqual(set(json.loads(state.read_text())), {"fingerprint", "head", "at"})
        self.gates(test_cmd="exit 1")
        self.assertEqual(self.fire().returncode, 0)  # same tree: not run again
        write(self.repo, "a.py", "changed")
        self.assertEqual(self.fire().returncode, 2)

    def test_clean_tree_at_last_passing_head_allows(self):
        self.gates(test_cmd="echo ok")
        write(self.repo, "a.py", "x")
        commit(self.repo)
        self.assertEqual(self.fire().returncode, 0)
        self.gates(test_cmd="exit 1")
        self.assertEqual(self.fire().returncode, 0)

    def test_timeout_blocks(self):
        write(self.repo, "a.py", "x")
        self.gates(test_cmd="sleep 30", verify_timeout=1)
        done = self.fire(hook_event_name="SubagentStop")
        self.assertEqual(done.returncode, 2)
        self.assertIn("timed out", done.stderr)


class BudgetGuardTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def usage(self, pct, minutes_ago=1):
        ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)).isoformat()
        write(self.repo, ".product-studio/usage.json", {"five_hour_pct": pct, "ts": ts})

    def fire(self):
        return run_hook(hook("budget_guard.py"), {"tool_name": "Agent", "tool_input": {}}, self.repo)

    def test_missing_file_allows(self):
        self.assertEqual(self.fire().returncode, 0)

    def test_over_guard_blocks_and_logs(self):
        self.usage(85)
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("85 percent against a guard of 80 percent", done.stderr)
        self.assertIn("sequentially", done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "budget_guard")

    def test_under_guard_allows(self):
        self.usage(79)
        self.assertEqual(self.fire().returncode, 0)

    def test_stale_usage_is_ignored(self):
        self.usage(99, minutes_ago=31)
        self.assertEqual(self.fire().returncode, 0)

    def test_configured_guard_and_garbage_file(self):
        write(self.repo, ".product-studio/project.json", {"capabilities": {"budget": {"guard_pct": 50}}})
        self.usage(60)
        self.assertEqual(self.fire().returncode, 2)
        write(self.repo, ".product-studio/usage.json", "not json")
        self.assertEqual(self.fire().returncode, 0)


class UsageStatuslineTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)
        project(self.repo)

    def test_prints_line_and_writes_usage_for_budget_guard(self):
        done = run_hook(hook("usage_statusline.py"), {"rate_limits": {"five_hour": {"used_percentage": 91.4}}}, self.repo)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout.strip(), "studio mvp | 5h 91%")
        usage = json.loads((self.repo / ".product-studio/usage.json").read_text())
        self.assertEqual(usage["five_hour_pct"], 91.4)
        self.assertEqual(run_hook(hook("budget_guard.py"), {"tool_name": "Agent"}, self.repo).returncode, 2)

    def test_workspace_dir_fallback_and_missing_percentage(self):
        done = run_hook(hook("usage_statusline.py"), {"cwd": None, "workspace": {"current_dir": str(self.repo)}}, self.repo)
        self.assertEqual(done.stdout.strip(), "studio mvp | 5h n/a")
        self.assertFalse((self.repo / ".product-studio/usage.json").exists())

    def test_unknown_state_and_bad_input_never_fail(self):
        (self.repo / ".product-studio/project.json").unlink()
        done = run_hook(hook("usage_statusline.py"), {"rate_limits": {"five_hour": {"used_percentage": 5}}}, self.repo)
        self.assertEqual(done.stdout.strip(), "studio ? | 5h 5%")
        self.assertEqual(run_hook(hook("usage_statusline.py"), "not json", self.repo).returncode, 0)


if __name__ == "__main__":
    unittest.main()
