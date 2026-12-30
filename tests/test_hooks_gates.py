"""Tests for the review-loop gate hooks: friction_log and guard_secrets. Each test runs the script against a temporary git repo.
"""
import json
import os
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

    def test_the_third_equal_failure_in_two_minutes_says_how_to_wait_and_never_blocks(self):
        # An agent of a builder's web project read the same missing file 738 times in 123 minutes (D-098).
        project(self.repo, {"friction_log": True})

        def fail(path: str, tool: str = "Read", error: str = "File does not exist.") -> str:
            done = run_hook(hook("friction_log.py"), {"hook_event_name": "PostToolUseFailure", "tool_name": tool,
                            "tool_input": {"file_path": str(self.repo / path)}, "error": error}, self.repo)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""

        self.assertEqual([fail("out/result.json"), fail("out/result.json")], ["", ""])
        self.assertEqual((fail("other.json"), fail("out/result.json", error="Is a directory.")), ("", ""), "another path or failure starts again")
        said = fail("out/result.json")
        self.assertIn("failed 3 times", said)
        self.assertIn("foreground", said)
        self.assertIn("failed 4 times", fail("out/result.json"))
        bash = lambda command: run_hook(hook("friction_log.py"), {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "error": "Exit code 1",  # noqa: E731
                                        "tool_input": {"command": f"python3 -m pytest {command}"}}, self.repo).stdout
        self.assertEqual([bash("a.py"), bash("b.py"), bash("c.py")], ["", "", ""], "three commands that start alike are not one call")
        self.assertEqual((bash("c.py"), "failed 3 times" in bash("c.py")), ("", True))
        self.assertEqual(friction(self.repo)[0]["key"], "out/result.json")
        fail("a/" * 60 + "the-name.json")
        self.assertTrue(friction(self.repo)[-1]["key"].endswith("the-name.json"))
        log = self.repo / ".product-studio/friction.jsonl"
        old = [json.dumps({**json.loads(line), "ts": "2026-01-01T00:00:00+00:00"}) for line in log.read_text().splitlines()]
        log.write_text("\n".join(old) + "\n")
        self.assertEqual(fail("out/result.json"), "", "only what happened within two minutes counts")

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


if __name__ == "__main__":
    unittest.main()
