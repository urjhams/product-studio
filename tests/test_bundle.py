"""The bundle passes its own checks, and the installer for other hosts puts five skills side by side."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install  # noqa: E402
SKILLS = ["graduate", "ideation-lab", "product-studio", "review-loop", "team-forge"]


def script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], capture_output=True, text=True)


class BundleTests(unittest.TestCase):
    def test_the_bundle_validates(self):
        done = script("validate_bundle.py", "--report")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("bundle ok: 5 skills", done.stdout)
        for name in SKILLS:
            self.assertIn(f"| {name} |", done.stdout)

    def test_every_trigger_case_has_a_grader_and_every_skill_has_sixteen(self):
        cases = sorted(path.name for path in (ROOT / "evals/triggers").iterdir() if path.is_dir())
        for name in SKILLS:
            self.assertEqual(len([case for case in cases if case.startswith(f"{name}-yes-")]), 8, name)
            self.assertEqual(len([case for case in cases if case.startswith(f"{name}-no-")]), 8, name)
        for case in cases:
            self.assertTrue((ROOT / "evals/triggers" / case / "prompt.md").is_file(), case)
            self.assertTrue(list((ROOT / "evals/triggers" / case / "graders").glob("*.md")), case)


class LedgerTests(unittest.TestCase):
    def test_the_readme_matrix_is_the_ledger(self):
        shown = script("validate_bundle.py", "--ledger").stdout.strip()
        readme = (ROOT / "README.md").read_text()
        found = re.search(r"<!-- ledger:start -->\n(.*?)\n<!-- ledger:end -->", readme, re.S)
        self.assertIsNotNone(found, "README.md has no ledger markers")
        self.assertEqual(found.group(1).strip(), shown, "regenerate the README matrix: python3 scripts/validate_bundle.py --ledger")

    def test_every_mechanism_has_an_answer_and_the_unanswered_are_listed(self):
        shown = script("validate_bundle.py", "--ledger").stdout
        self.assertEqual(script("validate_bundle.py").returncode, 0)
        self.assertRegex(shown, r"Seen here: \d+\. Seen elsewhere: \d+\. None observed: \d+\.")
        review = shown.split("to review for removal after 2026-12-07 (")[1]
        self.assertIn("- hook format.py (review-loop)", review)  # no evidence at all
        self.assertIn("- agent verifier.md (review-loop)", review)  # seen elsewhere only
        self.assertNotIn("- hook guard_secrets.py (review-loop)", review)  # seen here

    def test_an_answer_without_a_kind_of_evidence_fails(self):
        copy = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, copy, True)
        for part in ("skills", "commands", "scripts", "hooks", ".claude-plugin", ".codex-plugin"):
            shutil.copytree(ROOT / part, copy / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        path = copy / "skills/review-loop/templates/module.json"
        spec = json.loads(path.read_text())
        spec["settings"][0]["answers"] = "a refused merge; 2026-11; friction.md"
        path.write_text(json.dumps(spec))
        done = subprocess.run([sys.executable, str(copy / "scripts/validate_bundle.py")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("must start with 'seen here:' or 'seen elsewhere:'", done.stderr)


class ValidatorFailureTests(unittest.TestCase):
    """Break one thing in a copy of the parts the validator reads, and it must exit 1 naming the problem."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.copy = Path(self.tmp.name)
        for part in ("skills", "commands", "scripts", "hooks", ".claude-plugin", ".codex-plugin"):
            shutil.copytree(ROOT / part, self.copy / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    def validate(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py")], capture_output=True, text=True)

    def assert_fails(self, word: str) -> None:
        done = self.validate()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(word, done.stderr)

    def rewrite(self, relative: str, change) -> None:
        path = self.copy / relative
        path.write_text(change(path.read_text()))

    def agent(self) -> str:
        return sorted(path.relative_to(self.copy).as_posix() for path in (self.copy / "skills").glob("*/agents/*.md"))[0]

    def edit_json(self, relative: str, change) -> None:
        path = self.copy / relative
        spec = json.loads(path.read_text())
        change(spec)
        path.write_text(json.dumps(spec))

    def test_the_untouched_copy_passes(self):
        done = self.validate()
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_an_agent_with_a_temperature_fails(self):
        self.rewrite(self.agent(), lambda text: text.replace("\n---\n", "\ntemperature: 0.7\n---\n", 1))
        self.assert_fails("temperature is not a frontmatter field")

    def test_an_agent_without_an_effort_fails(self):
        self.rewrite(self.agent(), lambda text: re.sub(r"^effort: .*\n", "", text, flags=re.MULTILINE))
        self.assert_fails("no effort")

    def test_an_empty_frontmatter_value_is_reported_as_empty(self):
        self.rewrite(self.agent(), lambda text: re.sub(r"^model: .*$", "model: ", text, count=1, flags=re.MULTILINE))
        self.assert_fails("the value of model is empty")

    def test_a_description_with_a_colon_and_a_space_fails(self):
        self.rewrite("skills/graduate/SKILL.md", lambda text: text.replace("description: ", "description: Note: ", 1))
        self.assert_fails("would be read differently by a YAML parser")

    def test_a_command_without_a_description_fails(self):
        self.rewrite("commands/wait-what.md", lambda text: re.sub(r"^description: .*\n", "", text, flags=re.MULTILINE))
        self.assert_fails("a command needs a description line")

    def test_a_missing_wait_what_command_fails(self):
        (self.copy / "commands/wait-what.md").unlink()
        self.assert_fails("commands/wait-what.md is missing")

    def test_the_wait_what_command_uses_the_glossary_and_skips_a_missing_signal(self):
        text = (ROOT / "commands/wait-what.md").read_text()
        for needle in ("GLOSSARY.md", "Simplified Technical English", "signal wait-what --concept", "skip"):
            self.assertIn(needle, text)

    def test_a_named_reference_that_does_not_exist_fails(self):
        self.rewrite("skills/graduate/SKILL.md", lambda text: text + "\nSee `references/no-such-file.md`.\n")
        self.assert_fails("names references/no-such-file.md, which does not exist")

    def test_manifests_with_different_versions_fail(self):
        self.edit_json(".codex-plugin/plugin.json", lambda spec: spec.update(version="9.9.9"))
        self.assert_fails("the manifests disagree on the version")

    def test_a_module_that_lists_a_missing_file_fails(self):
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["files"].append({"src": "no-such-file.txt", "dst": "x.txt"}))
        self.assert_fails("lists no-such-file.txt, which does not exist")

    def test_a_hook_without_answers_fails(self):
        def drop(spec):
            entry = next(item for item in spec["files"] if item["src"] == "hooks/format.py")
            del entry["answers"]
        self.edit_json("skills/review-loop/templates/module.json", drop)
        self.assert_fails("the hook format.py has no answers")

    def test_an_empty_answers_on_a_settings_rule_fails(self):
        def blank(spec):
            spec["settings"][0]["answers"] = "  "
        self.edit_json("skills/review-loop/templates/module.json", blank)
        self.assert_fails("has no answers")

    def test_removing_a_mechanism_removes_its_ledger_row(self):
        before = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--ledger"], capture_output=True, text=True).stdout
        self.assertIn("hook format.py (review-loop)", before)
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["files"].remove(next(item for item in spec["files"] if item["src"] == "hooks/format.py")))
        after = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--ledger"], capture_output=True, text=True).stdout
        self.assertNotIn("format.py", after)
        self.assertNotEqual(before, after)

    def test_a_module_that_pre_approves_a_merge_fails(self):
        rule = "Bash(scripts/studio/land.py approved:*)"
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["settings"].append({"add": {"permissions": {"allow": [rule]}}}))
        self.assert_fails(f"allow rule {rule} would pre-approve a merge")

    # Context budget (spec 8.3): each ceiling fails the bundle's own gate.
    def test_the_budget_table_names_every_ceiling_and_the_approximation(self):
        done = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--budget"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        for needle in ("always loaded", "ideation-lab before work, prototype", "longest agent brief", "characters / 4, rounded up"):
            self.assertIn(needle, done.stdout)

    def test_an_always_loaded_sum_over_1500_tokens_fails(self):
        self.rewrite("skills/product-studio/scripts/studio.py", lambda text: text.replace('"## Product Studio",', '"## Product Studio" + " padding" * 200,', 1))
        self.assert_fails("always-loaded context is")

    def test_a_skill_over_500_lines_fails_and_over_200_warns(self):
        self.rewrite("skills/team-forge/SKILL.md", lambda text: text + "\n" * 300)
        done = self.validate()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("warning: skills/team-forge/SKILL.md has", done.stderr)
        self.rewrite("skills/team-forge/SKILL.md", lambda text: text + "\n" * 300)
        self.assert_fails("the hard limit is 500")

    def test_an_agent_brief_over_400_words_fails(self):
        self.rewrite(self.agent(), lambda text: text + "word " * 400)
        self.assert_fails("the ceiling is 400")

    def test_a_state_reference_that_pushes_a_skill_over_6000_tokens_fails_for_that_state_only(self):
        self.rewrite("skills/product-studio/references/prototype-state.md", lambda text: text + "word " * 2000)
        done = self.validate()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("ideation-lab loads", done.stderr)
        self.assertIn("in prototype", done.stderr)
        self.assertNotIn("in event", done.stderr)

    def test_an_event_or_prototype_reference_that_points_at_a_production_reference_fails(self):
        self.rewrite("skills/product-studio/references/event-state.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("must not load production machinery")

    def test_a_file_a_state_reference_names_cannot_point_at_production_either(self):
        self.rewrite("skills/product-studio/references/prototype-state.md", lambda text: text + "\nSee `house-rules.md`.\n")
        self.rewrite("skills/product-studio/references/house-rules.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("house-rules.md points at production-state.md")


class EvalRunnerTests(unittest.TestCase):
    def runner(self):
        spec = importlib.util.spec_from_file_location("eval_run", ROOT / "evals/run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_an_eval_that_writes_no_result_is_a_failure(self):
        runner = self.runner()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(runner, "RESULTS", Path(tmp)), \
                mock.patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = runner.plugin_eval("empty", ceiling=1)
        self.assertEqual(code, 1)
        self.assertIn("no result at", out.getvalue())

    def test_loop_is_in_the_usage_and_has_no_unreachable_parser(self):
        runner = self.runner()
        self.assertIn("run.py loop", runner.__doc__)
        self.assertNotIn('sub.add_parser("loop"', (ROOT / "evals/run.py").read_text())


class LocalGhTests(unittest.TestCase):
    def test_the_stand_in_never_talks_to_a_remote_that_is_not_a_local_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            for url in ("https://github.com/example/example.git", "git@github.com:example/example.git", "file:///nowhere", ""):
                subprocess.run(["git", "remote", "remove", "origin"], cwd=repo, capture_output=True)
                if url:
                    subprocess.run(["git", "remote", "add", "origin", url], cwd=repo, check=True)
                for action in ("create", "list", "view 1", "merge 1", "checkout 1"):
                    with self.subTest(url=url, action=action):
                        done = subprocess.run([sys.executable, str(ROOT / "evals/loop/gh"), "pr", *action.split()], cwd=repo, text=True,
                                              capture_output=True, env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})
                        self.assertEqual(done.returncode, 1)
                        self.assertIn("local dry runs only", done.stderr)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destination = Path(self.tmp.name) / "skills"

    def install(self, *args: str) -> subprocess.CompletedProcess[str]:
        return script("install.py", "--target", "project", "--destination", str(self.destination), *args)

    def test_a_dry_run_writes_nothing(self):
        done = self.install("--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(self.destination.exists())

    def test_five_skills_land_side_by_side_and_reach_each_other(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(sorted(path.name for path in self.destination.iterdir()), SKILLS)
        self.assertTrue((self.destination / "ideation-lab/../product-studio/scripts/studio.py").is_file())
        self.assertTrue((self.destination / "team-forge/../review-loop/templates/module.json").is_file())
        self.assertFalse(list(self.destination.rglob("__pycache__")))

    def test_nothing_is_overwritten_and_an_uninstall_removes_only_its_own(self):
        self.destination.mkdir(parents=True)
        (self.destination / "graduate").mkdir()
        (self.destination / "graduate/SKILL.md").write_text("someone else's skill\n")
        refused = self.install()
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(sorted(path.name for path in self.destination.iterdir()), ["graduate"])
        self.install("--uninstall")
        self.assertEqual((self.destination / "graduate/SKILL.md").read_text(), "someone else's skill\n")

    def test_a_failure_in_the_middle_leaves_nothing_behind(self):
        real, calls = shutil.copytree, []

        def fail_on_the_third(*args, **kwargs):
            calls.append(args[0])
            if len(calls) == 3:
                raise OSError("disk full")
            return real(*args, **kwargs)

        out = io.StringIO()
        with mock.patch.object(install.shutil, "copytree", fail_on_the_third), contextlib.redirect_stdout(out):
            code = install.main(["--target", "project", "--destination", str(self.destination)])
        self.assertEqual(code, 2)
        self.assertIn("disk full", out.getvalue())
        self.assertEqual(list(self.destination.iterdir()), [])
        self.assertEqual(self.install().returncode, 0, "a second run is not blocked by the failed one")

    def test_a_copy_is_removed_again(self):
        self.install()
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_a_linked_install_points_at_this_checkout(self):
        self.assertEqual(self.install("--symlink").returncode, 0)
        self.assertTrue((self.destination / "review-loop").is_symlink())
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(list(self.destination.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
