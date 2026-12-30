#!/usr/bin/env python3
"""One heavy run at a time on this machine, and what a run starts, it ends (D-098, D-101).

  studio.py heavy [--timeout SECONDS] -- <command>     a browser, simulator or full test run by hand or by an agent

land.py, mutation_check.py and planted_bugs.py use turn() and session() themselves. Failure answered: after browser tests of a
builder's web project, headless Chrome and its node process stayed alive for hours, because the helper ended Chrome only when
the test reached its last line; and several full suites at once slowed each other down.

turn() is the lock: an flock, which the kernel drops when the process ends, however it ends. session() notes what runs before,
watches what this process starts, and ends it on the way out: after a pass, a failure, a timeout, Ctrl-C, SIGTERM and SIGHUP.
It knows a process by its id and its start time, never by its name, and never ends one that ran before. A hard kill cannot be
caught, so what it saw is on disk, in runs/<id>.json: leftovers() ends it at the next heavy run and at the next session's start.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

LIMIT = 3600  # seconds a command run by hand may take, without --timeout
WAIT_LIMIT = 7200  # seconds to wait for a turn; after that it runs beside the other one and says so
GRACE = 3  # seconds between the polite signal and the hard one
HELD = "STUDIO_HEAVY"  # set while a turn is held, so that a run inside a run does not wait for itself
RUN_MARK = "STUDIO_RUN"  # each run's id, in the environment of all it starts

DEVICES = re.compile(r"simctl|xcodebuild|xcodemake|fastlane|emulator|\badb\b|gradle|docker|compose|detox|maestro|flutter|appium|podman")

Table = "dict[int, dict[str, Any]]"


def places() -> list[Path]:
    """This user's folders for the lock and the lists. A sandbox may close the home folder: then the temporary one."""
    own = os.environ.get("STUDIO_HEAVY_DIR")
    return [Path(own)] if own else [Path.home() / ".product-studio", Path(tempfile.gettempdir()) / f"product-studio-{os.getuid()}"]


def place() -> Path:
    for folder in places():
        try:
            (folder / "runs").mkdir(parents=True, exist_ok=True, mode=0o700)
            if os.access(folder / "runs", os.W_OK) and folder.stat().st_uid == os.getuid():
                return folder
        except OSError:
            continue
    return Path(tempfile.mkdtemp(prefix="product-studio-"))


def processes() -> Table:
    """Every process: its parent, group, start time and command. Empty when ps does not answer (a sandbox can refuse it)."""
    try:
        done = subprocess.run(["ps", "-axwwo", "pid=,ppid=,pgid=,lstart=,command="], capture_output=True, text=True, errors="replace",
                              env={**os.environ, "LC_ALL": "C", "TZ": "UTC0"}, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {}
    found = {}
    for line in done.stdout.splitlines():
        part = line.split(None, 8)
        if len(part) == 9 and not part[8].startswith("ps -axwwo"):
            found[int(part[0])] = {"parent": int(part[1]), "group": int(part[2]), "start": " ".join(part[3:8]), "command": part[8][:300]}
    return found


def marked(run: str) -> set[int]:
    """Processes that carry this run's id in their environment: those that left their parent before anyone looked. Linux tells
    it of each process of this user; macOS not of every one."""
    sign = f"{RUN_MARK}={run}"
    if Path("/proc/self/environ").exists():
        found = set()
        for path in Path("/proc").glob("[0-9]*/environ"):
            with contextlib.suppress(OSError):
                if sign.encode() in path.read_bytes().split(b"\0"):
                    found.add(int(path.parent.name))
        return found
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        done = subprocess.run(["ps", "-axEwwo", "pid=,command="], capture_output=True, text=True, errors="replace", timeout=20)
        return {int(line.split(None, 1)[0]) for line in done.stdout.splitlines() if sign in line.split()}
    return set()


def end(seen: Table) -> list[str]:
    """End these processes: politely, then hard. The id must still belong to the process that was seen."""
    def alive() -> list[int]:
        now = processes()
        return [pid for pid, item in seen.items() if pid in now and now[pid]["start"] == item["start"] and "<defunct>" not in now[pid]["command"]]

    ended = left = alive()
    for sign, wait in ((signal.SIGTERM, GRACE), (signal.SIGKILL, 1)):
        for pid in left:
            with contextlib.suppress(OSError):
                os.kill(pid, sign)
        until = time.monotonic() + wait
        while left and time.monotonic() < until:
            time.sleep(0.05)
            left = alive()
    return [seen[pid]["command"] for pid in ended]


def asked(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def devices() -> dict[str, dict[str, str]]:
    """The simulators, emulators and containers that are on: id -> its kind, its name, and the run a container's label names."""
    found = {}
    if shutil.which("xcrun"):
        with contextlib.suppress(ValueError, AttributeError):
            for group in json.loads(asked("xcrun", "simctl", "list", "devices", "booted", "-j") or "{}").get("devices", {}).values():
                found.update({item["udid"]: {"kind": "simulator", "name": item["name"], "run": ""} for item in group})
    if shutil.which("adb") and any("fork-server" in item["command"] for item in processes().values()):  # else asking would start adb's server
        found.update({name: {"kind": "emulator", "name": name, "run": ""} for name in re.findall(r"^(emulator-\d+)\t", asked("adb", "devices"), re.M)})
    if shutil.which("docker"):
        for line in asked("docker", "ps", "--format", '{{.ID}}\t{{.Names}}\t{{.Label "studio.run"}}').splitlines():
            number, name, run = (line.split("\t") + ["", ""])[:3]
            found[number] = {"kind": "container", "name": name, "run": run}
    return found


def end_devices(before: dict[str, Any], what: str, run: str) -> list[str]:
    """Shut down what this run turned on, one by its id, never all. They are shared services, so being new is no proof: the
    command must name the device, or the container carry the run's label (--label studio.run=$STUDIO_RUN). The rest is said."""
    said = []
    for name, item in devices().items():
        if name in before:
            continue
        label = f"{item['kind']} {item['name']} ({name})"
        if item["run"] == run or (item["kind"] != "container" and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", what)):
            asked(*{"simulator": ("xcrun", "simctl", "shutdown", name), "emulator": ("adb", "-s", name, "emu", "kill"),
                    "container": ("docker", "stop", name)}[item["kind"]])
            said.append(f"ended the {label}")
        else:
            said.append(f"still on, not ended because nothing shows it is this run's: {label}")
    return said


def leftovers(stop: bool = True) -> list[str]:
    """What runs that were killed hard left behind, from their lists: ended here, or only said. A process is still ours when
    its id, start time and command are those that were written down, when its parent is ours, or when it carries the run's mark."""
    said = []
    for path in [path for folder in places() for path in sorted((folder / "runs").glob("*.json"))]:
        now = processes()
        try:
            kept = json.loads(path.read_text())
            listed = {int(pid): item for pid, item in kept["processes"].items()}
            owner, run = now.get(kept["pid"]), str(kept["run"])
            if not now or path.stat().st_uid != os.getuid() or kept["host"] != platform.node() or (owner and kept["start"] in ("", owner["start"])):
                continue  # still running, or not ours to judge
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        same = {pid for pid, item in listed.items() if pid in now and all(now[pid][key] == item.get(key) for key in ("start", "command"))}
        same |= marked(run) & set(now)
        while True:
            more = {pid for pid in set(now) - same if now[pid]["parent"] in same}
            if not more:
                break
            same |= more
        above, pid = set(), os.getpid()
        while pid in now and pid not in above:  # never what this very run lives in
            above.add(pid)
            pid = now[pid]["parent"]
        same -= above
        unsure = [pid for pid in set(listed) - same if pid in now and now[pid]["start"] == listed[pid].get("start")]
        names = [now[pid]["command"][:80] for pid in same]
        if stop:
            end({pid: now[pid] for pid in same})
            for name in asked("docker", "ps", "-q", "--filter", f"label=studio.run={run}").split() if kept.get("devices") else []:
                asked("docker", "stop", name)
                names.append(f"container {name}")
            with contextlib.suppress(OSError):
                path.unlink()
        if names:
            said.append(f"{'ended ' if stop else ''}{len(names)} leftover(s) of `{kept['what'][:60]}`, which was killed: {'; '.join(names[:3])}")
        if unsure:
            said.append(f"not ended, its command has changed since: process {', '.join(map(str, unsure[:5]))} of `{kept['what'][:60]}`")
    return said


def report(data: dict[str, Any]) -> None:
    """The SubagentStop hook: tell the agent once what is left, and end nothing."""
    found = [] if data.get("stop_hook_active") else leftovers(stop=False)
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStop", "additionalContext":
              f"Still running from a run that was killed: {'; '.join(found)}. If it was yours, `python3 scripts/studio/studio.py heavy -- true` ends it. Then finish."}}))


class Watch(threading.Thread):
    """Keeps the list of what this process started, on disk too, while a run goes on."""

    def __init__(self, what: str) -> None:
        super().__init__(daemon=True)
        self.run_id, self.over, self.seen = uuid.uuid4().hex[:16], threading.Event(), {}
        self.before, self.group = processes(), 0  # the caller sets the group of the command it started
        own = self.before.get(os.getpid(), {})
        self.record = {"run": self.run_id, "what": what[:300], "host": platform.node(), "at": time.time(), "pid": os.getpid(), "start": own.get("start", "")}
        self.path = place() / "runs" / f"{self.run_id}.json"

    def look(self, by_mark: bool = False) -> None:
        now = processes()
        new = {pid for pid, item in now.items() if self.before.get(pid, {}).get("start") != item["start"]}
        # Only while it is the same process: an id that was given away belongs to someone else's program.
        mine = {os.getpid()} | {pid for pid, item in self.seen.items() if now.get(pid, {}).get("start") == item["start"]}
        if by_mark:
            mine |= marked(self.run_id) & new
        while True:
            more = {pid for pid in new - mine if now[pid]["parent"] in mine or self.group and now[pid]["group"] == self.group}
            if not more:
                break
            mine |= more
        found = {**self.seen, **{pid: now[pid] for pid in mine - {os.getpid()} if pid in now}}
        if found != self.seen or not self.path.exists():
            self.seen = found
            with contextlib.suppress(OSError):
                part = self.path.with_suffix(".part")
                part.write_text(json.dumps({**self.record, "processes": found}))
                part.replace(self.path)

    def run(self) -> None:
        pause = 0.05
        while not self.over.wait(pause):
            self.look()
            pause = min(pause * 2, 1)


@contextlib.contextmanager
def session(what: str, by_hand: bool = False) -> Iterator[Watch]:
    """What this process starts inside the block has ended when the block is left, whatever ended the block."""
    def stop(number: int, _: Any) -> None:
        raise SystemExit(128 + number)

    handlers = {}
    if threading.current_thread() is threading.main_thread():
        handlers = {number: signal.signal(number, stop) for number in (signal.SIGTERM, signal.SIGHUP)}
    outer, watch = os.environ.get(RUN_MARK), Watch(what)
    before = devices() if by_hand or DEVICES.search(what) else None  # asking takes about a second: not for each gate command
    watch.record["devices"] = before is not None
    os.environ[RUN_MARK] = watch.run_id
    watch.look()
    watch.start()
    try:
        yield watch
    finally:
        if handlers:  # a second signal does not stop the cleaning
            handlers[signal.SIGINT] = signal.getsignal(signal.SIGINT)
        for number in handlers:
            signal.signal(number, signal.SIG_IGN)
        watch.over.set()
        watch.join()
        watch.look(by_mark=True)
        ended = end(watch.seen)
        if watch.group and not watch.before:  # ps does not answer here: the group is all that is known
            with contextlib.suppress(OSError):
                os.killpg(watch.group, signal.SIGKILL)
        if ended:
            print(f"ended {len(ended)} process(es) this run left behind: {'; '.join(item[:80] for item in ended[:3])}", file=sys.stderr)
        for line in end_devices(before, what, watch.run_id) if before is not None else []:
            print(line, file=sys.stderr)
        with contextlib.suppress(OSError):
            watch.path.unlink()
        os.environ.pop(RUN_MARK, None)
        if outer:
            os.environ[RUN_MARK] = outer
        for number, handler in handlers.items():
            signal.signal(number, handler)


@contextlib.contextmanager
def turn(what: str) -> Iterator[None]:
    """One heavy run at a time on this machine. Take it before a clock starts: waiting counts in no timeout and no number."""
    if os.environ.get(HELD):
        yield
        return
    shared = Path.home() / ".product-studio/heavy.lock"  # a sandboxed run may read it, and so takes turns with every other one
    known = not os.environ.get("STUDIO_HEAVY_DIR") and shared.is_file()
    handle = os.open(shared, os.O_RDONLY) if known else os.open(place() / "heavy.lock", os.O_RDONLY | os.O_CREAT, 0o600)
    try:
        until, said = time.monotonic() + WAIT_LIMIT, False
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if not said:
                    print(f"waiting for its turn, another heavy run is on: {what[:80]}", file=sys.stderr, flush=True)
                    said = True
                if time.monotonic() > until:
                    print(f"note: no turn after {WAIT_LIMIT} s, so it runs beside the other one", file=sys.stderr)
                    break
                time.sleep(0.2)
        for line in leftovers():
            print(line, file=sys.stderr)
        os.environ[HELD] = "1"
        try:
            yield
        finally:
            os.environ.pop(HELD, None)
    finally:
        os.close(handle)


def stored(command: list[str]) -> int | None:
    """The exit code of this slow test file's stored result on this exact commit (land.py verify, D-105), or None: run it. A single
    case by name is another command, so it runs."""
    git = lambda *args: subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()  # noqa: E731
    with contextlib.suppress(OSError, ValueError, KeyError, AttributeError):
        if any(not line.endswith((".product-studio/fix-slices.jsonl", ".product-studio/runs.jsonl"))  # land.py writes both itself
               for line in git("status", "--porcelain", "--untracked-files=all").splitlines()):
            return None
        for path in sorted((Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/results" / git("rev-parse", "HEAD")).glob("*.json")):
            kept = json.loads(path.read_text())
            if kept.get("file") and (shlex.split(kept["cmd"]) == command or [kept["cmd"]] == command):
                print(f"{kept['file']} ran on this commit already: {'passed' if kept['passed'] else 'failed'}, {kept['s']} s, {kept['at']}. "
                      "Not run again: run a single case by its name, or commit the fix")
                return 0 if kept["passed"] and not kept.get("failures") else 1
    return None


def main(argv: list[str]) -> int:
    if argv == ["--report"]:
        with contextlib.suppress(ValueError):
            report(json.load(sys.stdin))
        return 0
    parser = argparse.ArgumentParser(prog="studio.py heavy", description="Run one heavy command alone on this machine and end all it started.")
    parser.add_argument("--timeout", type=float, default=LIMIT, help=f"seconds, {LIMIT} when not given")
    cut = argv.index("--") if "--" in argv else len(argv)
    args, command = parser.parse_args(argv[:cut]), argv[cut + 1:]
    if not command:
        parser.error("no command after --")
    known = stored(command)
    if known is not None:
        return known
    what = " ".join(command)
    # land.py takes its own turn, after its landing lock: holding one here first could make two runs wait for each other.
    alone = contextlib.nullcontext() if any("land.py" in item for item in command) else turn(what)
    with alone, session(what, by_hand=True) as watch:
        try:
            process = subprocess.Popen(command[0] if len(command) == 1 else command, shell=len(command) == 1, start_new_session=True)
            watch.group = process.pid
            return process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            print(f"stopped after {args.timeout:g} s: {what[:80]}", file=sys.stderr)
            return 124
        except OSError as error:
            print(f"error: {error}", file=sys.stderr)
            return 127


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
