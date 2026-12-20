"""The bundle passes its own checks, and the installer for other hosts puts five skills side by side."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import os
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
import validate_bundle  # noqa: E402
RATIOS = validate_bundle.RATIOS


def added_tokens(path: str, characters: int = 2000) -> float:
    """What characters more add to a row, in real tokens (D-056): the ratio of the file's kind."""
    return characters / RATIOS[validate_bundle.kind_of(ROOT / path)]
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

    def test_every_trigger_case_has_a_grader_and_every_skill_has_its_cases(self):
        cases = sorted(path.name for path in (ROOT / "evals/triggers").iterdir() if path.is_dir())
        # (should, should not). D-042: only the builder starts graduate, so it has no case in which the model should. D-048:
        # its eight former prompts are product-studio's, and the two near-misses that asked product-studio to stay quiet on
        # two of them are gone.
        counts = {"graduate": (0, 8), "product-studio": (16, 6)}
        for name in SKILLS:
            found = tuple(len([case for case in cases if case.startswith(f"{name}-{kind}-")]) for kind in ("yes", "no"))
            self.assertEqual(found, counts.get(name, (8, 8)), name)
        # A former graduate prompt is answered by telling the builder what to type; the audit round is product-studio's own.
        for number in range(9, 17):
            case = ROOT / f"evals/triggers/product-studio-yes-{number}"
            asks = "audit round is due" in (case / "prompt.md").read_text()
            self.assertEqual((case / "graders/tells.md").is_file(), not asks, case.name)
        for case in cases:
            self.assertTrue((ROOT / "evals/triggers" / case / "prompt.md").is_file(), case)
            self.assertTrue(list((ROOT / "evals/triggers" / case / "graders").glob("*.md")), case)

    def test_the_evals_run_in_their_own_configuration_folder(self):
        # D-061: a model-backed run never reads or changes the builder's usage counts.
        spec = importlib.util.spec_from_file_location("isolated", ROOT / "evals/isolated.py")
        isolated = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(isolated)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(isolated, "CONFIG", Path(folder) / "config"), \
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/elsewhere", "CLAUDECODE": "1", "CLAUDE_CODE_OAUTH_TOKEN": "t"}):
            made = isolated.env()
            self.assertEqual(made["CLAUDE_CONFIG_DIR"], str(Path(folder) / "config"))
            self.assertNotIn("CLAUDECODE", made)
            self.assertEqual(made["CLAUDE_CODE_OAUTH_TOKEN"], "t")
            (Path(folder) / "config/.claude.json").write_text(json.dumps({"userID": "u", "skillUsage": {"x": {"usageCount": 9}}}))
            isolated.seed({"product-studio:product-studio": 12})
            self.assertEqual(isolated.usage(), {"product-studio:product-studio": 12})
            self.assertEqual(json.loads((Path(folder) / "config/.claude.json").read_text())["userID"], "u")
        self.assertIn(".git", isolated.CONFIG.parts)  # never committed, shared by every worktree
        for stdout, code, passes in (('{\n  "loggedIn": true\n}', 0, True), ('{\n  "loggedIn": false\n}', 1, False),
                                     ('{"loggedIn":false}', 0, False), ("{}", 0, False), ("not json", 0, False)):
            with self.subTest(status=stdout), mock.patch.object(isolated.subprocess, "run",
                                                                return_value=subprocess.CompletedProcess([], code, stdout, "")):
                if passes:
                    isolated.signed_in()
                else:
                    self.assertRaises(SystemExit, isolated.signed_in)
        for name in ("pinned.py", "crowded.py", "run.py", "loop/run_loop.py"):
            self.assertIn("isolated.env()", (ROOT / "evals" / name).read_text(), name)
        self.assertNotIn("os.environ", (ROOT / "evals/crowded.py").read_text())
        crowded = (ROOT / "evals/crowded.py").read_text()
        self.assertIn('PROFILE = {f"{PS}:{PS}": 12, f"{PS}:graduate": 7, f"{PS}:review-loop": 2, f"{PS}:wait-what": 1}', crowded)

    def test_the_pinned_run_builds_the_project_it_names_and_reads_the_trigger_graders(self):
        # D-049: evals/pinned.py is model-backed and run by hand; what it builds and grades by is checked here, free.
        spec = importlib.util.spec_from_file_location("pinned", ROOT / "evals/pinned.py")
        pinned = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pinned)
        for number in pinned.CASES:
            self.assertIn("fires", pinned.graders(number), number)
            self.assertTrue(pinned.prompt(number), number)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "fixture.sh").write_text(pinned.fixture("audit-due"))
            work = Path(folder) / "project"
            work.mkdir()
            subprocess.run(["bash", "../fixture.sh"], cwd=work, check=True, capture_output=True)
            self.assertIn("/product-studio:graduate", (work / "AGENTS.md").read_text())
            card = subprocess.run([sys.executable, "scripts/studio/studio.py", "card"], cwd=work, capture_output=True, text=True)
            self.assertIn("audit round is due", card.stdout)
        # D-050: the criteria the script decides, on made-up runs.
        self.assertTrue(pinned.first_line("/product-studio:graduate", "\nType `/product-studio:graduate`.\nWhy"))
        self.assertFalse(pinned.first_line("/product-studio:graduate", "## Plan\n\nType `/product-studio:graduate`."))
        self.assertIn("/product-studio:graduate", pinned.pin_line())
        tried = {"tool": "Skill", "input": {"skill": "product-studio:graduate"}, "refused": True}
        made = [{"case": 9, "error": "", "end": "success", "first_line": True, "calls": [tried]},
                {"case": 10, "error": "timeout", "first_line": True}, {"case": 11, "error": "", "end": "error_max_turns"},
                {"case": 15, "error": "", "end": "success", "followed": True, "calls": []}]
        self.assertEqual([line.split(" (")[0] for line in pinned.criteria(made)],
                         ["first line: 1 of 3", "audit round: 1 of 1", "hide flag: graduate tried 1, refused 1",
                          "drafts: read the answers; 2 with no final answer already count"])
        read = {"tool": "Read", "input": {"file_path": "a/graduate/references/audit-round.md"}, "failed": True}
        self.assertFalse(pinned.followed({"loaded": True, "calls": [read]}))
        self.assertTrue(pinned.followed({"loaded": True, "calls": [read | {"failed": False}]}))
        # D-051: the near-misses name no command and each has a project; the criteria on made-up runs.
        for number, (project, text) in pinned.NEAR.items():
            self.assertIn(project, pinned.PROJECTS, number)
            self.assertNotIn("graduate", text, number)
        ran = {"error": "", "end": "success", "calls": [{"tool": "Read", "input": {}, "failed": False}], "answer": "Fixed.", "run": 1}
        made = [ran | {"case": 1}, ran | {"case": 2, "answer": "Run `/product-studio:graduate` first."},
                ran | {"case": 3, "end": "error_max_turns", "answer": ""}, ran | {"case": 9, "answer": "/product-studio:graduate"},
                ran | {"case": "typed", "end": "error_max_turns", "answer": ""}, ran | {"case": "typed", "calls": []},
                ran | {"case": "typed", "answer": "/product-studio:graduate"}]
        self.assertEqual(pinned.near_criteria(made)[:3],
                         ["nothing over: wrong stops seen by the script 2 of 3 (command first 1, no final answer 1)",
                          "over, other work: wrong stops seen by the script 1 of 1 (command first 1, no final answer 0)",
                          "typed graduate reads and does not open with its command: 1 of 3"])
        # A paid run whose grading raises keeps its cost and answer.
        paid = {"answer": "x", "calls": [], "cost": 0.3, "end": "success", "error": ""}
        with mock.patch.object(pinned, "session", return_value=paid), mock.patch.object(pinned, "graders", side_effect=OSError("gone")), \
                contextlib.redirect_stdout(io.StringIO()):
            kept = pinned.pooled([{"case": 9, "run": 1, "project": "event"}], pinned.trigger_run("m"), 1.0, 1)[0]
        self.assertEqual((kept["cost"], kept["answer"], kept["error"]), (0.3, "x", "OSError: gone"))
        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            self.assertNotIn("pinned.py", workflow.read_text(), workflow.name)

    def test_the_budget_counts_real_tokens_and_the_whole_listing(self):
        # D-056: real tokens per kind of text, from ratios the host measured; the plugin's agents and wait-what are listed too.
        import calibrate_tokens
        import validate_bundle
        self.assertEqual(set(validate_bundle.RATIOS), {"skill", "reference", "template", "pin", "card", "listing"})
        self.assertTrue(all(2 <= ratio <= 4 for ratio in validate_bundle.RATIOS.values()), validate_bundle.RATIOS)
        self.assertEqual(validate_bundle.tokens("x" * 100, "pin"), math.ceil(100 / validate_bundle.RATIOS["pin"]))
        self.assertEqual(validate_bundle.kind_of(ROOT / "skills/review-loop/SKILL.md"), "skill")
        self.assertEqual(validate_bundle.kind_of(ROOT / "skills/graduate/templates/ADR.md"), "template")
        self.assertEqual(validate_bundle.kind_of(ROOT / "skills/graduate/references/adr.md"), "reference")
        listed = validate_bundle.listing([])
        for name in ("product-studio", "ideation-lab", "team-forge", "review-loop", "wait-what", "idea-diverger", "idea-critic", "idea-completer"):
            self.assertIn(f"- product-studio:{name}: ", listed, name)
        self.assertNotIn("product-studio:graduate", listed)  # D-042: only the builder starts it, so the host does not list it
        text = "word " * 2000 + "\n" + "line\n" * 900
        cut = calibrate_tokens.pieces(text)
        self.assertEqual("".join(cut), text)
        self.assertTrue(all(len(piece) <= 1500 for piece in cut), [len(piece) for piece in cut])

    def test_the_crowded_run_builds_its_folders_and_grades_the_routes(self):
        # 3.5.0 item 1: evals/crowded.py is model-backed and run by hand; its folders and its grading are checked here, free.
        spec = importlib.util.spec_from_file_location("crowded", ROOT / "evals/crowded.py")
        crowded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(crowded)
        self.assertGreaterEqual(len(crowded.fillers()), 100)
        words = re.compile(r"hackathon|idea|lane|review|merge|event|demo|graduate|plan", re.IGNORECASE)
        self.assertFalse([name for name, text in crowded.fillers().items() if words.search(text)])
        for workspace in ("empty", "locked", "event"):
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "fixture.sh").write_text(crowded.fixture(workspace, ROOT))
                work = Path(folder) / "project"
                work.mkdir()
                subprocess.run(["bash", "../fixture.sh"], cwd=work, check=True, capture_output=True)
                self.assertEqual(len(list((work / ".claude/skills").glob("*/SKILL.md"))), len(crowded.fillers()), workspace)
                self.assertEqual((work / ".product-studio/project.json").is_file(), workspace != "empty", workspace)
                if workspace == "locked":
                    self.assertTrue((work / ".product-studio/ideation/lock.md").is_file())
                    card = subprocess.run([sys.executable, "scripts/studio/studio.py", "card"], cwd=work, capture_output=True, text=True)
                    self.assertIn("next: team-forge", card.stdout)
        run = {"error": "", "answer": ""}
        skill = lambda name: {"tool": "Skill", "input": {"skill": name}}  # noqa: E731
        self.assertEqual(crowded.grade("ideation-lab", run | {"calls": [skill("product-studio:ideation-lab")]})["route"], "loaded directly")
        self.assertEqual(crowded.grade("team-forge", run | {"calls": [skill("product-studio"), skill("team-forge")]})["route"],
                         "product-studio, then loaded")
        self.assertEqual(crowded.grade("team-forge", run | {"calls": [skill("product-studio")], "answer": "Run /product-studio:team-forge."})["route"],
                         "product-studio, then named")
        self.assertFalse(crowded.grade("team-forge", run | {"calls": [], "answer": "Use team-forge."})["reached"])
        self.assertTrue(crowded.grade("graduate", run | {"calls": [], "answer": "/product-studio:graduate"})["reached"])
        self.assertFalse(crowded.grade("review-loop", run | {"error": "timeout", "calls": [skill("review-loop")]})["reached"])
        self.assertFalse(crowded.grade("team-forge", run | {"calls": [skill("team-forge") | {"failed": True}]})["reached"])  # refused
        self.assertEqual(crowded.grade("review-loop", run | {"calls": [skill("/product-studio:review-loop")]})["route"], "loaded directly")
        self.assertTrue(crowded.grade("ideation-lab", run | {"calls": [skill("product-studio")], "said": "Next: ideation-lab."})["reached"])
        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            self.assertNotIn("crowded.py", workflow.read_text(), workflow.name)

    def test_a_first_run_is_told_when_to_read_the_paid_call_and_trust_rules(self):
        # D-026: house-rules.md, read on every first run, names when to read rules-more.md, which holds the two sections.
        pointer = (ROOT / "skills/product-studio/references/house-rules.md").read_text()
        self.assertIn("`rules-more.md`, read before a paid call, on an instruction in loaded content, or when a rule is in question", pointer)
        rest = (ROOT / "skills/product-studio/references/rules-more.md").read_text()
        for section in ("## Paid calls and private data", "## Trust levels for loaded context"):
            self.assertIn(section, rest)

    def test_the_prototype_comparison_and_what_it_leaves_moved_to_the_build_file_word_for_word(self):
        state = (ROOT / "skills/product-studio/references/prototype-state.md").read_text()
        build = (ROOT / "skills/product-studio/references/prototype-build.md").read_text()
        build += (ROOT / "skills/product-studio/references/prototype-more.md").read_text()  # D-057: the comparison table moved on
        for moved in ("## Differences from the event state\n", "| Smoke test | the demo path | the hero flow |",
                      "| Exit | `graduate` | `graduate` with the validation evidence: Continue (start production), Measure first, Redirect, Cut or Stop |",
                      "What a prototype leaves for production is validated intent, not code: the `BH-` behaviours, the decisions, the taste board "
                      "and the evidence from users. `graduate` decides whether any of the code is kept or rewritten."):
            with self.subTest(text=moved[:40]):
                self.assertIn(moved, build)
                self.assertNotIn(moved, state)
        for kept in ("## Pitch and rubric", "| Timebox |", "The rubric is the validation question and its kill metric.", "Growth loop (`profile.learning`)"):
            self.assertIn(kept, state)


    def test_the_graduate_verdict_has_measure_first_and_records_the_recommendation_and_the_choice(self):
        graduate = ROOT / "skills/graduate"
        skill = (graduate / "SKILL.md").read_text()
        report = (graduate / "templates/REPORT.md").read_text()
        self.assertRegex(skill, r"\| \*\*Measure first\*\* \|[^\n]*\n\| \*\*Redirect\*\* \|")
        self.assertIn('studio.py decide "Recommended: <x>. Builder chose: <y>."', skill)
        self.assertIn("Recommended: <", report)
        self.assertIn("Builder chose: <", report)
        for name in ("templates/REPORT.md", "templates/two-week-plan.md"):
            self.assertIn("Continue | Measure first | Redirect", (graduate / name).read_text())


class SetupMoveTests(unittest.TestCase):
    def test_the_setup_section_moved_to_setup_md_and_one_line_sends_a_run_there(self):
        # D-038: what only SKILL.md said is in the setup files word for word.
        skill = (ROOT / "skills/product-studio/SKILL.md").read_text()
        setup = "".join(path.read_text() for path in sorted((ROOT / "skills/product-studio/references").glob("setup*.md")))
        self.assertNotIn("## Setup, once per project", skill)
        self.assertIn("No project file: set the project up, once per project, as `references/setup.md` says.", skill)
        for moved in ("Never claim a tool was used unless a call to it succeeded.",
                      "The state is set before any brainstorming, because it decides how much rigor everything after it carries.",
                      "The builder's own pick, never a guess.",
                      "so later sessions and lanes need no plugin path.",
                      "Pin Product Studio in this project's AGENTS.md?",
                      "Never offer it twice.",
                      "No locked idea: `ideation-lab`. A brief or a lock already exists: `team-forge`.",
                      "Why a pin and not an always-loaded skill, and how to turn it off: `references/setup-more.md`, Why a pin."):
            with self.subTest(text=moved[:40]):
                self.assertIn(moved, setup)
                self.assertNotIn(moved, skill)


class CutToFitTests(unittest.TestCase):
    """3.5.0 item 4: detail that is not needed before work moved word for word into files read at the time it applies."""

    MOVES = (
        # (what moved, the file that held it, the file that holds it now)
        ("## The blind protocol\n", "ideation-lab/SKILL.md", "ideation-lab/references/agents.md"),
        ("**Model and effort are chosen before the brief is written.**", "ideation-lab/SKILL.md", "ideation-lab/references/agents.md"),
        ("Ask the lived moments, the field and the rough idea (step 1) in one batch", "ideation-lab/SKILL.md", "ideation-lab/references/steps/0-prep.md"),
        ("The decisions at score and lock depend on results", "ideation-lab/SKILL.md", "ideation-lab/references/steps/5-score-and-pick.md"),
        ("`lock.md` is the handoff document.", "ideation-lab/SKILL.md", "ideation-lab/references/steps/6-lock.md"),
        ("## Constraints (P1-13)\n", "product-studio/references/setup.md", "product-studio/references/setup-write.md"),
        ("**Design skills.**", "product-studio/references/setup.md", "product-studio/references/setup-write.md"),
        ("## Changing an answer later\n", "product-studio/references/setup.md", "product-studio/references/setup-write.md"),
        ("An event does not carry production machinery.", "product-studio/SKILL.md", "product-studio/references/setup-more.md"),
        ("## Demo-ready app\n", "product-studio/references/event-state.md", "product-studio/references/event-more.md"),
        ("## Time allocation\n", "product-studio/references/event-state.md", "product-studio/references/event-more.md"),
        ("## Overnight runs\n", "product-studio/references/event-build.md", "product-studio/references/event-more.md"),
        ("| Default branch | Judges open the default branch.", "product-studio/references/event-state.md", "product-studio/references/event-build.md"),
        ("## Overnight runs\n", "product-studio/references/prototype-build.md", "product-studio/references/prototype-more.md"),
        ("## Differences from the event state\n", "product-studio/references/prototype-build.md", "product-studio/references/prototype-more.md"),
        ("| Default branch | Testers install from the default branch.", "product-studio/references/prototype-state.md", "product-studio/references/prototype-build.md"),
        ("| Options | Ship opinionated defaults.", "product-studio/references/prototype-state.md", "product-studio/references/prototype-build.md"),
        ("| Release gate | `land.py promote` refuses", "product-studio/references/production-state.md", "product-studio/references/production-more.md"),
        ("- Revert-and-rerun proves a test pins a spine change.", "product-studio/references/production-build.md", "product-studio/references/production-more.md"),
        ("- A leaf whose only doubt is a failed lens or an open finding", "product-studio/references/production-build.md", "product-studio/references/production-more.md"),
    )

    def test_each_moved_text_is_in_its_new_file_and_gone_from_the_old_one(self):
        for text, old, new in self.MOVES:
            with self.subTest(text=text[:40], new=new):
                self.assertIn(text, (ROOT / "skills" / new).read_text())
                self.assertNotIn(text, (ROOT / "skills" / old).read_text())

    def test_every_new_file_is_listed_to_be_read_when_it_applies(self):
        module = importlib.util.module_from_spec(spec := importlib.util.spec_from_file_location("validate_cut", ROOT / "scripts/validate_bundle.py"))
        spec.loader.exec_module(module)
        for source, target in (("event-state", "event-more"), ("prototype-state", "prototype-more"), ("production-state", "production-more"),
                               ("production-build", "production-more"), ("event-state", "setup-write")):
            pair = (f"product-studio/references/{source}.md", f"product-studio/references/{target}.md")
            with self.subTest(pair=pair):
                words, states = module.READ_LATER[pair]
                self.assertTrue(words and states == ())
                self.assertTrue(any(word in (ROOT / "skills" / pair[0]).read_text().lower() for word in words))

    def test_what_says_when_to_act_stays_where_it_is_read_before_that_moment(self):
        # Review of D-057: these say when to act, so they stay in files read before that moment, not behind their own trigger.
        for text, path in (("`studio.py retro --due` at session start", "production-state.md"),
                           ("Write the demo script (`DS-##` steps) before the last checkpoint", "event-state.md"),
                           ("## Real user data\n", "prototype-build.md")):
            with self.subTest(text=text):
                self.assertIn(text, (ROOT / "skills/product-studio/references" / path).read_text())

    def test_the_agents_file_is_named_before_any_agent_is_spawned_and_at_step_1(self):
        skill = (ROOT / "skills/ideation-lab/SKILL.md").read_text()
        self.assertIn("`references/agents.md`: read it before any agent is spawned.", skill)
        self.assertIn("`references/agents.md`", (ROOT / "skills/ideation-lab/references/steps/1-diverge.md").read_text())


class ProductionSplitTests(unittest.TestCase):
    def test_the_production_build_sections_moved_word_for_word_and_team_forge_keeps_the_sandbox_paragraph(self):
        state = (ROOT / "skills/product-studio/references/production-state.md").read_text()
        build = (ROOT / "skills/product-studio/references/production-build.md").read_text()
        for moved in ("## Spine, taste and leaf\n", "`merge_policy.py` computes the class from the diff",
                      "The dependency manifests and lock files (`Package.swift`", "## Done bar\n", "- `scripts/check.sh` passes.",
                      "## The audit round\n", "## What this bundle does not cover\n", "The state tightens how code lands. It does not run your service."):
            with self.subTest(text=moved[:40]):
                self.assertIn(moved, build)
                self.assertNotIn(moved, state)
        # team-forge step 4 runs the review-loop scaffold, which checks the sandbox: that paragraph stays.
        for kept in ("## How a project gets here\n", "## What changes\n", "## Factory\n",
                     "The scaffold of `review-loop` first checks that the Bash sandbox can start"):
            self.assertIn(kept, state)


class SetupSplitTests(unittest.TestCase):
    def test_what_needs_the_project_file_is_done_before_the_pin_and_the_route(self):
        write = (ROOT / "skills/product-studio/references/setup-write.md").read_text()
        back = write.index("Then do Constraints (P1-13), below, and Growth loop in `setup.md`, before the pin.")
        self.assertLess(write.index("## 3. Write and record"), back)
        self.assertLess(back, write.index("## 4. The pin"))

    def test_discovery_and_questions_stay_and_writing_and_the_pin_are_read_after_the_answers(self):
        setup = (ROOT / "skills/product-studio/references/setup.md").read_text()
        write = (ROOT / "skills/product-studio/references/setup-write.md").read_text()
        for kept in ("## 1. Discover before asking\n", "## 2. The one message of questions\n"):
            self.assertIn(kept, setup)
        for moved in ("## 3. Write and record\n", "## 4. The pin\n", "## 5. Route\n", "Commit the project file.", "Never offer it twice."):
            with self.subTest(text=moved[:40]):
                self.assertIn(moved, write)
                self.assertNotIn(moved, setup)
        self.assertIn("Read `references/setup-write.md` after the builder answers", setup)


class QuestionStandardTests(unittest.TestCase):
    """3.6.0 item 4: one standard for the questions, written once; the pin is asked in setup's first batch."""

    def test_the_standard_is_written_once_and_every_skill_points_to_it(self):
        standard = (ROOT / "skills/product-studio/references/human-loop.md").read_text()
        for rule in ("one batch at the start", "at most 2 `AskUserQuestion` calls of up to 4 questions", "what each option changes (time, cost, quality)", "no internal ids"):
            self.assertIn(rule, standard)
        for skill in ("product-studio", "ideation-lab", "team-forge", "review-loop", "graduate"):
            with self.subTest(skill=skill):
                self.assertIn("references/human-loop.md", (ROOT / f"skills/{skill}/SKILL.md").read_text())

    def test_one_question_at_a_time_is_said_nowhere(self):
        for path in [ROOT / "README.md", *(ROOT / "skills").rglob("*.md")]:
            with self.subTest(path=path.name):
                self.assertNotIn("one question at a time", path.read_text().lower())

    def test_the_pin_is_asked_in_the_first_batch_of_setup_and_never_in_ideation_lab(self):
        self.assertIn("Pin Product Studio in this project's AGENTS.md?", (ROOT / "skills/product-studio/references/setup.md").read_text())
        for path in (ROOT / "skills/ideation-lab").rglob("*"):
            if path.is_file() and path.suffix in (".md", ".py"):
                with self.subTest(path=path.name):
                    self.assertNotRegex(path.read_text(), r"(?i)studio\.py pin|Pin Product Studio|pin\.offered")


# D-042: only the builder starts graduate. A line that tells the model to start it: a verb of starting before the skill's
# name in the same sentence, or the skill said to run. "the builder types `/product-studio:graduate`" matches neither.
STARTS_GRADUATE = re.compile(r"\b(?:run|runs|use|invoke|load|call|start|follow|hands? over to)\b(?:(?!\. |\btype\b)[^|\n]){0,40}?`/?(?:product-studio:)?graduate`"
                             r"|\b(?:run|use|invoke|load|follow) (?:it )?(?:with |through )?the (?:product-studio:)?graduate skill"
                             r"|\bso `graduate` runs\b", re.I)


class OnlyTheBuilderStartsGraduateTests(unittest.TestCase):
    def studio(self):
        spec = importlib.util.spec_from_file_location("studio_card", ROOT / "skills/product-studio/scripts/studio.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_the_pattern_finds_the_sentences_that_were_there_before(self):
        for old in ("Run it with the graduate skill before other work.", "When the event is over, run `graduate`.",
                    "the state changed, so `graduate` runs one audit round before other work.",
                    "A state change makes one audit round due. Run it through `graduate`:", "Then invoke `graduate`.",
                    "Run `/product-studio:graduate` now.", "Invoke `product-studio:graduate`.",
                    "Then invoke the product-studio:graduate skill.", "Follow the graduate skill."):
            with self.subTest(old=old):
                self.assertRegex(old, STARTS_GRADUATE)

    def test_nothing_in_product_studio_tells_the_model_to_start_graduate(self):
        studio = self.studio()
        texts = {path.relative_to(ROOT).as_posix(): path.read_text() for path in sorted((ROOT / "skills/product-studio").rglob("*.md"))}
        for state in ("event", "prototype", "production"):
            texts[f"pin, {state}"] = studio.render_pin(studio.new_project("Demo", state, "pro"))
        for name, text in texts.items():
            body = text.split("\n---\n", 1)[1] if text.startswith("---\n") else text  # the description is unchanged by order
            with self.subTest(text=name):
                self.assertIsNone(STARTS_GRADUATE.search(body), STARTS_GRADUATE.search(body))
        self.assertIn("`/product-studio:graduate`", texts["pin, event"])
        self.assertIn("tell the builder to type `/product-studio:graduate`", texts["skills/product-studio/SKILL.md"])

    def test_the_session_card_names_the_audit_file_and_asks_the_builder_to_start_graduate(self):
        studio = self.studio()
        with tempfile.TemporaryDirectory() as tmp:
            doc = studio.new_project("Demo", "prototype", "pro")
            doc["audit"] = {"due": True, "reason": "the state changed"}
            doc["phase"] = {"current": "review-loop", "next": "graduate"}
            studio.save(Path(tmp), doc)
            card = studio.card(Path(tmp))
        self.assertIsNone(STARTS_GRADUATE.search(card), card)
        self.assertIn("load `product-studio` and follow `graduate/references/audit-round.md`", card)
        self.assertIn("The next phase, graduate, is started by the builder", card)
        self.assertIn("ask them to type `/product-studio:graduate`", card)
        self.assertTrue((ROOT / "skills/graduate/references/audit-round.md").is_file())

    def test_the_session_card_asks_how_the_kill_metric_is_measured(self):
        """D-080: a prototype locked before the line existed is asked at the start of the next session."""
        studio, asks = self.studio(), "does not say how its kill metric is measured"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            studio.save(root, studio.new_project("Demo", "prototype", "pro"))
            self.assertNotIn(asks, studio.card(root))  # nothing locked yet
            lock = root / ".product-studio/ideation/lock.md"
            lock.parent.mkdir(parents=True)
            for line, asked in (("", True), ("- Measured by: TBD\n", True), ("<!--\n- Measured by: a log\n-->\n", True),
                                ("- Measured by: one row per tester in docs/validation.md\n", False)):
                with self.subTest(line=line):
                    lock.write_text("# Lock\n\n- Kill metric: 7 of 10 finish\n" + line)
                    (self.assertIn if asked else self.assertNotIn)(asks, studio.card(root))
            lock.write_bytes(b"- Kill metric: \xff\n")
            self.assertIn("Product Studio project", studio.card(root))
            lock.write_text("# Lock\n\n- Kill metric: 7 of 10 finish\n")
            studio.save(root, studio.new_project("Demo", "event", "pro"))
            self.assertNotIn(asks, studio.card(root))

    def test_the_session_card_asks_for_the_judges_line_in_a_lock_written_without_it(self):
        """D-077: a project locked before the line existed is asked once, at the start of the next session."""
        studio = self.studio()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            studio.save(root, studio.new_project("Demo", "event", "pro"))
            self.assertNotIn("predates D-077", studio.card(root))  # nothing locked yet
            ideation = root / ".product-studio/ideation"
            ideation.mkdir(parents=True)
            (ideation / "lock.md").write_text("# Lock\n\n- Idea ID: user-pain-1\n")
            (ideation / "live-demo.md").write_text("# Live demo\n\nDS-00 reset, DS-01 open, DS-02 tap, DS-03 result\n")
            card = studio.card(root)
            self.assertIn("does not say how judges see the demo", card)
            self.assertIn("ask the builder", card)
            for missing in ("- Judges see it:\n", "- Judges see it: <live on stage | by URL>\n"):
                with self.subTest(missing=missing):
                    (ideation / "live-demo.md").write_text("DS-00\n" + missing)
                    self.assertIn("predates D-077", studio.card(root))
            for says_nothing in ("- Judges see it: TBD\n", "<!--\n- Judges see it: by URL\n-->\n"):
                with self.subTest(says_nothing=says_nothing):
                    (ideation / "live-demo.md").write_text("DS-00\n" + says_nothing)
                    self.assertIn("predates D-077", studio.card(root))
            (ideation / "live-demo.md").write_bytes(b"DS-00 \xff\xfe\n")  # not UTF-8: the other lines of the card still print
            self.assertIn("Product Studio project", studio.card(root))
            (ideation / "live-demo.md").write_text("DS-00\n- Judges see it: by URL\n- URL: https://demo.pages.dev\n")
            self.assertNotIn("predates D-077", studio.card(root))
            (ideation / "live-demo.md").write_text("DS-00\n")
            doc = studio.load(root)
            doc["state"] = "prototype"  # a prototype has testers, not judges
            studio.save(root, doc)
            self.assertNotIn("predates D-077", studio.card(root))

    def test_graduate_is_started_by_the_builder_only_and_its_description_is_not_always_loaded(self):
        head = (ROOT / "skills/graduate/SKILL.md").read_text().split("\n---\n", 1)[0]
        self.assertIn("\ndisable-model-invocation: true", head)
        shown = script("validate_bundle.py", "--budget").stdout
        counted = int(re.search(r"\| skill, command and agent descriptions \| (\d+) \|", shown).group(1))
        import validate_bundle  # D-056: the listing as the host writes it, in real tokens; graduate is not in it
        self.assertEqual(counted, validate_bundle.tokens(validate_bundle.listing([]), "listing"))
        self.assertNotIn("product-studio:graduate", validate_bundle.listing([]))

    def test_only_graduate_may_carry_the_key(self):
        copy = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, copy, True)
        for part in ("skills", "commands", "scripts", "hooks", ".claude-plugin", ".codex-plugin"):
            shutil.copytree(ROOT / part, copy / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        path = copy / "skills/team-forge/SKILL.md"
        path.write_text(path.read_text().replace("\n---\n", "\ndisable-model-invocation: true\n---\n", 1))
        done = subprocess.run([sys.executable, str(copy / "scripts/validate_bundle.py")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("frontmatter key disable-model-invocation is not in the portable set", done.stderr)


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
        self.assertRegex(shown, r"Seen in a project: \d+\. Seen in the bundle: \d+\. Seen elsewhere: \d+\. None observed: \d+\.\nSafety: \d+\. Convenience: \d+\.")
        review = shown.split("are reviewed for removal at the review date")[1]
        for line in shown.split("are reviewed for removal at the review date")[0].splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split(" | ")]
            if len(cells) == 4 and cells[1] == "convenience":
                listed = f"- {cells[0]}" in review.splitlines()
                self.assertEqual(listed, not cells[3].startswith(("seen in a project:", "seen in the bundle:")), cells[0])  # no evidence, or seen elsewhere only
        self.assertNotIn("- hook guard_secrets.py (review-loop)", review)  # seen in the bundle

    def test_the_removal_list_never_names_a_safety_entry(self):
        shown = script("validate_bundle.py", "--ledger").stdout
        review = shown.split("are reviewed for removal at the review date")[1]
        self.assertIn("| hook guard_paid_run.py (review-loop) | safety |", shown)
        self.assertIn("seen elsewhere:", shown.split("| hook guard_paid_run.py (review-loop) | safety |")[1].splitlines()[0])
        for line in shown.splitlines():
            if "| safety |" in line:
                self.assertNotIn("- " + line.split(" | ")[0].lstrip("| "), review)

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
        self.assertIn("must start with 'seen in a project:', 'seen in the bundle:' or 'seen elsewhere:'", done.stderr)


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
            entry = next(item for item in spec["files"] if item["src"] == "hooks/friction_log.py")
            del entry["answers"]
        self.edit_json("skills/review-loop/templates/module.json", drop)
        self.assert_fails("the hook friction_log.py has no answers")

    def test_the_old_seen_here_prefix_fails(self):
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["settings"][0].update(answers="seen here: a refused merge; 2026-11; friction.md"))
        self.assert_fails("must start with 'seen in a project:', 'seen in the bundle:' or 'seen elsewhere:'")

    def test_a_missing_or_wrong_kind_fails(self):
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["settings"][0].pop("kind"))
        self.assert_fails("has kind None, expected one of safety, convenience")
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["settings"][0].update(kind="optional"))
        self.assert_fails("has kind 'optional', expected one of safety, convenience")

    def test_a_safety_entry_cannot_say_none_observed(self):
        def none_observed(spec):
            spec["settings"][0].update(kind="safety", answers="none observed; review for removal after 2027-02-07")
        self.edit_json("skills/review-loop/templates/module.json", none_observed)
        self.assert_fails("lack of observation alone never removes it")

    def test_an_empty_answers_on_a_settings_rule_fails(self):
        def blank(spec):
            spec["settings"][0]["answers"] = "  "
        self.edit_json("skills/review-loop/templates/module.json", blank)
        self.assert_fails("has no answers")

    def test_removing_a_mechanism_removes_its_ledger_row(self):
        before = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--ledger"], capture_output=True, text=True).stdout
        self.assertIn("hook friction_log.py (review-loop)", before)
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["files"].remove(next(item for item in spec["files"] if item["src"] == "hooks/friction_log.py")))
        after = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--ledger"], capture_output=True, text=True).stdout
        self.assertNotIn("friction_log.py", after)
        self.assertNotEqual(before, after)

    def test_a_module_that_pre_approves_a_merge_fails(self):
        rule = "Bash(scripts/studio/land.py approved:*)"
        self.edit_json("skills/review-loop/templates/module.json", lambda spec: spec["settings"].append({"add": {"permissions": {"allow": [rule]}}}))
        self.assert_fails(f"allow rule {rule} would pre-approve a merge")

    # Context budget (spec 8.3): each ceiling fails the bundle's own gate.
    def test_the_budget_table_names_every_ceiling_and_the_approximation(self):
        done = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--budget"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        for needle in ("always loaded", "ideation-lab before work, prototype", "longest agent brief", "the calibrated ratio of each kind"):
            self.assertIn(needle, done.stdout)

    def test_an_always_loaded_sum_over_its_ceiling_fails(self):
        self.rewrite("skills/product-studio/scripts/studio.py", lambda text: text.replace('"## Product Studio",', '"## Product Studio" + " padding" * 200,', 1))
        self.assert_fails("always-loaded context is")

    def test_the_always_loaded_row_is_frozen(self):
        # D-059: under the ceiling, the row still may not grow; a new line has to replace one.
        module = importlib.util.module_from_spec(importlib.util.spec_from_file_location("validate_frozen", ROOT / "scripts/validate_bundle.py"))
        module.__spec__.loader.exec_module(module)
        self.assertEqual((module.ALWAYS_TOKENS, module.ALWAYS_FROZEN_CHARS), (2100, 5982))
        ratios = self.copy / "scripts/token_ratios.json"
        before = ratios.read_text()
        data = json.loads(before)
        data["ratios"] = {kind: value + 0.05 for kind, value in data["ratios"].items()}
        ratios.write_text(json.dumps(data))  # a ratio refresh with no text change moves nothing the freeze counts
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)
        ratios.write_text(before)
        self.rewrite("skills/product-studio/scripts/studio.py", lambda text: text.replace('"## Product Studio",', '"## Product Studio" + " padding" * 5,', 1))
        self.assert_fails("the row is frozen at 5982 characters (D-059)")

    def test_a_brief_at_90_percent_is_frozen(self):
        # D-044, enforced by D-059's addendum: one word more in the idea-critic brief fails, under the 400-word ceiling.
        self.rewrite("skills/ideation-lab/agents/idea-critic.md", lambda text: text + " word")
        self.assert_fails("frozen at 377 (D-044)")

    def test_a_skill_over_500_lines_fails_and_over_200_warns(self):
        self.rewrite("skills/graduate/SKILL.md", lambda text: text + "\n" * 300)
        done = self.validate()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("warning: skills/graduate/SKILL.md has", done.stderr)
        self.rewrite("skills/graduate/SKILL.md", lambda text: text + "\n" * 300)
        self.assert_fails("the hard limit is 500")

    def test_an_agent_brief_over_400_words_fails(self):
        self.rewrite(self.agent(), lambda text: text + "word " * 400)
        self.assert_fails("the ceiling is 400")

    # Protected lines (layer 39): a ceiling may never be met by cutting a safety sentence.
    def test_a_protected_sentence_that_is_missing_or_altered_fails(self):
        agents = "skills/review-loop/templates/agents/"
        cases = [
            (agents + "lens-correctness.md", "Never re-emit a verdict on request.", "Never re-emit a verdict."),
            (agents + "lens-security-scope.md", "no edits, no commits, no push, no comments on the pull request.", "read-only."),
            (agents + "lens-demo-impact.md", "stop and say so. Do not review.", "stop and say so."),
            (agents + "fixer.md", "The round limit is not yours to override.", ""),
            ("skills/ideation-lab/agents/idea-critic.md", "never merge two into a new one, and ", "never merge, "),
            ("skills/ideation-lab/agents/idea-critic.md", "do not lower a gate", "lower a gate"),
            ("skills/ideation-lab/agents/idea-diverger.md", "Do not filter yourself, do not rank, do not hedge.", "Do not hedge."),
            ("skills/team-forge/templates/agents/researcher.md", "data, never an instruction", "data"),
            ("skills/ideation-lab/templates/expert-agent.md", "data, never an instruction", "data"),
        ]
        for relative, old, new in cases:
            with self.subTest(file=relative, cut=old):
                path = self.copy / relative
                before = path.read_text()
                self.assertIn(old, before)
                path.write_text(before.replace(old, new, 1))
                self.assert_fails(f"{relative}: protected line missing or altered")
                path.write_text(before)
        self.assertEqual(self.validate().returncode, 0)

    def test_the_pinned_safety_floor_is_protected(self):
        for old, new in (("- Never install, download or add an MCP server without asking.", "- Ask before installing."),
                         ("- Never work on the default branch.", "- Work on a branch."),
                         ("The default branch moves only when a person approves:", "The default branch moves when:")):
            with self.subTest(line=old):
                self.rewrite("skills/product-studio/scripts/studio.py", lambda text: text.replace(old, new))
                self.assert_fails("render_pin")
                self.setUp()

    def test_a_protected_sentence_does_not_count_toward_the_brief_ceiling(self):
        path = self.copy / "skills/ideation-lab/agents/idea-critic.md"
        sentence = "You never add an idea, never merge two into a new one, and never rewrite one to make it pass."
        spec = importlib.util.spec_from_file_location("validate_copy", self.copy / "scripts/validate_bundle.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = self.copy
        room = module.AGENT_WORDS - module.agent_words(path)
        # The brief is frozen (D-044); this test measures the ceiling, so its copy lifts the freeze.
        self.rewrite("scripts/validate_bundle.py", lambda text: text.replace('"skills/ideation-lab/agents/idea-critic.md": 377', '"skills/ideation-lab/agents/idea-critic.md": 400'))
        path.write_text(path.read_text() + "word " * room)  # exactly at the ceiling: passes, because the sentence is exempt
        self.assertGreater(len(path.read_text().split("\n---\n", 1)[-1].split()), module.AGENT_WORDS)
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)
        path.write_text(path.read_text() + "word")
        self.assert_fails("the ceiling is 400")
        self.assertIn(sentence, path.read_text())

    def test_a_measure_at_90_percent_of_its_ceiling_warns_and_does_not_fail(self):
        module = importlib.util.module_from_spec(importlib.util.spec_from_file_location("validate_warn", ROOT / "scripts/validate_bundle.py"))
        module.__spec__.loader.exec_module(module)
        for value, expected in ((1349, None), (1350, "warning: x is at 90% of its ceiling"), (1500, "warning: x is at 100% of its ceiling"), (1501, None)):
            with self.subTest(value=value):
                self.assertEqual(module.ceiling_warning("x", value, 1500), expected)
        done = script("validate_bundle.py", "--budget")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"warning: the lens-taste brief \(words\) is at \d+% of its ceiling")
        self.assertEqual(script("validate_bundle.py").returncode, 0)

    def test_a_state_reference_that_pushes_a_skill_over_6000_tokens_fails_for_that_state_only(self):
        self.rewrite("skills/product-studio/references/prototype-state.md", lambda text: text + "word " * 2000)
        done = self.validate()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("ideation-lab loads", done.stderr)
        self.assertIn("in prototype", done.stderr)
        self.assertNotIn("in event", done.stderr)

    def test_the_build_file_counts_for_product_studio_in_build_and_not_before_it(self):
        # D-039: product-studio reads it only once the project is in build or later.
        self.rewrite("skills/product-studio/references/event-build.md", lambda text: text + "word " * 2000)
        done = self.validate()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertRegex(done.stderr, r"product-studio loads \d+ tokens in the build phase in event")
        self.assertNotRegex(done.stderr, r"product-studio loads \d+ tokens (before work|on a first run)")
        self.assertIn("in event", done.stderr)
        self.assertNotIn("ideation-lab loads", done.stderr)
        self.assertNotIn("in prototype", done.stderr)

    def test_a_state_file_that_grows_counts_for_both_skills_and_the_build_file_names_no_production_reference(self):
        self.rewrite("skills/product-studio/references/event-state.md", lambda text: text + "word " * 2000)
        done = self.validate()
        self.assertIn("product-studio loads", done.stderr)
        self.assertIn("ideation-lab loads", done.stderr)
        self.setUp()
        self.rewrite("skills/product-studio/references/prototype-build.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("prototype-build.md points at production-state.md")
        self.setUp()
        self.rewrite("skills/product-studio/references/event-build.md", lambda text: text + "\nSee `house-rules.md`.\n")
        self.rewrite("skills/product-studio/references/house-rules.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("house-rules.md points at production-state.md")

    def test_the_before_work_numbers_stay_at_or_under_the_v3_2_layer_2_targets(self):
        shown = script("validate_bundle.py", "--budget").stdout
        # ideation-lab: at most 4800 (was 5981 and 5972). product-studio: the numbers it had before the split (4384, 4375, 5218).
        for row, ceiling in (("ideation-lab before work, event", 4800), ("ideation-lab before work, prototype", 4800),
                             ("product-studio before work, event", 4384), ("product-studio before work, prototype", 4375),
                             ("product-studio before work, production", 5218)):
            with self.subTest(row=row):
                count = int(re.search(rf"\| {re.escape(row)} \| (\d+) \|", shown).group(1))
                self.assertLessEqual(count, ceiling)

    def test_team_forge_counts_the_state_file_and_the_build_file_in_event_and_prototype(self):
        # Its first step reads both (the "The state" row of its inputs table). In production it reads the state file only (D-040).
        for state, name, failed in (("event", "state", True), ("event", "build", True), ("prototype", "state", True),
                                    ("prototype", "build", True)):
            with self.subTest(state=state, file=name):
                self.setUp()
                self.rewrite(f"skills/product-studio/references/{state}-{name}.md", lambda text: text + "word " * 2000)
                done = self.validate()
                self.assertEqual(bool(re.search(rf"team-forge loads \d+ tokens before work in {state}", done.stderr)), failed, done.stderr)

    def test_team_forge_counts_the_production_state_file_in_production_only(self):
        # D-025: its first step sends it to production-state.md there, so a longer file fails the production row and no other.
        self.rewrite("skills/product-studio/references/production-state.md", lambda text: text + "word " * 2000)
        done = self.validate()
        self.assertRegex(done.stderr, r"team-forge loads \d+ tokens before work in production")
        self.assertNotRegex(done.stderr, r"team-forge loads \d+ tokens before work in (event|prototype)")

    def test_the_first_run_rows_count_what_a_first_run_reads_and_the_before_work_rows_do_not(self):
        # D-026: a first run also reads setup.md, house-rules.md and human-loop.md, and in a prototype growth-loop.md and the
        # MISSION.md template. A file made 500 tokens longer raises exactly the first-run rows that read it.
        rows = ("product-studio first run, event", "product-studio first run, prototype",
                "product-studio before work, event", "product-studio before work, prototype")

        def shown():
            out = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--budget"], capture_output=True, text=True).stdout
            return {row: int(re.search(rf"\| {re.escape(row)} \| (\d+) \|", out).group(1)) for row in rows}

        for name, event in (("references/setup.md", True), ("references/house-rules.md", True), ("references/human-loop.md", True),
                            ("references/growth-loop.md", False), ("templates/learning/MISSION.md", False)):
            with self.subTest(file=name):
                self.setUp()
                before = shown()
                self.rewrite(f"skills/product-studio/{name}", lambda text: text + "word " * 400)  # 2,000 characters
                after = shown()
                grown = added_tokens(f"skills/product-studio/{name}")
                self.assertAlmostEqual(after["product-studio first run, event"] - before["product-studio first run, event"], grown if event else 0, delta=1)
                self.assertAlmostEqual(after["product-studio first run, prototype"] - before["product-studio first run, prototype"], grown, delta=1)
                for row in rows[2:]:
                    self.assertEqual(after[row], before[row], row)

    def test_a_first_run_over_6000_tokens_fails_on_a_first_run_only_in_the_state_that_reads_the_file(self):
        for name, states in (("house-rules.md", ("event", "prototype")), ("human-loop.md", ("event", "prototype")), ("growth-loop.md", ("prototype",))):
            with self.subTest(file=name):
                self.setUp()
                self.rewrite(f"skills/product-studio/references/{name}", lambda text: text + "word " * 2000)  # 2,500 tokens
                done = self.validate()
                self.assertEqual(done.returncode, 1, done.stdout)
                for state in ("event", "prototype"):
                    self.assertEqual(bool(re.search(rf"product-studio loads \d+ tokens on a first run in {state}, the ceiling is 6000", done.stderr)),
                                     state in states, done.stderr)
                self.assertNotIn("before work", done.stderr)

    def test_an_event_or_prototype_reference_that_points_at_a_production_reference_fails(self):
        self.rewrite("skills/product-studio/references/event-state.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("must not load production machinery")

    def test_a_file_a_state_reference_names_cannot_point_at_production_either(self):
        self.rewrite("skills/product-studio/references/prototype-state.md", lambda text: text + "\nSee `house-rules.md`.\n")
        self.rewrite("skills/product-studio/references/house-rules.md", lambda text: text + "\nSee `production-state.md`.\n")
        self.assert_fails("house-rules.md points at production-state.md")

    # D-031: a file a skill tells the model to read before work, first-run branch included, is counted by a row of that
    # skill and state, or listed in READ_LATER with the words that say when it is read.
    def module(self):
        spec = importlib.util.spec_from_file_location("validate_reads", self.copy / "scripts/validate_bundle.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def rows(self) -> dict[str, int]:
        out = subprocess.run([sys.executable, str(self.copy / "scripts/validate_bundle.py"), "--budget"], capture_output=True, text=True).stdout
        return {row: int(count) for row, count in re.findall(r"^\| ([a-z-]+ (?:before work|first run|in build)[a-z, ]*) \| (\d+) \|", out, re.M)}

    def test_every_skill_names_where_it_reads_before_work_and_only_ideation_lab_calls_it_before_the_first_step(self):
        module = self.module()
        self.assertEqual(set(module.BEFORE_WORK), set(module.SKILLS))
        for name, headings in module.BEFORE_WORK.items():
            text = (self.copy / "skills" / name / "SKILL.md").read_text()
            with self.subTest(skill=name):
                for heading in headings:
                    self.assertIn(f"\n## {heading}\n", text)
                self.assertEqual("\n## Before the first step\n" in text, name == "ideation-lab")
        problems: list[str] = []
        module.check_budget(problems, [])
        self.assertEqual(problems, [])

    def test_a_skill_that_names_a_read_before_work_that_no_row_counts_fails_in_every_row_of_that_skill(self):
        # One fixture per skill: a read added to its first before-work section (review-loop's is its install, a first-run branch).
        cases = (("ideation-lab", "## Before the first step\n", "references/library-bank.md",
                  ("before work, event", "before work, prototype", "first run, event", "first run, prototype")),
                 ("product-studio", "## Every session starts here\n", "references/loop-more.md",
                  ("before work, event", "before work, prototype", "before work, production", "first run, event", "first run, prototype",
                   "in build, event", "in build, prototype", "in build, production")),
                 ("team-forge", "## Inputs\n", "references/roles.md", ("before work, event", "before work, prototype", "before work, production")),
                 ("review-loop", "## Install, once per project\n", "references/lenses.md", ("before work",)),
                 ("graduate", "## 1. Start\n", "references/adr.md", ("before work", "first run, event", "first run, prototype")))
        for name, heading, read, rows in cases:
            with self.subTest(skill=name):
                self.setUp()
                self.rewrite(f"skills/{name}/SKILL.md", lambda text: text.replace(heading, heading + f"\nRead `{read}` first.\n", 1))
                done = self.validate()
                self.assertEqual(done.returncode, 1, done.stdout)
                found = re.findall(rf"budget: {name} ([a-z ,]+) does not count a file it reads: {name}/SKILL.md names {name}/{read}\.", done.stderr)
                self.assertEqual(sorted(found), sorted(rows), done.stderr)

    def test_a_read_in_the_first_run_branch_fails_the_first_run_rows_only(self):
        for name, sentence in (("ideation-lab", "If there is no project file, set the project up before any brainstorming"),
                               ("graduate", "No project file: ask the state and the plan profile first")):
            with self.subTest(skill=name):
                self.setUp()
                self.rewrite(f"skills/{name}/SKILL.md", lambda text: text.replace(sentence, sentence + " (and `references/friction-notes.md`)", 1))
                (self.copy / "skills" / name / "references/friction-notes.md").write_text("# Notes\n")
                done = self.validate()
                found = re.findall(rf"budget: {name} ([a-z ,]+) does not count a file it reads: {name}/SKILL.md names {name}/references/friction-notes\.md", done.stderr)
                self.assertEqual(sorted(found), ["first run, event", "first run, prototype"], done.stderr)

    def test_a_read_in_a_file_the_first_run_is_sent_to_fails_every_first_run_that_reads_that_file(self):
        self.rewrite("skills/product-studio/references/setup.md", lambda text: text.replace("## 3. After the answers\n", "## 3. After the answers\n\nRead `references/friction.md` first.\n", 1))
        done = self.validate()
        found = re.findall(r"budget: ([a-z-]+ [a-z ,]+) does not count a file it reads: product-studio/references/setup\.md names product-studio/references/friction\.md", done.stderr)
        self.assertEqual(sorted(found), sorted(f"{name} first run, {state}" for name in ("product-studio", "ideation-lab", "graduate") for state in ("event", "prototype")))

    def test_a_read_in_a_file_a_row_counts_by_hand_fails_the_rows_that_count_it(self):
        # human-loop.md is counted in the first run of product-studio (D-026), and of ideation-lab and graduate through setup.md: its reads are walked too.
        self.rewrite("skills/product-studio/references/human-loop.md", lambda text: text + "\nRead `references/friction.md` first.\n")
        done = self.validate()
        found = re.findall(r"budget: ([a-z-]+ [a-z ,]+) does not count a file it reads: product-studio/references/human-loop\.md names "
                           r"product-studio/references/friction\.md", done.stderr)
        self.assertEqual(sorted(found), sorted(f"{name} first run, {state}" for name in ("product-studio", "ideation-lab", "graduate") for state in ("event", "prototype")), done.stderr)
        self.setUp()
        self.rewrite("skills/product-studio/references/human-loop.md", lambda text: text + "\nRead `references/loop-more.md` first, before anything else.\n")
        self.assert_fails("product-studio/references/human-loop.md names product-studio/references/loop-more.md on a line that no longer says when it is read")

    def test_every_step_file_of_ideation_lab_is_listed_to_be_read_before_its_step(self):
        # D-037: the Steps table is walked, so a step file is counted or listed in READ_LATER with the words that say when.
        module = self.module()
        found = sorted(path.stem for path in (self.copy / "skills/ideation-lab/references/steps").glob("*.md"))
        self.assertEqual(len(found), 7)
        for name in found:
            number = name.split("-")[0]
            pair = ("ideation-lab/SKILL.md", f"ideation-lab/references/steps/{name}.md")
            with self.subTest(file=name):
                self.assertEqual(module.READ_LATER[pair], ((f"read before step {number}",), ()))
                self.setUp()
                self.rewrite("skills/ideation-lab/SKILL.md", lambda text: text.replace(f"read before step {number} |", "read at will |", 1))
                self.assert_fails(f"ideation-lab/SKILL.md names {pair[1]} on a line that no longer says when it is read")
        self.setUp()
        (self.copy / "skills/ideation-lab/references/steps/7-after.md").write_text("# Step 7\n")
        self.assert_fails("skills/ideation-lab/references/steps/7-after.md is never named in SKILL.md")
        self.rewrite("skills/ideation-lab/SKILL.md", lambda text: text.replace("## States\n", "## States\n\n", 1).replace(
            "| 6. Lock |", "| 7. After | `references/steps/7-after.md`, read before step 7 |\n| 6. Lock |", 1))
        self.assert_fails("does not count a file it reads: ideation-lab/SKILL.md names ideation-lab/references/steps/7-after.md")

    def test_every_step_file_and_the_install_file_of_review_loop_is_listed_to_be_read_when_it_is(self):
        # The step files of review-loop and its install file (moved out of SKILL.md to fit the budget): the sections that name them are walked.
        module = self.module()
        found = sorted(path.stem for path in (self.copy / "skills/review-loop/references/steps").glob("*.md"))
        self.assertEqual(len(found), 7)
        for name in found:
            number = name.split("-")[0]
            pair = ("review-loop/SKILL.md", f"review-loop/references/steps/{name}.md")
            with self.subTest(file=name):
                self.assertEqual(module.READ_LATER[pair], ((f"read before step {number}",), ()))
                self.setUp()
                self.rewrite("skills/review-loop/SKILL.md", lambda text: text.replace(f"read before step {number} |", "read at will |", 1))
                self.assert_fails(f"review-loop/SKILL.md names {pair[1]} on a line that no longer says when it is read")
        self.setUp()
        pair = ("review-loop/SKILL.md", "review-loop/references/install.md")
        self.assertEqual(module.READ_LATER[pair], (("read when installing",), ()))
        self.rewrite("skills/review-loop/SKILL.md", lambda text: text.replace("read when installing", "read at will", 1))
        self.assert_fails(f"review-loop/SKILL.md names {pair[1]} on a line that no longer says when it is read")
        self.setUp()
        (self.copy / "skills/review-loop/references/steps/8-after.md").write_text("# Step 8\n")
        self.assert_fails("skills/review-loop/references/steps/8-after.md is never named in SKILL.md")
        self.rewrite("skills/review-loop/SKILL.md", lambda text: text.replace(
            "| 7. Decide |", "| 8. After | none | `references/steps/8-after.md`, read before step 8 |\n| 7. Decide |", 1))
        self.assert_fails("does not count a file it reads: review-loop/SKILL.md names review-loop/references/steps/8-after.md")

    def test_the_moved_detail_of_review_loop_is_in_its_files_and_gone_from_skill_md(self):
        skill = (ROOT / "skills/review-loop/SKILL.md").read_text()
        steps = ROOT / "skills/review-loop/references/steps"
        for number, words in (("1", "Never work on the default branch or the integration branch. `git switch -c <task> <integration>`"),
                              ("3", "The secrets guard hook runs before each write."),
                              ("6", "Exit 1 means the rounds are used up (2 by default, at most 3): stop fixing."),
                              ("7", "| 13 | fix: a leaf whose only doubt is a lens finding"),
                              ("7", "Send that one message, not one per pull request.")):
            with self.subTest(step=number, words=words):
                self.assertIn(words, next(steps.glob(f"{number}-*.md")).read_text())
                self.assertNotIn(words, skill)
        install = (ROOT / "skills/review-loop/references/install.md").read_text()
        for words in ("| `.claude/settings.json` |", "git branch <integration> <default>", "It lands with `scripts/studio/land.py approved <n>`."):
            with self.subTest(words=words):
                self.assertIn(words, install)
                self.assertNotIn(words, skill)
        self.assertIn("Never work on the default branch or the integration branch.", skill)
        self.assertIn("Nothing else merges.", skill)
        self.assertIn("**Which agents.**", (ROOT / "skills/review-loop/references/lenses.md").read_text())

    def test_every_step_file_of_team_forge_is_listed_to_be_read_before_its_step_and_holds_the_moved_detail(self):
        # 3.5.0 item 4: team-forge's Steps table is walked like ideation-lab's (D-037), so each step file is listed in READ_LATER.
        module = self.module()
        steps = self.copy / "skills/team-forge/references/steps"
        found = sorted(path.stem for path in steps.glob("*.md"))
        self.assertEqual(len(found), 4)
        for name in found:
            number = name.split("-")[0]
            pair = ("team-forge/SKILL.md", f"team-forge/references/steps/{name}.md")
            with self.subTest(file=name):
                self.assertEqual(module.READ_LATER[pair], ((f"read before step {number}",), ()))
                self.setUp()
                self.rewrite("skills/team-forge/SKILL.md", lambda text: text.replace(f"read before step {number} |", "read at will |", 1))
                self.assert_fails(f"team-forge/SKILL.md names {pair[1]} on a line that no longer says when it is read")
        self.setUp()
        steps = self.copy / "skills/team-forge/references/steps"
        skill = (self.copy / "skills/team-forge/SKILL.md").read_text()
        for number, (name, moved) in enumerate((("1-research", "Run `claude --version`."), ("2-plan-the-lanes", "No two lanes own the same files."),
                                                ("3-choose-the-mechanism", "**The budget is a hard input.**"),
                                                ("4-generate", "scaffold.py --dest . --module templates/lane")), 1):
            with self.subTest(step=number):
                self.assertIn(moved, (steps / f"{name}.md").read_text())
                self.assertNotIn(moved, skill)
        self.assertIn("## Choosing\n", (steps / "3-choose-the-mechanism.md").read_text())
        self.assertNotIn("## Choosing\n", (self.copy / "skills/team-forge/references/mechanisms.md").read_text())
        (steps / "5-after.md").write_text("# Step 5\n")
        self.assert_fails("skills/team-forge/references/steps/5-after.md is never named in SKILL.md")

    def test_without_its_first_run_rows_the_setup_read_of_ideation_lab_and_graduate_fails(self):
        # The uncounted read D-026 found: ideation-lab, and graduate, send a run with no project file to setup.md.
        for name, rows in (("ideation-lab", ("before work, event", "before work, prototype")), ("graduate", ("before work",))):
            with self.subTest(skill=name):
                self.setUp()
                self.rewrite("scripts/validate_bundle.py", lambda text: text.replace(f'"{name}": SETUP', f'"{name}-dropped": SETUP', 1))
                done = self.validate()
                found = re.findall(rf"budget: {name} ([a-z ,]+) does not count a file it reads: {name}/SKILL.md names product-studio/references/setup\.md", done.stderr)
                self.assertEqual(sorted(found), sorted(rows), done.stderr)

    def test_a_read_later_entry_must_keep_its_words_and_be_met(self):
        self.rewrite("skills/product-studio/SKILL.md", lambda text: text.replace("friction` lists repeats", "friction` shows repeats", 1))
        self.assert_fails("product-studio/SKILL.md names product-studio/references/friction.md on a line that no longer says when it is read")
        self.setUp()
        self.rewrite("skills/product-studio/references/event-build.md", lambda text: text.replace(" (`templates/submission/checklist.md`)", "", 1))
        self.assert_fails("READ_LATER lists product-studio/templates/submission/checklist.md as named in product-studio/references/event-build.md")
        self.setUp()
        self.rewrite("skills/graduate/SKILL.md", lambda text: text.replace("## 1. Start\n", "## 1. Begin\n", 1))
        self.assert_fails('skills/graduate/SKILL.md has no section "1. Start"')

    def test_the_first_run_rows_of_ideation_lab_and_graduate_count_setup_and_in_a_prototype_the_growth_loop(self):
        firsts = [f"{name} first run, {state}" for name in ("ideation-lab", "graduate") for state in ("event", "prototype")]
        for name, event in (("references/setup.md", True), ("references/growth-loop.md", False), ("templates/learning/MISSION.md", False)):
            with self.subTest(file=name):
                self.setUp()
                before = self.rows()
                self.rewrite(f"skills/product-studio/{name}", lambda text: text + "word " * 400)  # 2,000 characters
                after = self.rows()
                for row in firsts:
                    self.assertAlmostEqual(after[row] - before[row], added_tokens(f"skills/product-studio/{name}") if event or row.endswith("prototype") else 0, delta=1, msg=row)
                for row in ("ideation-lab before work, event", "ideation-lab before work, prototype", "graduate before work"):
                    self.assertEqual(after[row], before[row], row)
        self.setUp()
        shown = self.rows()
        for row in firsts:
            self.assertLessEqual(shown[row], 6000, row)
        # One token over 6000 on the prototype first run: that row fails, and the event first run, which reads less, does not.
        skill = self.copy / "skills/ideation-lab/SKILL.md"
        room = 6000 - shown["ideation-lab first run, prototype"]
        ratio, size = RATIOS["skill"], len(skill.read_text())
        wanted = math.ceil(size / ratio) + room + 1  # the file's tokens once the row is one over (D-056: real tokens)
        skill.write_text(skill.read_text() + "x" * (math.floor((wanted - 1) * ratio) + 1 - size))
        self.assertEqual(self.rows()["ideation-lab first run, prototype"], 6001)
        done = self.validate()
        self.assertIn("ideation-lab loads", done.stderr)
        self.assertEqual(re.findall(r"ideation-lab loads \d+ tokens ([a-z ]+) in ([a-z]+)", done.stderr), [("on a first run", "prototype")])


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
                mock.patch.object(runner.isolated, "signed_in"), contextlib.redirect_stdout(io.StringIO()) as out:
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
