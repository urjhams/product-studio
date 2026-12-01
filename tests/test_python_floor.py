"""Layer 37: the replays run on the declared minimum Python (3.9, MIN_PYTHON in validate_bundle.py).

Answers the builder's request of 2026-12-01: land.py rejected `--` on 3.9 and the replays failed there.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validate_bundle", ROOT / "scripts/validate_bundle.py")
bundle = importlib.util.module_from_spec(spec)
sys.modules["validate_bundle"] = bundle
spec.loader.exec_module(bundle)


class PythonFloorTests(unittest.TestCase):
    def test_the_minimum_is_declared_once(self):
        self.assertEqual(bundle.MIN_PYTHON, (3, 9))
        self.assertIn("Needs Python 3.9 or later", (ROOT / "README.md").read_text())

    def test_replays_pass_on_the_minimum_python(self):
        python = bundle.minimum_python()
        if python is None:
            self.skipTest("no Python 3.9 interpreter found (python3.9 on PATH or /usr/bin/python3)")
        for state in ("event", "prototype", "production"):
            with self.subTest(state=state):
                done = subprocess.run([python, str(ROOT / "evals/run.py"), "replay", state], capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("FAIL", done.stdout)

    def test_a_file_the_minimum_cannot_compile_is_named(self):
        python = bundle.minimum_python()
        if python is None:
            self.skipTest("no Python 3.9 interpreter found (python3.9 on PATH or /usr/bin/python3)")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/new.py").write_text("match 1:\n    case 1:\n        pass\n")
            old, bundle.ROOT = bundle.ROOT, root
            try:
                problems: list[str] = []
                bundle.check_minimum_python(problems)
            finally:
                bundle.ROOT = old
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("scripts/new.py", problems[0])

    def test_land_splits_at_the_first_double_dash_itself(self):
        text = (ROOT / "skills/review-loop/templates/scripts/land.py").read_text()
        self.assertIn('argv.index("--")', text)


if __name__ == "__main__":
    unittest.main()
