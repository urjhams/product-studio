#!/usr/bin/env python3
"""Planted bugs: does the fast loop catch the bugs that matter? (D-070, seen in Miseo: 21 of 21 caught.)

  planted_bugs.py [--mutants docs/agent/mutants.json] [--cmd <command>] [--list] [M01 M07 ...]

The mutants are data, one realistic one-line bug each in a core flow (a skipped call, a flipped
condition, a wrong threshold):

  {"broken": "<optional regex: output that means the mutant did not build>",
   "mutants": [{"id": "M01", "file": "src/cart.ts", "find": "total > 0", "replace": "total >= 0"}]}

A bug planted for an invariant of docs/agent/CONTRACTS.md also has "invariant": "INV-001" and "test": the command that
runs that invariant's test alone. Then only that command counts: another test that fails proves nothing about it.

In a temporary worktree at HEAD (the working tree is never touched), the command first runs on the
unmutated code and must pass: a red suite kills every mutant and proves nothing. Then, for each mutant:

  killed    the command fails: a fast test caught it
  survived  the command passes: add the assertion, commit it, then run again (HEAD is what runs)
  broken    the output matches "broken": the mutant did not build, which proves nothing; or its own "test" fails unmutated
  stale     "find" is not in the file exactly once: a refactor moved it; update the mutant

The file is restored after each run. The command defaults to profile.testing.fast_cmd, else
profile.gates.test_cmd. Prints JSON; exits 0 only when every mutant run was killed.
Run it whenever tests are added or retired.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty


def sh(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def default_cmd(root: Path) -> str:
    for field in ("profile.testing.fast_cmd", "profile.gates.test_cmd"):
        done = subprocess.run([sys.executable, "scripts/studio/studio.py", "show", field], cwd=root, capture_output=True, text=True)
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.strip()
    return ""


def status(code: int, output: str, broken: str) -> str:
    if broken and re.search(broken, output):
        return "broken"
    return "killed" if code != 0 else "survived"


def run(cmd: str, cwd: Path) -> tuple[int, str]:
    quiet = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # a cached .pyc could hide a same-size bug planted within one second
    done = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, env=quiet)
    return done.returncode, done.stdout + done.stderr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plant one-line bugs and demand the fast loop fails on each.")
    parser.add_argument("ids", nargs="*", help="only these mutants")
    parser.add_argument("--mutants", default="docs/agent/mutants.json")
    parser.add_argument("--cmd", help="the test command (default: profile.testing.fast_cmd, else profile.gates.test_cmd)")
    parser.add_argument("--setup", action="append", default=[], help="a command to run in the fresh worktree first (repeat)")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    root = Path(sh("git", "rev-parse", "--show-toplevel"))
    try:
        data = json.loads((root / args.mutants).read_text())
        data = {"mutants": data} if isinstance(data, list) else data
        mutants = [m for m in data["mutants"] if not args.ids or m["id"] in args.ids]
        for m in mutants:
            if not all(isinstance(m.get(key), str) for key in ("id", "file", "find", "replace")):
                raise ValueError(f"a mutant needs id, file, find and replace as text: {m}")
            if "invariant" in m and not (isinstance(m.get("test"), str) and m["test"].strip()):
                raise ValueError(f"a mutant for an invariant needs test, the command that runs its test alone: {m}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: cannot read {args.mutants}: {error}", file=sys.stderr)
        return 2
    if args.list:
        for m in mutants:
            print(f"{m['id']}  {m['file']}")
        return 0
    cmd = args.cmd or default_cmd(root)
    if not cmd or not mutants:
        print("error: no test command (studio.py set profile.testing.fast_cmd=...) or no mutants", file=sys.stderr)
        return 2
    results: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "tree"
        sh("git", "worktree", "add", "--detach", "--quiet", str(tree), "HEAD", cwd=root)
        try:
            for command in args.setup:
                code, output = run(command, tree)
                if code != 0:
                    print(f"error: `{command}` fails in a fresh worktree at HEAD:\n{output[-2000:]}", file=sys.stderr)
                    return 1
            code, output = run(cmd, tree)
            if code != 0:
                print("error: the tests fail on the unmutated code in a fresh worktree at HEAD, so no mutant proves anything"
                      " (a command that needs ignored folders, such as node_modules or Pods, must install them itself):\n"
                      + output[-2000:], file=sys.stderr)
                return 1
            alone: dict[str, bool] = {}  # an invariant's own test must pass before its bug is planted
            for m in mutants:
                own = m["test"] if "invariant" in m else ""
                if own and own not in alone:
                    alone[own] = run(own, tree)[0] == 0
                path = (tree / m["file"]).resolve()
                inside = tree.resolve() in path.parents
                text = path.read_text() if inside and path.is_file() else ""
                if text.count(m["find"]) != 1:
                    results[m["id"]] = "stale"
                    continue
                if own and not alone[own]:
                    results[m["id"]] = "broken"
                    continue
                path.write_text(text.replace(m["find"], m["replace"]))
                try:
                    results[m["id"]] = status(*run(own or cmd, tree), data.get("broken", ""))
                finally:
                    path.write_text(text)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(tree)], cwd=root, capture_output=True)
    print(json.dumps(results, indent=2))
    return 0 if all(value == "killed" for value in results.values()) else 1


if __name__ == "__main__":
    try:
        import heavy
    except ImportError:  # land.py runs this file alone, from a temporary folder, inside its own turn and session
        sys.exit(main())
    with heavy.turn("the planted bugs"), heavy.session("the planted bugs"):
        sys.exit(main())
