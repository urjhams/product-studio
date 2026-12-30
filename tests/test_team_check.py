"""Tests for the team plan check: ownership, the spike, the budget and the time allocation."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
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
        {"name": "ui", "owner": "agent", "agent": "builder-ui", "paths": ["App/Views/**"], "mechanism": "subagent"},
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

    def test_a_stale_plan_warns_and_still_passes(self):
        self.assertEqual(self.problems(), [])
        for path in ("Sources/Core/a.swift", "App/Views/b.swift", "App/Models/c.swift", "App/Models/d.swift", "docs/x.html", "setup.py", "App/README.md"):
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text("x\n")
        for args in (("init", "-q"), ("add", "-A")):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)
        (self.root / "docs/agent").mkdir()
        plan = "## Checkpoints\n\n| Time | What must run |\n|---|---|\n| 2026-01-02 14:00 | the spike |\n| {last} | the demo |\n"
        for last, warns in (("2026-01-03", True), ("2999-01-01 09:00", False), ("14:00", False), ("<clock time>", True)):
            with self.subTest(last):
                (self.root / "docs/agent/TEAM.md").write_text(plan.format(last=last))
                before = os.getcwd()
                os.chdir(self.root)
                try:
                    with contextlib.redirect_stderr(io.StringIO()) as said, contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(team_check.main([]), 0)
                finally:
                    os.chdir(before)
                self.assertIn("2 product file(s) have no owner: App/Models/ (2).", said.getvalue())
                self.assertEqual("every checkpoint has passed" in said.getvalue(), warns)

    def test_an_invariant_with_no_test_is_a_note_and_in_production_a_failure(self):
        docs = self.root / "docs/agent"
        docs.mkdir(parents=True)
        (self.root / "test_stock.py").write_text("def test_INV_001_stock():\n    pass\n")
        (docs / "mutants.json").write_text(json.dumps([{"id": "M1", "invariant": "INV-001", "test": "pytest -k INV_001"}]))
        for args in (("init", "-q"), ("add", "-A")):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)
        named = "INV-001: never negative. Test: `test_INV_001_stock`"
        wrapped = named.replace("negative. ", "negative,\n    whatever is sold. ")
        rows = [(f"- Invariants:\n  - {named}\n- Fixture: x\n  - not one\n", ""), (f"- Invariants:\n  - {wrapped}\n", ""), ("- Invariants: none\n", ""), ("- Invariants: none\n  (it only reads)\n", ""), ("- Invariants: <what always holds>\n", ""),
                ("- Invariants:\n  - INV-001: <what>. Test: `<name>`\n", ""), ("- Invariants: never negative\n", "has no INV- id"),
                ("- Invariants:\n  - INV-002: never negative\n", "INV-002 (Stock) names no test"),
                ("- Invariants:\n  - INV-002: never. Test: `test_gone`\n", "no tracked file outside the documents"),
                ("- Invariants:\n  - INV-002: never. Test: `test_INV_001_stock`\n", "has no planted bug"),
                (f"- Invariants:\n  - {named}\n  - {named}\n", "used twice")]
        before = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)
        for state in ("event", "prototype", "production"):
            (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "max")))
            for text, word in rows:
                with self.subTest(text, state=state), contextlib.redirect_stderr(io.StringIO()) as said:
                    (docs / "CONTRACTS.md").write_text("# Contracts\n\n## Stock\n\n" + text)
                    self.assertEqual(team_check.main(["--invariants"]), 1 if word and state == "production" else 0)
                    self.assertIn(word, said.getvalue())
                    self.assertEqual(bool(said.getvalue()), bool(word))
                    self.assertEqual(any(word in item for item in self.problems()), bool(word) and state == "production")

    def test_the_examples_run_and_catch_a_planted_bug(self):
        text = (ROOT / "skills/team-forge/references/invariants.md").read_text()
        code = lambda language: text.split(f"```{language}\n")[1].split("\n```")[0] + "\n"  # noqa: E731
        good, bad = "amount > held", "amount > held + 1"
        order = 'export const STATES = ["open", "paid"], STEPS = ["pay", "edit"];\nexport const step = (o, name) => name === "pay" ? { ...o, state: "paid" }\n  : o.state === "RULE" ? o : { ...o, total: 9 };\n'
        rows = [("python", "python3", {"stock.py": f"def take(held, amount):\n    return held if {good} else held - amount\n",
                                       "t.py": code("python") + "test_INV_001_stock_is_never_negative()\n"}, ["python3", "-B", "t.py"], "stock.py", good, bad),
                ("js", "node", {"order.mjs": order.replace("RULE", "paid"), "t.mjs": code("js")}, ["node", "--test", "t.mjs"], "order.mjs", '=== "paid"', '=== "gone"'),
                ("swift", "swiftc", {"main.swift": f"func take(_ held: Int, _ amount: Int) -> Int {{ {good} ? held : held - amount }}\n" + code("swift")
                                     + "checkStockIsNeverNegative()\n"}, ["sh", "-c", "swiftc main.swift -o t && ./t"], "main.swift", good, bad)]
        for language, tool, files, command, target, find, plant in rows:
            if not shutil.which(tool):
                continue
            with self.subTest(language), tempfile.TemporaryDirectory() as folder:
                for name, body in files.items():
                    (Path(folder) / name).write_text(body)
                run = lambda: subprocess.run(command, cwd=folder, capture_output=True, text=True)  # noqa: E731
                done = run()
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                (Path(folder) / target).write_text(files[target].replace(find, plant, 1))
                self.assertNotEqual(run().returncode, 0)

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
        flow = lambda plan: plan["lanes"][0].update(mechanism="workflow")
        self.assertEqual(self.problems(flow), [])
        self.project("pro")
        self.assert_problem(flow, "needs the builder's approval")
        self.assertEqual(self.problems(lambda plan: plan["lanes"][0].update(mechanism="workflow", approved="D-004")), [])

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
        self.assertIn("only the spike lanes (core) run", text)
        self.problems(lambda plan: plan["spike"].update(status="passed"))
        self.assertEqual(self.run_main("--fan-out")[0], 0)

    def slices(self, *changes):
        """A plan with two good slices, then each change applied to the slice list."""
        def change(plan):
            plan["slices"] = [
                {"id": "s1", "behaviour": "A user sees the answer.", "check": "pytest -k answer", "est_min": 20,
                 "owner": "core", "depends_on": [], "kept_by_builder": False, "riskiest": True, "feature": "ask"},
                {"id": "s2", "behaviour": "A user sees the history.", "check": "pytest -k history", "est_min": 30,
                 "owner": "ui", "depends_on": ["s1"], "kept_by_builder": True, "feature": "ask"},
            ]
            for item in changes:
                item(plan["slices"])
        return change

    def test_a_sound_slice_list_passes_and_a_plan_without_slices_still_does(self):
        self.assertEqual(self.problems(self.slices()), [])
        self.assertEqual(self.problems(), [])

    def test_slice_rules(self):
        cases = [
            (lambda s: s[1].update(check=""), "has no check"),
            (lambda s: s[1].pop("check"), "has no check"),
            (lambda s: s[1].update(est_min=9), "est_min must be 10 to 40"),
            (lambda s: s[1].update(est_min=41), "est_min must be 10 to 40"),
            (lambda s: s[1].update(est_min="20"), "est_min must be 10 to 40"),
            (lambda s: s[1].update(owner="nobody"), "is not a lane"),
            (lambda s: s[1].update(depends_on=["s9"]), "depends_on"),
            (lambda s: s[1].update(id="s1"), "listed twice"),
            (lambda s: s[1].update(behaviour=""), "behaviour in one sentence"),
            (lambda s: s.extend({**s[1], "id": f"x{n}"} for n in range(9)), "has 11 slices"),
            (lambda s: (s[0].update(status="active", owner="core"), s[1].update(status="active", owner="core")), "builder agent builder-core has 2 active"),
        ]
        for change, word in cases:
            with self.subTest(word):
                self.assert_problem(self.slices(change), word)

    def test_ten_slices_under_one_feature_pass_and_other_features_count_apart(self):
        def ten(s):
            s.extend({**s[1], "id": f"x{n}", "depends_on": []} for n in range(8))
        self.assertEqual(self.problems(self.slices(ten)), [])
        def two_features(s):
            ten(s)
            s.extend({**s[1], "id": f"y{n}", "depends_on": [], "feature": "other"} for n in range(5))
        self.assertEqual(self.problems(self.slices(two_features)), [])

    def test_two_lanes_sharing_one_agent_share_its_one_active_slice(self):
        def share(plan):
            self.slices(lambda s: (s[0].update(status="active"), s[1].update(status="active")))(plan)
            plan["lanes"][1]["agent"] = "builder-core"
        self.assert_problem(share, "builder agent builder-core has 2 active")
        def apart(s):
            s[0].update(status="active")
            s[1].update(status="active")
        self.assertEqual(self.problems(self.slices(apart)), [])

    def test_the_stacked_cap_is_read_from_a_count_passed_in(self):
        self.problems(self.slices())
        self.assertEqual(self.run_main("--stacked", "core=4")[0], 0)
        code, text = self.run_main("--stacked", "core=5")
        self.assertEqual(code, 1)
        self.assertIn("lane core has 5 stacked pull requests", text)
        self.assertIn("is no lane", self.run_main("--stacked", "ghost=1")[1])
        self.assertEqual(self.run_main("--stacked", "core")[0], 2)

    def test_a_first_slice_that_is_not_the_riskiest_warns_but_passes(self):
        self.problems(self.slices(lambda s: s.reverse()))
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("not the one marked riskiest", text)
        self.problems(self.slices())
        self.assertNotIn("riskiest", self.run_main()[1])

    def test_a_missing_plan_is_a_problem_not_a_traceback(self):
        self.assertEqual(self.run_main()[0], 1)

class FactoryDocTests(unittest.TestCase):
    """FACTORY.md: a task row with an empty answer is not wired (P1-17). An event project does not need the file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".product-studio").mkdir()

    TEMPLATE = ROOT / "skills/team-forge/templates/docs/FACTORY.md"

    def run_with(self, state: str, text: str | None) -> list[str]:
        doc = studio.new_project("Demo", state, "max")
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        (self.root / ".product-studio/team.json").write_text(json.dumps(PLAN))
        if text is not None:
            (self.root / "docs/agent").mkdir(parents=True, exist_ok=True)
            (self.root / "docs/agent/FACTORY.md").write_text(text)
        return team_check.check(self.root)[0]

    def test_the_template_passes_and_an_empty_answer_fails_in_prototype_and_production(self):
        text = self.TEMPLATE.read_text()
        broken = text.replace("| a comment on the issue |", "|  |", 1)
        self.assertNotEqual(text, broken)
        for state in ("prototype", "production"):
            with self.subTest(state):
                self.assertEqual(self.run_with(state, text), [])
                found = self.run_with(state, broken)
                self.assertTrue(any("task triage is not wired" in item and "builder re-enters" in item for item in found), found)

    def test_a_missing_task_row_fails_and_an_event_project_is_not_checked(self):
        text = self.TEMPLATE.read_text()
        short = "\n".join(line for line in text.splitlines() if not line.startswith("| lesson "))
        self.assertTrue(any("task lesson has no row" in item for item in self.run_with("production", short)))
        self.assertEqual(self.run_with("event", short), [])
        self.assertEqual(self.run_with("event", text.replace("| a comment on the issue |", "|  |")), [])

    def test_the_template_marks_the_runner_rows_for_verification_and_the_linux_claim_stays_unverified(self):
        text = self.TEMPLATE.read_text()
        self.assertEqual(text.count("Verify for the installed version"), 4)
        self.assertIn("not verified", text)


if __name__ == "__main__":
    unittest.main()
