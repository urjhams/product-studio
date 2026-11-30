"""Tests for the scaffold engine: placeholders, the manifest, settings merge, uninstall."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import scaffold  # noqa: E402
import studio  # noqa: E402

GROUP = {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 .claude/hooks/studio/guard.py"}]}


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.dest, self.module = base / "project", base / "module"
        (self.dest / ".product-studio").mkdir(parents=True)
        self.module.mkdir()
        doc = studio.new_project("Demo", "mvp", "pro")
        studio.set_value(doc, "profile.gates.test_cmd", "swift test")
        (self.dest / ".product-studio/project.json").write_text(json.dumps(doc))
        (self.module / "agent.md").write_text("---\nname: builder\nmodel: {{MODEL:builder}}\neffort: {{EFFORT:builder}}\n---\nRun {{TEST_CMD}} in {{LANE}}.\n")
        (self.module / "guard.py").write_text("#!/usr/bin/env python3\n# {{NOT_A_PLACEHOLDER_HERE}}\n")
        (self.module / "module.json").write_text(json.dumps({
            "name": "demo",
            "files": [
                {"src": "agent.md", "dst": ".claude/agents/builder.md"},
                {"src": "guard.py", "dst": ".claude/hooks/studio/guard.py", "exec": True, "fill": False},
                {"src": "agent.md", "dst": "only-when-asking.md", "when": {"field": "profile.merge_policy", "in": ["ask"]}},
            ],
            "settings": [
                {"add": {"permissions": {"deny": ["Bash(gh pr merge:*)"]}, "hooks": {"PreToolUse": [GROUP]}}},
                {"when": {"field": "profile.merge_policy", "in": ["auto_on_gates", "stack_on_doubt", "trunk_gate"]},
                 "add": {"permissions": {"allow": ["Bash(scripts/studio/land.py:*)"]}}},
            ],
        }))

    def install(self, *extra: str, force: bool = False) -> int:
        values = dict(pair.split("=", 1) for pair in extra)
        return scaffold.install(self.dest, self.module, values, force=force)

    def test_placeholders_come_from_the_project_file_and_the_command_line(self):
        self.assertEqual(self.install("LANE=ui"), 0)
        text = (self.dest / ".claude/agents/builder.md").read_text()
        self.assertIn("model: sonnet", text)
        self.assertIn("effort: medium", text)
        self.assertIn("Run swift test in ui.", text)

    def test_an_unfilled_placeholder_writes_nothing(self):
        self.assertEqual(self.install(), 2)
        self.assertFalse((self.dest / ".claude").exists())

    def test_a_file_marked_no_fill_is_copied_as_is_and_made_executable(self):
        self.install("LANE=ui")
        guard = self.dest / ".claude/hooks/studio/guard.py"
        self.assertIn("{{NOT_A_PLACEHOLDER_HERE}}", guard.read_text())
        self.assertTrue(guard.stat().st_mode & 0o111)

    def test_conditions_follow_the_compiled_profile(self):
        self.install("LANE=ui")
        self.assertFalse((self.dest / "only-when-asking.md").exists())
        settings = json.loads((self.dest / ".claude/settings.json").read_text())
        self.assertEqual(settings["permissions"]["allow"], ["Bash(scripts/studio/land.py:*)"])
        self.assertEqual(settings["permissions"]["deny"], ["Bash(gh pr merge:*)"])

    def test_a_second_run_changes_nothing_and_an_edited_file_is_kept(self):
        self.install("LANE=ui")
        before = (self.dest / ".claude/settings.json").read_text()
        (self.dest / ".claude/agents/builder.md").write_text("mine now\n")
        self.assertEqual(self.install("LANE=ui"), 0)
        self.assertEqual((self.dest / ".claude/agents/builder.md").read_text(), "mine now\n")
        self.assertEqual((self.dest / ".claude/settings.json").read_text(), before)

    def test_settings_a_person_wrote_survive_install_and_uninstall(self):
        path = self.dest / ".claude/settings.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}, "model": "sonnet"}))
        self.install("LANE=ui")
        merged = json.loads(path.read_text())
        self.assertEqual(merged["permissions"]["allow"], ["Bash(ls:*)", "Bash(scripts/studio/land.py:*)"])
        self.assertEqual(scaffold.uninstall(self.dest, "demo"), 0)
        self.assertEqual(json.loads(path.read_text()), {"permissions": {"allow": ["Bash(ls:*)"]}, "model": "sonnet"})

    def test_uninstall_removes_unchanged_files_and_keeps_edited_ones(self):
        self.install("LANE=ui")
        (self.dest / ".claude/agents/builder.md").write_text("edited\n")
        scaffold.uninstall(self.dest, "demo")
        self.assertTrue((self.dest / ".claude/agents/builder.md").exists())
        self.assertFalse((self.dest / ".claude/hooks").exists())
        self.assertFalse((self.dest / ".claude/settings.json").exists())

    def test_a_settings_file_that_does_not_parse_is_never_overwritten(self):
        path = self.dest / ".claude/settings.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"model": "opus",}')
        self.assertEqual(self.install("LANE=ui"), 2)
        self.assertEqual(path.read_text(), '{"model": "opus",}')
        self.assertFalse((self.dest / ".claude/agents").exists())

    def test_a_placeholder_value_cannot_write_outside_the_project(self):
        spec = json.loads((self.module / "module.json").read_text())
        spec["files"].append({"src": "agent.md", "dst": "notes/{{LANE}}.md"})
        (self.module / "module.json").write_text(json.dumps(spec))
        self.assertEqual(self.install("LANE=../../escaped"), 2)
        self.assertFalse((self.dest.parent / "escaped.md").exists())
        self.assertFalse((self.dest / ".claude").exists())

    def test_a_value_with_a_line_break_is_refused_when_a_placeholder_uses_it(self):
        self.assertEqual(self.install("LANE=ui\nmodel: opus"), 2)
        self.assertFalse((self.dest / ".claude").exists())
        project = json.loads((self.dest / ".product-studio/project.json").read_text())
        project["capabilities"]["budget"]["roles"]["builder"]["model"] = "sonnet\ntools: Bash"
        (self.dest / ".product-studio/project.json").write_text(json.dumps(project))
        self.assertEqual(self.install("LANE=ui"), 2)
        self.assertFalse((self.dest / ".claude").exists())

    def test_a_value_with_a_line_break_that_no_placeholder_uses_does_not_matter(self):
        self.assertEqual(self.install("LANE=ui", "UNUSED=a\nb"), 0)

    def test_a_module_can_refuse_a_project_it_is_not_for(self):
        spec = json.loads((self.module / "module.json").read_text())
        spec["requires"] = {"field": "profile.guardrails", "in": ["standard", "strict"], "message": "guardrails are off in this state"}
        (self.module / "module.json").write_text(json.dumps(spec))
        self.assertEqual(self.install("LANE=ui"), 2)
        self.assertEqual(self.install("LANE=ui", force=True), 0)

    def test_a_dry_run_through_main_writes_nothing(self):
        before = sorted(p.relative_to(self.dest) for p in self.dest.rglob("*"))
        code = scaffold.main(["--dest", str(self.dest), "--module", str(self.module), "--set", "LANE=ui", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.relative_to(self.dest) for p in self.dest.rglob("*")), before)

    def test_a_settings_entry_two_modules_add_goes_with_the_second_uninstall(self):
        other = self.module.parent / "other"
        other.mkdir()
        (other / "module.json").write_text(json.dumps({
            "name": "other",
            "settings": [{"add": {"permissions": {"deny": ["Bash(gh pr merge:*)"]}, "hooks": {"PreToolUse": [GROUP]},
                                  "env": {"X": "1"}, "set": {"statusLine": {"type": "command"}}}}],
        }))
        self.install("LANE=ui")
        self.assertEqual(scaffold.install(self.dest, other, {}), 0)
        self.assertEqual(scaffold.uninstall(self.dest, "demo"), 0)
        settings = json.loads((self.dest / ".claude/settings.json").read_text())
        self.assertEqual(settings["permissions"], {"deny": ["Bash(gh pr merge:*)"]})
        self.assertEqual(settings["hooks"], {"PreToolUse": [GROUP]})
        self.assertEqual(scaffold.uninstall(self.dest, "other"), 0)
        self.assertFalse((self.dest / ".claude/settings.json").exists())

    def test_a_number_in_the_project_file_fills_without_an_error(self):
        path = self.dest / ".product-studio/project.json"
        doc = json.loads(path.read_text())
        doc["profile"]["merge"]["integration_branch"] = 2024
        doc["profile"]["gates"]["test_cmd"] = 7
        path.write_text(json.dumps(doc))
        (self.module / "agent.md").write_text("{{INTEGRATION_BRANCH}} {{TEST_CMD}} {{LANE}}\n")
        self.assertEqual(self.install("LANE=ui"), 0)
        self.assertEqual((self.dest / ".claude/agents/builder.md").read_text(), "2024 7 ui\n")


if __name__ == "__main__":
    unittest.main()
