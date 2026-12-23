#!/usr/bin/env python3
"""Revert-and-rerun: does a test pin this spine change? (spec P1-6, ported from the glendonize design.)

  mutation_check.py --base <rev> --head <sha> --test-cmd <command>

In a temporary worktree at the head commit, the part of the diff `base...head` outside the test files is
reverse-applied and the test command runs. The working tree is never touched.

  pinned     the tests fail with the change reverted: a test pins it
  unpinned   the tests still pass: nothing pins it, so the builder is asked
  no_drill   no test command is set, or the diff has no part outside the tests
  skipped    the reverse patch does not apply, or the change is not spine

The status is written to `<git dir>/studio/mutation/<head>.json`, where land.py reads it, and printed as JSON.
land.py runs this for a spine change when `profile.review.mutation` is `required` (production), and, under a live
delegate grant, for every change to product code (with --only, --setup and --baseline).
Without --baseline the tests are assumed green at the head commit: CI or land.py's local run checks that before a merge.

Answers: a spine change that no test pins can be undone by any later change without a failure (glendonize L.13).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty

STATUSES = ("pinned", "unpinned", "no_drill", "skipped")
# A test file by its path: a test folder (tests/, Tests/, __tests__/, spec/, ScoreTests/) or a test file name
# (test_x.py, x_test.go, ScoreTests.swift, ScoreTest.kt, x.test.ts, x.spec.js).
TEST_PATH = re.compile(r"(?:^|/)(?:[Tt]ests?|__tests__|[Ss]pecs?|[^/]*Tests)/"
                       r"|(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.\w+|[^/]*Tests?\.(?:swift|kt|java)|[^/]*\.(?:test|spec|cy)\.\w+)$")


def is_test(path: str) -> bool:
    return TEST_PATH.search(path) is not None


def status(*, spine: bool, test_cmd: str, non_test: list[str], applied: bool, passed: bool) -> str:
    """The decision, pure. `applied` and `passed` count only once the earlier rows let the drill run."""
    if not spine:
        return "skipped"
    if not test_cmd.strip() or not non_test:
        return "no_drill"
    if not applied:
        return "skipped"
    return "unpinned" if passed else "pinned"


def git(*args: str, cwd: Path | None = None, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd, input=stdin)


def drill(base: str, head: str, test_cmd: str, *, only: list[str] | None = None, setup: list[str] | None = None,
          baseline: bool = False) -> dict[str, object]:
    """Run the drill on a range and return the record. `only` narrows what is reverted to these files; `setup` commands
    run in the fresh worktree first; with `baseline` the tests must pass there before anything is reverted."""
    record: dict[str, object] = {"head": head, "base": base}
    listed = git("diff", "--name-only", "-z", "--no-renames", f"{base}...{head}", "--")
    if listed.returncode != 0:
        return {**record, "status": "skipped", "reason": f"git could not diff {base}...{head}"}
    non_test = sorted(path for path in listed.stdout.split("\0") if path and not is_test(path) and (not only or path in only))
    record["reverted"] = non_test
    if not test_cmd.strip() or not non_test:
        reason = "no test command is set" if not test_cmd.strip() else "the change has no part outside the tests"
        return {**record, "status": status(spine=True, test_cmd=test_cmd, non_test=non_test, applied=False, passed=False),
                "reason": reason}
    patch = git("--literal-pathspecs", "diff", "--binary", "--no-renames", "--no-color", "--no-ext-diff", f"{base}...{head}", "--", *non_test).stdout
    folder = Path(tempfile.mkdtemp(prefix="studio-mutation-"))
    try:
        if git("worktree", "add", "--detach", "--quiet", str(folder), head).returncode != 0:
            return {**record, "status": "skipped", "reason": f"no worktree could be made at {head[:12]}"}
        quiet = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # a cached .pyc could outlive the revert within one second

        def passes(command: str) -> bool:
            return subprocess.run(command, shell=True, capture_output=True, text=True, cwd=folder, env=quiet).returncode == 0
        # A fresh worktree with nothing installed fails whatever is reverted, which would read as pinned.
        failed = next((command for command in [*(setup or []), *([test_cmd] if baseline else [])] if not passes(command)), "")
        if failed:
            return {**record, "status": "no_drill", "reason": f"`{failed}` fails in a fresh worktree at the head commit"}
        applied = git("apply", "-R", "--whitespace=nowarn", "-", cwd=folder, stdin=patch).returncode == 0
        passed = applied and passes(test_cmd)
        result = status(spine=True, test_cmd=test_cmd, non_test=non_test, applied=applied, passed=passed)
        reason = {"pinned": f"`{test_cmd}` fails with the change reverted",
                  "unpinned": f"`{test_cmd}` still passes with the change reverted",
                  "skipped": "the reverse patch does not apply on the head commit"}[result]
        return {**record, "status": result, "reason": reason}
    finally:
        git("worktree", "remove", "--force", str(folder))
        shutil.rmtree(folder, ignore_errors=True)
        git("worktree", "prune")


def store() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    return Path(common) / "studio" / "mutation"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="the base of the range, such as origin/dev")
    parser.add_argument("--head", required=True, help="the head commit")
    parser.add_argument("--test-cmd", default="", help="profile.gates.test_cmd")
    parser.add_argument("--only", action="append", help="revert only this file (repeat); default: every file that is no test")
    parser.add_argument("--setup", action="append", help="a command to run in the fresh worktree first (repeat)")
    parser.add_argument("--baseline", action="store_true", help="the tests must pass there before anything is reverted")
    args = parser.parse_args()
    head = git("rev-parse", "--verify", "-q", f"{args.head}^{{commit}}").stdout.strip()
    if not head:
        print(f"error: no commit {args.head}", file=sys.stderr)
        return 2
    record = drill(args.base, head, args.test_cmd, only=args.only, setup=args.setup, baseline=args.baseline)
    path = store() / f"{head}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record) + "\n")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
