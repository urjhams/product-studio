"""The pytest reader of the waiting list, as references/contract-pr.md prints it (D-095)."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "skills/team-forge/references/contract-pr.md").read_text()


class ReaderTests(unittest.TestCase):
    def test_a_listed_test_must_fail_and_the_run_names_one_that_passes(self):
        reader = re.search(r"```python\n(.*?)```", TEXT, re.S).group(1)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs/agent").mkdir(parents=True)
            (root / "conftest.py").write_text(reader)
            (root / "test_a.py").write_text("def test_BH_001_built():\n    import built\n\n\ndef test_free():\n    pass\n")

            def run(waiting: str, **env: str) -> tuple[int, str]:
                (root / "docs/agent/waiting-tests.txt").write_text(waiting)
                done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root, capture_output=True, text=True,
                                      env={**os.environ, **env})
                return done.returncode, done.stdout

            code, out = run("BH-001\n")
            self.assertEqual(code, 0, out)
            self.assertIn("1 passed, 1 xfailed", out)
            self.assertIn("1 passed, 1 skipped", run("BH-001\n", STUDIO_WAITING="skip")[1], "the fast loop leaves it out")
            self.assertIn("1 passed, 1 xfailed", run("BH-001\n", STUDIO_WAITING="skip", STUDIO_PROOF="1")[1], "the proof never does")
            self.assertEqual(run("")[0], 1, "off the list and not built")
            (root / "built.py").write_text("")
            self.assertEqual(run("")[0], 0)
            code, out = run("BH-001\n")
            self.assertEqual(code, 1, "listed and built")
            self.assertIn("test_BH_001", out)


if __name__ == "__main__":
    unittest.main()
