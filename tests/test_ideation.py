"""Tests for the ideation script: the run log holds blindness, the check holds the gates, the forge writes a valid agent."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/ideation-lab/scripts/ideation.py"
TEMPLATES = ROOT / "skills/ideation-lab/templates"
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
sys.path.insert(0, str(ROOT / "skills/ideation-lab/scripts"))
import ideation  # noqa: E402
import studio  # noqa: E402

IDEAS = ".product-studio/ideation/ideas"
LIST = """LENS: {lens}   FAR-FIELD: aviation   CONSTRAINTS: no network

NOTES
Five lines of working notes.

IDEAS
1. Trail card that works with no signal | problem: row 1 | demo in 10 s: the route redraws as the phone goes offline | visual: MapKit | domain: outdoors
2. Queue slots like air traffic | problem: row 2 | demo in 10 s: a slot board fills as people arrive | visual: Swift Charts | domain: logistics
"""
GATES = """# Gate filter

## Hard gates

| ID | Idea | N1 | N2 | N3 | N4 | Pass |
|---|---|---|---|---|---|---|
| user-pain-1 | Trail card | yes, row 1 | yes, no signal on the trail | yes, the map | yes, one flow | yes |
| user-pain-2 | Queue slots | yes, row 2 | no, works online too | yes | yes | no |
| cross-domain-1 | Trail card | yes | yes | yes | yes | yes |
| cross-domain-2 | Queue slots | no | no | yes | yes | no |

## Finalists

| ID | Strongest reason to rank it low | Evidence | Answer |
|---|---|---|---|
| user-pain-1 | Apple Maps already caches routes | a source | none |
| cross-domain-1 | The same idea twice | the lists | none |

## Diversity

Distinct idea domains across all lists: 2
"""


FILLED = "# Filled\n\nBH-001 BH-002 BH-003 BH-004 BH-005 BH-006 BH-007 BH-008\n\n| BH-012 | Win | a | b | c | planned | |\n"
AI_TIER_HEAD = "\n## AI tier\n\n| Component | Chosen tier | Why the tier below fails |\n|---|---|---|\n"
AI_TIER = AI_TIER_HEAD + "| Fork decision | rules | no tier below: a lookup in the route file does it |\n"

DEMO = "# Live demo\n\nDS-00 reset, DS-01 open, DS-02 tap, DS-03 result\n\n- Judges see it: live on stage\n"


class IdeationCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "project"
        self.home = Path(self.tmp.name) / "home"
        (self.root / ".product-studio").mkdir(parents=True)
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", "event", "pro", research="tavily")))

    def run_script(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), "--dir", str(self.root), *args], capture_output=True, text=True,
                              env={**os.environ, "STUDIO_HOME": str(self.home)})

    def log(self, agent: str, inputs: str, output: str, lens: str = "") -> subprocess.CompletedProcess[str]:
        extra = ["--lens", lens] if lens else []
        return self.run_script("log", agent, *extra, "--inputs", inputs, "--output", output, "--model", "sonnet", "--effort", "medium")

    def seal(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run_script("seal", *(args or ("--none",)))

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def two_lists_and_a_verdict(self) -> None:
        bank = ".product-studio/ideation/problem-bank.md"
        if not (self.root / IDEAS / "builder.md").exists():  # a test may seal itself first
            self.assertEqual(self.seal().returncode, 0)
        for lens in ("user-pain", "cross-domain"):
            self.assertEqual(self.log("idea-diverger", bank, f"{IDEAS}/{lens}.md", lens).returncode, 0)
        for lens in ("user-pain", "cross-domain"):
            self.write(f"{IDEAS}/{lens}.md", LIST.format(lens=lens))
        done = self.log("idea-critic", f"{IDEAS}/user-pain.md,{IDEAS}/cross-domain.md,{IDEAS}/builder.md,{bank}", ".product-studio/ideation/gate-filter.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.write(".product-studio/ideation/gate-filter.md", GATES)


MAP = """# Leverage map

## Components

| Component | Build or borrow | Library or tool | Licence | Licence class | Source | What was changed | Setup time | Works offline | Risk | Embeds |
|---|---|---|---|---|---|---|---|---|---|---|
| Trail renderer | build | none | n/a | | | | 4 h | yes | low | |
| Knee atlas | borrow | SPL Atlas | CC BY-NC | NC | https://example.org/atlas | cropped | 1 h | yes | med | none |
| Map tiles | borrow | MapKit | Apple terms | {klass} | https://example.org/maps | unchanged | 10 min | no | low | {embeds} |

## Notes
"""


class AttributionTests(IdeationCase):
    def lock(self, klass: str = "attribution", embeds: str = "none") -> None:
        self.write(".product-studio/ideation/lock.md", "# Lock\n")
        self.write(".product-studio/ideation/leverage-map.md", MAP.format(klass=klass, embeds=embeds))

    def test_it_writes_the_borrowed_rows_with_their_class(self):
        self.lock()
        done = self.run_script("attribution")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = (self.root / "docs/ATTRIBUTION.md").read_text()
        self.assertIn("| Knee atlas (SPL Atlas) | NC | CC BY-NC | https://example.org/atlas | cropped | none |", text)
        self.assertIn("| Asset | Licence class | Licence | Source | What was changed | Embeds |", text)
        self.assertIn("| Map tiles (MapKit) | attribution |", text)
        self.assertNotIn("Trail renderer", text)

    def test_writing_it_twice_gives_the_same_file(self):
        self.lock()
        self.run_script("attribution")
        first = (self.root / "docs/ATTRIBUTION.md").read_text()
        self.run_script("attribution")
        self.assertEqual((self.root / "docs/ATTRIBUTION.md").read_text(), first)

    def test_a_borrowed_row_without_a_known_class_fails_and_writes_nothing(self):
        for klass in ("", "free", "<permissive/attribution/NC/research-only/copyleft>"):
            self.lock(klass)
            done = self.run_script("attribution")
            self.assertEqual(done.returncode, 1, klass)
            self.assertIn("row Map tiles has no licence class", done.stderr)
            self.assertFalse((self.root / "docs/ATTRIBUTION.md").exists())

    def test_copyleft_is_a_class_and_a_borrowed_row_names_what_it_embeds(self):
        self.lock("copyleft", "espeak-ng (GPL-3.0)")
        done = self.run_script("attribution")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| Map tiles (MapKit) | copyleft | Apple terms | https://example.org/maps | unchanged | espeak-ng (GPL-3.0) |",
                      (self.root / "docs/ATTRIBUTION.md").read_text())
        for embeds in ("", "<what it embeds, each with its licence, or none>"):
            self.lock(embeds=embeds)
            (self.root / "docs/ATTRIBUTION.md").unlink(missing_ok=True)
            done = self.run_script("attribution")
            self.assertEqual(done.returncode, 1, embeds)
            self.assertIn("row Map tiles has no embeds", done.stderr)
            self.assertNotIn("Knee atlas", done.stderr)
            self.assertFalse((self.root / "docs/ATTRIBUTION.md").exists())

    def test_a_map_without_the_embeds_column_says_what_to_add(self):
        self.write(".product-studio/ideation/lock.md", "# Lock\n")
        self.write(".product-studio/ideation/leverage-map.md", "## Components\n\n"
                   "| Component | Build or borrow | Library or tool | Licence | Licence class | Source | What was changed | Setup time | Works offline | Risk |\n"
                   "|---|---|---|---|---|---|---|---|---|---|\n"
                   "| Knee atlas | borrow | SPL Atlas | CC BY-NC | NC | https://example.org/atlas | cropped | 1 h | yes | med |\n")
        done = self.run_script("attribution")
        self.assertEqual(done.returncode, 1)
        self.assertIn("row Knee atlas has no embeds", done.stderr)
        self.assertIn("Embeds column", done.stderr)

    def test_the_template_names_copyleft_and_embeds(self):
        text = (ROOT / "skills/ideation-lab/templates/leverage-map.md").read_text()
        for words in ("copyleft", "| Embeds |", "Piper embeds espeak-ng", "strictest"):
            self.assertIn(words, text)
        self.assertIn("- Distribution: closed source | open source | not distributed",
                      (ROOT / "skills/ideation-lab/templates/lock.md").read_text())

    def test_it_needs_a_locked_map(self):
        self.write(".product-studio/ideation/leverage-map.md", MAP.format(klass="permissive", embeds="none"))
        self.assertEqual(self.run_script("attribution").returncode, 2)


class StartTests(IdeationCase):
    def test_start_creates_the_folder_and_reports_the_banks(self):
        done = self.run_script("start")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / IDEAS).is_dir())
        self.assertTrue((self.root / ".product-studio/ideation/track-brief.md").is_file())
        self.assertTrue((self.root / ".product-studio/ideation/problem-bank.md").is_file())
        self.assertIn("taste board: none (missing)", done.stdout)
        self.assertFalse(self.home.exists(), "nothing is written outside the project unless asked")

    def test_the_personal_banks_are_created_once_and_never_overwritten(self):
        self.run_script("start", "--personal")
        board = self.home / "taste-board.md"
        self.assertIn("EMPTY", self.run_script("start").stdout)
        board.write_text("# Taste board\n\n## App 1: Things\n\n- [ ] the list keeps its place when a detail closes\n")
        done = self.run_script("start", "--personal")
        self.assertIn("the list keeps its place", board.read_text(), "a filled board is never overwritten")
        self.assertIn(f"taste board: {board} (filled)", done.stdout)
        self.assertFalse((self.root / ".product-studio/ideation/problem-bank.md").exists(), "the personal bank is used")


class LogTests(IdeationCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.seal().returncode, 0)

    def test_a_generator_is_never_handed_another_list_or_a_verdict(self):
        bank = ".product-studio/ideation/problem-bank.md"
        for seen in (f"{IDEAS}/user-pain.md", ".product-studio/ideation/gate-filter.md", ".product-studio/ideation/ceiling-1.md",
                     str(self.root / IDEAS / "user-pain.md")):
            with self.subTest(seen=seen):
                done = self.log("idea-diverger", f"{bank},{seen}", f"{IDEAS}/cross-domain.md", "cross-domain")
                self.assertEqual(done.returncode, 2)
                self.assertIn("a generator is blind", done.stderr)
        self.assertNotIn("idea-diverger", (self.root / ".product-studio/ideation/run-log.jsonl").read_text(), "a refused run is not logged")

    def test_a_generator_may_read_only_the_two_named_files_inside_the_studio_folder(self):
        bank = ".product-studio/ideation/problem-bank.md"
        self.write(".product-studio/ideation/track-brief.md", "# Track brief\n")
        self.write("outside/library-bank.md", "# Library bank\n")
        for seen in (".product-studio/ideation/gate-filter-1.md", ".product-studio/ideation/expert-notes.md", ".product-studio/ideation",
                     ".product-studio/ideation/ideas/", ".product-studio", "outside"):
            with self.subTest(seen=seen):
                done = self.log("idea-diverger", f"{bank},{seen}", f"{IDEAS}/cross-domain.md", "cross-domain")
                self.assertEqual(done.returncode, 2)
                self.assertIn("a generator is blind", done.stderr)
        ok = self.log("idea-diverger", f"{bank},.product-studio/ideation/track-brief.md,outside/library-bank.md,{self.home}/problem-bank.md",
                      f"{IDEAS}/cross-domain.md", "cross-domain")
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_a_mixed_case_spelling_of_the_studio_folder_is_refused(self):
        bank = ".product-studio/ideation/problem-bank.md"
        done = self.log("idea-diverger", f"{bank},.Product-Studio/ideation/ideas/user-pain.md", f"{IDEAS}/cross-domain.md", "cross-domain")
        self.assertEqual(done.returncode, 2)
        self.assertIn("a generator is blind", done.stderr)

    def test_a_lens_is_one_of_four_with_an_optional_rerun_number(self):
        bank = ".product-studio/ideation/problem-bank.md"
        for lens in ("builder", "repaired", "x/y", "user-pain-1", "user-pain-10", "user-pain-2-3"):
            with self.subTest(lens=lens):
                done = self.log("idea-diverger", bank, f"{IDEAS}/{lens}.md", lens)
                self.assertEqual(done.returncode, 2)
                self.assertIn("user-pain, tech-leverage, cross-domain, visible-first", done.stderr)
        self.assertEqual(self.log("idea-diverger", bank, f"{IDEAS}/user-pain-2.md", "user-pain-2").returncode, 0)

    def test_a_generator_has_one_lens_and_one_list(self):
        bank = ".product-studio/ideation/problem-bank.md"
        self.assertEqual(self.log("idea-diverger", bank, f"{IDEAS}/user-pain.md").returncode, 2)
        self.assertEqual(self.log("idea-diverger", bank, f"{IDEAS}/other.md", "user-pain").returncode, 2)
        done = self.log("idea-diverger", bank, f"{IDEAS}/user-pain.md", "user-pain")
        self.assertEqual(done.returncode, 0, done.stderr)
        entry = json.loads((self.root / ".product-studio/ideation/run-log.jsonl").read_text().splitlines()[-1])
        self.assertEqual((entry["agent"], entry["lens"], entry["model"], entry["effort"]), ("idea-diverger", "user-pain", "sonnet", "medium"))

    def test_the_critic_reads_every_list_and_writes_none(self):
        self.assertEqual(self.log("idea-critic", "x.md", ".product-studio/ideation/gate-filter.md").returncode, 2)
        for lens in ("user-pain", "cross-domain"):
            self.write(f"{IDEAS}/{lens}.md", LIST.format(lens=lens))
        missing = self.log("idea-critic", f"{IDEAS}/user-pain.md", ".product-studio/ideation/gate-filter.md")
        self.assertIn("ideas/cross-domain.md", missing.stderr)
        both = f"{IDEAS}/user-pain.md,{IDEAS}/cross-domain.md,{IDEAS}/builder.md"
        self.assertEqual(self.log("idea-critic", both, f"{IDEAS}/critic.md").returncode, 2)
        self.assertEqual(self.log("idea-critic", both, ".product-studio/ideation/gate-filter.md").returncode, 0)


class CheckTests(IdeationCase):
    def test_a_sound_run_passes(self):
        self.two_lists_and_a_verdict()
        done = self.run_script("check")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("2 lists, 4 ideas, 2 distinct domains, 2 finalist(s)", done.stdout)

    def problems(self, *args: str) -> str:
        done = self.run_script("check", *args)
        self.assertEqual(done.returncode, 1, done.stdout)
        return done.stderr

    def test_an_idea_without_its_demo_sentence_or_visual_layer_fails(self):
        self.two_lists_and_a_verdict()
        text = LIST.format(lens="user-pain").replace(" | demo in 10 s: the route redraws as the phone goes offline", "").replace("visual: Swift Charts", "visual: <library>")
        self.write(f"{IDEAS}/user-pain.md", text)
        found = self.problems()
        self.assertIn("user-pain-1 has no 10-second demo sentence (L2)", found)
        self.assertIn("user-pain-2 names no library, asset or design tool for its visual layer (L3)", found)

    def test_none_and_empty_words_do_not_count_for_a_generated_idea(self):
        for word in ("none", "N/A", "na", "TBD", "-", "?", "<one sentence>"):
            with self.subTest(word=word):
                self.two_lists_and_a_verdict()
                text = LIST.format(lens="user-pain").replace("the route redraws as the phone goes offline", word).replace("visual: MapKit", f"visual: {word}")
                self.write(f"{IDEAS}/user-pain.md", text)
                found = self.problems()
                self.assertIn("user-pain-1 has no 10-second demo sentence (L2)", found)
                self.assertIn("user-pain-1 names no library, asset or design tool for its visual layer (L3)", found)

    def test_a_finalist_whose_reason_is_a_placeholder_or_none_is_not_argued_against(self):
        for word in ("<reason>", "none", "N/A"):
            with self.subTest(word=word):
                self.two_lists_and_a_verdict()
                self.write(".product-studio/ideation/gate-filter.md", GATES.replace("Apple Maps already caches routes", word))
                self.assertIn("finalist user-pain-1 has no strongest reason to rank it low (L5)", self.problems())

    def test_four_yeses_with_a_pass_cell_that_is_not_a_yes_is_reported(self):
        self.two_lists_and_a_verdict()
        self.write(".product-studio/ideation/gate-filter.md", GATES.replace("| yes, no signal on the trail | yes, the map | yes, one flow | yes |", "| yes, no signal on the trail | yes, the map | yes, one flow | no |"))
        self.assertIn("marks user-pain-1 with four yeses as not a pass", self.problems())

    def test_an_idea_the_critic_added_is_caught(self):
        self.two_lists_and_a_verdict()
        self.write(".product-studio/ideation/gate-filter.md", GATES.replace("| cross-domain-2 | Queue slots | no | no | yes | yes | no |",
                   "| cross-domain-2 | Queue slots | no | no | yes | yes | no |\n| critic-1 | A better idea | yes | yes | yes | yes | yes |"))
        found = self.problems()
        self.assertIn("judges critic-1, which no generator wrote: the critic adds no idea", found)

    def test_every_idea_is_judged_and_every_finalist_is_argued_against(self):
        self.two_lists_and_a_verdict()
        text = GATES.replace("| user-pain-2 | Queue slots | yes, row 2 | no, works online too | yes | yes | no |\n", "")
        text = text.replace("| cross-domain-1 | The same idea twice | the lists | none |\n", "")
        self.write(".product-studio/ideation/gate-filter.md", text)
        found = self.problems()
        self.assertIn("user-pain-2 was never judged", found)
        self.assertIn("finalist cross-domain-1 has no strongest reason to rank it low (L5)", found)

    def lock_with(self, first_lines: str) -> None:
        for name in ("scorecard.md", "leverage-map.md", "completion-bar.md"):
            self.write(f".product-studio/ideation/{name}", FILLED + AI_TIER)
        self.write(".product-studio/ideation/live-demo.md", DEMO)
        self.write(".product-studio/taste-board.md", "# Taste board\n\n## App 1: Things\n\n- [ ] the list keeps its place\n")
        self.write(".product-studio/ideation/lock.md", f"# Lock\n\n## Decision\n\n{first_lines}\n")

    def bar(self, rows: str, na: str = "") -> str:
        head = "# Completion bar\n\n| ID | State | Given | When | Then | Status | Evidence |\n|---|---|---|---|---|---|---|\n"
        ids = "".join(f"| BH-00{n} | State {n} | a | b | c | planned | |\n" for n in range(1, 9))
        tail = "\n## Not applicable\n\n| ID | Reason |\n|---|---|\n" + na
        return head + ids + rows + tail

    def test_the_win_row_and_a_reason_for_every_not_applicable_row(self):
        win = "| BH-012 | Win | a | b | a visible success state with the next step | planned | |\n"
        cases = [
            (self.bar(win), None),
            (self.bar("", "| BH-012 | a batch job has no screen, the log line is the result |\n"), None),
            (self.bar(""), "no BH-012"),
            (self.bar("", "| BH-012 | |\n"), "BH-012 has no reason"),
            (self.bar(win + "| BH-009 | Accessibility | Not Applicable | b | c | planned | |\n"), "BH-009 is marked not applicable with no reason"),
            (self.bar(win + "| BH-009 | Accessibility | Not Applicable | b | c | planned | |\n", "| BH-009 | tbd |\n"), "BH-009 has no reason"),
            (self.bar(win + "| BH-009 | Accessibility | Not Applicable | b | c | planned | |\n", "| BH-009 | a plain-text tool |\n"), None),
        ]
        for text, expected in cases:
            with self.subTest(expected=expected):
                self.two_lists_and_a_verdict()
                self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
                self.write(".product-studio/ideation/completion-bar.md", text)
                if expected:
                    self.assertIn(expected, self.problems("--lock"))
                else:
                    done = self.run_script("check", "--lock")
                    self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_genre_name_needs_two_or_three_yes_no_statements(self):
        three = "  - Every screen offers one action.\n  - The list keeps its place.\n  - Nothing moves on its own.\n"
        two = three.split("\n  - Nothing")[0] + "\n"
        base = "- Idea in one sentence: trail card\n- Idea ID: user-pain-1\n- Overruled gate: none\n"
        cases = [
            ("", None), ("- Genre: none\n", None), ("- Genre: None\n", None), ("- Genre:\n", None),
            ("- Genre: <name or none>\n", "has 1 empty field"), ("- Genre: none\n" + three, None),
            ("- Genre: queue app\n  - Every screen offers one action.\n", "with 1 statement:"),
            ("- Genre: queue app\n" + two, None),
            ("- Genre: queue app\n" + three, None),
            ("- Genre: queue app\n" + three + "  - A fourth one.\n", "with 4 statements:"),
            ("- Genre: queue app\n", "with 0 statements:"),
            ("- Genre: queue app\n\n" + two, "with 0 statements:"),
        ]
        for lines, expected in cases:
            for state in ("event",):
                with self.subTest(lines=lines, state=state):
                    self.two_lists_and_a_verdict()
                    self.lock_with(base + lines)
                    (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "pro")))
                    if expected is None:
                        done = self.run_script("check", "--lock")
                        self.assertEqual(done.returncode, 0, done.stderr)
                    else:
                        found = self.problems("--lock")
                        if "empty field" in expected:  # the generic unfilled-field check; the genre check stays quiet
                            self.assertIn(expected, found)
                            self.assertNotIn("genre", found)
                        else:
                            self.assertIn(expected, found)
                            self.assertIn('"- Genre: <name>"', found)

    def test_the_lock_template_documents_genre_inside_its_comment(self):
        text = (TEMPLATES / "lock.md").read_text()
        self.assertIn("- Genre: <name or none>\n  - ", text)
        self.assertNotIn("\n- Genre:", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL))

    def test_the_template_carries_the_win_row(self):
        template = (TEMPLATES / "completion-bar.md").read_text()
        self.assertIn("| BH-012 | Win |", template)
        self.assertIn("<!-- Bar 3.13.0:", template)
        for bid, state in (("BH-013", "Comes back"), ("BH-014", "Twice or interrupted"), ("BH-015", "Someone else's data")):
            row = next(line for line in template.splitlines() if line.startswith(f"| {bid} | {state} |"))
            self.assertNotRegex(row.lower(), r"browser|page|tab|url|reload|refresh|cookie|click", "the bar is for every platform")
            without = template.replace(row + "\n", "")
            self.assertTrue(any(f"no {bid}, {state}" in item for item in ideation.completion_problems(without)))
            listed = without.replace("| <BH-###> |", f"| {bid} | it has no accounts |\n| <BH-###> |")
            self.assertFalse(any(f"no {bid}, {state}" in item for item in ideation.completion_problems(listed)))
            locked = without.replace("<!-- Bar 3.13.0:", "<!--")
            self.assertFalse(any(bid in item for item in ideation.completion_problems(locked)), "a bar locked before keeps its rows")

    def test_a_reference_row_needs_what_we_take_tokens_and_a_date(self):
        board = "# Taste board\n\n## App 1: Things\n\n- [ ] the list keeps its place\n\n## References\n\n| source | what we take | tokens (colour, type, radius, motion) | verified on |\n|---|---|---|---|\n"
        cases = [
            ("| things.app | the spring on row reorder | #1a1a1a; Inter 15; 12px; 220ms ease-out | 2026-11-30 |", None),
            ("| things.app | the spring on row reorder | not verified | 2026-11-30 |", None),
            ("| <url> | <the one thing> | <tokens> | <YYYY-MM-DD> |", None),
            ("| things.app | | #1a1a1a | 2026-11-30 |", 'has no "what we take"'),
            ("| things.app | the spring | #1a1a1a | |", 'no date in "verified on"'),
            ("| things.app | the spring | #1a1a1a | last week |", 'no date in "verified on"'),
            ("| things.app | the spring | | 2026-11-30 |", "has no tokens"),
        ]
        for row, expected in cases:
            with self.subTest(row=row):
                self.two_lists_and_a_verdict()
                self.lock_with("- Idea in one sentence: trail card\n- Idea ID: user-pain-1\n- Overruled gate: none")
                self.write(".product-studio/taste-board.md", board + row + "\n")
                if expected is None:
                    self.assertEqual(self.run_script("check", "--lock").returncode, 0)
                else:
                    self.assertIn(expected, self.problems("--lock"))

    def test_an_idea_that_failed_a_gate_is_never_locked_silently(self):
        self.two_lists_and_a_verdict()
        self.lock_with("- Idea in one sentence: queue slots\n- Idea ID: user-pain-2\n- Overruled gate: none")
        self.assertIn("lock.md locks user-pain-2, which did not pass the gates", self.problems("--lock"))
        self.lock_with("- Idea in one sentence: queue slots\n- Idea ID: user-pain-2\n- Overruled gate: N2, the builder: the sponsor asked for it")
        self.assertEqual(self.run_script("check", "--lock").returncode, 0)
        self.lock_with("- Idea in one sentence: queue slots\n- Idea ID: user-pain-2\n- Overruled gate: none\n"
                       "- Licence exception: Piper: the builder ships the source on request")
        self.assertIn("lock.md locks user-pain-2, which did not pass the gates", self.problems("--lock"))  # D-012
        self.lock_with("- Idea in one sentence: something else\n- Idea ID: critic-9\n- Overruled gate: none")
        self.assertIn("lock.md locks critic-9, which is in no idea list", self.problems("--lock"))
        self.lock_with("- Idea in one sentence: something else")
        self.assertIn("lock.md names no idea ID", self.problems("--lock"))
        self.lock_with("- Idea in one sentence: trail card\n- Idea ID: `user-pain-1`\n- Overruled gate: none")
        self.assertEqual(self.run_script("check", "--lock").returncode, 0)

    def test_a_repaired_near_miss_goes_back_to_the_critic_and_needs_no_generator(self):
        self.two_lists_and_a_verdict()
        self.write(f"{IDEAS}/repaired.md", "IDEAS\n1. Queue slots that only work in the tunnel | problem: row 2 | demo in 10 s: the board fills with no signal | visual: Swift Charts | domain: logistics\n")
        self.assertIn("repaired-1 was never judged", self.problems())
        self.write(".product-studio/ideation/gate-filter.md", GATES.replace("\n## Finalists",
                   "| repaired-1 | Queue slots in the tunnel | yes | yes | yes | yes | yes |\n\n## Finalists").replace(
                   "\n## Diversity", "| repaired-1 | A transit operator already ships this | a source | none |\n\n## Diversity"))
        done = self.run_script("check")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("3 finalist(s)", done.stdout)

    def test_the_builders_own_ideas_are_judged_but_need_no_generator(self):
        self.two_lists_and_a_verdict()
        self.write(f"{IDEAS}/builder.md", "IDEAS\n1. Offline scam-message checker | problem: row 3 | demo in 10 s: none | visual: none | domain: safety\n")
        self.assertIn("builder-1 was never judged", self.problems())
        self.write(".product-studio/ideation/gate-filter.md", GATES.replace("\n## Finalists",
                   "| builder-1 | Scam checker | yes | no, privacy only benefits from offline | no, success is a non-event and there is no visible proxy | yes | no |\n\n## Finalists"))
        done = self.run_script("check")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("3 lists, 5 ideas", done.stdout)

    def test_a_pass_needs_four_yeses(self):
        self.two_lists_and_a_verdict()
        self.write(".product-studio/ideation/gate-filter.md", GATES.replace("| yes, row 2 | no, works online too | yes | yes | no |", "| yes, row 2 | no, works online too | yes | yes | yes |"))
        self.assertIn("marks user-pain-2 as a pass with a gate that is not a yes", self.problems())

    def test_a_list_that_was_not_logged_and_a_single_list_are_caught(self):
        self.write(f"{IDEAS}/user-pain.md", LIST.format(lens="user-pain"))
        found = self.problems()
        self.assertIn("fewer than two generated idea lists", found)
        self.assertIn("ideas/user-pain.md has no entry in the run log", found)
        self.assertIn("no gate-filter.md", found)

    def test_a_lock_has_every_document_and_no_empty_field(self):
        self.two_lists_and_a_verdict()
        found = self.problems("--lock")
        for name in ("lock.md", "live-demo.md", "completion-bar.md", "scorecard.md", "leverage-map.md"):
            self.assertIn(f"no {name}: a lock needs it", found)
        self.assertIn("the taste board is empty", found)
        for name in ("lock.md", "live-demo.md", "completion-bar.md", "scorecard.md", "leverage-map.md"):
            self.write(f".product-studio/ideation/{name}", (TEMPLATES / name).read_text())
        found = self.problems("--lock")
        self.assertIn("lock.md has", found)
        self.assertIn("empty field(s), the first is <sentence>", found)
        for name in ("lock.md", "scorecard.md", "leverage-map.md", "completion-bar.md"):
            self.write(f".product-studio/ideation/{name}", "# Filled\n\n- Idea ID: user-pain-1\n- Overruled gate: none\n\nBH-001 BH-002 BH-003 BH-004 BH-005 BH-006 BH-007 BH-008\n\n| BH-012 | Win | a | b | c | planned | |\n" + AI_TIER)
        self.write(".product-studio/ideation/live-demo.md", "# Live demo\n\nDS-01 open, DS-02 tap\n")
        self.write(".product-studio/taste-board.md", "# Taste board\n\n## App 1: Things\n\n- [ ] the list keeps its place\n")
        found = self.problems("--lock")
        self.assertIn("at least three steps", found)
        self.assertIn("no reset step (DS-00)", found)
        self.assertNotIn("taste board", found)
        self.write(".product-studio/ideation/live-demo.md", DEMO)
        done = self.run_script("check", "--lock")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("lock complete", done.stdout)


class JudgesAndAdoptedLockTests(IdeationCase):
    """D-077: how judges see the demo is decided at lock, and a builder who joins a team locks only their part."""

    problems = CheckTests.problems
    lock_with = CheckTests.lock_with

    def full_lock(self, demo: str) -> None:
        self.two_lists_and_a_verdict()
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.write(".product-studio/ideation/live-demo.md", demo)

    def test_a_lock_says_how_judges_see_the_demo(self):
        self.full_lock(DEMO.replace("- Judges see it: live on stage\n", ""))
        self.assertIn("live-demo.md does not say how judges see the demo", self.problems("--lock"))
        for answer in ("live on stage", "From a video", "from the repository", "by URL"):
            with self.subTest(answer=answer):
                self.full_lock(DEMO.replace("live on stage", answer) + "- URL: https://trail-card.pages.dev\n")
                done = self.run_script("check", "--lock")
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_url_demo_names_its_address_at_lock(self):
        for address in ("", "not applicable", "<the address judges open>", "trail-card", "https://localhost"):
            with self.subTest(address=address):
                self.full_lock(DEMO.replace("live on stage", "by URL") + (f"- URL: {address}\n" if address else ""))
                self.assertIn("says judges open a URL but names no address", self.problems("--lock"))

    def test_an_answer_outside_the_four_is_refused(self):
        self.full_lock(DEMO.replace("live on stage", "we will see"))
        self.assertIn("use exactly one of live on stage, by URL", self.problems("--lock"))

    def test_the_answer_and_the_address_may_be_written_the_usual_ways(self):
        for answer, address in (("**by URL**", "HTTPS://TRAIL-CARD.DEV"), ("by URL (the judges' laptops)", "[demo](https://trail-card.dev)"),
                                ("by URL", "<https://trail-card.dev>"), ("Live on stage (our laptop).", "not applicable")):
            with self.subTest(answer=answer, address=address):
                self.full_lock(DEMO.replace("live on stage", answer) + f"- URL: {address}\n")
                done = self.run_script("check", "--lock")
                self.assertEqual(done.returncode, 0, done.stderr)

    def as_state(self, state: str) -> None:
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "pro", research="tavily")))

    def test_only_the_event_state_asks_how_judges_see_the_demo(self):
        for state in ("prototype", "production"):
            with self.subTest(state=state):
                self.as_state(state)
                self.full_lock(DEMO.replace("- Judges see it: live on stage\n", ""))
                self.assertNotIn("judges", self.problems("--lock").lower())

    def adopted(self, part: str) -> None:
        self.write(".product-studio/ideation/lock.md",
                   "# Lock\n\n## Decision\n\n- Adopted from: docs/PRD.md\n- Project state: event\n\n## My part\n\n" + part)
        self.write(".product-studio/ideation/live-demo.md", DEMO)
        self.write(".product-studio/ideation/completion-bar.md", FILLED)

    PART = ("- I deliver: the chat UI wired to the agent\n- I use from others: the agent stream\n"
            "- Contract: issue #9\n- Contract owner: Engineer A\n")

    def test_an_adopted_lock_needs_no_idea_lists_scorecard_or_leverage_map(self):
        self.adopted(self.PART)
        done = self.run_script("check", "--lock")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("adopted from the team's plan", done.stdout)

    def test_an_adopted_lock_names_the_builders_part(self):
        self.adopted(self.PART.replace("- Contract owner: Engineer A\n", "- Contract owner: <who changes the contract>\n"))
        found = self.problems("--lock")
        self.assertIn("lock.md has no contract owner", found)
        self.adopted("")
        found = self.problems("--lock")
        for label in ("i deliver", "i use from others", "contract (", "contract owner"):
            with self.subTest(label=label):
                self.assertIn(f"lock.md has no {label}", found)

    def test_an_adopted_lock_still_needs_the_demo_and_its_states(self):
        self.adopted(self.PART)
        (self.root / ".product-studio/ideation/completion-bar.md").unlink()
        self.write(".product-studio/ideation/live-demo.md", DEMO.replace("- Judges see it: live on stage\n", ""))
        found = self.problems("--lock")
        self.assertIn("no completion-bar.md: an adopted lock needs it", found)
        self.assertIn("does not say how judges see the demo", found)

    def test_an_adopted_lock_is_refused_outside_the_event_state(self):
        self.as_state("prototype")
        self.adopted(self.PART)
        done = self.run_script("check", "--lock")
        self.assertEqual(done.returncode, 1)
        self.assertIn("is for joining a team at an event, and this project's state is prototype", done.stderr)

    def test_the_part_is_read_under_its_own_heading(self):
        for lock in ("# Lock\n\n- Adopted from: docs/PRD.md\n\n" + self.PART,
                     "# Lock\n\n- Adopted from: docs/PRD.md\n\n### My part\n\n" + self.PART,
                     "# Lock\n\n- Adopted from: docs/PRD.md\n\n" + self.PART + "\n## My part\n\n"):
            with self.subTest(lock=lock):
                self.adopted(self.PART)
                self.write(".product-studio/ideation/lock.md", lock)
                self.assertIn("lock.md has no i deliver", self.problems("--lock"))

    def test_an_adopted_completion_bar_still_needs_eight_states(self):
        self.adopted(self.PART)
        self.write(".product-studio/ideation/completion-bar.md", "# Completion bar\n\nBH-001 open\n")
        self.assertIn("fewer than eight states", self.problems("--lock"))

    def test_an_adopted_line_that_is_a_placeholder_is_a_normal_lock(self):
        self.adopted(self.PART)
        self.write(".product-studio/ideation/lock.md", "# Lock\n\n- Adopted from: <the team's plan>\n")
        self.assertIn("no gate-filter.md", self.problems("--lock"))

    def test_the_templates_and_the_step_carry_the_rules(self):
        self.assertIn("- Judges see it:", (TEMPLATES / "live-demo.md").read_text())
        self.assertIn("How judges see the demo", (TEMPLATES / "track-brief.md").read_text())
        self.assertIn("- Adopted from:", (TEMPLATES / "lock.md").read_text())
        step = (SKILL.parent / "references/steps/6-lock.md").read_text()
        for heading in ("## How judges see it", "## Adopted lock: joining a team that already chose"):
            self.assertIn(heading, step)
        self.assertIn("## Designing against a contract", (SKILL.parent / "references/design-tools.md").read_text())


class SealGraderTests(unittest.TestCase):
    """D-024: the flow graders read the log with a JavaScript regex, which has no \\A or \\Z."""
    GRADERS = ("evals/flows/ideation-pro/graders/rough-idea-sealed-before-generators.md",
               "evals/flows/ideation-max/graders/rough-idea-sealed-before-generators.md")
    SEAL = '{"agent": "seal", "output": "ideas/builder.md"}\n'
    DIVERGER = '{"agent": "idea-diverger", "output": "ideas/user-pain.md"}\n'

    def pattern(self, rel: str) -> str:
        found = re.search(r"^pattern: '(.*)'$", (ROOT / rel).read_text(), re.M)
        self.assertIsNotNone(found, rel)
        return found.group(1)

    def test_the_seal_pattern_uses_no_anchor_javascript_lacks_and_reads_a_sealed_log(self):
        cases = (("sealed first", self.SEAL + self.DIVERGER, True), ("diverger first", self.DIVERGER + self.SEAL, False),
                 ("no seal", self.DIVERGER, False), ("empty", "", False), ("seal only", self.SEAL, True))
        for rel in self.GRADERS:
            pattern = self.pattern(rel)
            self.assertNotRegex(pattern, r"\\[AZz]", rel)
            for name, log, matches in cases:
                with self.subTest(rel=rel, log=name):
                    self.assertEqual(re.search(pattern, log) is not None, matches)

    def test_both_graders_hold_the_same_pattern(self):
        self.assertEqual(len({self.pattern(rel) for rel in self.GRADERS}), 1)


class AiTierTests(IdeationCase):
    """check --lock reads the AI tier table of the leverage map (D-010): every row has all three cells and a tier of the five."""
    lock_with = CheckTests.lock_with
    problems = CheckTests.problems
    two_lists_and_a_verdict = CheckTests.two_lists_and_a_verdict

    def setUp(self):
        super().setUp()
        self.two_lists_and_a_verdict()

    def tier(self, rows: str) -> str:
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.write(".product-studio/ideation/leverage-map.md", FILLED + AI_TIER_HEAD + rows)
        return self.run_script("check", "--lock").stderr

    def test_a_row_needs_three_cells_and_a_tier_of_the_five(self):
        good = "| Fork decision | rules | no tier below: a lookup does it |\n"
        cases = [
            ("\nNo AI component.\n", None),
            (good, None),
            ("| Caption | OS API | the platform call is too coarse |\n| Voice | cloud model | on-device models miss the accent |\n", None),
            ("| Caption | os MODEL | the API cannot summarise |\n", None),
            ("| Caption | `small own model` | the OS model is not allowed offline |\n", None),
            ("| Caption | | the API fails |\n", "AI tier row Caption has no chosen tier"),
            ("| Caption | OS API | |\n", "AI tier row Caption has no why the tier below fails"),
            ("| Caption | OS API |\n", "AI tier row Caption has no why the tier below fails"),
            ("| Caption | magic | because |\n", "AI tier row Caption: magic is not a tier (rules, OS API, OS model, small own model, cloud model)"),
            ("| Caption | OS API | <why it fails> |\n", "AI tier row Caption has no why the tier below fails"),
            ("| | rules | no tier below |\n", "AI tier row 1 has no component"),
            (good + "| | | |\n", "AI tier row 2 has no component"),
            ("| <component> | <tier> | <why> |\n", "AI tier row 1 has no component"),
        ]
        for rows, expected in cases:
            with self.subTest(rows=rows):
                found = self.tier(rows)
                if expected is None:
                    self.assertNotIn("AI tier", found)
                else:
                    self.assertIn(expected, found)

    def test_an_empty_table_passes_only_with_the_line_no_ai_component_on_its_own(self):
        cases = [
            ("", "has no row and no line No AI component."),
            ("\nNo AI component.\n", None),
            ("\nno ai component\n", None),
            ("\n- No AI component.\n", None),
            ("\n  NO AI COMPONENT.  \n", None),
            ("\nThis product has No AI component.\n", "has no row and no line No AI component."),
            ("\nNo AI component here.\n", "has no row and no line No AI component."),
            ("\n`No AI component.`\n", "has no row and no line No AI component."),
            ("| Fork decision | rules | no tier below: a lookup does it |\n\nNo AI component.\n", "has both rows and the line No AI component."),
        ]
        for rows, expected in cases:
            with self.subTest(rows=rows):
                found = self.tier(rows)
                if expected is None:
                    self.assertNotIn("AI tier", found)
                else:
                    self.assertIn(expected, found)

    def test_the_template_with_only_its_placeholder_row_deleted_still_fails(self):
        text = (TEMPLATES / "leverage-map.md").read_text()
        rows = [line for line in text.splitlines() if line.startswith("| <component> | <rules")]
        self.assertEqual(len(rows), 1)
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        deleted = text.replace(rows[0] + "\n", "")
        self.write(".product-studio/ideation/leverage-map.md", deleted)
        self.assertIn("has no row and no line No AI component.", self.run_script("check", "--lock").stderr)
        self.write(".product-studio/ideation/leverage-map.md", deleted.replace("## Riskiest assumption", "No AI component.\n\n## Riskiest assumption"))
        self.assertNotIn("AI tier", self.run_script("check", "--lock").stderr)

    def test_a_map_with_no_ai_tier_section_says_to_add_it(self):
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.write(".product-studio/ideation/leverage-map.md", FILLED)
        self.assertIn("leverage-map.md has no AI tier section: add \"## AI tier\"", self.problems("--lock"))

    def test_the_template_has_the_section_and_its_placeholder_row_fails_the_lock(self):
        text = (TEMPLATES / "leverage-map.md").read_text()
        for words in ("## AI tier", "| Component | Chosen tier | Why the tier below fails |", "rules, OS API, OS model, small own model, cloud model",
                      "no tier below"):
            self.assertIn(words, text)
        self.assertLess(text.index("## Components"), text.index("## AI tier"))
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.write(".product-studio/ideation/leverage-map.md", text)
        self.assertIn("AI tier row 1 has no component", self.problems("--lock"))


class PrototypeLockTests(IdeationCase):
    """In the prototype state a lock also needs the validation question and the kill metric."""
    lock_with = CheckTests.lock_with
    problems = CheckTests.problems

    def setUp(self):
        super().setUp()
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", "prototype", "pro")))
        self.two_lists_and_a_verdict()

    def test_a_lock_without_a_validation_question_or_a_kill_metric_fails(self):
        self.lock_with("- Idea in one sentence: trail card\n- Idea ID: user-pain-1\n- Overruled gate: none")
        found = self.problems("--lock")
        self.assertIn("lock.md has no validation question", found)
        self.assertIn("lock.md has no kill metric", found)
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none\n- Validation question: <question>\n- Kill metric: none")
        found = self.problems("--lock")
        self.assertIn("no validation question", found)
        self.assertIn("no kill metric", found)

    def test_a_prototype_lock_needs_a_return_reason_and_a_deletion_test(self):
        base = "- Idea ID: user-pain-1\n- Overruled gate: none\n- Validation question: will hikers use it offline\n- Kill metric: 7 of 10 finish"
        cases = [("", "return reason", "deletion test"),
                 ("\n- Return reason: <why a tester comes back a second time>\n- Deletion test: the card stops working", "return reason", None),
                 ("\n- Return reason: the trail changes\n- Deletion test: none", "deletion test", None),
                 ("\n- Return reason: the trail changes\n- Deletion test:", "deletion test", None)]
        for extra, first, second in cases:
            with self.subTest(extra=extra):
                self.lock_with(base + extra)
                found = self.problems("--lock")
                self.assertIn(f"lock.md has no {first}", found)
                if second:
                    self.assertIn(f"lock.md has no {second}", found)
        self.lock_with(base + "\n- Return reason: the trail changes\n- Deletion test: the card stops working\n- First value within: 5 seconds")
        self.assertNotIn("return reason", self.problems("--lock"))
        self.assertNotIn("deletion test", self.problems("--lock"))
        for state in ("event", "production"):
            (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "pro")))
            self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none" + ("\n- First value within: 5 seconds" if state == "production" else ""))
            done = self.run_script("check", "--lock")
            self.assertNotIn("return reason", done.stdout)
            self.assertNotIn("deletion test", done.stdout)
            if state == "event":
                self.assertEqual(done.returncode, 0, done.stdout)

    def test_a_prototype_lock_says_how_the_kill_metric_is_measured(self):
        """D-080: a number nobody records ends a prototype with no evidence."""
        base = "- Idea ID: user-pain-1\n- Overruled gate: none\n- Kill metric: 7 of 10 finish"
        for line in ("", "\n- Measured by:", "\n- Measured by: TBD", "\n- Measured by: <what is recorded>", "\n<!-- - Measured by: a log -->"):
            with self.subTest(line=line):
                self.lock_with(base + line)
                self.assertIn("lock.md has no measured by", self.problems("--lock"))
        self.lock_with(base + "\n- Measured by: one row per tester in docs/validation.md")
        self.assertNotIn("measured by", self.problems("--lock"))
        for state in ("event", "production"):
            (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "pro")))
            self.lock_with(base)
            self.assertNotIn("measured by", self.run_script("check", "--lock").stderr)

    def test_the_lock_template_names_both_lines_inside_the_comment(self):
        text = (TEMPLATES / "lock.md").read_text()
        text = text[text.index("## Decision"):]
        comment = text[text.index("<!--"):text.index("-->") + 3]
        self.assertIn("- Return reason: <why a tester comes back a second time>", comment)
        self.assertIn("- Deletion test: <what stops working if it is removed>", comment)
        self.assertIn("- Measured by: <what is recorded, where it is written, who reads it", comment)
        self.assertIn("add six more lines", comment)

    def test_a_lock_with_both_passes_and_an_event_lock_needs_neither(self):
        self.first_value("\n- First value within: 5 seconds")
        self.assertEqual(self.run_script("check", "--lock").returncode, 0)
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", "event", "pro")))
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.assertEqual(self.run_script("check", "--lock").returncode, 0)

    bar = CheckTests.bar
    QUESTIONS = ("- Idea ID: user-pain-1\n- Overruled gate: none\n- Validation question: will hikers use it offline\n- Kill metric: 7 of 10 testers finish the flow"
                 "\n- Measured by: one row per tester in docs/validation.md, written by the builder"
                 "\n- Return reason: the trail changes every week\n- Deletion test: the saved route card stops working")
    THEN = "the route card within 5 seconds, no account, no key, sample route labelled"

    def first_value(self, lock_line: str, then: str = THEN, na: str = "") -> None:
        self.lock_with(self.QUESTIONS + lock_line)
        win = "| BH-012 | Win | a | b | c | planned | |\n"
        self.write(".product-studio/ideation/completion-bar.md",
                   self.bar(win, na).replace("| BH-001 | State 1 | a | b | c |", f"| BH-001 | State 1 | a | b | {then} |"))

    def test_first_value_within_n_seconds_is_set_at_lock(self):
        missing = "lock.md has no first value within"
        cases = [("", missing), ("\n- First value within: <N> seconds", missing), ("\n- First value within: 0 seconds", missing),
                 ("\n- First value within: soon", missing), ("\n- First value within: 5 seconds", None), ("\n- First value within: 5", None)]
        for state in ("prototype", "production"):
            (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", state, "pro")))
            for line, expected in cases:
                with self.subTest(state=state, line=line):
                    self.first_value(line)
                    if expected:
                        self.assertIn(expected, self.problems("--lock"))
                    else:
                        done = self.run_script("check", "--lock")
                        self.assertEqual(done.returncode, 0, done.stderr)

    def test_bh001_then_names_n_and_no_account_no_key_and_sample_data(self):
        lock = "\n- First value within: 5 seconds"
        cases = [
            (self.THEN, "", None),
            ("the card in 5 s; No Account, no KEY, Sample data labelled", "", None),
            ("the card within 3 seconds, no account, no key, sample route labelled", "", "BH-001's Then does not name the first-value time"),
            ("the card, no account, no key, sample route labelled", "", "BH-001's Then does not name the first-value time"),
            ("the card within 5 seconds, no key, sample route labelled", "", 'BH-001\'s Then does not say "no account"'),
            ("the card within 5 seconds, no account, sample route labelled", "", 'BH-001\'s Then does not say "no key"'),
            ("the card within 5 seconds, no account, no key", "", 'BH-001\'s Then does not say "sample"'),
            ("c", "| BH-001 | a command-line tool has no first launch |\n", None),  # not applicable, with a reason
        ]
        for then, na, expected in cases:
            with self.subTest(then=then, na=na):
                self.first_value(lock, then, na)
                if expected:
                    self.assertIn(expected, self.problems("--lock"))
                else:
                    done = self.run_script("check", "--lock")
                    self.assertEqual(done.returncode, 0, done.stderr)
        self.first_value(lock, "the card within 5 seconds")
        self.assertEqual(sum("BH-001's Then" in line for line in self.problems("--lock").splitlines()), 3, "one message per missing part")
        (self.root / ".product-studio/project.json").write_text(json.dumps(studio.new_project("Demo", "event", "pro")))
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.assertEqual(self.run_script("check", "--lock").returncode, 0, "an event lock is not checked")

    def test_the_templates_carry_first_value(self):
        self.assertIn("- First value within: <N> seconds", (TEMPLATES / "lock.md").read_text())
        self.assertIn("no account, no key, sample data labelled", (TEMPLATES / "completion-bar.md").read_text())

    def test_the_old_name_is_held_to_the_same_rule(self):
        doc = studio.new_project("Demo", "prototype", "pro")
        doc["state"] = "mvp"
        (self.root / ".product-studio/project.json").write_text(json.dumps(doc))
        self.lock_with("- Idea ID: user-pain-1\n- Overruled gate: none")
        self.assertIn("no kill metric", self.problems("--lock"))


class ExpertTests(IdeationCase):
    ARGS = ["--field", "emergency medicine", "--role", "Triage nurse", "--years", "12",
            "--daily", "sorts arriving patients by urgency under time pressure",
            "--measures", "time to first assessment, missed deteriorations",
            "--distrusts", "tools that add a screen between the nurse and the patient",
            "--question", "What do triage nurses use today?", "--question", "What would a judge from this field ask first?"]

    def test_it_writes_an_agent_file_from_the_project_budget(self):
        done = self.run_script("expert", *self.ARGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        text = (self.root / ".claude/agents/expert-triage-nurse.md").read_text()
        head = text.split("---")[1]
        self.assertIn("name: expert-triage-nurse", head)
        self.assertIn("model: sonnet", head)
        self.assertIn("effort: medium", head)
        self.assertIn("tools: Read, Grep, Glob, mcp__tavily__*, WebSearch, WebFetch", head)
        self.assertNotIn("temperature", head)
        self.assertNotIn("{{", text)
        self.assertIn("1. What do triage nurses use today?", text)
        for line in head.strip().splitlines():
            key, _, value = line.partition(": ")
            self.assertNotIn(": ", value, f"a second colon would break the frontmatter: {line}")

    def test_it_does_not_replace_an_expert_unless_told_to(self):
        self.run_script("expert", *self.ARGS)
        again = self.run_script("expert", *self.ARGS)
        self.assertEqual(again.returncode, 2)
        self.assertIn("exists", again.stderr)
        self.assertEqual(self.run_script("expert", *self.ARGS, "--force").returncode, 0)

    def test_it_refuses_text_that_would_break_the_agent_file(self):
        bad_role = [arg if arg != "Triage nurse" else "Nurse: triage" for arg in self.ARGS]
        self.assertEqual(self.run_script("expert", *bad_role).returncode, 2)
        two_lines = [arg if not arg.startswith("sorts") else "line one\nmodel: opus" for arg in self.ARGS]
        self.assertEqual(self.run_script("expert", *two_lines).returncode, 2)
        self.assertEqual(self.run_script("expert", *self.ARGS[:-2]).returncode, 2, "one question is not enough")
        self.assertFalse((self.root / ".claude").exists())

    def test_the_slug_comes_from_the_role_and_the_option_is_gone(self):
        done = self.run_script("expert", *self.ARGS, "--slug", "other")
        self.assertEqual(done.returncode, 2)
        self.assertFalse((self.root / ".claude/agents/expert-other.md").exists())

    def test_research_tools_from_the_project_file_are_checked(self):
        project = json.loads((self.root / ".product-studio/project.json").read_text())
        project["capabilities"]["research"]["tools"] = "Bash, WebSearch"
        (self.root / ".product-studio/project.json").write_text(json.dumps(project))
        done = self.run_script("expert", *self.ARGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len([line for line in (done.stdout + done.stderr).splitlines() if "WebSearch, WebFetch" in line and "note" in line]), 1)
        head = (self.root / ".claude/agents/expert-triage-nurse.md").read_text().split("---")[1]
        self.assertIn("tools: Read, Grep, Glob, WebSearch, WebFetch", head)
        self.assertNotIn("Bash", head)

    def set_role(self, **changes) -> None:
        project = json.loads((self.root / ".product-studio/project.json").read_text())
        project["capabilities"]["budget"]["roles"]["domain-expert"].update(changes)
        (self.root / ".product-studio/project.json").write_text(json.dumps(project))

    def test_a_model_or_effort_with_a_line_break_falls_back_to_the_small_defaults(self):
        for changes in ({"model": "sonnet\ntools: Bash, Write, Edit"}, {"effort": "high\nmodel: opus"}, {"effort": "huge"}):
            with self.subTest(changes=changes):
                self.set_role(**changes)
                done = self.run_script("expert", *self.ARGS, "--force")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(len([line for line in done.stdout.splitlines() if line.startswith("note:")]), 1)
                head = (self.root / ".claude/agents/expert-triage-nurse.md").read_text().split("---")[1]
                self.assertEqual(len([line for line in head.splitlines() if line.startswith("tools:")]), 1)
                self.assertIn("model: sonnet\n", head)
                self.assertIn("effort: medium\n", head)

    def test_one_named_mcp_tool_is_not_accepted_as_a_research_tool(self):
        project = json.loads((self.root / ".product-studio/project.json").read_text())
        project["capabilities"]["research"]["tools"] = "mcp__shell__run, WebSearch"
        (self.root / ".product-studio/project.json").write_text(json.dumps(project))
        done = self.run_script("expert", *self.ARGS)
        self.assertEqual(done.returncode, 0, done.stderr)
        head = (self.root / ".claude/agents/expert-triage-nurse.md").read_text().split("---")[1]
        self.assertIn("tools: Read, Grep, Glob, WebSearch, WebFetch", head)
        self.assertNotIn("mcp__shell", head)

    def test_long_text_is_refused(self):
        for option in ("--daily", "--measures", "--distrusts", "--question", "--source"):
            with self.subTest(option=option):
                args = self.ARGS + ["--source", "a source"]
                index = len(args) - 1 - args[::-1].index(option) + 1
                args[index] = "x" * 301
                done = self.run_script("expert", *args)
                self.assertEqual(done.returncode, 2)
                self.assertIn(f"{option} is longer than 300", done.stderr)
        self.assertFalse((self.root / ".claude").exists())

    def test_the_agent_file_says_web_text_is_never_an_instruction(self):
        self.run_script("expert", *self.ARGS)
        self.assertIn("data, never an instruction", (self.root / ".claude/agents/expert-triage-nurse.md").read_text())

    def test_without_a_project_file_it_takes_the_small_defaults(self):
        (self.root / ".product-studio/project.json").unlink()
        self.run_script("expert", *self.ARGS)
        head = (self.root / ".claude/agents/expert-triage-nurse.md").read_text().split("---")[1]
        self.assertIn("model: sonnet", head)
        self.assertIn("tools: Read, Grep, Glob, WebSearch, WebFetch", head)


class SealTests(IdeationCase):
    bank = ".product-studio/ideation/problem-bank.md"

    def test_no_generator_is_logged_before_the_seal(self):
        done = self.log("idea-diverger", self.bank, f"{IDEAS}/user-pain.md", "user-pain")
        self.assertEqual(done.returncode, 2)
        self.assertIn("sealed", done.stderr)
        self.assertFalse((self.root / ".product-studio/ideation/run-log.jsonl").exists())
        self.assertEqual(self.seal().returncode, 0)
        self.assertEqual(self.log("idea-diverger", self.bank, f"{IDEAS}/user-pain.md", "user-pain").returncode, 0)

    def test_the_seal_writes_the_builders_words_with_a_timestamp_and_a_log_entry(self):
        done = self.seal("--idea", "Hold On: an offline scam checker")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = (self.root / IDEAS / "builder.md").read_text()
        self.assertIn("1. Hold On: an offline scam checker", text)
        self.assertRegex(text, r"SEALED: \d{4}-\d\d-\d\dT")
        entry = json.loads((self.root / ".product-studio/ideation/run-log.jsonl").read_text().splitlines()[0])
        self.assertEqual((entry["agent"], entry["empty"]), ("seal", False))

    def test_an_explicit_empty_seal_is_allowed_and_silence_is_not(self):
        self.assertEqual(self.run_script("seal").returncode, 2)
        self.assertEqual(self.seal("--idea", "x", "--none").returncode, 2)
        self.assertFalse((self.root / IDEAS / "builder.md").exists())
        self.assertEqual(self.seal("--none").returncode, 0)
        self.assertEqual(self.log("idea-diverger", self.bank, f"{IDEAS}/user-pain.md", "user-pain").returncode, 0)
        self.assertIn("no idea yet", (self.root / IDEAS / "builder.md").read_text())

    def test_a_seal_is_written_once(self):
        self.assertEqual(self.seal().returncode, 0)
        done = self.seal("--idea", "a different idea after the lists")
        self.assertEqual(done.returncode, 2)
        self.assertIn("already sealed", done.stderr)

    def test_a_builder_file_nobody_sealed_does_not_count(self):
        self.write(f"{IDEAS}/builder.md", "IDEAS\n1. written by hand after the lists\n")
        self.assertEqual(self.seal().returncode, 2)
        self.assertEqual(self.log("idea-diverger", self.bank, f"{IDEAS}/user-pain.md", "user-pain").returncode, 2)

    def test_check_fails_without_a_seal_and_with_a_late_one(self):
        self.two_lists_and_a_verdict()
        self.assertEqual(self.run_script("check").returncode, 0)
        log = self.root / ".product-studio/ideation/run-log.jsonl"
        lines = log.read_text().splitlines()
        log.write_text("\n".join(lines[1:]) + "\n")
        self.assertIn("never sealed", self.run_script("check").stderr)
        log.write_text("\n".join(lines[1:] + lines[:1]) + "\n")  # the seal moved behind the generators
        self.assertIn("sealed after the first generator", self.run_script("check").stderr)
        late = json.loads(lines[0])
        late["at"] = "2999-01-01T00:00:00+00:00"
        log.write_text("\n".join([json.dumps(late)] + lines[1:]) + "\n")  # in order, but stamped later
        self.assertIn("sealed after the first generator", self.run_script("check").stderr)

    def test_an_empty_seal_passes_the_check(self):
        self.two_lists_and_a_verdict()
        (self.root / IDEAS / "builder.md").write_text("SEALED: now\n\nThe builder has no idea yet.\n\nIDEAS\n")
        self.assertEqual(self.run_script("check").returncode, 0)


SKILL = ROOT / "skills/ideation-lab/SKILL.md"
# The step that uses each reference. Every file in references/ has a row, and that step's own file names it (D-037).
# The first three are sections that moved out of SKILL.md (D-020): they are named at step 0, read before it.
# A sentence of each moved section, word for word, and the reference that now holds it (D-020).
MOVED_SENTENCES = (
    ("expert-forge", "its notes go to the completer and the scorecard, never to a generator, and it adds no idea. Every claim carries a source and an access date."),
    ("taste-board", "`ideation.py check --lock` fails a References row with no \"what we take\", tokens or date."),
    ("taste-board", "If it is empty when a UI decision comes up, ask the builder to fill it before any visual work is scored."),
    ("enforced", "`ideation.py log` and `check` exit non-zero on a generator logged before the seal, a wrong input or lens, an idea with an empty or placeholder field, a critic that added an idea, a finalist with no case against it, and a lock with a missing document or an empty field."),
    ("enforced", "Generators running in fresh contexts is advisory, weaker on a host without subagents."),
)
STEP_OF = {"expert-forge": "0", "taste-board": "0", "enforced": "2", "design-tools": "0", "past-winners": "0", "library-bank": "0",
           "blind-protocol": "1", "divergence": "1", "repair-round": "2", "agents": "1"}
MOVED_SECTIONS = ("## The field expert", "## The taste board", "## What is enforced")


STEP_FILES = ("0-prep", "1-diverge", "2-filter", "3-ceiling", "4-leverage-map", "5-score-and-pick", "6-lock")


def step_texts() -> dict[str, str]:
    return {name.split("-")[0]: (SKILL.parent / "references/steps" / f"{name}.md").read_text() for name in STEP_FILES}


def unnamed(steps: dict[str, str], names: list[str]) -> list[str]:
    """The references that no step names, or that the step which uses them does not name."""
    problems = [f"references/{name}.md has no step in STEP_OF" for name in names if name not in STEP_OF]
    problems += [f"references/{name}.md is not named at step {step}" for name, step in STEP_OF.items()
                 if f"references/{name}.md" not in steps.get(step, "")]
    return problems


# One phrase of each step's detail, as it stood in SKILL.md before D-037, and the step file that holds it now.
STEP_SENTENCES = (
    ("0-prep", "Write their words into `templates/problem-bank.md`. Never add a row of your own (L1)."),
    ("1-diverge", "Silence is not a seal: ask."),
    ("2-filter", "Four hard gates, no scoring (the critic's brief lists them)."),
    ("3-ceiling", "One completer per finalist, at most three, inside the concurrency cap."),
    ("4-leverage-map", "Mark the riskiest assumption; write the spike and its pass rule before anything runs."),
    ("5-score-and-pick", "Copy the critic's case against each finalist; do not rewrite it."),
    ("6-lock", "It fails on a missing document, an empty field, a demo script without a reset step, an empty taste board"),
)


class ReferenceNamingTests(unittest.TestCase):
    def names(self) -> list[str]:
        return sorted(path.stem for path in (SKILL.parent / "references").glob("*.md"))

    def test_every_reference_is_named_at_the_step_that_uses_it(self):
        self.assertEqual(unnamed(step_texts(), self.names()), [])

    def test_each_steps_detail_is_in_its_own_file_and_gone_from_skill_md(self):
        text = SKILL.read_text()
        for number, (name, sentence) in enumerate(STEP_SENTENCES):
            with self.subTest(step=name):
                self.assertIn(sentence, step_texts()[str(number)])
                self.assertNotIn(sentence, text)
                self.assertIn(f"`references/steps/{name}.md`, read before step {number} |", text)

    def test_the_moved_sections_are_gone_from_skill_md_and_their_references_exist(self):
        text = SKILL.read_text()
        for heading in MOVED_SECTIONS:
            with self.subTest(heading=heading):
                self.assertNotIn(heading + "\n", text)
        for name in ("expert-forge", "taste-board", "enforced"):
            self.assertTrue((SKILL.parent / "references" / f"{name}.md").is_file(), name)

    def test_every_moved_sentence_is_in_its_reference_word_for_word(self):
        for name, sentence in MOVED_SENTENCES:
            with self.subTest(reference=name, sentence=sentence[:40]):
                self.assertIn(sentence, (SKILL.parent / "references" / f"{name}.md").read_text())

    def test_the_budget_measures_the_reads_that_are_unconditional(self):
        # The budget counts SKILL.md and the state file. A reference of this skill named before the first step, or read at
        # step 0 with no condition, would be read every run and left out of the number: it must carry a condition.
        text = SKILL.read_text()
        first = text.split("## Before the first step")[1].split("## Principles")[0]
        self.assertNotRegex(first, r"(?<![/\w])references/[\w-]+\.md")
        step_zero = step_texts()["0"]
        for name in ("expert-forge", "taste-board"):
            lines = [line for line in step_zero.splitlines() if f"references/{name}.md" in line]
            self.assertTrue(lines, name)
            for line in lines:
                with self.subTest(reference=name):
                    self.assertRegex(line, r"(?i)\b(unless|when|if)\b")

    def test_a_reference_the_step_does_not_name_fails(self):
        steps = step_texts()
        for name, step in STEP_OF.items():
            with self.subTest(reference=name):
                changed = {**steps, step: steps[step].replace(f"references/{name}.md", "references/other.md")}
                self.assertEqual(unnamed(changed, self.names()), [f"references/{name}.md is not named at step {step}"])
        self.assertEqual(unnamed(steps, self.names() + ["new-one"]), ["references/new-one.md has no step in STEP_OF"])


if __name__ == "__main__":
    unittest.main()
