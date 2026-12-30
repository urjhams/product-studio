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

    def killed(self) -> int:
        """A run whose wrapper was killed hard: the browser it started lives on."""
        run = self.start(*self.browser("import time; time.sleep(300)"))
        browser = self.pid()
        self.addCleanup(lambda: alive(browser) and os.kill(browser, signal.SIGKILL))
        time.sleep(1.5)
        run.kill()
        run.wait(timeout=60)
        run.stdout.close()
        self.assertTrue(alive(browser))
        return browser

    def test_the_next_heavy_run_ends_what_a_killed_one_left_and_says_so(self):
        own = subprocess.Popen(["sleep", "300"])
        self.addCleanup(own.wait)
        self.addCleanup(own.kill)
        browser = self.killed()
        said = self.start("true").communicate(timeout=60)[0]
        self.assertIn("leftover(s) of", said)
        self.assertEqual((alive(browser), alive(own.pid)), (False, True))
        self.assertNotIn("leftover", self.start("true").communicate(timeout=60)[0], "said once")

    def test_a_live_run_is_not_ended_from_another_time_zone(self):
        run = self.start(*self.browser("import time; time.sleep(4)"))
        browser = self.pid()
        time.sleep(0.5)
        subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(HEAVY.parent)!r}); import heavy; print(heavy.leftovers())"],
                       env={**self.env, "TZ": "Asia/Tokyo"}, timeout=60, check=True)
        self.assertTrue(alive(browser))
        self.assertEqual(run.wait(timeout=60), 0)
        run.stdout.close()

    def test_a_second_ctrl_c_does_not_stop_the_cleaning(self):
        run = self.start(sys.executable, "-c", "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); " + BROWSER + "import time; time.sleep(300)", str(self.dir / "pid"))
        browser = self.pid()
        time.sleep(0.5)
        for _ in range(2):
            run.send_signal(signal.SIGINT)
            time.sleep(1)
        run.communicate(timeout=60)
        self.assertFalse(alive(browser))
        self.assertEqual(list((self.dir / "machine/runs").glob("*")), [])

    def test_land_py_inside_one_string_takes_its_own_turn(self):
        (self.dir / "land.py").write_text("import os\nprint('held' if os.environ.get('STUDIO_HEAVY') else 'free')\n")
        for command in ((f"{sys.executable} land.py land x",), (sys.executable, "land.py")):
            self.assertIn("free", self.start(*command).communicate(timeout=60)[0])

    def test_the_start_of_a_session_ends_them_too_and_a_subagents_end_only_reports(self):
        sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
        import studio
        browser = self.killed()
        report = lambda **data: subprocess.run([sys.executable, str(HEAVY), "--report"], input=json.dumps(data), env=self.env, capture_output=True, text=True).stdout  # noqa: E731
        self.assertIn("Still running", json.loads(report())["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(report(stop_hook_active=True), "", "said once")
        self.assertTrue(alive(browser))
        studio.save(self.dir, studio.new_project("Demo", "event", "max"))
        card = [sys.executable, str(ROOT / "skills/product-studio/scripts/studio.py"), "card"]
        said = subprocess.run(card, cwd=self.dir, env=self.env, capture_output=True, text=True).stdout
        self.assertIn("leftover(s) of", said)
        self.assertFalse(alive(browser))
        self.assertEqual(report(), "")

    def test_an_id_that_belongs_to_another_process_now_is_not_ended(self):
        for name, change, said in (("another start time", {"start": "Mon Jan  1 00:00:00 2024"}, ""), ("another command", {"command": "node server.js"}, "not ended")):
            with self.subTest(name):
                own = subprocess.Popen(["sleep", "300"])
                self.addCleanup(own.wait)
                self.addCleanup(own.kill)
                sys.path.insert(0, str(HEAVY.parent))
                import heavy
                item = {**heavy.processes()[own.pid], **change}
                runs = self.dir / "machine/runs"
                runs.mkdir(parents=True, exist_ok=True)
                (runs / "old.json").write_text(json.dumps({"run": "feedfacefeedface", "what": "npm run e2e", "host": heavy.platform.node(), "pid": 999999,
                                                           "start": "Mon Jan  1 00:00:00 2024", "processes": {str(own.pid): item}}))
                text = self.start("true").communicate(timeout=60)[0]
                self.assertTrue(alive(own.pid))
                self.assertEqual(said in text if said else "leftover" not in text, True, text)

    def test_only_the_device_the_command_names_and_the_runs_own_container_are_ended(self):
        # Stand-ins: each "on" device is a line in a file; the run turns three simulators-or-containers on.
        tools = self.dir / "bin"
        tools.mkdir()
        (self.dir / "sims").write_text("OWN-1 mine\n")
        (self.dir / "boxes").write_text("")
        xcrun = f"""#!{sys.executable}
import json, sys
path = {str(self.dir / 'sims')!r}
rows = [line.split() for line in open(path)]
if sys.argv[2] == "list":
    print(json.dumps({{"devices": {{"iOS": [{{"udid": row[0], "name": row[1]}} for row in rows]}}}}))
else:
    open(path, "w").writelines(" ".join(row) + "\\n" for row in rows if row[0] != sys.argv[3])
"""
        docker = f"""#!{sys.executable}
import sys
path = {str(self.dir / 'boxes')!r}
rows = [line.split() for line in open(path)]
if sys.argv[1] == "ps":
    print("\\n".join("\\t".join((row + [""])[:3]) for row in rows))
else:
    open(path, "w").writelines(" ".join(row) + "\\n" for row in rows if row[0] != sys.argv[2])
"""
        for name, text in (("xcrun", xcrun), ("docker", docker)):
            (tools / name).write_text(text)
            (tools / name).chmod(0o755)
        self.env["PATH"] = f"{tools}{os.pathsep}{self.env['PATH']}"
        (self.dir / "e2e.sh").write_text("echo 'AAAA-1 phone' >> sims; echo 'BBBB-2 tablet' >> sims; echo \"c1 db $STUDIO_RUN\" >> boxes; echo 'c2 other' >> boxes\n")
        run = self.start("sh", "e2e.sh", "-destination", "id=AAAA-1")
        said = run.communicate(timeout=60)[0]
        self.assertEqual((self.dir / "sims").read_text().split("\n")[:2], ["OWN-1 mine", "BBBB-2 tablet"], said)
        self.assertEqual((self.dir / "boxes").read_text().split(), ["c2", "other"], said)
        self.assertIn("still on, not ended", said)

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
