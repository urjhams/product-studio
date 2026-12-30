"""D-098, D-101: one heavy run at a time, and what a run starts it ends. Real processes, no stand-in."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEAVY = ROOT / "skills/review-loop/templates/scripts/heavy.py"
# A "browser": it leaves its parent's group, as Playwright starts Chrome, and lives on when its parent ends.
BROWSER = ("import subprocess, sys; child = subprocess.Popen(['sleep', '300'], start_new_session=True); "
           "open(sys.argv[1], 'w').write(str(child.pid)); ")


def alive(pid: int) -> bool:
    done = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
    return bool(done.stdout.strip()) and not done.stdout.strip().startswith("Z")


class HeavyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.env = {**os.environ, "STUDIO_HEAVY_DIR": str(self.dir / "machine")}
        self.env.pop("STUDIO_HEAVY", None)

    def start(self, *command: str, options: tuple = ()) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, str(HEAVY), *options, "--", *command], cwd=self.dir, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def browser(self, after: str) -> list[str]:
        return [sys.executable, "-c", BROWSER + after, str(self.dir / "pid")]

    def pid(self) -> int:
        until = time.monotonic() + 20
        while time.monotonic() < until:
            if (self.dir / "pid").exists() and (self.dir / "pid").read_text():
                return int((self.dir / "pid").read_text())
            time.sleep(0.05)
        self.fail("the browser never started")

    def test_a_run_that_passes_fails_or_hangs_leaves_nothing_and_the_persons_own_browser_stays(self):
        own = subprocess.Popen(["sleep", "300"])
        self.addCleanup(own.wait)
        self.addCleanup(own.kill)
        for name, after, options, code in (("passes", "import time; time.sleep(1)", (), 0), ("fails", "import time; time.sleep(1); sys.exit(3)", (), 3),
                                           ("hangs", "import time; time.sleep(300)", ("--timeout", "2"), 124)):
            with self.subTest(name):
                (self.dir / "pid").unlink(missing_ok=True)
                run = self.start(*self.browser(after), options=options)
                said = run.communicate(timeout=60)[0]
                self.assertEqual(run.returncode, code, said)
                self.assertFalse(alive(self.pid()), said)
                self.assertIn("process(es) this run left behind", said)
                self.assertEqual(list((self.dir / "machine/runs").glob("*")), [])
        self.assertTrue(alive(own.pid))

    def test_a_run_that_is_stopped_ends_what_it_started(self):
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(number):
                (self.dir / "pid").unlink(missing_ok=True)
                run = self.start(*self.browser("import time; time.sleep(300)"))
                browser = self.pid()
                time.sleep(0.5)
                run.send_signal(number)
                run.communicate(timeout=60)
                self.assertFalse(alive(browser))

    def test_after_a_hard_kill_the_list_is_on_disk(self):
        run = self.start(*self.browser("import time; time.sleep(300)"))
        browser = self.pid()
        self.addCleanup(lambda: alive(browser) and os.kill(browser, signal.SIGKILL))
        time.sleep(2)
        run.kill()
        run.wait(timeout=60)
        run.stdout.close()
        (path,) = (self.dir / "machine/runs").glob("*.json")
        kept = json.loads(path.read_text())
        self.assertEqual(kept["pid"], run.pid)
        self.assertIn(str(browser), kept["processes"])
        for pid in kept["processes"]:
            if alive(int(pid)):
                os.kill(int(pid), signal.SIGKILL)

    def test_two_runs_do_not_overlap_and_a_run_inside_a_run_does_not_wait_for_itself(self):
        line = f"echo in >> log; {sys.executable} {HEAVY} -- true; sleep 1; echo out >> log"
        runs = [self.start(line) for _ in range(2)]
        said = "".join(run.communicate(timeout=60)[0] for run in runs)
        self.assertEqual((self.dir / "log").read_text().split(), ["in", "out", "in", "out"])
        self.assertIn("waiting for its turn", said)

    def test_a_killed_run_frees_the_turn(self):
        first = self.start("exec sleep 5")
        time.sleep(1)
        first.kill()
        first.wait(timeout=60)
        first.stdout.close()
        started = time.monotonic()
        self.assertEqual(self.start("true").wait(timeout=30), 0)
        self.assertLess(time.monotonic() - started, 4)


if __name__ == "__main__":
    unittest.main()
