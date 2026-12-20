"""evals/lenses.py is model-backed and run by hand; its cases and its grading are checked here, free (D-081)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
import lenses  # noqa: E402


def verdict(*findings, result="fail"):
    return {"lens": "x", "verdict": result, "findings": list(findings)}


def finding(path, summary, severity="high"):
    return {"severity": severity, "path": path, "summary": summary}


class LensEvalTests(unittest.TestCase):
    def test_every_change_applies_and_passes_its_own_tests(self):
        self.assertEqual(lenses.check(), [])

    def test_each_lens_has_bugs_and_a_clean_change(self):
        for lens in ("correctness", "tests", "security"):
            bugs = [bool(case["bug"]) for case in lenses.CASES.values() if case["lens"] == lens]
            self.assertGreaterEqual(bugs.count(True), 3, lens)
            self.assertEqual(bugs.count(False), 1, lens)

    def test_the_grade_needs_the_file_the_words_and_the_severity(self):
        case = lenses.CASES["sql-from-a-string"]
        cases = [
            ([verdict(finding("shop/store.py", "SQL injection"))], "caught"),
            ([verdict(finding("./shop/store.py:12", "the query is an f-string"))], "caught"),
            ([verdict(finding("shop/orders.py", "SQL injection"))], "missed"),
            ([verdict(finding("shop/store.py", "no docstring"))], "missed"),
            ([verdict(finding("shop/store.py", "SQL injection", "low"), result="pass")], "missed"),
            ([verdict(result="pass")], "missed"),
            ([], "no verdict"),
        ]
        for verdicts, expected in cases:
            with self.subTest(verdicts=verdicts):
                self.assertEqual(lenses.grade(case, verdicts), expected)

    def test_naming_the_function_is_not_naming_the_bug(self):
        for case, summary in (("page-starts-at-zero", "page has no type hints"), ("behavior-without-a-test", "discounted has a long docstring")):
            path = lenses.CASES[case]["bug"][0][0]
            self.assertEqual(lenses.grade(lenses.CASES[case], [verdict(finding(path, summary))]), "missed")
        self.assertEqual(lenses.grade(lenses.CASES["page-starts-at-zero"], [verdict(finding("shop/orders.py", "page 1 skips the first items"))]), "caught")

    def test_a_clean_change_is_a_false_alarm_only_at_medium_or_higher(self):
        case = lenses.CASES["clean-invoice"]
        self.assertEqual(lenses.grade(case, [verdict(finding("shop/store.py", "a nit", "low"), result="pass")]), "clean")
        self.assertEqual(lenses.grade(case, [verdict(finding("shop/store.py", "a worry", "medium"))]), "false alarm")
        self.assertEqual(lenses.grade(case, []), "no verdict")

    def test_the_report_counts_by_lens_and_names_what_went_wrong(self):
        rows = [{"case": "a", "lens": "tests", "result": "caught", "cost": 0.1}, {"case": "b", "lens": "tests", "result": "missed", "cost": 0.2}]
        text = lenses.report(rows)
        self.assertIn("| tests | 1 | 1 | 0 | 0 | 0 |", text)
        self.assertIn("missed: b", text)
        self.assertIn("cost 0.30 USD", text)


if __name__ == "__main__":
    unittest.main()
