"""The trunk-mode replay, run as `run.py replay <state>` would run it. Deterministic: no model, no network."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import subprocess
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
            if state == "event":
                self.assertIn("replay event with a delegate grant: passed", text)
            # spec 8.3: a report is one screen (250 words) and at most 3 questions
            self.assertRegex(text, r"ok   checkpoint-1: the report is \d+ words, at most 250")
            self.assertRegex(text, r"ok   checkpoint-2: 3 question\(s\), at most 3")
            self.assertRegex(text, r"ok   checkpoint-1: the report does not say the Human load is unavailable")

    def test_production_lands_a_leaf_stacks_a_spine_and_asks_when_unpinned(self):
        spec = importlib.util.spec_from_file_location("eval_run", ROOT / "evals/run.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = runner.main(["replay", "production"])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        for line in ("#1 a leaf change lands without the builder", "#2 2 message(s) for 2 finding(s)",
                     "#2 carries the mutation status no_drill", "#3 a taste change the taste lens passes lands",
                     "#4 an unpinned spine change asks the builder",
                     "#5 a pinned spine change stacks with the status pinned"):
            self.assertIn(f"ok   {line}", text)
        self.assertNotIn("FAIL", text)
        self.assertRegex(text, r"ok   the summary is \d+ words and 2 question\(s\), at most 250 and 3")
        self.assertIn("ok   the summary holds all six Human load numbers, by name", text)

    @unittest.skipUnless(Path("/usr/bin/python3").exists(), "no system python3")
    def test_the_replays_pass_on_the_system_python(self):
        """The floor is Python 3.9: land.py and studio.py run under the interpreter the replay is started with."""
        for state in ("event", "prototype", "production"):
            with self.subTest(state=state):
                done = subprocess.run(["/usr/bin/python3", str(ROOT / "evals/run.py"), "replay", state], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertNotIn("Human load: unavailable", done.stdout)


if __name__ == "__main__":
    unittest.main()
