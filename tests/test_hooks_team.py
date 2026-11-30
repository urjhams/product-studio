"""Tests for the team-forge hooks: task_admission, task_done and teammate_idle. Each test runs the
script against a temporary git repo, with the review-loop hooks directory on PYTHONPATH for _common.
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
    return TEAM / name


LANES = {"lanes": [
    {"name": "ui", "owner": "agent", "agent": "design-polish", "paths": ["App/Views/**"], "test_cmd": ""},
    {"name": "core", "owner": "agent", "agent": "builder", "paths": ["Sources/**", "*.toml"],
     "test_cmd": "echo CORETESTS; exit 1"},
]}
RULE = "Which step of the live demo does this task improve? If none, it goes to the backlog."


def team(repo, lanes=None):
    write(repo, ".product-studio/team.json", lanes or LANES)


class TaskAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def fire(self, subject, description=""):
        return run_hook(hook("task_admission.py"), {"hook_event_name": "TaskCreated", "task_id": "1",
                        "task_subject": subject, "task_description": description}, self.repo)

    def test_no_team_file_is_a_noop(self):
        done = self.fire("anything at all")
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_anchored_and_owned_task_is_admitted(self):
        team(self.repo)
        for text in ("BH-012 polish App/Views/Home.swift", "Make it DS-03: edit `Sources/core/api.py`.", "BH-001 (App/Views/Home.swift)"):
            done = self.fire(text)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""), text)

    def test_missing_anchor_blocks_with_rule(self):
        team(self.repo)
        done = self.fire("Polish App/Views/Home.swift")
        self.assertEqual(done.returncode, 2)
        self.assertIn("anchor", done.stderr)
        self.assertNotIn("owned by a lane", done.stderr)
        self.assertTrue(done.stderr.strip().endswith(RULE))
        self.assertEqual(friction(self.repo)[0]["event"], "task_admission")

    def test_missing_owned_path_blocks(self):
        team(self.repo)
        done = self.fire("BH-004 refactor docs/readme.md", "ids BH-4 and DS-123 are malformed")
        self.assertEqual(done.returncode, 2)
        self.assertIn("a path owned by a lane", done.stderr)
        self.assertIn(RULE, done.stderr)

    def test_malformed_ids_do_not_anchor(self):
        team(self.repo)
        self.assertEqual(self.fire("BH-0012 DS-123 App/Views/A.swift").returncode, 2)

    def test_contract_anchor_matches_heading_case_insensitively(self):
        team(self.repo)
        write(self.repo, "docs/agent/CONTRACTS.md", "# Contracts\n\n## Auth Session\n\ntext\n")
        self.assertEqual(self.fire("contract:auth-session wire App/Views/Login.swift").returncode, 0)
        self.assertEqual(self.fire("CONTRACT:AUTH-SESSION. App/Views/Login.swift").returncode, 0)
        self.assertEqual(self.fire("contract:billing App/Views/Login.swift").returncode, 2)

    def park(self, qid="Q-001", blocks="ui", status="open"):
        write(self.repo, "docs/agent/OPEN_QUESTIONS.md",
              f"# Open questions\n\n## {qid} · 2026-11-30 · Dark mode?\n- Blocks: {blocks}\n"
              f"- Settled by: run the A/B on the home screen\n- Commit: abc\n- Status: {status}\n")

    def test_an_open_q_blocks_its_lane_and_names_the_settling_act(self):
        team(self.repo)
        self.park()
        done = self.fire("BH-012 polish App/Views/Home.swift")
        self.assertEqual(done.returncode, 2)
        self.assertIn("Q-001 blocks ui", done.stderr)
        self.assertIn("run the A/B on the home screen", done.stderr)

    def test_a_slice_that_failed_its_gate_three_times_goes_back_to_decide(self):
        slices = [{"id": "s-ask", "gate_failures": 3}, {"id": "s-ask-more", "gate_failures": 0}, {"id": "s-hist", "gate_failures": 2}]
        team(self.repo, {**LANES, "slices": slices})
        done = self.fire("BH-012 slice s-ask: edit Sources/core/api.py")
        self.assertEqual(done.returncode, 2)
        self.assertIn("back to Decide: attack the premise", done.stderr)
        for text in ("BH-012 s-hist edit Sources/core/api.py", "BH-012 s-ask-more edit Sources/core/api.py",
                     "BH-012 edit Sources/core/api.py"):
            self.assertEqual(self.fire(text).returncode, 0, text)
        team(self.repo, {**LANES, "slices": ["x", {"id": "s-ask", "gate_failures": "3"}]})
        self.assertEqual(self.fire("BH-012 s-ask edit Sources/core/api.py").returncode, 0)

    def test_an_open_q_blocks_a_named_slice_only(self):
        team(self.repo)
        self.park(blocks="slice-7")
        self.assertEqual(self.fire("BH-012 slice-7 edit Sources/core/api.py").returncode, 2)
        self.assertEqual(self.fire("BH-012 slice-70 edit Sources/core/api.py").returncode, 0)

    def test_other_lanes_and_closed_questions_go_on(self):
        team(self.repo)
        self.park()
        self.assertEqual(self.fire("BH-001 edit Sources/core/api.py").returncode, 0)
        self.park(status="closed")
        self.assertEqual(self.fire("BH-012 polish App/Views/Home.swift").returncode, 0)

    def test_a_parked_question_blocks_by_its_tokens_with_or_without_a_team_file(self):
        # review of P0, F8: each of these tasks was admitted
        self.park(blocks="ui")
        self.assertEqual(self.fire("BH-012 polish the ui home screen").returncode, 2, "no team file, a blocked lane named")
        self.park(blocks="slice BH-001")
        done = self.fire("BH-001 edit Sources/core/api.py")
        self.assertEqual(done.returncode, 2, "an id in Blocks blocks a task that cites it")
        self.assertIn("Q-001 blocks slice BH-001", done.stderr)
        self.assertEqual(self.fire("BH-002 edit Sources/core/api.py").returncode, 0)
        team(self.repo, {"lanes": LANES["lanes"] + [{"name": "checkout", "paths": ["src/checkout/**"]}]})
        self.park(blocks="checkout lane")
        self.assertEqual(self.fire("BH-003 fix rounding in src/checkout/tax.ts").returncode, 2, "a path the lane owns")
        self.assertEqual(self.fire("BH-003 the checkout total, see App/Views/Cart.swift").returncode, 2, "the lane named")
        self.assertEqual(self.fire("BH-003 edit Sources/core/api.py").returncode, 0)

    def test_an_assumption_never_blocks(self):
        team(self.repo)
        write(self.repo, "docs/agent/DECISIONS.md", "# Decisions\n\n## A-001 · 2026-11-30 · ui is fine\n- Why: x\n- Revisit when: y\n- Status: active\n")
        self.assertEqual(self.fire("BH-012 polish App/Views/Home.swift").returncode, 0)


class TaskDoneTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def fire(self, teammate="", subject="BH-001 work", description=""):
        return run_hook(hook("task_done.py"), {"hook_event_name": "TaskCompleted", "task_id": "1", "task_subject": subject,
                        "task_description": description, "teammate_name": teammate}, self.repo)

    def test_no_team_file_is_a_noop(self):
        self.assertEqual(self.fire("builder").returncode, 0)

    def test_failing_lane_tests_block_with_command_and_output(self):
        team(self.repo)
        done = self.fire("builder")
        self.assertEqual(done.returncode, 2)
        self.assertIn("echo CORETESTS", done.stderr)
        self.assertIn("CORETESTS", done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "task_done")

    def test_lane_found_by_name_or_cited_path(self):
        team(self.repo)
        self.assertEqual(self.fire("core").returncode, 2)
        self.assertEqual(self.fire("", description="touches Sources/core/main.py").returncode, 2)

    def test_passing_lane_tests_allow(self):
        lanes = {"lanes": [{"name": "core", "agent": "builder", "paths": ["Sources/**"], "test_cmd": "echo fine"}]}
        team(self.repo, lanes)
        done = self.fire("builder")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_falls_back_to_gates_test_cmd_then_to_nothing(self):
        team(self.repo)
        self.assertEqual(self.fire("design-polish").returncode, 0)  # lane has no test_cmd, no gates
        project(self.repo, {"test_cmd": "echo GATEFAIL; exit 3"})
        done = self.fire("design-polish")
        self.assertEqual(done.returncode, 2)
        self.assertIn("GATEFAIL", done.stderr)
        self.assertEqual(self.fire("unknown-agent").returncode, 2)  # no lane: gates command applies

    def test_a_slow_test_command_times_out_at_the_profile_limit(self):
        lanes = {"lanes": [{"name": "core", "agent": "builder", "paths": [], "test_cmd": "sleep 30"}]}
        team(self.repo, lanes)
        project(self.repo, {"verify_timeout": 1})
        done = self.fire("builder")
        self.assertEqual(done.returncode, 2)
        self.assertIn("timed out after 1s", done.stderr)

    def test_only_last_forty_lines_are_shown(self):
        lanes = {"lanes": [{"name": "core", "agent": "builder", "paths": [], "test_cmd": "seq 1 100; exit 1"}]}
        team(self.repo, lanes)
        done = self.fire("builder")
        self.assertIn("\n100", done.stderr)
        self.assertIn("\n61\n", done.stderr)
        self.assertNotIn("\n60\n", done.stderr)


class TeammateIdleTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo(self)

    def fire(self, name="design-polish"):
        return run_hook(hook("teammate_idle.py"), {"hook_event_name": "TeammateIdle", "teammate_name": name}, self.repo)

    def ready(self):
        team(self.repo)
        write(self.repo, "docs/agent/handoff/ui.md", "done, next, blockers")
        commit(self.repo)

    def test_no_team_file_is_a_noop(self):
        write(self.repo, "dirty.txt", "x")
        done = self.fire()
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_clean_tree_with_handoff_allows(self):
        self.ready()
        done = self.fire()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_dirty_tree_blocks_and_lists_up_to_ten_paths(self):
        self.ready()
        for i in range(12):
            write(self.repo, f"scratch/f{i:02d}.txt", "x")
        done = self.fire()
        self.assertEqual(done.returncode, 2)
        self.assertIn("scratch/f00.txt", done.stderr)
        self.assertIn("scratch/f09.txt", done.stderr)
        self.assertNotIn("scratch/f10.txt", done.stderr)
        self.assertIn("Commit or discard", done.stderr)
        self.assertEqual(friction(self.repo)[0]["event"], "teammate_idle")

    def test_missing_handoff_blocks_and_names_the_note(self):
        team(self.repo)
        commit(self.repo)
        done = self.fire("builder")
        self.assertEqual(done.returncode, 2)
        self.assertIn("docs/agent/handoff/core.md", done.stderr)
        self.assertIn("what is done, what is next, what blocks you", done.stderr)

    def test_unknown_teammate_falls_back_to_its_own_name(self):
        self.ready()
        done = self.fire("ghost")
        self.assertEqual(done.returncode, 2)
        self.assertIn("docs/agent/handoff/ghost.md", done.stderr)

    def test_studio_files_do_not_count_as_changes(self):
        self.ready()
        write(self.repo, ".product-studio/friction.jsonl", "{}")
        self.assertEqual(self.fire().returncode, 0)


class NotJsonTests(unittest.TestCase):
    def test_every_team_hook_ignores_input_that_is_not_json(self):
        repo = make_repo(self)
        team(repo)
        for name in ("task_admission.py", "task_done.py", "teammate_idle.py"):
            with self.subTest(name):
                done = run_hook(hook(name), "this is not json", repo)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
