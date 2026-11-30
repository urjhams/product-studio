"""The real modules, installed into a scratch project: every file lands, every hook runs, nothing is left unfilled."""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import scaffold  # noqa: E402
import studio  # noqa: E402

REVIEW = ROOT / "skills/review-loop/templates"
BUDGET = REVIEW / "budget"
TEAM = ROOT / "skills/team-forge/templates"
LANE, FLAG = TEAM / "lane", TEAM / "agent-team"
GUARDRAILS = ROOT / "skills/graduate/templates/guardrails/swift"
LANE_VALUES = {"LANE": "core", "LANE_PATHS": "Sources/Core/**", "LANE_TEST_CMD": "swift test"}
MODELS = {"haiku", "sonnet", "opus", "fable", "inherit"}


class ModuleCase(unittest.TestCase):
    def project(self, state: str = "event", plan: str = "max") -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=dest, check=True)
        studio.save(dest, studio.new_project("Demo", state, plan))
        return dest

    def install(self, dest: Path, module: Path, values: dict[str, str] | None = None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = scaffold.install(dest, module, values or {})
        return code, out.getvalue()

    def everything(self, dest: Path) -> None:
        for module, values in ((REVIEW, None), (BUDGET, None), (TEAM, None), (LANE, LANE_VALUES)):
            code, text = self.install(dest, module, values)
            self.assertEqual(code, 0, text)


class InstallTests(ModuleCase):
    def test_every_state_and_plan_installs_with_nothing_unfilled(self):
        for state in ("event", "prototype", "production"):
            for plan in ("max", "pro"):
                with self.subTest(state=state, plan=plan):
                    dest = self.project(state, plan)
                    self.everything(dest)
                    for path in dest.rglob("*"):
                        if path.is_file() and ".git/" not in path.as_posix() and path.suffix in (".md", ".json"):
                            self.assertNotRegex(path.read_text(), r"\{\{[A-Z][A-Z0-9_:a-z-]*\}\}", path.relative_to(dest))

    def test_every_agent_names_a_model_and_an_effort_and_no_temperature(self):
        dest = self.project("event", "pro")
        self.everything(dest)
        agents = sorted((dest / ".claude/agents").glob("*.md"))
        self.assertEqual(sorted(path.stem for path in agents), [
            "builder-core", "design-polish", "eval", "fixer", "lead", "lens-correctness", "lens-correctness-tests",
            "lens-demo-impact", "lens-scope", "lens-security", "lens-security-scope", "lens-taste", "lens-tests", "lens-validation-impact", "researcher"])
        for path in agents:
            with self.subTest(path.name):
                head = dict(line.split(": ", 1) for line in path.read_text().split("---")[1].strip().splitlines())
                self.assertEqual(head["name"], path.stem)
                self.assertIn(head["model"], MODELS)
                self.assertIn(head["effort"], studio.EFFORTS)
                self.assertNotIn("temperature", head)
                self.assertNotIn(": ", head["description"], "a second colon breaks the frontmatter")
                if path.stem.startswith("lens-") or path.stem in ("eval", "researcher"):
                    self.assertFalse({"Edit", "Write", "Agent"} & set(re.split(r",\s*", head["tools"])), "a judge does not write")

    def test_the_budget_decides_the_tier(self):
        for plan, lead, taste in (("max", "opus", "opus"), ("pro", "sonnet", "opus")):
            dest = self.project("event", plan)
            self.everything(dest)
            self.assertIn(f"model: {lead}", (dest / ".claude/agents/lead.md").read_text())
            self.assertIn(f"model: {taste}", (dest / ".claude/agents/lens-taste.md").read_text())
            self.assertIn("model: sonnet", (dest / ".claude/agents/builder-core.md").read_text())

    def test_every_hook_in_the_settings_exists_and_runs_from_where_it_was_installed(self):
        dest = self.project()
        self.everything(dest)
        settings = json.loads((dest / ".claude/settings.json").read_text())
        commands = [hook["command"] for groups in settings["hooks"].values() for group in groups for hook in group["hooks"]]
        commands.append(settings["statusLine"]["command"])
        self.assertGreaterEqual(len(commands), 14)
        for command in commands:
            with self.subTest(command):
                script = Path(command.replace('python3 "$CLAUDE_PROJECT_DIR"', str(dest)))
                self.assertTrue(script.is_file(), command)
                done = subprocess.run([sys.executable, str(script)], input=json.dumps({"cwd": str(dest), "tool_name": "Bash",
                                      "tool_input": {"command": "ls"}}), capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
        blocked = subprocess.run([sys.executable, str(dest / ".claude/hooks/studio/guard_merge.py")], capture_output=True, text=True,
                                 input=json.dumps({"cwd": str(dest), "tool_name": "Bash", "tool_input": {"command": "gh pr merge 3"}}))
        self.assertEqual(blocked.returncode, 2)

    def test_the_team_document_carries_the_budget(self):
        for plan, cap, guard in (("max", "4", "80"), ("pro", "2", "60")):
            dest = self.project("event", plan)
            self.everything(dest)
            text = (dest / "docs/agent/TEAM.md").read_text()
            self.assertIn(f"Concurrency cap: {cap} (plan profile `{plan}`)", text)
            self.assertIn(f"Budget guard at {guard}%", text)
            self.assertTrue((dest / "docs/agent/handoff/core.md").is_file())

    def test_a_prototype_installs_its_lens_and_no_verifier_no_revert_check_and_no_ci(self):
        dest = self.project("prototype")
        self.everything(dest)
        self.assertTrue((dest / ".claude/agents/lens-validation-impact.md").is_file())
        installed = [p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file() and ".git/" not in p.as_posix()]
        for path in installed:
            self.assertNotRegex(path, r"verifier|revert|mutation|^\.github/", path)
        self.assertIn("--lens validation-impact", (dest / ".claude/agents/lens-validation-impact.md").read_text())

    def test_the_landing_script_is_pre_approved_only_where_the_policy_merges_on_its_own(self):
        for state, policy, expected in (("event", "", True), ("prototype", "", True), ("production", "", True), ("production", "ask", False)):
            dest = self.project(state)
            if policy:
                doc = studio.load(dest)
                studio.set_value(doc, "profile.merge_policy", policy)
                studio.save(dest, doc)
            self.install(dest, REVIEW)
            settings = json.loads((dest / ".claude/settings.json").read_text())
            allow = settings["permissions"]["allow"]
            self.assertEqual("Bash(scripts/studio/land.py auto:*)" in allow, expected, (state, policy))
            self.assertNotIn("Bash(scripts/studio/land.py approved:*)", allow, "a person's approval is never pre-approved")
            ask = settings["permissions"].get("ask", [])
            for rule in ("Bash(scripts/studio/land.py approved:*)", "Bash(python3 scripts/studio/land.py approved:*)"):
                self.assertIn(rule, ask, state)
                self.assertNotIn(rule, allow, state)
            self.assertFalse(any("land.py:*" in rule or rule.endswith("land.py *)") for rule in allow))

    def test_trunk_mode_pre_approves_landing_a_slice_and_the_checkpoint_and_pr_mode_does_not(self):
        for state, expected in (("event", True), ("prototype", True), ("production", False)):
            dest = self.project(state)
            self.install(dest, REVIEW)
            allow = json.loads((dest / ".claude/settings.json").read_text())["permissions"]["allow"]
            for rule in ("Bash(scripts/studio/land.py commit:*)", "Bash(python3 scripts/studio/land.py checkpoint)"):
                self.assertEqual(rule in allow, expected, (state, rule))

    def test_promote_prompts_in_trunk_mode_where_it_moves_the_default_branch_and_is_allowed_in_pr_mode(self):
        # In trunk mode promote fast-forwards the default branch: its prompt is the person's approval (CV-7).
        for state, trunk in (("event", True), ("prototype", True), ("production", False)):
            dest = self.project(state)
            self.install(dest, REVIEW)
            permissions = json.loads((dest / ".claude/settings.json").read_text())["permissions"]
            for rule in ("Bash(scripts/studio/land.py promote)", "Bash(python3 scripts/studio/land.py promote)"):
                with self.subTest(state=state, rule=rule):
                    self.assertEqual(rule in permissions.get("ask", []), trunk)
                    self.assertEqual(rule in permissions["allow"], not trunk)

    def test_modules_build_on_each_other_in_order(self):
        dest = self.project()
        code, text = self.install(dest, TEAM)
        self.assertEqual(code, 2)
        self.assertIn("builds on review-loop", text)
        self.everything(dest)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            self.assertEqual(scaffold.uninstall(dest, "review-loop"), 2)
            for name in ("lane", "team", "budget", "review-loop"):
                self.assertEqual(scaffold.uninstall(dest, name), 0, name)
        self.assertFalse((dest / ".claude").exists(), "an uninstall leaves nothing of ours behind")
        self.assertFalse((dest / "scripts/studio/land.py").exists())

    def test_a_status_line_the_project_already_has_is_kept(self):
        dest = self.project()
        (dest / ".claude").mkdir()
        (dest / ".claude/settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "mine"}}))
        self.install(dest, REVIEW)
        code, text = self.install(dest, BUDGET)
        self.assertEqual(code, 0, text)
        self.assertIn("kept (the project already sets it): statusLine", text)
        self.assertEqual(json.loads((dest / ".claude/settings.json").read_text())["statusLine"]["command"], "mine")

    def test_agent_teams_follow_the_plan_profile(self):
        dest = self.project("event", "max")
        self.install(dest, REVIEW)
        self.install(dest, TEAM)
        self.assertEqual(self.install(dest, FLAG)[0], 0)
        self.assertEqual(json.loads((dest / ".claude/settings.json").read_text())["env"], {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1"})
        dest = self.project("event", "pro")
        self.install(dest, REVIEW)
        self.install(dest, TEAM)
        code, text = self.install(dest, FLAG)
        self.assertEqual(code, 2)
        self.assertIn("outside this plan profile", text)

    def test_guardrails_come_with_the_production_state(self):
        dest = self.project("event")
        code, text = self.install(dest, GUARDRAILS)
        self.assertEqual(code, 2)
        self.assertIn("guardrails are off in this state", text)
        dest = self.project("production")
        code, text = self.install(dest, GUARDRAILS)
        self.assertEqual(code, 0, text)
        self.assertEqual((dest / ".swiftlint.yml").read_text(), (GUARDRAILS / "swiftlint.standard.yml").read_text())
        self.assertTrue((dest / "scripts/check.sh").stat().st_mode & 0o111)
        self.assertTrue((dest / "docs/agent/ANTI-SLOP.md").is_file())

    def test_a_lane_pre_approves_its_own_test_command_whatever_it_contains(self):
        dest = self.project()
        self.install(dest, REVIEW)
        self.install(dest, TEAM)
        command = 'swift test --filter "Core\\Scoring"'
        code, text = self.install(dest, LANE, {**LANE_VALUES, "LANE_TEST_CMD": command})
        self.assertEqual(code, 0, text)
        allow = json.loads((dest / ".claude/settings.json").read_text())["permissions"]["allow"]
        self.assertIn(f"Bash({command})", allow)

    def test_a_protected_path_stops_the_install_cleanly_and_a_second_run_continues(self):
        dest = self.project()
        (dest / ".claude").mkdir()
        (dest / ".claude").chmod(0o500)
        self.addCleanup((dest / ".claude").chmod, 0o700)
        code, text = self.install(dest, REVIEW)
        self.assertEqual(code, 2)
        self.assertIn("cannot write .claude/hooks/studio/_common.py", text)
        self.assertIn("cannot write .claude/settings.json", text)
        self.assertIn("ask the builder to run this same command", text)
        self.assertNotIn("Traceback", text)
        self.assertTrue((dest / "scripts/studio/land.py").is_file(), "what the host allows is still written")
        self.assertFalse((dest / ".claude/settings.json").exists())
        (dest / ".claude").chmod(0o700)
        code, text = self.install(dest, REVIEW)
        self.assertEqual(code, 0, text)
        self.assertTrue((dest / ".claude/agents/fixer.md").is_file())
        self.assertTrue((dest / "scripts/studio/land.py").is_file())

    def test_a_lane_needs_its_three_values(self):
        dest = self.project()
        self.install(dest, REVIEW)
        self.install(dest, TEAM)
        code, text = self.install(dest, LANE, {"LANE": "core"})
        self.assertEqual(code, 2)
        self.assertIn("LANE_PATHS", text)
        self.assertFalse((dest / ".claude/agents/builder-core.md").exists())
        code, text = self.install(dest, LANE, {"LANE_PATHS": "x/**", "LANE_TEST_CMD": "true"})
        self.assertEqual(code, 2)
        self.assertIn("LANE", text)


if __name__ == "__main__":
    unittest.main()
