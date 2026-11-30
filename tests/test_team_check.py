"""Tests for the team plan check: ownership, the spike, the budget and the time allocation."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
sys.path.insert(0, str(ROOT / "skills/team-forge/templates/scripts"))
import studio  # noqa: E402
import team_check  # noqa: E402

PLAN = {
    "spike": {"what": "the on-device model answers in under two seconds", "pass_rule": "p95 under 2 s on the demo phone",
              "status": "pending", "lanes": ["core"]},
    "time": {"hours": 20, "build": 60, "eval": 15, "demo": 25},
    "lanes": [
        {"name": "core", "owner": "agent", "agent": "builder-core", "paths": ["Sources/Core/**", "Package.swift"],
         "test_cmd": "swift test", "mechanism": "subagent"},
        {"name": "ui", "owner": "agent", "agent": "design-polish", "paths": ["App/Views/**"], "mechanism": "subagent",
         "starts_at_hour": 0},
    ],
}


class TeamCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".product-studio").mkdir()
        self.project("max")

    def project(self, plan: str) -> None:
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", "event", plan)))

    def problems(self, change=None) -> list[str]:
        plan = copy.deepcopy(PLAN)
        if change:
            change(plan)
        (self.root / ".product-studio/team.json").write_text(json.dumps(plan))
        return team_check.check(self.root)[0]

    def assert_problem(self, change, word: str) -> None:
        found = self.problems(change)
        self.assertTrue(any(word in item for item in found), found)

    def test_a_sound_plan_passes(self):
        self.assertEqual(self.problems(), [])

    def test_two_lanes_never_own_the_same_files(self):
        cases = [
            (["App/Views/**"], "the same directory"),
            (["App/**"], "a parent directory"),
            (["App/Views/Home/**"], "a child directory"),
            (["App/Views/HomeView.swift"], "a file inside the other lane's directory"),
            (["app/views/**"], "the same directory in another case"),
        ]
        for paths, name in cases:
            with self.subTest(name):
                self.assert_problem(lambda plan, paths=paths: plan["lanes"][0].update(paths=paths), "own the same files")
        self.assertEqual(self.problems(lambda plan: plan["lanes"][0].update(paths=["App/ViewModels/**", "App/Views.md"])), [])

    def test_ownership_is_a_file_or_a_whole_directory(self):
        for pattern in ("**/*View.swift", "App/*.swift", "Sources/**/Tests", "**"):
            with self.subTest(pattern):
                self.assert_problem(lambda plan, pattern=pattern: plan["lanes"][0].update(paths=[pattern]), "one exact file or a whole directory")

    def test_a_directory_with_a_trailing_slash_is_refused(self):
        self.assert_problem(lambda plan: plan["lanes"][0].update(paths=["App/Views/"]), "one exact file or a whole directory")

    def test_the_team_may_add_spine_paths_as_a_list_of_globs(self):
        self.assertEqual(self.problems(lambda plan: plan.update(spine_paths=["Sources/Ledger/**", "db/seed.sql"])), [])
        for bad in ("db/**", [3], [""]):
            with self.subTest(bad=bad):
                self.assert_problem(lambda plan, bad=bad: plan.update(spine_paths=bad), "spine_paths must be a list of globs")

    def test_wrong_types_are_problems_not_tracebacks(self):
        cases = [
            (lambda plan: plan.update(lanes="core"), "lanes must be a list of objects"),
            (lambda plan: plan.update(lanes=["core", plan["lanes"][0]]), "lanes must be a list of objects"),
            (lambda plan: plan["lanes"][0].update(paths="Sources/**"), "paths must be a list of text values"),
            (lambda plan: plan["lanes"][0].update(paths=[3]), "paths must be a list of text values"),
            (lambda plan: plan["lanes"][0].update(paths={"a": 1}), "paths must be a list of text values"),
        ]
        for change, word in cases:
            with self.subTest(word):
                self.assert_problem(change, word)
        for capabilities in ("none", {"budget": []}):
            with self.subTest(capabilities):
                (self.root / ".product-studio/project.json").write_text(json.dumps({"capabilities": capabilities}))
                self.assert_problem(None, "must be objects")

    def test_every_lane_needs_an_owner_paths_and_a_known_mechanism(self):
        self.assert_problem(lambda plan: plan["lanes"][0].update(owner=""), "has no owner")
        self.assert_problem(lambda plan: plan["lanes"][0].update(paths=[]), "owns no paths")
        self.assert_problem(lambda plan: plan["lanes"][0].update(mechanism="swarm"), "mechanism must be one of")
        self.assert_problem(lambda plan: plan["lanes"][0].update(name="Core Lane"), "lower-case")
        self.assert_problem(lambda plan: plan["lanes"].append(dict(plan["lanes"][0], paths=["Other/**"])), "listed twice")

    def test_the_plan_profile_limits_the_mechanisms(self):
        team = lambda plan: plan["lanes"][0].update(mechanism="agent-team")
        flow = lambda plan: plan["lanes"][0].update(mechanism="workflow")
        self.assertEqual(self.problems(team), [])
        self.assertEqual(self.problems(flow), [])
        self.project("pro")
        self.assert_problem(team, "outside this plan profile")
        self.assert_problem(flow, "needs the builder's approval")
        self.assertEqual(self.problems(lambda plan: plan["lanes"][0].update(mechanism="workflow", approved="D-004")), [])

    def test_design_polish_starts_at_hour_zero(self):
        self.assert_problem(lambda plan: plan["lanes"].pop(), "no design-polish lane")
        self.assert_problem(lambda plan: plan["lanes"][1].update(starts_at_hour=16), "starts at hour 0")
        self.assert_problem(lambda plan: plan["lanes"][1].pop("starts_at_hour"), "starts at hour 0")
        no_ui = lambda plan: (plan["lanes"].pop(), plan.update(no_ui_reason="a command-line tool"))
        self.assertEqual(self.problems(no_ui), [])

    def test_the_spike_is_named_before_anything_fans_out(self):
        self.assert_problem(lambda plan: plan["spike"].update(pass_rule=""), "pass_rule")
        self.assert_problem(lambda plan: plan["spike"].update(status="done"), "spike.status")
        self.assert_problem(lambda plan: plan["spike"].update(lanes=[]), "one or two of the lanes")
        self.assert_problem(lambda plan: plan["spike"].update(lanes=["core", "ui", "data"]), "one or two of the lanes")
        self.assert_problem(lambda plan: plan.pop("spike"), "pass_rule")

    def test_the_time_allocation_adds_up(self):
        self.assert_problem(lambda plan: plan["time"].update(demo=10), "add up to 100")
        self.assert_problem(lambda plan: plan["time"].update(hours=0), "add up to 100")
        self.assert_problem(lambda plan: plan.pop("time"), "add up to 100")

    def test_the_team_document_lists_the_same_lanes(self):
        table = "# Team\n\n## Lanes\n\n| Lane | Owner |\n|---|---|\n| {} | agent |\n| ui | agent |\n\n## Start\n"
        (self.root / "docs/agent").mkdir(parents=True)
        (self.root / "docs/agent/TEAM.md").write_text(table.format("core"))
        self.assertEqual(self.problems(), [])
        (self.root / "docs/agent/TEAM.md").write_text(table.format("model"))
        self.assert_problem(None, "lists lanes")
        (self.root / "docs/agent/TEAM.md").write_text("# Team\n\n## Lanes\n\n| Lane | Owner |\n|---|---|\n| <lane> | <owner> |\n")
        self.assertEqual(self.problems(), [], "the unfilled template is not a mismatch")

    def run_main(self, *args: str) -> tuple[int, str]:
        here = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, here)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = team_check.main(list(args))
        os.chdir(here)
        return code, out.getvalue() + err.getvalue()

    def test_fan_out_waits_for_the_spike(self):
        self.problems()
        self.assertEqual(self.run_main()[0], 0)
        code, text = self.run_main("--fan-out")
        self.assertEqual(code, 1)
        self.assertIn("only the spike lanes (core) and design-polish run", text)
        self.problems(lambda plan: plan["spike"].update(status="passed"))
        self.assertEqual(self.run_main("--fan-out")[0], 0)

    def test_a_missing_plan_is_a_problem_not_a_traceback(self):
        self.assertEqual(self.run_main()[0], 1)


if __name__ == "__main__":
    unittest.main()
