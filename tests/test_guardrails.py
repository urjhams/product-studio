from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("swiftlint"), "swiftlint is not installed")
class SwiftCheckScriptTests(unittest.TestCase):
    """The installed scripts/check.sh, run for real against a scratch Swift project."""

    TEMPLATE = ROOT / "skills/graduate/templates/guardrails/swift"

    def project(self) -> Path:
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        subprocess.run(["git", "init", "-q"], cwd=directory, check=True)
        shutil.copy(self.TEMPLATE / "swiftlint.standard.yml", directory / ".swiftlint.yml")
        shutil.copy(self.TEMPLATE / "swiftlint.ratchet", directory / ".swiftlint.ratchet")
        (directory / "scripts").mkdir()
        shutil.copy(self.TEMPLATE / "check.sh", directory / "scripts/check.sh")
        (directory / "Sources").mkdir()
        (directory / "Sources/Clean.swift").write_text("let answer = 42\n")
        return directory

    def check(self, directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", "scripts/check.sh", *args], cwd=directory, text=True, capture_output=True)

    def test_a_clean_project_passes(self):
        result = self.check(self.project())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("check: pass (0 known violations", result.stdout)

    def test_a_clean_project_passes_with_the_strict_configuration(self):
        directory = self.project()
        shutil.copy(self.TEMPLATE / "swiftlint.strict.yml", directory / ".swiftlint.yml")
        result = self.check(directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("check: pass", result.stdout)

    def test_a_print_fails_with_the_banned_rule(self):
        directory = self.project()
        (directory / "Sources/Loud.swift").write_text('print("x")\n')
        result = self.check(directory)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no_print 0 -> 1", result.stderr)

    def test_a_print_in_a_tests_directory_is_ignored(self):
        directory = self.project()
        (directory / "FooTests").mkdir()
        (directory / "FooTests/LoudTests.swift").write_text('print("x")\n')
        result = self.check(directory)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_baseline_records_existing_debt_and_update_never_raises_it(self):
        directory = self.project()
        (directory / "Sources/Loud.swift").write_text('print("x")\n')
        refused = self.check(directory, "--update")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("refusing to record a higher count", refused.stderr)
        self.assertEqual((directory / ".swiftlint.ratchet").read_text(), "")

        recorded = self.check(directory, "--baseline")
        self.assertEqual(recorded.returncode, 0, recorded.stderr)
        self.assertEqual((directory / ".swiftlint.ratchet").read_text(), "no_print 1\n")
        self.assertEqual(self.check(directory).returncode, 0)

        (directory / "Sources/Louder.swift").write_text('print("y")\n')
        self.assertEqual(self.check(directory).returncode, 1)
        raised = self.check(directory, "--update")
        self.assertEqual(raised.returncode, 1)
        self.assertEqual((directory / ".swiftlint.ratchet").read_text(), "no_print 1\n")

    def test_a_fall_must_be_recorded_with_update(self):
        directory = self.project()
        (directory / ".swiftlint.ratchet").write_text("no_print 1\n")
        fell = self.check(directory)
        self.assertEqual(fell.returncode, 1)
        self.assertIn("no_print fell 1 -> 0", fell.stderr)
        self.assertEqual(self.check(directory, "--update").returncode, 0)
        self.assertEqual((directory / ".swiftlint.ratchet").read_text(), "")

    def test_a_malformed_ratchet_line_is_reported_not_a_traceback(self):
        directory = self.project()
        (directory / ".swiftlint.ratchet").write_text("no_print 1\ngarbage\n")
        result = self.check(directory, "--update")
        self.assertEqual(result.returncode, 1)
        self.assertIn("malformed ratchet line 2", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_an_instruction_file_over_100_lines_fails(self):
        directory = self.project()
        (directory / "AGENTS.md").write_text("line\n" * 100)
        self.assertEqual(self.check(directory).returncode, 0)
        (directory / "AGENTS.md").write_text("line\n" * 101)
        result = self.check(directory)
        self.assertEqual(result.returncode, 1)
        self.assertIn("AGENTS.md has 101 lines", result.stderr)
        self.assertIn("docs/agent/", result.stderr)
        self.assertNotIn("check: pass", result.stdout, "a failing cap must not also print the pass line")

    def test_the_cap_counts_a_last_line_with_no_trailing_newline(self):
        directory = self.project()
        (directory / "AGENTS.md").write_text("line\n" * 100 + "last line, no newline")
        result = self.check(directory)
        self.assertEqual(result.returncode, 1)
        self.assertIn("AGENTS.md has 101 lines", result.stderr)


if __name__ == "__main__":
    unittest.main()
