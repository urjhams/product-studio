"""Tests for the citation check (spec P1-7): an id cited in a tracked file must resolve in the registers."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/review-loop/templates/scripts/citation_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import citation_check  # noqa: E402

sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import studio  # noqa: E402


class PureTests(unittest.TestCase):
    def test_which_citations_are_found(self):
        known = {"D-001", "A-002", "BH-004", "Q-003"}
        table = [
            ("# see (D-001), (A-002), (BH-004) and (Q-003)", []),
            ("# (D-012) is not logged", [("f", "D-012")]),
            ("# (BH-009) (BH-009)", [("f", "BH-009")]),
            ("# BH-009 in a test name, not in parentheses", []),
            ("# (X-001) is not an id of ours", []),
        ]
        for text, expected in table:
            with self.subTest(text=text):
                self.assertEqual(citation_check.unresolved({"f": text}, known), expected)

    def test_the_message_names_the_file_the_id_and_the_fix(self):
        self.assertIn("src/a.py: D-012", citation_check.message("src/a.py", "D-012"))
        self.assertIn("studio.py decide", citation_check.message("src/a.py", "D-012"))
        self.assertIn("docs/agent/BEHAVIORS.md", citation_check.message("src/a.py", "BH-004"))


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)

    def project(self, state):
        doc = studio.new_project("Demo", state, "max")
        (self.repo / ".product-studio").mkdir(exist_ok=True)
        (self.repo / ".product-studio/project.json").write_text(json.dumps(doc))

    def check(self):
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True)
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.repo)], capture_output=True, text=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_production_fails_on_an_unresolved_id_and_names_it(self):
        self.project("production")
        self.write("src/a.py", "# why: (D-012)\n")
        done = self.check()
        self.assertEqual(done.returncode, 1)
        self.assertIn("src/a.py: D-012", done.stderr)

    def test_production_passes_when_every_register_holds_its_id(self):
        self.project("production")
        self.write("docs/agent/DECISIONS.md", "# Decisions\n\n## D-012 · 2026-11-30 · x\n\n## A-002 · 2026-11-30 · y\n")
        self.write("docs/agent/BEHAVIORS.md", "## BH-004 empty state\n")
        self.write("docs/agent/OPEN_QUESTIONS.md", "## Q-003 which lane\n")
        self.write("src/a.py", "# (D-012) (A-002) (BH-004) (Q-003)\n")
        self.assertEqual(self.check().returncode, 0)

    def test_event_and_prototype_do_not_check(self):
        for state in ("event", "prototype"):
            with self.subTest(state=state):
                self.project(state)
                self.write("src/a.py", "# (D-012)\n")
                self.assertEqual(self.check().returncode, 0)

    def test_the_registers_and_other_markdown_are_not_scanned(self):
        self.project("production")
        self.write("docs/notes.md", "we cited (D-999) once\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_decision_logged_with_studio_py_resolves(self):
        self.project("production")
        new_id = studio.decide(self.repo, "use sqlite", "it ships with python")
        self.write("src/a.py", f"# ({new_id})\n")
        done = self.check()
        self.assertEqual(done.returncode, 0, done.stderr)


class ProfileTests(unittest.TestCase):
    def test_citations_are_all_in_production_only(self):
        self.assertEqual({s: studio.compile_profile(s)["gates"]["citations"] for s in studio.PRESETS},
                         {"event": "off", "prototype": "off", "production": "all"})
        old = {"merge_policy": "ask", "review": {"lenses": ["correctness"]}}
        self.assertEqual(studio.compile_profile("production", old)["gates"]["citations"], "all", "a version 2 file gets the default")
        with self.assertRaises(ValueError):
            studio.compile_profile("production", {"gates": {"citations": "sometimes"}})


if __name__ == "__main__":
    unittest.main()
