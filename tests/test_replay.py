"""The trunk-mode replay, run as `run.py replay <state>` would run it. Deterministic: no model, no network."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TrunkReplayTests(unittest.TestCase):
    def test_twenty_leaf_slices_land_with_no_pull_request_and_one_review_per_checkpoint(self):
        spec = importlib.util.spec_from_file_location("eval_run", ROOT / "evals/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        for state, checkpoints in (("event", 4), ("prototype", 2)):
            with self.subTest(state=state), contextlib.redirect_stdout(io.StringIO()) as out:
                code = runner.main(["replay", state])
            text = out.getvalue()
            self.assertEqual(code, 0, text)
            self.assertIn("ok   0 pull request(s) opened", text)
            self.assertIn(f"ok   {checkpoints} batch review(s) for {checkpoints} checkpoint(s)", text)
            self.assertNotIn("FAIL", text)


if __name__ == "__main__":
    unittest.main()
