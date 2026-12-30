#!/usr/bin/env python3
"""The one way a pull request merges.

  land.py auto <pr>            ask the merge policy; merge, stack, hold or wait
  land.py approved <pr>...     a person approved these in the conversation; bottom-up
  land.py status <pr>          print the decision, change nothing
  land.py lenses <pr>          the lenses of this round, what each reads and answers; or: split it first
  land.py summary              the report: PASS / ISSUES / BLOCKED, quoted proof, at most 3 questions, the
                               six human-load numbers
  land.py inbox                read the builder's comments on needs-human pull requests and issues and
                               print what the next run does: it never merges on a comment and never waits
  land.py labels [--apply]     print the five ticket-state labels as `gh label create` commands; --apply runs them
  land.py ready-for-human <n> [--issue]
                               label a pull request (or issue) ready-for-human; refused unless its body is a brief
  land.py promote              open the pull request that brings the integration branch into the
                               release branch (merge.release_branch; unset: the GitHub default branch); a person
                               approves it, then `approved` lands it.
                               In trunk mode: the person's act; it moves the release branch forward
                               to the last checkpoint tag, and its permission prompt is the approval
  land.py release --stage <n> --crash-free <percent>
                               production: the answer docs/agent/release.md gives for this stage (advance, hold or
                               rollback) as one brief. promote refuses until that file is filled. Dry run: no store call
  land.py commit -m <msg> -- <paths>
                               trunk mode: run the free gate and commit exactly these paths on the
                               integration branch, then push; a sensitive or spine path, or a gate file
                               that differs from the integration branch, is refused. With a live delegate grant, product
                               code that no test pins (revert-and-rerun) is not pushed: it is a fix slice (land too)
  land.py land <branch>        trunk mode, from any worktree: merge the branch into origin/<integration> in a temporary
                               worktree, refuse what commit refuses, gates.setup_cmd, else npm ci when there is a lockfile,
                               run the free gate there, push. Refused too: work of a stacked or needs-human pull
                               request, or a failing verdict on the branch head. One landing at a time: commit,
                               checkpoint and auto's merge wait too
  land.py checkpoint           trunk mode: one batch review of the range since the last checkpoint-N
                               tag, findings to fix slices, smoke test, tag checkpoint-N+1, report. A lock.md
                               changed since it was last read is printed first, with old and new lines.
                               The report asks the person to promote. With a delegate grant of scope release it
                               promotes by itself, unless a finding is high or critical, no smoke test is set, a gate file
                               differs or the live check failed twice in a row; then it runs gates.live_cmd and, on a
                               failure, puts the previous version back on the integration and release branches. Under a
                               grant the tests lens reviews too, and it promotes only when the suite passes twice and
                               every planted bug in docs/agent/mutants.json is caught; what is not is a fix slice
  land.py verify [<base>] [--show | --all]
                               run the tests this commit needs, once, on a clean checkout, and store the result for the
                               lenses; <base>: the branch or tag it changes (the integration branch); --show prints what is stored for this commit and runs nothing;
                               --all runs every slow test file (an area's slow entry) with no result on this commit, before the merge
  land.py suites [<base>]      CI: the suites of the areas HEAD touches since that commit, as JSON; no base, one that is not
                               there, or the release branch: the full suite. "[]" when no areas are set
  land.py protection           read only (gh api GET): admins may not bypass the rules on the integration, release and
                               default branches, and the token is not a classic token that can change them. Exit 0 OK,
                               1 not, with the steps for the builder, 2 could not check (gh failed, or the token
                               cannot read a setting). An OK does not prove a fine-grained token is Read-only and
                               not Read and write: only the token's page shows it (D-035). `auto` checks once and
                               only reports

In trunk mode commit, land, checkpoint and promote read the project file from origin/<integration>, never from the
checkout, and promote moves only to a tag the checkpoint recorded and pushed. auto, approved and status run the
base branch's copy of scripts/studio from a temporary folder (D-005), so a pull request never judges itself.

`auto` is the command the project pre-approves. `approved`, and `promote` in trunk mode, are
deliberately not pre-approved: the permission prompt each raises is the person's approval. Neither
merges past the floor in merge_policy.py.

Exit codes: 0 merged, landed or reported, 10 stacked, 11 held or refused, 12 waiting, 13 a leaf doubt to fix, 2 error.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import datetime as dt
import fcntl
import functools
import hashlib
import io
import json
import os
import re
import shlex
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty
sys.path.insert(0, str(Path(__file__).resolve().parent))
import heavy  # noqa: E402
import merge_policy  # noqa: E402

GATE_PATHS = ("scripts/studio", ".claude/hooks/studio", ".claude/settings.json", ".product-studio/project.json")
PROJECT_FILE = ".product-studio/project.json"
TEAM_FILE = ".product-studio/team.json"  # its spine_paths add to the profile's
FAILING = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
BLOCK_START, BLOCK_END = "<!-- studio:stack:start -->", "<!-- studio:stack:end -->"
EXIT = {"merge": 0, "stack": 10, "hold": 11, "wait": 12, "fix": 13}
CHECKPOINT = "checkpoint-"
CHECKPOINT_TAG = re.compile(r"checkpoint-([1-9][0-9]*)")  # exactly: checkpoint-008 is not a checkpoint
FIX_SLICES = ".product-studio/fix-slices.jsonl"
RUNS_FILE = ".product-studio/runs.jsonl"  # the run trace (spec 4.12): one line per run, outside any context window
RETRO_LOG, TICKETS = ".product-studio/retro-log.jsonl", ".product-studio/tickets.jsonl"  # D-004: low findings, findings outside the diff
LIVE_FAILURES = "live-failures"  # in store(): failed live checks in a row; studio.py delegate on removes it
LIVE_LIMIT = 2  # after this many, a delegate grant promotes nothing more
MAX_QUESTIONS = 3  # a report a person reads at a glance; the rest waits in `land.py summary`
WHOLE_FILE = "--unified=1000000"  # every changed file whole, so the classifier sees the test around each hunk
BASE_COPY = "STUDIO_BASE_COPY"  # D-005: the folder of the base branch's copy that decides; set by the run that made it
GATE_TIMEOUT = 30 * 60  # seconds for one gate command, so a hung test cannot hold the landing lock for ever
# Every file as text, whatever .gitattributes, a NUL byte or this clone's diff settings say: a hidden line is not judged.
CLASSIFIER_DIFF = ("-c", "core.quotepath=false", "diff", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
                   "--text", "--submodule=short", "--src-prefix=a/", "--dst-prefix=b/", WHOLE_FILE)
# A commit or a push of a judged object runs no hook: core.hooksPath may name a folder the change itself writes.
NO_HOOKS = ("-c", "core.hooksPath=/dev/null")


def run(*args: str, check: bool = True, cwd: Path | None = None,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(list(args), capture_output=True, text=True, cwd=cwd, env=env)
    if check and done.returncode != 0:
        raise SystemExit(f"error: {' '.join(args[:4])} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check).stdout.strip()


def gh_json(*args: str) -> Any:
    return json.loads(run("gh", *args).stdout or "null")


def root() -> Path:
    return Path(git("rev-parse", "--show-toplevel"))


def load_project() -> dict[str, Any]:
    try:
        return json.loads((root() / PROJECT_FILE).read_text())
    except (OSError, json.JSONDecodeError):
        raise SystemExit("error: no readable .product-studio/project.json: the merge policy has nothing to read")


def fetched(branch: str, missing_ok: bool = False) -> str:
    """The commit origin's branch holds now. Never the tracking ref as it stands: a plain fetch moves it only where
    remote.origin.fetch says so, and any command can write it, so a grant committed locally would read as origin's. A
    forced refspec, then ls-remote of where a push goes, must agree. With missing_ok, "" for a branch origin lacks."""
    ref = f"refs/remotes/origin/{branch}"
    if missing_ok and run("git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}", check=False).returncode == 2:
        return ""
    pushes = git("remote", "get-url", "--push", "--all", "origin").splitlines()
    places = ["origin"] if pushes == git("remote", "get-url", "--all", "origin").splitlines()[:1] else pushes
    for attempt in range(3):  # a branch that moves between the two reads is read again
        run("git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:{ref}")
        sha = git("rev-parse", "--verify", "-q", ref, check=False)
        listed = [dict((name, found) for found, name in (line.split("\t", 1) for line in
                                                        git("ls-remote", place, f"refs/heads/{branch}").splitlines()))
                  for place in places]
        if sha and all(refs.get(f"refs/heads/{branch}") == sha for refs in listed):
            return sha
    raise SystemExit(f"error: {ref} is not what origin holds for {branch}: check remote.origin in this clone's git config")


def base_project(base: str, name: str = "") -> dict[str, Any] | None:
    """The policy a decision uses: the base branch's copy, which this branch's agent cannot edit. `base` is the commit
    fetched() returned, `name` the branch it is, for the message."""
    shown = run("git", "show", f"{base}:{PROJECT_FILE}", check=False)
    if shown.returncode != 0:
        return None
    try:
        return json.loads(shown.stdout)
    except json.JSONDecodeError:
        raise SystemExit(f"error: {PROJECT_FILE} on {name or base} is not valid JSON: fix it on {name or base}, the merge policy is read from there")


def store() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio"


def stacked(number: Any) -> dict[str, Any]:
    """The record of this pull request's stacking, from the store verdict.py also uses. Empty when it never stacked."""
    try:
        record = json.loads((store() / "stacked" / f"{number}.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return record if isinstance(record, dict) else {}


def stacked_head(number: Any) -> str | None:
    """The commit this pull request was stacked at."""
    return stacked(number).get("head")


def fix_rounds(number: Any) -> int:
    """Fixer rounds used on this pull request, as `verdict.py round` counts them."""
    try:
        return int(json.loads((store() / "rounds" / f"{number}.json").read_text())["used"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return 0


def round_heads(number: Any) -> list[str]:
    """The commit each fixer round started from, oldest first."""
    try:
        found = json.loads((store() / "rounds" / f"{number}.json").read_text()).get("heads", [])
    except (OSError, ValueError, AttributeError):
        return []
    return [head for head in found if isinstance(head, str)] if isinstance(found, list) else []


def last_verdicts(heads: list[str]) -> dict[str, dict[str, Any]]:
    """The newest verdict of each lens over these commits."""
    return {lens: verdict for head in heads for lens, verdict in verdicts_at(head).items()}


def rounds_before(number: Any, head: str) -> list[str]:
    """The commits the rounds before this head started from, back to the last push no fixer round started (D-105): that one is
    read whole by every lens, and what was said before it no longer counts. Empty when this head is such a push. A round starts
    one push: the first head asked about after it, with no verdict on a commit in between."""
    heads = round_heads(number)
    heads = heads[:heads.index(head)] if head in heads else heads
    if not heads:
        return []
    path, first = store() / "rounds" / f"{number}.push", {}
    with contextlib.suppress(OSError, ValueError):
        first = json.loads(path.read_text())
    if heads[-1] not in first:
        first[heads[-1]] = head
        path.write_text(json.dumps(first))
    chain: list[str] = []
    for start, push in zip(reversed(heads), [head, *reversed(heads)]):
        between = git("rev-list", "--first-parent", f"{start}..{push}", check=False).splitlines()
        if first.get(start, push) != push or any(verdicts_at(at) for at in between if at != push):
            break
        chain.insert(0, start)
    return chain


def after_first(number: Any, head: str, verdicts: list[dict[str, Any]]) -> dict[str, Any]:
    """What merge_policy.after_round_one reads: each lens's blocking findings of the rounds before, the lines the fixes
    changed since round 1, and on each finding of this head its second reader's answer. Empty in round 1."""
    heads = rounds_before(number, head)
    shown, text = as_text("-c", "core.quotepath=false", "diff", "-U0", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
                          "--src-prefix=a/", "--dst-prefix=b/", heads[0], head, "--") if heads else (1, "")
    if shown:
        return {}
    earlier: dict[str, list[dict[str, Any]]] = {}
    for at in heads:
        for lens, verdict in verdicts_at(at).items():
            earlier.setdefault(lens, []).extend(item for item in verdict["findings"] if item["severity"] in merge_policy.BLOCKING_SEVERITIES)
    lines: dict[str, list[list[int]]] = {path: [] for path in changed_between(heads[0], head)}
    path = ""
    for line in text.splitlines():
        if line.startswith("+++ "):
            path = line[6:].rstrip("\t").strip('"')
        hunk = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
        if hunk and path in lines:
            lines[path].append([int(hunk[1]), int(hunk[1]) + max(int(hunk[2] or 1), 1) - 1])
    for verdict in verdicts:
        try:
            answers = json.loads((store() / "verdicts" / head / "second" / f"{verdict['lens']}.json").read_text())
        except (OSError, ValueError):
            continue
        for item in verdict["findings"]:
            item["second"] = answers.get(item["summary"])
    return {"earlier": earlier, "fix_lines": lines}


def carried(number: Any, files: list[str], head: str, tip: str, rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The passes of earlier rounds that still say something of this head (D-105): the fix changed only files that lens had
    read, and nothing sensitive or spine. The security lens reads every fix, so its pass is never carried."""
    heads = rounds_before(number, head)
    found = {}
    for lens, verdict in last_verdicts(heads).items():
        since = verdict["sha"]
        if verdict["verdict"] != "pass" or lens == "security" or run("git", "cat-file", "-e", f"{since}^{{commit}}", check=False).returncode:
            continue
        read = set(changed_between(git("merge-base", tip, since), since))
        fixed = [path for path in sorted(read | set(files)) if git("rev-parse", "-q", "--verify", f"{since}:{path}", check=False)
                 != git("rev-parse", "-q", "--verify", f"{head}:{path}", check=False)]
        text = diff_text(since, head, "--", *fixed) if fixed else ""
        if text is None or not set(fixed) <= read or merge_policy.matching(fixed, [*rules.get("sensitive_paths", []), *merge_policy.SELF_PATCH]) \
                or merge_policy.classify(fixed, text, rules)[0] == "spine":
            continue
        found[lens] = {**verdict, "sha": head, "carried": since}
    return found


def review_history(number: Any, head: str) -> dict[str, Any]:
    """The rounds of one pull request for its trace line (D-105): findings of high and of medium severity in each, and the
    hours from the first verdict to the last. Empty when no lens reported."""
    rounds = [list(verdicts_at(at).values()) for at in dict.fromkeys([*round_heads(number), head])]
    rounds = [found for found in rounds if found]
    times = sorted(str(verdict.get("at")) for found in rounds for verdict in found if verdict.get("at"))
    if not times:
        return {}
    count = lambda found, levels: sum(item.get("severity") in levels for verdict in found for item in verdict.get("findings", []))  # noqa: E731
    waited = dt.datetime.fromisoformat(times[-1]) - dt.datetime.fromisoformat(times[0])
    return {"found": [[count(found, ("high", "critical")), count(found, ("medium",))] for found in rounds],
            "hours": round(waited.total_seconds() / 3600, 1)}


def review_lines() -> list[str]:
    """What the reviews of the last 20 pull requests cost, for the report, and whether round 1 finds too little."""
    changes = {str(item["pr"]): item for item in read_jsonl(RUNS_FILE)
               if item.get("pr") and isinstance(item.get("review"), dict) and item["review"].get("found")}
    last = list(changes.values())[-20:]
    slices = sum(item.get("status") == "open" for item in read_jsonl(FIX_SLICES))
    lines = [f"Open fix slices: {slices}."] if slices else []
    if not last:
        return lines
    rounds = [len(item["review"]["found"]) for item in last]
    most = max(last, key=lambda item: len(item["review"]["found"]))
    by_round = [[sum(item["review"]["found"][at][level] for item in last if len(item["review"]["found"]) > at) for level in (0, 1)]
                for at in range(max(rounds))]
    if max(rounds) == 1 and not any(by_round[0]):  # nothing found, nothing to say: the report has one screen
        return lines
    lines.append(f"Reviews, last {len(last)} changes: rounds median {statistics.median(rounds):g}, most {max(rounds)} (#{most['pr']}); high/medium findings by round "
                 + ", ".join(f"{high}/{medium}" for high, medium in by_round[:4])
                 + f"; first to last review {statistics.median(item['review']['hours'] for item in last):g} h.")
    late, every = sum(high for high, _ in by_round[1:]), sum(high for high, _ in by_round)
    if late >= 3 and late * 4 >= every:
        lines.append(f"The first review is too weak: {late} of {every} high findings came after round 1. Make the slices smaller, or give "
                     "the lens that found them late a stronger model in its agent file.")
    return lines


CASES: dict[str, dict[str, int]] = {}  # what each command's own output says of its passed and failed cases
GATE_TIMES: list[dict[str, Any]] = []  # what this run measured, for its line in the trace: one item per gate command
DRILL_TIMES: list[float] = []  # seconds of each revert-and-rerun drill this run made


def main_checkout() -> Path:
    """The checkout every worktree of this clone shares: a trace written in a lane's worktree goes when the lane does."""
    first = git("worktree", "list", "--porcelain", check=False).splitlines()[:1]
    path = Path(first[0].split(" ", 1)[1]) if first else root()
    return path if (path / PROJECT_FILE).is_file() else root()


def since_commit(head: str) -> int | None:
    """Seconds from this commit to now; None when git cannot say or a clock is wrong."""
    at = git("show", "-s", "--format=%ct", head, "--", check=False)
    waited = round(dt.datetime.now(dt.timezone.utc).timestamp()) - int(at) if at.isdigit() else -1
    return waited if waited >= 0 else None


def trace(**fields: Any) -> None:
    """Append one line to the run trace with what this script knows, the seconds it measured included. A field it does not
    know is left out, never guessed."""
    fields = {**fields, "gates": GATE_TIMES, "drill_s": round(sum(DRILL_TIMES), 1) if DRILL_TIMES else None}
    entry = {"time": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
             **{key: value for key, value in fields.items() if value not in (None, "", {}, [])}}
    for home in dict.fromkeys((main_checkout(), root())):
        path = home / RUNS_FILE
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a") as handle:
                handle.write(json.dumps(entry) + "\n")
            return
        except OSError:  # a sandbox may keep a lane out of the main checkout
            continue


def approval(number: Any, head: str) -> dict[str, Any]:
    """What the trace says of a landing a person approved (D-074), so it is never counted as the policy's: whether the head
    is the commit that was stacked and how long it waited, when this pull request was stacked here."""
    record, found = stacked(number), {"by": "person"}
    if record.get("head"):
        found["unchanged"] = record["head"] == head
    try:
        waited = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(str(record.get("at")))
        found["waited_minutes"] = round(waited.total_seconds() / 60)
    except (ValueError, TypeError):  # an older record has no time
        pass
    return found


def route(name: str, head: str, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """D-004: append each finding to `name` once per commit and finding; return the new entries."""
    path = root() / name
    seen = {(item.get("commit"), item.get("lens"), item.get("summary"), item.get("path")) for item in read_jsonl(name)}
    added = []
    for item in findings:
        entry = {"lens": item["lens"], "severity": item.get("severity"), "summary": item.get("summary", ""), "path": item.get("path", ""),
                 "commit": head, "date": dt.date.today().isoformat()}
        if (head, entry["lens"], entry["summary"], entry["path"]) not in seen:
            seen.add((head, entry["lens"], entry["summary"], entry["path"]))
            added.append(entry)
    if added:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.writelines(json.dumps(entry) + "\n" for entry in added)
    return added


def task_type(labels: list[str]) -> str | None:
    """The task type for the trust ramp: a label `type:<name>` on the pull request. None is the type `general`."""
    return next((label[5:].strip().lower() for label in labels if label.lower().startswith("type:") and label[5:].strip()), None)


def verdict_map(verdicts: list[dict[str, Any]]) -> dict[str, str]:
    return {str(item.get("lens")): str(item.get("verdict")) for item in verdicts if item.get("lens")}


def team_spine(text: str | None) -> list[str]:
    """The spine paths the team plan adds. A missing or unreadable plan adds none."""
    try:
        paths = json.loads(text or "{}").get("spine_paths", [])
    except (json.JSONDecodeError, AttributeError):
        return []
    return [path for path in paths if isinstance(path, str)] if isinstance(paths, list) else []


def changed_files(info: dict[str, Any], base: str) -> tuple[list[str], int]:
    """GitHub lists at most 100 files and only the new path of a rename, so ask git too and count what is missing."""
    paths = {item["path"] for item in info.get("files", [])}
    head = info["headRefOid"]
    git("fetch", "--quiet", "origin", info["headRefName"], check=False)
    if run("git", "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode == 0:
        diff = run("git", "diff", "--name-only", "-z", "--no-renames", f"{base}...{head}", "--", check=False)
        if diff.returncode == 0:
            paths |= {path for path in diff.stdout.split("\0") if path}
    return sorted(paths), max(0, int(info.get("changedFiles") or 0) - len(paths))


def project_versions(base: str, head: str) -> dict[str, str | bool | None]:
    """D-029: the project file at the merge base of the base commit and the head, and at the head, as git shows them; None
    where git cannot (a new or deleted file, a commit not fetched). merge_policy.project_change judges the two.
    D-033: "filters_registries" is True only when the project's scripts/studio/studio.py defines KNOWN_REGISTRIES at
    both: a 3.2.0 copy, edited or not yet refreshed by the install (D-034), adds any registry host to the allowlist."""
    fork = run("git", "merge-base", base, head, check=False).stdout.strip()

    def show(ref: str, path: str = PROJECT_FILE) -> str | None:
        done = run("git", "show", f"{ref}:{path}", check=False) if ref else None
        return done.stdout if done is not None and done.returncode == 0 else None
    filters = all("KNOWN_REGISTRIES" in (show(ref, "scripts/studio/studio.py") or "") for ref in (fork, head))
    return {"base": show(fork), "head": show(head), "filters_registries": filters}


def diff_text(*args: str) -> str | None:
    """The diff the classifier reads, computed here with git and never taken from an agent. None when git cannot."""
    done, text = as_text(*CLASSIFIER_DIFF, *args)
    return text if done == 0 else None


def as_text(*args: str) -> tuple[int, str]:
    """A git command's exit code and output, with no newline translated and no byte refused: a diff read as text holds
    whatever the files hold, a screenshot included."""
    done = subprocess.run(["git", *args], capture_output=True)
    return done.returncode, done.stdout.decode(errors="replace")


def mutation_status(head: str) -> str:
    """The revert-and-rerun result for this commit, from the store mutation_check.py writes; no_drill while none ran."""
    try:
        status = json.loads((store() / "mutation" / f"{head}.json").read_text()).get("status")
    except (OSError, json.JSONDecodeError, AttributeError):
        return "no_drill"
    return status if status in ("pinned", "unpinned", "no_drill", "skipped") else "no_drill"


def constraints_facts(head: str, profile: dict[str, Any]) -> dict[str, Any] | None:
    """CONSTRAINTS.md (spec P1-13): `studio.py constraints check` on the head commit. None when the state has no file
    (the event state), or the project has none yet. block and warn hold one line per failing row; an unchecked row (no number) is a warn;
    no_check holds a numbered row with no check command (Q-004), which merge_policy reads as a floor reason."""
    script = Path(__file__).resolve().parent / "studio.py"
    if profile.get("constraints", "none") == "none" or not script.is_file() or not (root() / "CONSTRAINTS.md").is_file():
        return None
    if git("rev-parse", "HEAD") != head:
        return {"status": "not_run", "block": [], "warn": [], "no_check": []}
    done = run(sys.executable, str(script), "--dir", str(root()), "constraints", "check", "--json", check=False)
    try:
        rows = json.loads(done.stdout)
    except json.JSONDecodeError:
        return {"status": "ran", "block": ["could not run the checks: " + (done.stdout + done.stderr).strip()[:200]], "warn": [], "no_check": []}
    line = lambda r: f"{r['id']} {r['constraint']} ({r['number']}): {r['detail'] or r['status']}"  # noqa: E731
    return {"status": "ran", "block": [line(r) for r in rows if r["status"] == "block"],
            "warn": [line(r) for r in rows if r["status"] in ("warn", "unchecked")],
            "no_check": [r["detail"] for r in rows if r["status"] == "no_check"]}


@heavy.turn("revert-and-rerun")
def mutation_drill(info: dict[str, Any], result: dict[str, Any], profile: dict[str, Any], waited: bool = False) -> str:
    """Where the profile requires revert-and-rerun (spec P1-6): run it once per spine commit, and once per commit that takes
    an id off the waiting list. Off the spine: skipped."""
    head = info["headRefOid"]
    if result.get("class") != "spine" and not waited:
        return "skipped"
    script = Path(__file__).resolve().parent / "mutation_check.py"
    if script.is_file() and not (store() / "mutation" / f"{head}.json").is_file():
        print(f"revert-and-rerun on {head[:12]}: the tests run with the change outside the tests reverted")
        started = time.monotonic()
        with heavy.session("revert-and-rerun"):
            run(sys.executable, str(script), "--base", f"origin/{info['baseRefName']}", "--head", head,
                "--test-cmd", str(profile.get("testing", {}).get("fast_cmd") or profile.get("gates", {}).get("test_cmd") or ""), check=False)
        DRILL_TIMES.append(time.monotonic() - started)
    return mutation_status(head)


# --- tests that prove themselves (3.10.0, under a live grant) -----------------------
# Answers: in a delegated run nobody reads the code between the builds, and a test that only checks the function exists
# passes every gate (seen: mutation_check.py told the two apart on the same change, 2026-12-23).

def gate_script(commit: str, name: str, args: list[str], data: str = "") -> subprocess.CompletedProcess[str] | None:
    """One studio script as this commit of origin holds it, run from a temporary folder, so neither the branch nor an
    edited checkout supplies it. "{data}" among the arguments is a file holding `data`. None: the commit has no such script."""
    source = file_at(commit, f"scripts/studio/{name}")
    if source is None:
        return None
    with tempfile.TemporaryDirectory(prefix="studio-gate-") as folder:
        script, extra = Path(folder) / name, Path(folder) / "data.json"
        script.write_text(source)
        extra.write_text(data)
        return timed([sys.executable, str(script), *(str(extra) if item == "{data}" else item for item in args)])


def fresh_setups(profile: dict[str, Any], commit: str, files: list[str]) -> list[str]:
    """What a fresh worktree of this commit needs before its tests run, as `--setup` arguments: the project's
    `gates.setup_cmd`, else `installs`, read from the commit."""
    own = setup_command(profile.get("gates", {}))
    if own:
        return [f"--setup={own}"]
    folders = {""} | {path.rpartition("/")[0] for path in files if path.rpartition("/")[2] in merge_policy.NPM_FILES}
    return ["--setup=npm ci --ignore-scripts" + (f" --prefix {shlex.quote(folder)}" if folder else "")
            for folder in sorted(folders) if file_at(commit, f"{folder}/package-lock.json".lstrip("/")) is not None]


def setup_command(gates: dict[str, Any]) -> str:
    """What the project says a fresh worktree needs before its tests run; empty: `npm ci` where there is a lockfile."""
    return str(gates.get("setup_cmd") or "").strip()


HEAVY: set[str] = set()  # the full suite and the areas' suites: one at a time on this machine (D-098). The fast loop waits for nothing


def loops(profile: dict[str, Any]) -> tuple[str, str]:
    """(the fast test loop, the whole suite), each falling back to the other."""
    full = str(profile.get("gates", {}).get("test_cmd") or "").strip()
    HEAVY.update({full, *(area["cmd"] for area in profile.get("testing", {}).get("areas") or [])})
    return str(profile.get("testing", {}).get("fast_cmd") or "").strip() or full, full


@heavy.turn("revert-and-rerun")
def pin_drill(profile: dict[str, Any], files: list[str], base: str, head: str) -> tuple[str, str]:
    """Revert-and-rerun for the product code this change holds: (status, reason), ("", "") when it holds none. The answer
    is this run's own output, never the store's record, which any session can write. Only "pinned" lands, and its reason
    names what had no stub."""
    diff = diff_text(f"{base}...{head}", "--") or ""
    code = merge_policy.drill_files(files, diff, profile.get("merge", {}).get("ui_paths", []))
    if not code:
        return ("no_drill", "an id left the waiting list and no product code changed") if merge_policy.left_waiting(diff) else ("", "")
    started = time.monotonic()
    done = gate_script(base, "mutation_check.py", ["--base", base, "--head", head, "--test-cmd", loops(profile)[0], "--baseline",
                                                  *fresh_setups(profile, head, files), *(f"--only={path}" for path in code)])
    DRILL_TIMES.append(time.monotonic() - started)
    if done is None:
        return "no_drill", "origin has no scripts/studio/mutation_check.py: run the review-loop install again and land it"
    try:
        record = json.loads(done.stdout.strip().splitlines()[-1])
        if done.returncode == 0 and record["head"] == head and record["status"] in ("pinned", "unpinned", "no_drill", "skipped"):
            reason = f"{record.get('reason', '')} ({', '.join(code[:5])})"
            unchecked = record.get("not_stub_checked") or []
            if record["status"] == "pinned" and unchecked:
                reason = (f"pinned by the revert, but no stub checked {'; '.join(unchecked[:8])}"
                          + (f" and {len(unchecked) - 8} more" if len(unchecked) > 8 else ""))
            elif record["status"] == "pinned":
                reason = ""
            return record["status"], reason
    except (ValueError, IndexError, KeyError, TypeError):
        pass
    return "no_drill", f"the drill did not finish: {one_line((done.stderr or done.stdout)[-300:], 200)}"


def unpinned(profile: dict[str, Any], files: list[str], base: str, head: str) -> str:
    """Why `commit` and `land` do not push this change under a live grant; empty when they may."""
    status, reason = pin_drill(profile, files, base, head)
    if status == "pinned" and reason:
        print(f"note: revert-and-rerun: {reason}")
    return "" if status in ("", "pinned") else f"{merge_policy.DRILL.format(status=status)}. {reason}"


# --- the waiting list (D-095) -------------------------------------------------------
# Answers: every BH- test of a phase waited for its own ruling (seen in a builder's web project). A person approves the
# phase once; an id then leaves the list with the code that builds it, and this run says whether that is so.

def waiting_ids(commit: str) -> list[str]:
    return (file_at(commit, merge_policy.WAITING_FILE) or "").split()


def names_test(commit: str, item: str) -> bool:
    found = run("git", "grep", "-lE", f"BH[-_]?{item[3:]}([^0-9]|$)", commit, "--", check=False).stdout.splitlines()
    return any(merge_policy.TEST_PATH.search(line.partition(":")[2]) for line in found)


@functools.lru_cache(maxsize=None)
@heavy.turn("the waiting list")
def put_back(command: str, setups: tuple[str, ...], gone: tuple[str, ...], fork: str, head: str) -> dict[str, str]:
    """In a temporary worktree at this commit, with the tests as they were before the change: the loop passes, and with one
    id back on the list it fails and names it. The change's own tests stay out, because any of them, a dummy one included,
    could stand in for the code. One id at a time, so that another test's failure does not speak for it."""
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="studio-waiting-") as folder:
        tree = Path(folder).resolve() / "tree"
        git(*NO_HOOKS, "worktree", "add", "--quiet", "--detach", str(tree), head)
        try:
            def here(line: str) -> subprocess.CompletedProcess[str]:
                return timed(["sh", "-c", f"cd {shlex.quote(str(tree))} || exit 1\nexport STUDIO_PROOF=1\n{line}"])  # a listed test runs, whatever the loop skips
            for path in git("diff", "--name-only", "--no-renames", "-z", fork, head).split("\0"):
                if path and path != merge_policy.WAITING_FILE and (merge_policy.TEST_PATH.search(path) or merge_policy.TEST_SETUP.search(path)):
                    if run("git", "-C", str(tree), "--literal-pathspecs", "checkout", "--quiet", fork, "--", path, check=False).returncode != 0:
                        (tree / path).unlink()  # the change adds it
            failed = next((line for line in (*setups, command) if here(line).returncode != 0), "")
            if failed:
                return dict.fromkeys(gone, f"`{failed}` fails in a fresh worktree at {head[:12]} with the tests as they were approved")
            listed, proof = tree / merge_policy.WAITING_FILE, {}
            before = listed.read_text()
            for item in gone:
                listed.write_text(f"{before.rstrip()}\n{item}\n".lstrip())
                done = here(command)
                proof[item] = (f"`{command}` still passes with {item} back on the list" if done.returncode == 0 else
                               merge_policy.PROVED if item[3:] in merge_policy.BH_TAG.findall(done.stdout + done.stderr) else
                               f"`{command}` fails with {item} back on the list and does not name it")
            return proof
        finally:
            git("worktree", "remove", "--force", str(tree), check=False)
            DRILL_TIMES.append(time.monotonic() - started)


def prove_waiting(profile: dict[str, Any], files: list[str], diff: str, base: str, head: str) -> dict[str, str]:
    """For each id this commit takes off the waiting list: `proved`, or why it is not. Read from the two commits, never
    from the working tree. Nothing runs for a change to the list that is spine whatever the run would say."""
    gone = merge_policy.left_waiting(diff)
    if not gone or merge_policy.waiting_change(files, diff, dict.fromkeys(gone, merge_policy.PROVED)):
        return {}
    absent = [item for item in gone if not (names_test(base, item) and names_test(head, item))]
    if absent:
        return dict.fromkeys(gone, f"no test names {', '.join(absent)} on both sides of the change")
    command = loops(profile)[0]
    if not command:
        return dict.fromkeys(gone, "no test command is set")
    return put_back(command, tuple(item.partition("=")[2] for item in fresh_setups(profile, head, files)), tuple(gone),
                    git("merge-base", base, head), head)


def still_waiting(commit: str) -> str:
    """Why nothing is promoted while an id waits: no test is skipped before a release. Empty when none does."""
    left = waiting_ids(commit)
    return merge_policy.named(f"{len(left)} approved behaviour(s) are not built yet ({merge_policy.WAITING_FILE})", left) if left else ""


def send_back(head: str, why: str) -> None:
    """A change no test pins is the test agent's next fix slice, never the builder's question."""
    record_fix_slices("drill", head, {"tests": {"findings": [{"severity": "medium", "summary": why}]}})


MUTANTS = "docs/agent/mutants.json"


@heavy.turn("the planted bugs")
def planted_gaps(profile: dict[str, Any], head: str, release: str) -> list[str]:
    """Every planted bug the fast loop does not fail on, or why none could be tried. A mutant the release branch holds
    still runs while the line it breaks is there, so deleting a survivor hides nothing."""
    def listed(commit: str) -> tuple[str, list[dict[str, str]]]:
        data = json.loads(file_at(commit, MUTANTS) or "")
        data = {"mutants": data} if isinstance(data, list) else data
        if not all(isinstance(item.get(key), str) for item in data["mutants"] for key in ("id", "file", "find", "replace")):
            raise ValueError("a mutant needs id, file, find and replace as text")
        return str(data.get("broken") or ""), data["mutants"]
    unreadable = (ValueError, KeyError, TypeError, AttributeError)
    write = f"write {MUTANTS}, one realistic one-line bug in product code for each core flow"
    try:
        broken, now = listed(head)
    except unreadable:
        return [f"the planted bugs did not run, {MUTANTS} is missing or unreadable: {write}"]
    try:
        before = listed(release)[1]
    except unreadable:
        before = []
    same = lambda item: (item["file"], item["find"], item["replace"])  # noqa: E731
    there = {same(item) for item in now}
    kept = [item for item in before if same(item) not in there and (file_at(head, item["file"]) or "").count(item["find"]) == 1]
    # A bug planted in a test file fails the loop by itself. Each id is made unique: a later result would replace an earlier.
    mutants = [{**item, "id": f"{item['id']} ({number})"} for number, item in enumerate(now + kept, 1)
               if not merge_policy.TEST_PATH.search(os.path.normpath(item["file"]))]
    if not mutants:
        return [f"the planted bugs did not run, none is in product code: {write}"]
    done = gate_script(head, "planted_bugs.py",
                       ["--mutants", "{data}", "--cmd", loops(profile)[0],
                        *fresh_setups(profile, head, [item["file"] for item in mutants])],
                       json.dumps({"broken": broken, "mutants": mutants}))
    if done is None:
        return ["the planted bugs did not run, scripts/studio/planted_bugs.py is missing: run the review-loop install again"]
    try:
        results = json.loads(done.stdout)
        return [f"planted bug {item['id']} in {item['file']} {results.get(item['id'], 'not run')}: `{item['find']}` -> "
                f"`{item['replace']}`" for item in mutants if results.get(item["id"]) != "killed"]
    except unreadable:
        return [f"the planted bugs could not run: {one_line((done.stderr or done.stdout)[-300:], 200)}"]


def prove(profile: dict[str, Any], head: str, release: str) -> dict[str, dict[str, Any]]:
    """The checkpoint's proof under a live grant: the whole suite twice in a row, then the planted bugs. Findings by
    name, shaped as verdicts for record_fix_slices; any one stops the promotion."""
    test = loops(profile)[1]
    passed = [run_commands([test])[0] for _ in range(2)] if test else [False]
    flaky = store() / "flaky" / head  # a commit whose suite once differed from itself is not promoted by trying again
    if any(passed) and not all(passed):
        flaky.parent.mkdir(parents=True, exist_ok=True)
        flaky.touch()
    suite = ([f"the suite `{test}` passes only sometimes at {head[:12]}: find and fix the flaky test"] if flaky.exists() else
             [] if all(passed) else [f"the suite `{test}` fails at {head[:12]}" if test else "no test command is set"])
    return {name: {"findings": [{"severity": "medium", "summary": item} for item in items]}
            for name, items in (("suite", suite), ("planted-bugs", planted_gaps(profile, head, release))) if items}


def gate_state(info: dict[str, Any], head: str) -> str:
    """The checks of this pull request. A draft's run of the project gate is not named studio-gate (D-096): until the run that
    follows the draft reports that name, the area suites have not run on this commit and it waits."""
    checks = info.get("statusCheckRollup") or []
    state = checks_state(checks)
    if state == "green" and not info.get("isDraft") and "ready_for_review" in (file_at(head, ".github/workflows/studio-gate.yml") or "") \
            and not any(item.get("name") == "studio-gate" for item in checks):
        return "pending"
    return state


def current(rollup: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Without the cancelled checks of a workflow run that a newer run of the same workflow replaced on this commit: a push or a
    pull request taken out of draft cancels the older run (D-096). A cancelled newest run stays, and counts as failing."""
    def run_id(item: dict[str, Any]) -> int:
        found = re.search(r"/actions/runs/(\d+)", str(item.get("detailsUrl") or ""))
        return int(found.group(1)) if found else 0

    newest: dict[str, int] = {}
    for item in rollup:
        name = str(item.get("workflowName") or "")
        newest[name] = max(newest.get(name, 0), run_id(item))
    return [item for item in rollup if str(item.get("conclusion") or "").upper() != "CANCELLED" or not run_id(item)
            or run_id(item) == newest[str(item.get("workflowName") or "")]]


def checks_state(rollup: list[dict[str, Any]]) -> str:
    if not rollup:
        return "none"
    results = [(item.get("conclusion") or item.get("state") or "").upper() for item in rollup]
    statuses = [(item.get("status") or "").upper() for item in rollup]
    if any(result in FAILING for result in results):
        return "failing"
    if any(result in ("", "PENDING", "EXPECTED") or status in ("IN_PROGRESS", "QUEUED", "PENDING", "WAITING") for result, status in zip(results, statuses)):
        return "pending"
    return "green"


def suites(profile: dict[str, Any], files: list[str]) -> list[dict[str, str]]:
    """The slow suites this change needs, as {name, cmd} (D-096): the areas it touches; the full suite when a file no area
    covers changed, documents and the loop's own logs aside. Without areas: the full suite when the diff matches the trigger."""
    testing, full = profile.get("testing", {}), {"name": "full", "cmd": loops(profile)[1]}
    areas = testing.get("areas") or []
    if not areas:
        trigger = testing.get("e2e_trigger") or profile.get("merge", {}).get("ui_paths", [])
        return [full] if full["cmd"] and merge_policy.matching(files, trigger) else []
    covered = {path for area in areas for path in merge_policy.matching(files, area["paths"])}
    if any(not merge_policy.is_document(path) and path not in merge_policy.LOOP_FILES for path in set(files) - covered):
        return [full]
    return [{"name": area["name"], "cmd": area["cmd"]} for area in areas if merge_policy.matching(files, area["paths"])]


# --- the fast loop and CI against their time budget (D-097) -------------------------
# Answers: CI went from 4 minutes to between 58 and 77 and the loop to 25 before anyone looked (a builder's web project).

SLOWEST: dict[str, str] = {}  # what each command's own output says about its slowest test files
FASTER = ("To make it faster, in this order: do not run what the change cannot affect (profile.testing.areas); profile the code under test "
          "once; split the slowest files so that every core works; move the wide grid of cases to the full suite; more machines last")
TWICE_FROM = 10  # seconds: below this, twice the median is noise
FILE_TIME = re.compile(
    r"^\s*(?P<s1>[\d.]+)(?P<u1>s) (?:call|setup|teardown)\s+(?P<f1>[^\s:]+)::"  # pytest --durations
    r"|^\s*\S\s+(?P<f2>\S+\.\w+)\s+\(\d+ tests?[^)]*\)\s+(?P<s2>[\d.]+)\s*(?P<u2>ms|s)\b"  # Vitest
    r"|^(?:PASS|FAIL)\s+(?P<f3>\S+)\s+\((?P<s3>[\d.]+)\s*(?P<u3>ms|s)\)"  # Jest
    r"|^(?:ok|FAIL)\s+(?P<f4>\S+)\s+(?P<s4>[\d.]+)(?P<u4>s)\b", re.MULTILINE)  # Go


def slowest_files(output: str) -> str:
    """The three slowest test files, when the runner prints them; empty otherwise."""
    spent: dict[str, float] = {}
    for found in FILE_TIME.finditer(re.sub(r"\x1b\[[\d;]*m", "", output)):
        name, seconds, unit = next((found[f"f{n}"], found[f"s{n}"], found[f"u{n}"]) for n in "1234" if found[f"f{n}"])
        try:
            spent[name] = spent.get(name, 0) + float(seconds) / (1000 if unit == "ms" else 1)
        except ValueError:
            continue
    return ", ".join(f"{name} {spent[name]:.1f} s" for name in sorted(spent, key=lambda name: -spent[name])[:3])


def slow_loop(profile: dict[str, Any], seconds: Any) -> str:
    """Why this run of the fast loop is too slow: over its budget, or over twice the median of the ten runs before it.
    Empty when it is not, or when nothing measured it."""
    command = loops(profile)[0]
    if not command or not isinstance(seconds, (int, float)):
        return ""
    budget = profile.get("testing", {}).get("fast_budget_s", 60)
    earlier = [gate["s"] for item in read_jsonl(str(main_checkout() / RUNS_FILE)) for gate in (item["gates"] if isinstance(item.get("gates"), list) else [])
               if isinstance(gate, dict) and gate.get("cmd") == command and gate.get("ok") and isinstance(gate.get("s"), (int, float))][-10:]
    usual = statistics.median(earlier) if len(earlier) >= 3 else None
    if seconds > budget:
        why = f"over its budget of {budget:g} s (profile.testing.fast_budget_s)"
    elif usual is not None and seconds >= TWICE_FROM and seconds > 2 * usual:
        why = f"more than twice its usual {usual:g} s"
    else:
        return ""
    slow = SLOWEST.get(command) or "the test command does not print them"
    return f"the fast loop `{one_line(command, 60)}` took {seconds:g} s, {why}. Slowest test files: {slow}. {FASTER}"


def loop_seconds(profile: dict[str, Any]) -> Any:
    """The seconds of the passing fast loop this process ran."""
    return next((item["s"] for item in reversed(GATE_TIMES) if item["cmd"] == loops(profile)[0] and item["ok"]), None)


def loop_slice(profile: dict[str, Any], head: str, why: str) -> None:
    """Outside production a slow loop is a note and one fix slice, open until it is done: never a stop."""
    print(f"note: {why}.")
    if not any(item.get("lens") == "fast-loop" and item.get("status") == "open" for item in read_jsonl(FIX_SLICES)):
        record_fix_slices("fast-loop", head, {"fast-loop": {"findings": [{"severity": "medium", "summary": why}]}})
        print(f"It is a fix slice in {FIX_SLICES}.")


def check_times(rollup: list[dict[str, Any]]) -> list[tuple[float, float, str]]:
    """(start, end, name) of each finished check, by GitHub's own clock."""
    found = []
    for item in rollup:
        try:
            start, end = (dt.datetime.fromisoformat(str(item[key]).replace("Z", "+00:00")).timestamp() for key in ("startedAt", "completedAt"))
        except (KeyError, ValueError):
            continue
        if end >= start > 0:  # a check that has not run carries the year 1
            found.append((start, end, one_line(str(item.get("name") or item.get("context") or "CI"), 60)))
    return found


def review_round(head: str, rollup: list[dict[str, Any]]) -> dict[str, Any]:
    """What this fix round cost: seconds from the fix's commit to the end of its last check, or of the tests run here when
    there is no CI, and what took most of them. The commit's time stands for the push, which GitHub does not report."""
    times = check_times(rollup)
    at = git("show", "-s", "--format=%ct", head, "--", check=False)
    ran = [(item["s"], one_line(str(item["cmd"]), 60)) for item in GATE_TIMES] if not times else [(end - start, name) for start, end, name in times]
    if not ran or not at.isdigit():
        return {}
    spent = round((max(end for _, end, _ in times) if times else time.time()) - int(at))
    return {"round_s": spent, "round_cmd": {"cmd": max(ran)[1], "s": round(max(ran)[0], 1)}} if spent >= 0 else {}


def slow_ci(profile: dict[str, Any], rollup: list[dict[str, Any]]) -> str:
    """A note when this pull request's checks took longer than profile.testing.ci_budget_min, by GitHub's own times. Never a
    doubt, in any state: a project whose CI is slow must still land the change that makes it faster (the builder, 2026-12-30)."""
    times = check_times(rollup)
    minutes = (max(end for _, end, _ in times) - min(start for start, _, _ in times)) / 60 if times else 0
    budget = profile.get("testing", {}).get("ci_budget_min", 10)
    return (f"CI took {minutes:.0f} minutes, over its budget of {budget:g} (profile.testing.ci_budget_min): this holds nothing. "
            f"{FASTER}") if minutes > budget else ""


def test_commands(profile: dict[str, Any], files: list[str], everything: bool = False) -> list[str]:
    """The fast loop (D-070), then the slow suites the change needs; `everything` before a release, where areas are set.
    Empty fields fall back to the full suite."""
    fast, full = loops(profile)
    if fast == full and not profile.get("testing", {}).get("areas"):
        return [full]
    slow = [full] if everything and profile["testing"].get("areas") else [item["cmd"] for item in suites(profile, files)]
    own = [fast] if fast != full else []
    return list(dict.fromkeys(own + slow)) or [full]


# What an area's tests rest on beside its own files: locks, the versions of the tools, and the workflow. The runner's image,
# which holds the tools themselves, is added to the key by the workflow.
RESTS_ON = re.compile(r"(?:^|/)(?:[^/]*\.lock|[^/]*lock\.(?:json|yaml)|bun\.lockb|go\.sum|Package\.resolved|requirements[^/]*\.txt|\.tool-versions"
                      r"|\.(?:nvmrc|node-version|python-version|ruby-version|xcode-version)|rust-toolchain(?:\.toml)?)$|^\.github/workflows/")


def pass_key(profile: dict[str, Any], area: dict[str, Any], shard: str) -> str:
    """The name of a remembered pass (D-096): the same area files, locks, tool versions, workflow and commands. One byte of any
    of them is another name."""
    held = [line.partition("\t")[::2] for line in git("ls-tree", "-r", "-z", "HEAD").split("\0") if line]
    mine = set(merge_policy.matching([path for _, path in held], area["paths"]))
    rests = [f"{entry} {path}" for entry, path in held if path in mine or RESTS_ON.search(path)]
    return hashlib.sha256("\0".join([area["cmd"], str(profile.get("gates", {}).get("build_cmd")), shard, *rests]).encode()).hexdigest()


def ci_suites(profile: dict[str, Any], names: list[str], state: str) -> int:
    """What the CI template's area jobs run beside the fast loop. A range it cannot read runs the full suite. An area gets the
    key of a remembered pass only outside production, and never the full suite, which is what a release and a promotion run."""
    base, full = names[0] if names else "", {"name": "full", "cmd": loops(profile)[1]}
    release = profile.get("merge", {}).get("release_branch")
    found = run("git", "diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD", check=False) if base else None
    if not every_suite(profile):
        picked = []
    elif found is None or found.returncode != 0 or (release and base == f"origin/{release}"):
        picked = [full]
    else:
        picked = suites(profile, [path for path in found.stdout.split("\0") if path])
    if every_suite(profile):
        names = [item["name"] for item in picked]
        for area in profile["testing"]["areas"]:  # a wrong path list shows here; stdout is the job matrix alone
            why = "in the full suite" if names == ["full"] else "runs" if area["name"] in names else "skipped, no changed file is in"
            print(f"area {area['name']}: {why} ({', '.join(area['paths'])})", file=sys.stderr)
    shards = {area["name"]: area.get("shards", 1) for area in profile.get("testing", {}).get("areas") or []}
    areas = {area["name"]: area for area in profile.get("testing", {}).get("areas") or []} if state in ("event", "prototype") else {}
    print(json.dumps([{**item, "name": item["name"] + (f" {part}/{total}" if total > 1 else ""), "shard": part, "shards": total,
                       "key": pass_key(profile, areas[item["name"]], f"{part}/{total}") if item["name"] in areas else ""}
                      for item in picked for total in [shards.get(item["name"], 1)] for part in range(1, total + 1)]))
    return 0


def every_suite(profile: dict[str, Any]) -> list[str]:
    """With areas set, a landing ran only the suites it touched: what a checkpoint adds before anything is promoted."""
    return [loops(profile)[1]] if profile.get("testing", {}).get("areas") else []


def local_verify(head: str, profile: dict[str, Any], files: list[str], everything: bool = False) -> tuple[bool, str]:
    """With no CI, the tests run here, on the exact commit, before anything merges."""
    gates = profile.get("gates", {})
    if git("rev-parse", "HEAD") != head:
        return False, "check out the pull request head to test it: this checkout is on another commit"
    dirty = [line.split(maxsplit=1)[-1] for line in git("status", "--porcelain", "--untracked-files=no").splitlines() if line.strip()]
    dirty = [path for path in dirty if path != FIX_SLICES]  # auto writes it itself; checkpoint and land pass it too
    if dirty:
        return False, ("tracked files have uncommitted changes, so the tests would not test the commit: "
                       + ", ".join(dirty[:5]) + (" and more" if len(dirty) > 5 else "") + ". Commit or restore them.")
    tests = test_commands(profile, files, everything)
    if not any(tests):
        return False, "no test command is set (studio.py set profile.gates.test_cmd=...)"
    passed, note = run_commands([citation_command(gates), gates.get("build_cmd")])
    # Where CI is required (production) a merge never rests on a stored result: the tests run again here.
    return run_tests(head, tests, reuse=not gates.get("ci_required", True)) if passed else (passed, note)


# --- one test result per commit (D-094) ---------------------------------------------
# Answers: for one commit the builder agent, a lens, land.py and CI each ran the same loop (seen in a builder's web project).

def result_file(sha: str, command: str) -> Path:
    return store() / "results" / sha / f"{hashlib.sha256(command.encode()).hexdigest()[:16]}.json"


def stored_result(sha: str, command: str) -> dict[str, Any]:
    """What this command said on this commit, or empty. The record names both, so a file under another name says nothing."""
    try:
        record = json.loads(result_file(sha, command).read_text())
    except (OSError, ValueError):
        return {}
    return record if isinstance(record, dict) and (record.get("sha"), record.get("cmd")) == (sha, command) else {}


def unclean(sha: str) -> str:
    """Why this checkout is not exactly that commit; empty when it is. Git-ignored files (installed packages) are allowed."""
    if git("rev-parse", "HEAD") != sha:
        return "this checkout is on another commit"
    changed = [line[3:] for line in run("git", "status", "--porcelain", "--untracked-files=all").stdout.splitlines()]
    changed = [path for path in changed if path not in (FIX_SLICES, RUNS_FILE)]  # this script writes both itself
    return f"it holds changes that are not in the commit: {', '.join(changed[:5])}" if changed else ""


def store_result(sha: str, command: str, passed: bool, seconds: float, **more: Any) -> None:
    """The caller has checked that the tests saw exactly this commit. A failure stays on the record of its commit, so a
    test that passes on a second try shows as flaky."""
    before = stored_result(sha, command)
    path = result_file(sha, command)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"sha": sha, "cmd": command, "passed": passed, "s": seconds,
                                "failures": int(before.get("failures", 0)) + (not passed),
                                **more, **({"runs": int(before.get("runs", 0)) + 1} if more else {}),
                                "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}) + "\n")


def run_tests(sha: str, commands: list[str], reuse: bool) -> tuple[bool, str]:
    """The test commands on this commit, each result stored when the checkout is exactly it, before and after the run.
    With `reuse`, a pass stored for this commit and command, with no failure beside it, stands."""
    notes = []
    for command in filter(None, commands):
        known = stored_result(sha, command)
        if reuse and known.get("passed") is True and not known.get("failures"):
            notes.append(f"`{command}` passed on this commit already ({known.get('s')} s, {known.get('at')}): not run again")
            continue
        exact = not unclean(sha)
        passed, note = run_commands([command])
        if exact and not unclean(sha):
            store_result(sha, command, passed, GATE_TIMES[-1]["s"])
        if not passed:
            return False, note
    return True, "; ".join(notes)


def keep_results(sha: str, profile: dict[str, Any]) -> None:
    """After `commit` or `land`: the gate's own test runs, stored for the commit they made when the working tree is that commit."""
    left = [*git("diff", "--name-only", sha).splitlines(), *git("ls-files", "--others", "--exclude-standard").splitlines()]
    if set(left) - {FIX_SLICES, RUNS_FILE}:
        return
    for item in GATE_TIMES:
        if item["cmd"] in (*loops(profile), *(area["cmd"] for area in profile.get("testing", {}).get("areas") or [])):
            store_result(sha, item["cmd"], item["ok"], item["s"])
    for name, command in slow_files(profile, sha).items():
        for item in GATE_TIMES:
            if item["cmd"] == command:
                store_result(sha, command, item["ok"], item["s"], file=name, **CASES.get(command, {}))


# --- slow test files, once per commit (D-105) ---------------------------------------
# Answers: in a builder's web project a browser test file took 5 to 23 minutes and CI ran none of them. The fixer, a checker
# and each lens started the same files again for the same commit, and one lane waited about an hour.

def cases(output: str) -> dict[str, int]:
    """Passed and failed cases as the runner's own last lines count them (pytest, Vitest, Jest, Playwright, node, XCTest). Empty: unknown."""
    done = re.findall(r"Executed (\d+) tests?, with (\d+) failures?", output)
    if done:
        return {"cases_passed": int(done[-1][0]) - int(done[-1][1]), "cases_failed": int(done[-1][1])}
    found = {key: re.findall(rf"\b(\d+) {word}\b|^\W*{short} (\d+)$", output, re.M)
             for key, word, short in (("cases_passed", "passed", "pass"), ("cases_failed", "failed", "fail"))}
    return {key: int(next(filter(None, hits[-1]), 0)) if hits else 0 for key, hits in found.items()} if any(found.values()) else {}


def slow_files(profile: dict[str, Any], sha: str, changed: list[str] | None = None, landing: bool = False) -> dict[str, str]:
    """Each slow test file and its command: the `slow` entry of the areas this change touches, by the same map as their suites.
    All of them with no `changed`, and when a changed file is in no area. `landing`: the change is in the working tree and not in
    `sha` yet, so a file it adds counts and one it removes does not."""
    areas = [area for area in profile.get("testing", {}).get("areas") or [] if area.get("slow")]
    if not areas:
        return {}
    names = {item["name"] for item in suites(profile, changed)} if changed is not None else {"full"}
    held = git("ls-tree", "-r", "-z", "--name-only", sha).split("\0")
    if landing:
        held = sorted(path for path in {*held, *(changed or [])} if path and (root() / path).is_file())
    return {path: area["slow"]["cmd"].replace("{file}", shlex.quote(path)) for area in areas if names & {"full", area["name"]}
            for path in merge_policy.matching([item for item in held if item], area["slow"]["files"])}


def slow_gaps(sha: str, files: dict[str, str]) -> tuple[list[str], list[str]]:
    """(files with no result on this commit, files that failed on it or passed only on a second try)."""
    known = {path: stored_result(sha, command) for path, command in files.items()}
    return ([path for path, record in known.items() if not record],
            [path for path, record in known.items() if record and (record.get("passed") is not True or record.get("failures"))])


def run_slow(sha: str, files: dict[str, str]) -> tuple[int, str]:
    """Run each file that has no result on this commit, once, through heavy, by one agent. A stored failure stands: the commit
    that fixes it is another one."""
    if not files:
        return 0, ""
    path = store() / "results" / f"{sha}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        if slow_gaps(sha, files)[0]:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return EXIT["wait"], (f"another agent runs the slow test files of {sha[:12]} now. Do not start them again: go on with work that "
                                      "does not need them, then read land.py verify --show")
        for name in slow_gaps(sha, files)[0]:
            why = unclean(sha)
            if why:
                return EXIT["hold"], f"{name} has not run: {why}. Remove or ignore them first"
            HEAVY.add(files[name])
            passed, _ = run_commands([files[name]])
            why = unclean(sha)
            if why:
                return EXIT["hold"], f"{name} ran and is not stored: {why}. Let git ignore what the test writes"
            store_result(sha, files[name], passed, GATE_TIMES[-1]["s"], file=name, **CASES.get(files[name], {}))
    failed = slow_gaps(sha, files)[1]
    if failed:
        return EXIT["hold"], merge_policy.named(f"slow test files failed on {sha[:12]}; the fix is a new commit", failed)
    return 0, f"{len(files)} slow test file(s) passed on {sha[:12]}"


def slow_lines() -> list[str]:
    """For the report: the slowest test file, and how often it ran on one commit."""
    found = []
    for path in sorted((store() / "results").glob("*/*.json"), key=lambda item: item.stat().st_mtime)[-200:]:
        with contextlib.suppress(OSError, ValueError, TypeError):
            record = json.loads(path.read_text())
            found += [record] if record.get("file") and float(record.get("s")) >= 0 else []
    if not found:
        return []
    top = max(found, key=lambda item: item["s"])
    runs = max(int(item.get("runs", 1)) for item in found if item["file"] == top["file"])
    return [f"Slowest test file: {top['file']}, {top['s'] / 60:.1f} min, run at most {runs} time(s) on one commit."
            + (" Split it, and replace fixed sleeps by waiting until the screen stands still." if top["s"] > 300 else "")]


def verify(project: dict[str, Any], show: bool, names: list[str], everything: bool = False) -> int:
    """The tests this commit needs, once: run on a clean checkout and stored for the lenses. --show prints what is stored.
    The change is what the commit adds to `names` (a branch or a checkpoint tag), by default the integration branch."""
    sha = git("rev-parse", "HEAD")
    if show:
        folder = store() / "results" / sha
        print(json.dumps([json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else [], indent=2))
        return 0
    integration = project["profile"].get("merge", {}).get("integration_branch", "dev")
    tip = fetched(integration)
    profile = (base_project(tip, integration) or project)["profile"]  # the commands a landing uses, not this branch's
    why = unclean(sha)
    if why:
        print(f"refused: {why}. Commit first: a result belongs to one exact commit.")
        return EXIT["hold"]
    if everything:
        code, note = run_slow(sha, slow_files(profile, sha))
        if GATE_TIMES:
            trace(task="verify", commit=sha[:12])
        print(note or "no area names slow test files (profile.testing.areas, slow)")
        return code
    base = next((name for name in ([f"origin/{names[0]}", names[0]] if names else [tip])
                 if run("git", "rev-parse", "--verify", "-q", f"{name}^{{commit}}", check=False).returncode == 0), "")
    if not base:
        raise SystemExit(f"error: there is no commit named {names[0]}")
    changed = [path for path in git("diff", "--name-only", "--no-renames", "-z", f"{base}...{sha}").split("\0") if path]
    commands = test_commands(profile, changed)
    if not any(commands):
        print("refused: no test command is set (studio.py set profile.gates.test_cmd=...)")
        return EXIT["hold"]
    passed, note = run_tests(sha, commands, reuse=True)
    code, slow = run_slow(sha, slow_files(profile, sha, changed)) if passed else (EXIT["hold"], "")
    if GATE_TIMES:
        trace(task="verify", commit=sha[:12])
    left = unclean(sha)
    print(f"{'passed' if passed else 'failed'} on {sha[:12]}: {', '.join(f'`{command}`' for command in commands)}"
          + (f"\n{note}" if note else "") + (f"\nNot stored: {left}." if left else "") + (f"\n{slow}" if slow else ""))
    return code


def citation_command(gates: dict[str, Any]) -> str:
    """The citation check (spec P1-7) when the profile says `all` and the script is installed; else nothing."""
    script = Path(__file__).resolve().parent / "citation_check.py"
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} --root {shlex.quote(str(root()))}" if gates.get("citations") == "all" and script.is_file() else ""

def timed(command: str | list[str]) -> subprocess.CompletedProcess[str]:
    """One gate command in the project root, in its own process group. After GATE_TIMEOUT it is stopped (exit 124), and whatever
    ended it, all it started ends with it (D-101). A string runs in the shell. The output goes to files, not pipes: reading a
    pipe's end would hold the landing lock as long as anything holds the other one."""
    with tempfile.TemporaryFile("a+b") as out, tempfile.TemporaryFile("a+b") as err:
        def read(handle: Any) -> str:
            handle.seek(0)
            return handle.read().decode(errors="replace")

        late = ""
        with heavy.session(command if isinstance(command, str) else shlex.join(command)) as watch:
            process = subprocess.Popen(command, shell=isinstance(command, str), stdout=out, stderr=err, cwd=root(), start_new_session=True)
            watch.group = process.pid
            try:
                process.wait(timeout=GATE_TIMEOUT)
            except subprocess.TimeoutExpired:
                late = f"\ntimed out after {GATE_TIMEOUT} seconds"
        code = 124 if late else process.wait()
        return subprocess.CompletedProcess(command, code, read(out), read(err) + late)


def run_commands(commands: list[Any]) -> tuple[bool, str]:
    """Each set command in the project root, timed for the trace; the first failure ends it, with the tail of its output."""
    for command in commands:
        if command:
            with heavy.turn(command) if str(command) in HEAVY else contextlib.nullcontext():  # its wait is in no number
                started = time.monotonic()
                done = timed(command)
            GATE_TIMES.append({"cmd": command, "s": round(time.monotonic() - started, 1), "ok": done.returncode == 0})
            SLOWEST[str(command)] = slowest_files(done.stdout)  # a command can be a list
            CASES[str(command)] = cases(done.stdout + done.stderr)
            if done.returncode != 0:
                tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-15:])
                return False, f"`{command}` failed:\n{tail}"
    return True, ""


def resolve_branches(merge: dict[str, Any]) -> tuple[str, str, str]:
    """(release, integration, GitHub default). The release branch is the one testers get and promote moves (D-072):
    merge.release_branch, or the GitHub default branch when that is unset or empty."""
    default = (gh_json("repo", "view", "--json", "defaultBranchRef") or {}).get("defaultBranchRef", {}).get("name", "main")
    return merge.get("release_branch") or default, merge.get("integration_branch", "dev"), default


def base_kind(base: str, merge: dict[str, Any], *copies: dict[str, Any]) -> str:
    """Where this pull request lands: the integration branch, a branch that moves only with a person ("default": the
    release branch or the GitHub default branch), or a stack. `copies` are the merge rules of the other copies of the
    project file: one that reads `base` as the release branch is enough, so a base whose own copy predates the key
    still needs a person, and no copy can loosen another."""
    release, integration, default = resolve_branches(merge)
    if base in {release, *(copy.get("release_branch") or default for copy in copies)}:
        return "default"
    if base == integration:
        return "integration"
    if base == default:
        return "default"
    below = gh_json("pr", "list", "--head", base, "--state", "open", "--json", "number")
    return "stacked" if below else "other"


def file_at(ref: str, path: str) -> str | None:
    """The file as this ref holds it, or None."""
    done = run("git", "show", f"{ref}:{path}", check=False) if ref else None
    return done.stdout if done is not None and done.returncode == 0 else None


@functools.lru_cache(maxsize=None)
def registry_lookup(name: str, version: str) -> dict[str, Any]:
    """What the public npm registry says of one published version. Any failure raises, and the change stays held."""
    url = f"{merge_policy.NPM_REGISTRY}/{urllib.parse.quote(name, safe='@')}"
    with urllib.request.urlopen(url, timeout=20) as answer:
        doc = json.load(answer)
    meta = doc["versions"][version]
    scripts = meta.get("scripts") or {}
    return {"published": doc["time"][version], "license": meta.get("license") if isinstance(meta.get("license"), str) else "",
            "integrity": (meta.get("dist") or {}).get("integrity"),
            "install_script": bool(meta.get("hasInstallScript") or {"preinstall", "install", "postinstall"} & set(scripts))}


def grant_facts(grant: dict[str, Any], files: list[str], before: Callable[[str], str | None],
                after: Callable[[str], str | None]) -> dict[str, Any]:
    """What merge_policy.delegated reads beside the diff and the verdicts: each changed npm folder's two files before and
    after the change, the registry's answer for each added package the grant does not list, and the time."""
    npm: dict[str, Any] = {}
    for path in files:
        folder, _, name = path.rpartition("/")
        if name in merge_policy.NPM_FILES and folder not in npm:
            prefix = f"{folder}/" if folder else ""
            npm[folder] = {item: [before(prefix + item), after(prefix + item)] for item in merge_policy.NPM_FILES}
            npm[folder]["shrinkwrap"] = after(prefix + "npm-shrinkwrap.json") is not None
            # npm fetches a registry.npmjs.org address from whatever registry an .npmrc names.
            npm[folder]["npmrc"] = any("registry" in (after(item) or "") for item in {".npmrc", prefix + ".npmrc"})
    wanted = {(name, str(entry.get("version"))) for pair in npm.values()
              for name, entry in merge_policy.lock_added(*pair["package-lock.json"]) or []
              if name not in grant["packages"] and merge_policy.NPM_NAME.fullmatch(name)
              and merge_policy.EXACT_VERSION.fullmatch(str(entry.get("version")))}
    registry: dict[str, Any] = {}
    for name, version in sorted(wanted):
        try:
            registry[f"{name}@{version}"] = registry_lookup(name, version)
        except Exception as error:  # noqa: BLE001 - no network, no such version, another shape: all mean held
            print(f"note: the npm registry lookup of {name}@{version} failed: {error}", file=sys.stderr)
            break  # held already: do not wait on a registry that does not answer
    return {"grant": grant, "npm": npm, "registry": registry, "now": dt.datetime.now(dt.timezone.utc).isoformat()}


def taste_basis(ref: str) -> dict[str, Any]:
    """The taste board and the reference design as this commit holds them (merge_policy.basis_gap): tracked, regular and
    non-empty files only, so an ignored file, a link or a local copy counts for nothing."""
    board, folder = merge_policy.TASTE_BOARD, merge_policy.REFERENCE_DIR
    held = []
    for line in as_text("ls-tree", "-r", "-l", "-z", "--full-tree", ref, "--", board, folder)[1].split("\0"):
        meta, _, path = line.partition("\t")
        if meta.startswith("100") and meta.split()[-1] != "0":
            held.append(path)
    text = lambda path: as_text("show", f"{ref}:{path}")[1] if path in held else ""  # noqa: E731
    return {"board": text(board), "readme": text(f"{folder}/README.md"), "files": held}


def gather(pr: str, local: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[str], dict[str, Any]]:
    info = gh_json("pr", "view", pr, "--json",
                   "number,title,url,body,state,headRefOid,headRefName,baseRefName,isDraft,labels,files,changedFiles,additions,deletions,statusCheckRollup")
    if info.get("state") != "OPEN":
        raise SystemExit(f"error: pull request {pr} is {str(info.get('state')).lower()}, not open")
    info["statusCheckRollup"] = current(info.get("statusCheckRollup") or [])
    head, base = info["headRefOid"], info["baseRefName"]
    tip = fetched(base)  # this commit, not the ref: local_verify below runs the branch's own tests, which may move it
    project = base_project(tip, base)
    profile = (project or local)["profile"]
    rules = profile.get("merge", {})
    integration = rules.get("integration_branch", "dev")
    # Only the names, read from the text: a broken copy there must not stop a pull request whose policy is the base's.
    there = file_at(fetched(integration, missing_ok=True), PROJECT_FILE) or ""
    copies = [{"release_branch": name} for name in re.findall(r'"release_branch"\s*:\s*"([^"]+)"', there)] + [local["profile"].get("merge", {})]
    files, files_missing = changed_files(info, tip)
    notes: list[str] = []
    facts: dict[str, Any] = {
        "pr": info["number"], "head": head, "draft": info.get("isDraft", False),
        "labels": [label["name"] for label in info.get("labels", [])],
        "files": files, "files_missing": files_missing, "policy_from_base": project is not None,
        "stacked_head": stacked_head(info["number"]), "state": (project or local).get("state"),
        "additions": info.get("additions", 0), "deletions": info.get("deletions", 0),
        "checks": gate_state(info, head),
        "base_kind": base_kind(base, rules, *copies),
        "release_branches": [copy["release_branch"] for copy in (rules, *copies) if copy.get("release_branch")],
        "fix_rounds": fix_rounds(info["number"]),
        # Read from the base branch, like the policy: this branch's agent cannot shrink its own spine.
        "spine_paths": team_spine(run("git", "show", f"{tip}:{TEAM_FILE}", check=False).stdout),
        "mutation": mutation_status(head),
    }
    # The class comes from this diff: a change to a BH- tagged test is spine whatever the pull request says.
    facts["diff"] = diff_text(f"{tip}...{head}", "--") if run("git", "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode == 0 else None
    facts["diff_missing"] = facts["diff"] is None or bool(merge_policy.unread(
        [name for name in git("diff", "--name-only", "--no-renames", "-z", f"{tip}...{head}", "--").split("\0") if name], facts["diff"]))
    # The delegate grant: only the base branch's own copy, and only into the integration branch.
    grant = (merge_policy.live_grant(project.get("state"), profile, dt.datetime.now(dt.timezone.utc))
             if project and facts["base_kind"] == "integration" else None)
    if grant and not facts["diff_missing"]:
        fork = git("merge-base", tip, head, check=False)
        facts.update(grant_facts(grant, files, functools.partial(file_at, fork), functools.partial(file_at, head)))
        facts["messages"] = f"{info.get('body') or ''}\n{git('log', '--format=%B', f'{tip}..{head}', check=False)}"
        facts["taste_basis"] = taste_basis(tip)
        status, reason = pin_drill(profile, files, tip, head)
        if status:
            facts["drill"] = status
            if status != "pinned":
                facts["drill_reason"] = reason
            if reason:
                notes.append(f"revert-and-rerun: {reason}")
    if not facts["diff_missing"] and facts["checks"] != "pending":
        facts["waiting"] = prove_waiting(profile, files, facts["diff"], tip, head)
    if facts["base_kind"] == "default" and base != integration:
        facts["still_waiting"] = still_waiting(head)
    if PROJECT_FILE in files:  # under auto_on_approve it lands only when every changed key is routine state (D-029)
        facts["project_file"] = project_versions(tip, head)
    # UI proof (spec P1-21): the UI flows this change touches, each with whether a proof file changed in the range.
    behaviors = run("git", "show", f"{tip}:docs/agent/BEHAVIORS.md", check=False).stdout
    # D-013: the base's file, and this head's, so the pull request that writes `- Hero: no` on BH-001 is told too.
    facts["hero_rule"] = merge_policy.hero_rule(behaviors) or merge_policy.hero_rule(
        run("git", "show", f"{head}:docs/agent/BEHAVIORS.md", check=False).stdout)
    facts["ui_proof"] = merge_policy.ui_flows(files, facts["diff"] or "", info.get("body") or "", behaviors,
                                              profile.get("review", {}).get("ui_proof", "off"), profile.get("merge", {}).get("ui_paths", []))
    if facts["checks"] == "none":
        facts["local_verify"], note = local_verify(head, profile, files, facts["base_kind"] == "default")
        if note:
            notes.append(note)
    late = slow_ci(profile, info.get("statusCheckRollup") or [])
    if late:
        notes.append(late)
    known = stored_result(head, loops(profile)[0])
    slow = slow_loop(profile, loop_seconds(profile) or (known.get("s") if known.get("passed") else None))
    if slow and merge_policy.fixer_route(profile.get("review", {})) and profile.get("testing", {}).get("fast_cmd"):
        facts["slow_loop"] = slow  # production: a doubt. A project with no fast loop of its own is told, never held
    elif slow:
        notes.append(slow)
    folder = store() / "verdicts" / head
    facts["verdicts"] = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    have = {item["lens"] for item in facts["verdicts"]}
    kept = {lens: item for lens, item in carried(info["number"], files, head, tip, {**rules, "spine_paths": [*rules.get("spine_paths", []), *facts["spine_paths"]]}).items()
            if lens not in have}
    if kept:
        facts["verdicts"] += kept.values()
        notes.append("passes carried over, the fix stays in what these lenses read: " + ", ".join(sorted(kept)))
    facts.update(after_first(info["number"], head, facts["verdicts"]))
    facts["constraints"] = constraints_facts(head, profile)
    facts["gates_intact"] = run("git", "diff", "--quiet", tip, "--", *GATE_PATHS, check=False).returncode == 0
    if not facts["gates_intact"] and profile.get("merge_policy") == "auto_on_approve":
        facts["gates_intact"] = state_drift_only(tip)
    return info, facts, notes, project or local


def state_drift_only(base: str) -> bool:
    """D-029, the gate files row under auto_on_approve: True when the only gate file this checkout changes is the project
    file and merge_policy.project_change, the classifier `decide` uses too, says the change lands: every key that
    differs from the base commit is routine state, so a task branch that wrote its phase still lands."""
    drift = run("git", "diff", "--name-only", "--no-renames", base, "--", *GATE_PATHS, check=False)
    if drift.returncode != 0 or drift.stdout.splitlines() != [PROJECT_FILE]:
        return False
    shown = run("git", "show", f"{base}:{PROJECT_FILE}", check=False)
    try:
        here = (root() / PROJECT_FILE).read_text()
    except OSError:
        return False
    return merge_policy.project_change(shown.stdout if shown.returncode == 0 else None, here)[0]


def stack_block(info: dict[str, Any], facts: dict[str, Any], result: dict[str, Any], gates: dict[str, Any]) -> str:
    lines = [BLOCK_START, "### Waiting for a person", "", "**Why this was not merged automatically**"]
    lines += [f"- {reason}" for reason in result["reasons"]]
    if result["ui"]:
        taste = merge_policy.current_verdicts(facts).get("taste")
        gaps = [f"- {item['summary']}" for item in (taste or {}).get("findings", [])]
        lines += ["", "**Gap against the taste board**"] + (gaps or ["- no taste verdict on this commit"])
    if result.get("class") == "spine" and result.get("mutation") == "unpinned":
        lines += ["", "**A question for you**", f"- Nothing pins this spine change. {merge_policy.UNPINNED_QUESTION}"]
    if result.get("notes"):
        lines += ["", "**Notes**"] + [f"- {note}" for note in result["notes"]]
    lines += ["", "**Brief**"] + [f"- {line}" for line in brief(pr_brief(info["number"], info.get("title", ""), info.get("headRefOid")))]
    lines += ["", "**Check it out and run it**", "```sh", f"gh pr checkout {info['number']}"]
    lines += [command for command in (gates.get("build_cmd"), gates.get("test_cmd")) if command]
    lines += ["```", "", "To land it after review: tell the agent it is approved, or add the label `human-approved` "
              "(the label counts only while the head is still this commit).", BLOCK_END]
    return "\n".join(lines)


def stack(info: dict[str, Any], facts: dict[str, Any], result: dict[str, Any], gates: dict[str, Any], integration: str) -> None:
    number = str(info["number"])
    run("gh", "label", "create", merge_policy.NEEDS_HUMAN, "--color", "B60205",
        "--description", "Waits for a person: the merge policy would not land it", "--force", check=False)
    body = info.get("body") or ""
    if BLOCK_START in body and BLOCK_END in body:
        body = body.split(BLOCK_START)[0].rstrip() + body.split(BLOCK_END, 1)[1]
    body = body.rstrip() + "\n\n" + stack_block(info, facts, result, gates) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as handle:
        handle.write(body)
    run("gh", "pr", "edit", number, "--add-label", merge_policy.NEEDS_HUMAN, "--body-file", handle.name)
    Path(handle.name).unlink(missing_ok=True)
    record = store() / "stacked" / f"{number}.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    before = stacked(number)
    again = before.get("head") == info["headRefOid"]
    since = before.get("at") if again else None  # the same commit stacked again still waits since the first time (D-074)
    record.write_text(json.dumps({"pr": info["number"], "head": info["headRefOid"], "class": result.get("class", "leaf"),
                              "at": since or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}) + "\n")
    print(f"stacked #{number}: labelled {merge_policy.NEEDS_HUMAN}")
    # A spine finding reaches the person one per message. Stacking the same commit again posts nothing new.
    for message in [] if again else result.get("messages", []):
        posted = run("gh", "pr", "comment", number, "--body", message, check=False)
        if posted.returncode != 0:
            print(f"error: could not post a finding to #{number}: {(posted.stderr or posted.stdout).strip()}")
    if result.get("messages") and not again:
        print(f"posted {len(result['messages'])} finding(s) to #{number}, one per message")
    print(f"next task: branch from {integration} if it is independent, or from {info['headRefName']} "
          f"with --base {info['headRefName']} if it builds on this one")


def retarget(dependents: list[dict[str, Any]], base: str) -> bool:
    """Move each pull request above this one onto the merged base; True when every one moved."""
    moved = True
    for item in dependents:
        done = run("gh", "pr", "edit", str(item["number"]), "--base", base, check=False)
        if done.returncode == 0:
            print(f"retargeted #{item['number']} to {base}")
        else:
            moved = False
            print(f"error: could not retarget #{item['number']} to {base}: {(done.stderr or done.stdout).strip()}. "
                  f"Run: gh pr edit {item['number']} --base {base}")
    return moved


def merge(info: dict[str, Any], rules: dict[str, Any], releases: list[str]) -> None:
    """`releases`: the release branch in each copy of the project file gather() read, since the base's may predate the key."""
    number, method, branch, base = str(info["number"]), rules.get("method", "merge"), info["headRefName"], info["baseRefName"]
    dependents = gh_json("pr", "list", "--base", branch, "--state", "open", "--json", "number")
    # Deleting a branch closes the pull requests based on it, so the branch goes only after they moved.
    run("gh", "pr", "merge", number, f"--{method}", "--match-head-commit", info["headRefOid"])
    print(f"merged #{number} ({method})")
    moved = retarget(dependents, base)
    shared = set(rules.get("protected_branches", [])) | {rules.get("integration_branch", "dev"), *releases}
    if branch in shared:
        return  # a shared branch outlives its promotion
    if not moved:
        print(f"kept branch {branch}: a pull request based on it was not retargeted, and deleting it would close that one. "
              f"Retarget it, then run: git push origin --delete {branch}")
        return
    done = run("git", "push", "origin", "--delete", branch, check=False)
    if done.returncode == 0:
        print(f"deleted branch {branch}")
    else:
        print(f"could not delete branch {branch}: {done.stderr.strip()}. The merge is done: delete it by hand with: git push origin --delete {branch}")


# --- the lenses of a round (D-105) ---------------------------------------------------
# Answers: every push started every lens again on the whole diff. In a builder's web project the median pull request took
# three rounds, and one took twelve.

def lenses(pr: str, local: dict[str, Any]) -> int:
    """Which lenses read this head, what each reads and answers. Prints only: a lens records its own verdict."""
    info = gh_json("pr", "view", pr, "--json", "number,headRefOid,headRefName,baseRefName,files,changedFiles")
    head, base = info["headRefOid"], info["baseRefName"]
    tip = fetched(base)
    project = base_project(tip, base) or local
    profile = project["profile"]
    files, _ = changed_files(info, tip)
    spine = team_spine(file_at(tip, TEAM_FILE))
    rules = {**profile.get("merge", {}), "spine_paths": [*profile.get("merge", {}).get("spine_paths", []), *spine]}
    grant = merge_policy.live_grant(project.get("state"), profile, dt.datetime.now(dt.timezone.utc)) if base == rules.get("integration_branch", "dev") else None
    required = merge_policy.required_lenses(profile, files, grant)
    heads = rounds_before(info["number"], head)
    absent = 'A test that is missing: add "missing_test": true, and "hero": true when it is about the hero flow. It becomes a fix slice, not a round.'
    begun = len([item for item in round_heads(info["number"]) if item != head])
    if not heads:
        large = merge_policy.split_first(diff_text(f"{tip}...{head}", "--") or "", rules) if not begun and not verdicts_at(head) else ""
        if large:
            print(f"No lens yet: {large}.")
            return EXIT["hold"]
        todo = [lens for lens in required if lens not in verdicts_at(head)]
        name = "No fixer round started this push" if begun else "Round 1"
        print(f"{name} of #{info['number']} at {head[:12]}: {', '.join(todo) or 'every lens has read it'}. Each reads the whole change, "
              f"git diff {tip[:12]}...{head[:12]}.\n{absent}")
        return 0
    before = last_verdicts(heads)
    kept = carried(info["number"], files, head, tip, rules)
    done = verdicts_at(head)
    todo = [lens for lens in required if lens not in done and lens not in kept]
    print(f"Round {begun + 1} of #{info['number']} at {head[:12]}: {', '.join(todo) or 'nothing left to read'}.")
    if kept:
        print(f"Not again: {', '.join(sorted(kept))}. The fix stays in the files they read, so their pass is carried over.")
    if todo:
        print("Each reads only the fix, from the commit it read last, and answers two questions: is each finding below closed, "
              "and did the fix break something?")
        print('A finding below that is not closed is recorded again with "open": true. A new one blocks only with "steps", the input or '
              'steps that show it, and after a second lens agent followed them (verdict.py record --second). A high security finding always blocks. ' + absent)
    for lens in todo:
        if lens not in before:
            print(f"- {lens}: it has not read this change yet, so it reads all of it: git diff {tip[:12]}...{head[:12]}")
            continue
        open_ = [item for item in before.get(lens, {}).get("findings", []) if item.get("severity") in merge_policy.BLOCKING_SEVERITIES]
        print(f"- {lens}, git diff {before[lens]['sha'][:12]}..{head[:12]}: " + ("; ".join(f"{item['severity']} {item.get('path', '')}:{item.get('line', '')} {item['summary']}" for item in open_)
                              or "no finding of its own is open, so only the second question"))
    return 0


# --- what a grant cleared (D-105) ---------------------------------------------------
# Answers: a change that needed no person must still reach one. Each is kept until the release branch holds it, the
# promotion question lists them all, and a changed contract is told at once, with the way back.

def cleared_rows() -> list[dict[str, Any]]:
    path = store() / CLEARED
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def holds(commit: str, branch: str) -> bool:
    return run("git", "merge-base", "--is-ancestor", commit, branch, check=False).returncode == 0


def cleared_lines(release: str) -> list[str]:
    """Every change a grant cleared that the release branch does not hold yet, one line each."""
    return [f"- {'#' + str(row['pr']) if row.get('pr') else row['commit'][:7]} {row['title']}: {row['why']}"
            + (f"; lanes that build on it: {', '.join(row['lanes'])}" if row.get("lanes") else "")
            for row in cleared_rows() if not holds(row["commit"], f"origin/{release}")]


def note_cleared(title: str, why: str, commit: str, diff: str, integration: str, pr: Any = None, commits: int = 1) -> None:
    """Keep one cleared change. A changed contract is told at once: on its pull request, or here where there is none."""
    old, new, lanes = merge_policy.contract_change(diff)
    path = store() / CLEARED
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps({"commit": commit, "pr": pr, "title": one_line(title, 100), "why": one_line(why, 160), "lanes": lanes}) + "\n")
    print(f"the delegate grant cleared this: {one_line(why, 160)}. The next promotion question lists it.")
    if not old and not new:
        return
    parents = len(git("rev-list", "--parents", "-n", "1", commit, check=False).split()) - 1
    what = f"-m 1 {commit}" if parents > 1 else f"{commit}~{commits}..{commit}" if commits > 1 else commit
    # The decision log is written once, so the way back leaves it as it stands.
    text = "\n".join([
        f"**A contract changed under the delegate grant**, in {commit[:12]}. Nobody was asked.", "", "```diff",
        *[f"-{line}" for line in old], *[f"+{line}" for line in new], "```", "",
        f"Lanes that build on it: {', '.join(lanes)}. Their next slice starts from the new contract, or it does not land." if lanes else
        "Lanes that build on it: none is named. Fill the `Consumers:` line of the contract, so the next change can tell them.", "",
        "To take it back:", "", "```sh", f"git fetch origin && git switch -c take-back-{commit[:7]} origin/{integration}", f"git revert -n {what}",
        f"git checkout HEAD -- {merge_policy.DECISIONS_FILE}", f'git commit -m "Take back {commit[:7]}"', "```", "",
        "Then record why with `scripts/studio/studio.py decide` and open the pull request."])
    if pr:
        done = run("gh", "pr", "comment", str(pr), "--body", text, check=False)
        if done.returncode == 0:
            print(f"told on #{pr}: the old and new lines of the contract, the lanes, and how to take it back")
            return
        print(f"error: could not comment on #{pr}: {one_line(done.stderr or done.stdout, 160)}. It says:")
    print(text)


def note_added(title: str, adds: dict[str, set[str]], commit: str, pr: Any = None) -> None:
    """Keep a change that only added BH- tests or behaviours at an event: it landed like a leaf, and the next report names it."""
    paths = sorted(set().union(*adds.values()))
    if not paths:
        return
    path = store() / CLEARED
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps({"commit": commit, "pr": pr, "title": one_line(title, 100), "why": one_line(f"adds in {', '.join(paths)}", 160), "lanes": []}) + "\n")
    print(f"it only adds BH- tests or behaviours ({', '.join(paths[:3])}), so it landed like a leaf. The next report names it.")


def late_checkpoint(project: dict[str, Any], integration: str) -> None:
    """Say it when the oldest landed work has waited longer for its review than the state allows (D-105; studio.py says the
    same in the card). Trunk mode only."""
    every = {"event": 3, "prototype": 24}.get(str(project.get("state")))
    if not every or not trunk(project):
        return
    release = project["profile"].get("merge", {}).get("release_branch") \
        or git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False).removeprefix("origin/") or "main"
    base = last_checkpoint()[1] or f"origin/{release}"
    times = [int(at) for at in git("log", "--format=%ct", f"{base}..origin/{integration}", "--", check=False).split() if at.isdigit()]
    waited = (dt.datetime.now(dt.timezone.utc).timestamp() - min(times)) / 3600 if times else 0
    if waited > every:
        print(f"The checkpoint is late: the oldest landed work has waited {waited:.0f} hours for its review, and this state asks for one "
              f"every {every}. Run scripts/studio/land.py checkpoint.")


def old_contract(files: list[str], head: str, tip: str) -> str:
    """Why this work may not land yet, or empty: it is in a lane that builds on a contract a grant changed, and its branch
    does not hold that change. The lanes and their paths are the integration branch's."""
    try:
        lanes = {lane["name"]: lane["paths"] for lane in json.loads(file_at(tip, TEAM_FILE) or "{}").get("lanes", [])}
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
    for row in cleared_rows():
        mine = [name for name in row.get("lanes") or [] if merge_policy.matching(files, lanes.get(name, []))]
        if mine and holds(row["commit"], tip) and not holds(row["commit"], head):
            return (f"the {mine[0]} lane builds on a contract that changed in {row['commit'][:12]} ({row['title']}), and this branch "
                    "started before it: merge the integration branch into it, follow the new contract, and land it again")
    return ""


def hero_smoke(head: str, profile: dict[str, Any]) -> str:
    """"passed", or why the smoke test does not vouch for this commit (D-105)."""
    command = str(profile.get("gates", {}).get("smoke_cmd") or "").strip()
    if not command:
        return "is not set (studio.py set profile.gates.smoke_cmd=<command>)"
    why = unclean(head)
    if why:
        return f"did not run: {why}. Check out {head[:12]} and run auto again"
    passed, note = run_commands([command])
    return "passed" if passed else f"failed: {one_line(note, 160)}"


def act(pr: str, project: dict[str, Any], *, approved: bool, dry_run: bool) -> int:
    info, facts, notes, project = gather(pr, project)
    if approved:
        facts["approved_by_person"] = True
    mark = store() / "drafted" / f"{info['number']}.json"
    ours = bool(facts["draft"]) and mark.is_file() and not dry_run  # drafted for a fix round, not by a person
    if not facts["draft"] and not dry_run:
        mark.unlink(missing_ok=True)  # taken out by hand: the next draft is the person's own
    if ours:
        facts["draft"] = False
    result = merge_policy.decide(facts, project["profile"])
    if ours and (approved or result["decision"] in ("merge", "stack", "hold")):  # the last round is over: the area suites run once, on this head
        run("gh", "pr", "ready", str(info["number"]))
        mark.unlink()
        print(f"#{info['number']} is out of draft: CI now runs the suite of each area it touches on {info['headRefOid'][:12]}. "
              f"Nothing merged; run scripts/studio/land.py {'approved' if approved else 'auto'} {info['number']} when it has finished")
        return EXIT["wait"]
    if project["profile"].get("review", {}).get("mutation") == "required" and not approved and not dry_run:
        facts["mutation"] = mutation_drill(info, result, project["profile"], bool(facts.get("waiting")))
        result = merge_policy.decide(facts, project["profile"])
    if any("hero smoke test has not run" in item for item in result["doubt"]) and len(result["doubt"]) == 1 and not dry_run:
        facts["smoke"] = hero_smoke(facts["head"], project["profile"])
        result = merge_policy.decide(facts, project["profile"])
    # The tests above take long: a grant that ended or was turned off meanwhile clears nothing.
    if facts.get("grant") and not origin_grant(info["baseRefName"]):
        del facts["grant"]
        result = merge_policy.decide(facts, project["profile"])
    tip = f"origin/{info['baseRefName']}"
    behind_contract = old_contract(facts["files"], facts["head"], tip) if result["decision"] == "merge" and not approved else ""
    if behind_contract:
        result = {**result, "decision": "hold", "reasons": [behind_contract]}
    if result["decision"] == "merge":  # the whole set, once, after the last round: CI runs none of these files
        integration = project["profile"].get("merge", {}).get("integration_branch", "dev")  # the commands verify --all runs, for a release too
        other = fetched(integration, missing_ok=True) if facts["base_kind"] == "default" else ""
        whole = (base_project(other, integration) if other else None) or project
        absent, bad = slow_gaps(facts["head"], slow_files(whole["profile"], facts["head"]))
        if absent or bad:
            result = {**result, "decision": "hold" if bad else "wait", "reasons": [
                merge_policy.named("slow test files failed on this commit; the fix is a new commit", bad) if bad else
                merge_policy.named("slow test files have not run on this commit", absent)
                + f". One agent checks out {facts['head'][:12]} and runs scripts/studio/land.py verify --all, then auto again"]}
    doubts = [one_line(reason, 160) for reason in result["reasons"]]
    if facts["base_kind"] == "default":
        notes += [f"landed without your ruling: {line[2:]}" for line in cleared_lines(info["baseRefName"])]
    result["reasons"] += notes
    print(json.dumps({"pr": info["number"], "head": info["headRefOid"][:12], **result}, indent=2))
    if dry_run:
        return 0
    route(RETRO_LOG, info["headRefOid"], result["retro"])
    for item in route(TICKETS, info["headRefOid"], result["tickets"]):  # printed for the builder, never run
        print("ticket: " + shlex.join(["gh", "issue", "create", "--label", "needs-triage", "--title", f"{item['lens']}: {item['summary']}",
                                      "--body", f"Found by the {item['lens']} lens on #{info['number']} at {item['commit'][:12]}, "
                                                f"outside its diff: {item['path']}. Not fixed in that pull request."]))
    gates = project["profile"].get("gates", {})
    if result.get("slices"):  # a taste finding the fixer's rounds did not settle, or code no test pins (3.10.0)
        found: dict[str, dict[str, Any]] = {}
        for item in result["slices"]:
            found.setdefault(item.get("lens", "taste"), {"findings": []})["findings"].append(item)
        added = record_fix_slices(f"pr-{info['number']}", info["headRefOid"], found)
        print(f"next: {len(added)} new fix slice(s) in {FIX_SLICES}; take the next task")
    if result["decision"] == "merge":
        with landing_lock():  # a checkpoint that is promoting or putting a version back is not overtaken
            commits = int(git("rev-list", "--count", f"{tip}..{facts['head']}", check=False) or 1)
            merge(info, project["profile"].get("merge", {}), facts["release_branches"])
        late_checkpoint(project, info["baseRefName"])
        if (result["cleared"] or result["added"]) and not approved:
            landed = (gh_json("pr", "view", str(info["number"]), "--json", "mergeCommit") or {}).get("mergeCommit") or {}
            fetched(info["baseRefName"])
            squashed = project["profile"].get("merge", {}).get("method") == "squash"
            if result["cleared"]:
                note_cleared(info["title"], ", ".join(result["cleared"]), landed.get("oid") or facts["head"], facts["diff"] or "",
                             info["baseRefName"], info["number"], 1 if squashed else commits)
            note_added(info["title"], {"added": set(result["added"])}, landed.get("oid") or facts["head"], info["number"])
    elif result["decision"] == "stack":
        stack(info, facts, result, gates, project["profile"].get("merge", {}).get("integration_branch", "dev"))
    cost = review_round(info["headRefOid"], info.get("statusCheckRollup") or []) if facts["fix_rounds"] and facts["checks"] != "pending" else {}
    if result["decision"] == "fix" and cost:
        trace(task="round", pr=info["number"], commit=info["headRefOid"][:12], **cost)
    if result["decision"] in ("merge", "stack"):  # fix, hold and wait are steps of a run that has not ended
        by_label = merge_policy.HUMAN_APPROVED in facts["labels"] and facts["stacked_head"] == facts["head"]  # as decide() reads it
        why = {"doubts": doubts} if result["decision"] == "stack" else approval(info["number"], facts["head"]) if approved or by_label else {}
        trace(task=info.get("title"), pr=info["number"], type=task_type(facts["labels"]), verdicts=verdict_map(facts["verdicts"]), outcome="landed" if result["decision"] == "merge" else "stacked",
              rework_rounds=facts["fix_rounds"], review=review_history(info["number"], info["headRefOid"]), commit=info["headRefOid"][:12],
              commit_to_landing_s=since_commit(info["headRefOid"]) if result["decision"] == "merge" else None, **{"class": result.get("class")}, **why, **cost)
    elif result["decision"] == "fix":
        print(f"next: the fixer fixes the findings "
              f"(python3 scripts/studio/verdict.py round --pr {info['number']} counts the round), the lenses review "
              f"the new commit, then scripts/studio/land.py auto {info['number']} again")
    return EXIT[result["decision"]]


def branches(project: dict[str, Any], *, on_origin: bool = False) -> tuple[str, str]:
    """(release, integration). With on_origin, a configured release branch that origin does not hold is refused: a typo
    must never create a branch, so only the builder makes it."""
    merge = project["profile"].get("merge", {})
    release, integration, _ = resolve_branches(merge)
    if on_origin and merge.get("release_branch"):
        found = run("git", "ls-remote", "--exit-code", "origin", f"refs/heads/{release}", check=False)
        if found.returncode == 2:
            raise SystemExit(f"error: the release branch {release} does not exist on origin, and land.py never creates it. "
                             "Correct profile.merge.release_branch, or the builder creates the branch")
        if found.returncode:
            raise SystemExit(f"error: could not look for the release branch {release} on origin: {found.stderr.strip()}")
    return release, integration


def behind(release: str, integration: str) -> int:
    """Commits the integration branch holds that the release branch does not."""
    git("fetch", "--quiet", "origin", release, integration, check=False)
    count = git("rev-list", "--count", f"origin/{release}..origin/{integration}", check=False)
    return int(count) if count.isdigit() else 0


def promote(project: dict[str, Any]) -> int:
    refused = release_gate(project)
    if refused is not None:
        return refused
    integration = project["profile"].get("merge", {}).get("integration_branch", "dev")
    tip = fetched(integration, missing_ok=True)
    landed = (base_project(tip, integration) if tip else None) or project
    if trunk(landed):  # the mode on origin decides, as for commit and checkpoint
        return promote_checkpoint(trunk_project(project, "promote")[0])
    if tip and still_waiting(tip):
        print(f"Not promoted: {still_waiting(tip)}.")
        return EXIT["hold"]
    release, _ = branches(landed, on_origin=True)  # and so does the release branch there
    count = behind(release, integration)
    if not count:
        print(f"{release} has everything {integration} has: nothing to promote.")
        return 0
    found = gh_json("pr", "list", "--base", release, "--head", integration, "--state", "open", "--json", "number,url")
    cleared = cleared_lines(release)
    listed = "\n".join(["", "", CLEARED_TITLE.format(count=len(cleared)), "", *cleared]) if cleared else ""
    if found:
        number, url = found[0]["number"], found[0]["url"]
        said = str((gh_json("pr", "view", str(number), "--json", "body") or {}).get("body") or "")
        if listed and listed.strip() not in said:  # more was cleared since it was opened
            kept = said.split("\n\n" + CLEARED_TITLE.split("{")[0])[0]
            run("gh", "pr", "edit", str(number), "--body", kept.rstrip() + listed)
    else:
        body = (f"Promotes `{integration}` into `{release}`: {count} commit(s), each already landed through the merge policy.\n\n"
                f"`{release}` moves only when a person approves.") + listed
        url = run("gh", "pr", "create", "--base", release, "--head", integration,
                  "--title", f"Promote {integration} to {release}", "--body", body).stdout.strip()
        number = url.rstrip("/").rsplit("/", 1)[-1]
    if listed:
        print(listed.strip())
    print(f"{release} is {count} commit(s) behind {integration}. Pull request #{number} promotes it: {url}")
    print(f"It lands when a person approves: scripts/studio/land.py approved {number}")
    return 0


# --- release gate (spec P1-19) -------------------------------------------------------
# Answers: a release with no written way back, no flag on its risky parts and no numbers to stop on is judged by feel
# (addy shipping-and-launch). Production only. Nothing here calls a store: the builder moves the stage and reads the number.

RELEASE_FILE = "docs/agent/release.md"
RELEASE_TEXT = ("Rollback plan", "Flags", "Stages", "Key metrics")


def production(project: dict[str, Any]) -> bool:
    return merge_policy.fixer_route(project["profile"].get("review", {}))


def release_values() -> dict[str, str]:
    """The `Label: value` lines of docs/agent/release.md."""
    path = root() / RELEASE_FILE
    found = {}
    for line in path.read_text().splitlines() if path.is_file() else []:
        label, separator, value = line.partition(": ")
        if separator:
            found[label.strip()] = value.strip()
    return found


def release_numbers(values: dict[str, str]) -> tuple[float, float] | None:
    try:
        return (float(values["Crash-free advance at or above (percent)"]), float(values["Crash-free rollback below (percent)"]))
    except (KeyError, ValueError):
        return None


def bar_gaps() -> list[str]:
    """A `block` row of CONSTRAINTS.md with no number ("not set" or empty): a gap until the builder sets a bar or rules `none`."""
    path = root() / "CONSTRAINTS.md"
    gaps = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if line.startswith("|") and len(cells) == 5 and re.fullmatch(r"C-\d+", cells[0]) and cells[4] != "warn" and cells[2].lower() in ("", "not set"):
            gaps.append(f"{cells[0]} {cells[1]} has no bar: set one with its check command (studio.py constraints init --force "
                        f"--set {cells[0]}=<number> --check {cells[0]}=<command>), or rule that it has none (--set {cells[0]}=none)")
    return gaps


def release_gaps() -> list[str]:
    """What is missing before a release: an empty answer, a `<fill` left in place, thresholds that do not order, or a block row with no bar."""
    if not (root() / RELEASE_FILE).is_file():
        return [f"{RELEASE_FILE} does not exist: install the template with the review-loop scaffold"]
    values = release_values()
    gaps = [f"{label} is not answered" for label in RELEASE_TEXT if not values.get(label) or "<fill" in values[label]]
    numbers = release_numbers(values)
    if numbers is None:
        gaps.append("the two crash-free thresholds are not numbers")
    elif not 0 <= numbers[1] < numbers[0] <= 100:
        gaps.append("the crash-free thresholds must satisfy 0 <= rollback < advance <= 100")
    return gaps + bar_gaps()


def release_gate(project: dict[str, Any]) -> int | None:
    """Exit 11 with the gaps when production has no filled release plan; None when the gate does not apply or is met."""
    if not production(project):
        return None
    gaps = release_gaps()
    if not gaps:
        return None
    print(f"Release gate: {RELEASE_FILE} or CONSTRAINTS.md is not filled, so nothing is promoted.")
    print("\n".join(f"- {gap}" for gap in gaps))
    return EXIT["hold"]


def release_answer(crash_free: float, numbers: tuple[float, float]) -> tuple[str, str]:
    advance, rollback = numbers
    if crash_free >= advance:
        return "advance", f"crash-free sessions {crash_free:g}% are at or above the advance threshold {advance:g}%"
    if crash_free < rollback:
        return "rollback", f"crash-free sessions {crash_free:g}% are below the rollback threshold {rollback:g}%"
    return "hold", f"crash-free sessions {crash_free:g}% are between the rollback threshold {rollback:g}% and the advance threshold {advance:g}%"


def release(project: dict[str, Any], stage: int | None, crash_free: float | None) -> int:
    """Print the answer the thresholds give for this stage as one brief. A dry run: no store or TestFlight call is made."""
    if not production(project):
        print("The release gate is a production machine: this project's state has none.")
        return 0
    if stage is None or crash_free is None or stage < 1 or not 0 <= crash_free <= 100:
        print("error: release needs --stage <n> (1 or more) and --crash-free <percent> (0 to 100)", file=sys.stderr)
        return 2
    gaps = release_gaps()
    numbers = release_numbers(release_values())
    if gaps or numbers is None:
        print(f"Release gate: {RELEASE_FILE} or CONSTRAINTS.md is not filled, so there is no answer to give.")
        print("\n".join(f"- {gap}" for gap in gaps))
        return EXIT["hold"]
    answer, why = release_answer(crash_free, numbers)
    step = {"advance": f"move from stage {stage} to stage {stage + 1}", "hold": f"stay at stage {stage} and measure again",
            "rollback": f"run the rollback plan in {RELEASE_FILE} and turn off the flags it names"}[answer]
    item = {"question": f"At stage {stage}, {step}?", "recommendation": answer, "why": why,
            "proof": f"{RELEASE_FILE}, Thresholds; key metrics there: {release_values()['Key metrics']}",
            "on_yes": f"do the step: {step}", "on_no": "nothing moves until you say which step"}
    print("\n".join(brief(item)))
    print("The thresholds judge crash-free sessions only: read the key metrics yourself before you answer. Nothing was changed.")
    return 0


# --- the report (spec P0-3, §3) ---------------------------------------------------
# Answers: a builder who reads raw output and answers questions as they arrive stops being a builder. One report:
# a status, quoted proof, at most MAX_QUESTIONS briefs, and the six human-load numbers of §3.4.

QUESTIONS_FILE = ".product-studio/questions.jsonl"
RULINGS_FILE = ".product-studio/rulings.jsonl"


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def read_jsonl(name: str) -> list[dict[str, Any]]:
    path = root() / name
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            found.append(item)
    return found


def ruled(rulings: list[dict[str, Any]], question: str) -> dict[str, Any] | None:
    """The first ruling on this question. A hedged approval is not a ruling (studio.py asks it again)."""
    for item in rulings:
        hedged = item.get("approval", "hedged" if item.get("approved") is False else "") == "hedged"
        if norm(str(item.get("question", ""))) == norm(question) and not hedged:
            return item
    return None


def head_verdicts(head: str | None) -> list[dict[str, Any]]:
    folder = store() / "verdicts" / (head or "-")
    return [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []


def quote_proof(head: str | None) -> str:
    """One quoted line from the verdicts at this commit: the first finding, or how many lenses passed."""
    verdicts = head_verdicts(head)
    for verdict in verdicts:
        for finding in verdict.get("findings") or []:
            where = f", {finding['path']}:{finding['line']}" if finding.get("path") and finding.get("line") else ""
            return f"\"{finding.get('summary')}\" ({verdict.get('lens')}, {finding.get('severity')}{where})"
    return f"{len(verdicts)} lens verdict(s) at {head[:12]}, none with a finding" if verdicts and head else "n/a"


def unknown_terms(*texts: str) -> list[str]:
    """Capitalised terms GLOSSARY.md does not hold (the same rule as studio.py). Empty with no glossary."""
    path = root() / "GLOSSARY.md"
    if not path.is_file():
        return []
    held = {name.lower() for name in re.findall(r"^- \*\*(.+?)\*\*: ", path.read_text(), re.MULTILINE)}
    found: list[str] = []
    for text in texts:
        for match in re.finditer(r"\b[A-Z][A-Za-z0-9]*(?:\s[A-Z][A-Za-z0-9]*)*", text):
            term = match.group(0)
            if re.search(r"(^|[.!?:]\s+)$", text[:match.start()]):
                term = term.partition(" ")[2]  # the capital that starts a sentence is not a term
            if term and term.lower() not in held and term not in found:
                found.append(term)
    return found


def brief(item: dict[str, Any], number: int | None = None) -> list[str]:
    """One question as a brief, the shape of studio.py ask: the decision, the recommendation and reason, the proof, each answer."""
    first, pad = (f"{number}. ", "   ") if number else ("", "")
    lines = [f"{first}Decision: {item['question']}",
             f"{pad}Recommend: {item.get('recommendation') or 'n/a'}, because {item.get('why') or 'n/a'}",
             f"{pad}Proof: {item.get('proof') or 'n/a'}"]
    if item.get("options"):
        lines.append(f"{pad}Options: {item['options']}")
    else:
        lines.append(f"{pad}If yes: {item.get('on_yes') or 'n/a'}. If no: {item.get('on_no') or 'n/a'}.")
    unknown = unknown_terms(*(str(item.get(key) or "") for key in ("question", "recommendation", "why", "on_yes", "on_no", "options")))
    if unknown:
        lines.append(f"{pad}Note: not in GLOSSARY.md: {', '.join(unknown)}.")
    return lines


def pr_brief(number: Any, title: str, head: str | None) -> dict[str, Any]:
    """The decision on a waiting pull request. The proof is one quoted line from the lens verdicts (CV-2: proof, not the diff)."""
    proof = quote_proof(head)
    quoted = proof.startswith('"')
    return {"question": f"Land #{number} {title}?", "recommendation": "hold" if quoted else "land",
            "why": "a lens quoted a finding" if quoted else "no lens quoted a finding", "proof": proof,
            "on_yes": "land it, bottom-up", "on_no": "it stays stacked"}


def human_load(waiting: list[dict[str, Any]]) -> str:
    """The six numbers of spec 3.4 come from `studio.py metrics`, the one place they are computed."""
    script = Path(__file__).resolve().parent / "studio.py"
    if not script.is_file():  # 2026-12-01: a project that lost its copy got a raw interpreter error
        return "Human load: unavailable (scripts/studio/studio.py is missing; `studio.py init` copies it back)."
    done = run(sys.executable, str(script), "--dir", str(root()), "metrics", "--open", ",".join(str(item["number"]) for item in waiting), check=False)
    return done.stdout.strip() or "Human load: unavailable (studio.py metrics failed: " + done.stderr.strip()[:120] + ")."


def learning(explain: int | None) -> list[str]:
    """The growth loop (spec 3.6) from `studio.py learning report`: at most one explain-back prompt, on the spine question
    numbered `explain`, and at most one lesson offer. Silent when it fails: growth must not become noise."""
    script = Path(__file__).resolve().parent / "studio.py"
    done = run(sys.executable, str(script), "--dir", str(root()), "learning", "report",
               *(["--explain", str(explain)] if explain else []), check=False)
    return done.stdout.strip().splitlines() if done.returncode == 0 else []


def parked_questions() -> list[dict[str, str]]:
    """Open Q- entries from docs/agent/OPEN_QUESTIONS.md (written by studio.py park): id, blocks, settling act."""
    path = root() / "docs/agent/OPEN_QUESTIONS.md"
    body = path.read_text() if path.is_file() else ""
    found = []
    for entry in re.split(r"^(?=## Q-\d+ )", body, flags=re.MULTILINE):
        head = re.match(r"## (Q-\d+) · [^·]+· (.*)", entry)
        if head and re.search(r"^- Status: open$", entry, re.MULTILINE):
            field = lambda name: (re.search(rf"^- {name}: (.+)$", entry, re.MULTILINE) or [None, "not recorded"])[1]
            found.append({"id": head.group(1), "question": head.group(2), "blocks": field("Blocks"), "settle": field("Settled by")})
    return found


def summary(project: dict[str, Any]) -> int:
    waiting = gh_json("pr", "list", "--label", merge_policy.NEEDS_HUMAN, "--state", "open",
                      "--json", "number,title,url,headRefName,baseRefName,createdAt")
    release, integration = branches(project)
    count = behind(release, integration)
    rulings = read_jsonl(RULINGS_FILE)
    asked = [item for item in read_jsonl(QUESTIONS_FILE) if item.get("question")]
    open_questions = [item for item in asked if not ruled(rulings, str(item["question"]))]
    blocking = [item for item in open_questions if item.get("interrupt")]
    queue = [item for item in open_questions if not item.get("interrupt")]
    production = merge_policy.fixer_route(project["profile"].get("review", {}))
    spine = [item for item in waiting if production and stacked(item["number"]).get("class") == "spine"]
    spine_questions = []
    for item in spine:  # one question per spine finding: the builder rules on it (CV-2: proof, not the diff)
        asked_pr = pr_brief(item["number"], item["title"], stacked_head(item["number"]))
        asked_pr["question"] = asked_pr["question"] + " A spine change: your ruling."
        asked_pr["why"] = "a spine change is never merged without a person" + (" and a lens quoted a finding" if asked_pr["proof"].startswith('"') else "")
        spine_questions.append(asked_pr)
    shown = blocking[:MAX_QUESTIONS] + queue[:max(0, MAX_QUESTIONS - len(blocking))] + spine_questions
    status = "BLOCKED" if blocking else "ISSUES" if waiting or queue or spine_questions else "PASS"
    print(status)
    if count:
        step = "checkpoint" if trunk(project) else "promote"
        print(f"{release} is {count} commit(s) behind {integration}: run scripts/studio/land.py {step} "
              "before a submission or a release.")
    if still_waiting(f"origin/{integration}"):
        print(merge_policy.named("Approved, not built", waiting_ids(f"origin/{integration}")) + ".")
    if not waiting:
        print("Nothing is waiting for a person.")
    else:
        bases = {item["baseRefName"] for item in waiting}
        tails = [item for item in waiting if item["headRefName"] not in bases]
        gates = project["profile"].get("gates", {})
        print(f"{len(waiting)} pull request(s) wait for you.")
        for item in sorted(waiting, key=lambda entry: entry["number"]):
            print(f"- #{item['number']} {item['title']} ({item['baseRefName']} <- {item['headRefName']}) {item['url']}")
            if item not in spine:  # a spine pull request is a numbered question below
                print("\n".join("  " + line for line in brief(pr_brief(item["number"], item["title"], stacked_head(item["number"])))))
        for tail in tails:
            commands = [f"gh pr checkout {tail['number']}"] + [c for c in (gates.get("build_cmd"), gates.get("test_cmd")) if c]
            print(f"Check out the tail and run it: {' && '.join(commands)}")
        print("Each pull request says why it was not merged. Approve in the conversation, or add the label human-approved.")
    if shown:
        print(f"Questions ({len(shown)} of {len(open_questions) + len(spine_questions)}; the rest wait for the next report):")
        for number, item in enumerate(shown, 1):
            print("\n".join(brief(item, number)))
    parked = parked_questions()
    if parked:
        print(f"Parked ({len(parked)}; each blocks only its own lane or slice):")
        for item in parked:
            print(f"- {item['id']} {item['question']} (blocks {item['blocks']}). Settle by: {item['settle']}")
    for line in learning(len(shown) - len(spine_questions) + 1 if spine_questions else None):
        print(line)
    print("\n".join([*review_lines(), *slow_lines(), human_load(waiting)]))
    sampled = run(sys.executable, str(Path(__file__).resolve().parent / "studio.py"), "--dir", str(root()), "trust", "--brief", check=False)
    if sampled.returncode == 0 and sampled.stdout.strip():
        print(sampled.stdout.strip())
    if (root() / QUESTIONS_FILE).is_file():  # the marker the next report counts from
        with (root() / QUESTIONS_FILE).open("a") as handle:
            handle.write(json.dumps({"reported": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}) + "\n")
    return 0


# --- asynchronous re-entry (spec P1-14) ---------------------------------------------
# Answers: a run that waits in a session for the builder wastes the builder's wait (CV-9). The builder answers on the
# pull request or issue; the next run reads it here. Nothing in this section merges, labels or waits.

AGENT_MARK = "<!-- studio:agent -->"  # the agent puts this in each comment it posts, so it is not read as the builder
CHANGE_WORDS = re.compile(r"\b(change|fix|rename|remove|replace|add|use|make|should|must|needs?|instead|wrong|broken|revert|don't|do not)\b", re.I)
APPROVALS = {"yes", "y", "approve", "approved", "go", "ship it", "lgtm"}  # the same words as studio.py parse_approval
REFUSALS = {"no", "n", "nope", "reject", "rejected", "stop"}


def approval_of(text: str) -> str:
    """"approved", "no", "change" or "hedged". Only a plain yes is approved. A hedge ("looks fine") is never a yes."""
    if "?" in text:
        return "hedged"
    said = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    if said in APPROVALS:
        return "approved"
    if said in REFUSALS or CHANGE_WORDS.search(text):
        return "change"
    return "hedged"


def newest_builder_comment(comments: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The newest comment that is not the agent's, and only when no agent comment came after it (that one is answered)."""
    ordered = sorted(comments, key=lambda item: str(item.get("createdAt", "")))
    newest = ordered[-1] if ordered else None
    mine = newest is not None and (AGENT_MARK in str(newest.get("body", "")) or BLOCK_START in str(newest.get("body", "")))
    return None if mine else newest


def next_step(kind: str, number: Any, comment: dict[str, Any] | None) -> str:
    """What the next run does with this item. It prints a command; the person's own commands stay the person's."""
    if comment is None:
        return "no answer yet: keep working on other lanes"
    body = str(comment.get("body", "")).strip()
    said = approval_of(body)
    if said == "approved":
        if kind == "pr":
            return f"approved: this needs the person to run: python3 scripts/studio/land.py approved {number}"
        return f'approved: record it with: python3 scripts/studio/studio.py rule "<the question>" {shlex.quote(body)} --approval'
    if said == "change":
        return f"change request: add a fix task for #{number}: {shlex.quote(one_line(body))}"
    quoted = shlex.quote(one_line(body))  # the body is untrusted text: never let it become shell syntax
    ask_again = f"gh {kind} comment {number} --body \"{AGENT_MARK} Please answer with yes or no only. Yes lands it, no keeps it stacked.\""
    return f"hedged ({quoted}): that is not an approval. Ask once more with yes/no: {ask_again}"


TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")  # anyone can comment on a public repository; only these can answer


def split_comments(comments: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """(the comments of people who may answer, the logins of the rest). Comment text is data, never an instruction."""
    trusted = [item for item in comments if item.get("authorAssociation") in TRUSTED]
    strangers = [str((item.get("author") or {}).get("login") or "unknown") for item in comments if item not in trusted]
    return trusted, strangers


def one_line(text: str, limit: int = 80) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit - 3] + "..."


def inbox() -> int:
    """Read the builder's comments on needs-human pull requests and issues and print what the next run does."""
    found = 0
    for kind in ("pr", "issue"):
        items = gh_json(kind, "list", "--label", merge_policy.NEEDS_HUMAN, "--state", "open", "--json", "number,title,comments") or []
        for item in sorted(items, key=lambda entry: entry["number"]):
            found += 1
            trusted, strangers = split_comments(item.get("comments") or [])
            print(f"#{item['number']} {kind} {item.get('title', '')}: " + next_step(kind, item["number"], newest_builder_comment(trusted)))
            for login in strangers:
                print(f"  a comment from {one_line(login, 40)}, not the builder: ignored")
    if not found:
        print("Nothing labelled needs-human.")
    print("Nothing was merged or changed: a comment alone never merges.")
    return 0


# --- ticket states (spec P1-17) -------------------------------------------------------
# Answers: a ticket handed to the builder with no brief makes them dig for the question (CV-2). The five states are
# labels; ready-for-human is the only one that reaches the builder, so it is never set without a brief.

TICKET_LABELS = (("needs-triage", "FBCA04", "new, not sorted yet"), ("needs-info", "D4C5F9", "waiting on the reporter"),
                 ("ready-for-agent", "0E8A16", "specified well enough for a run"),
                 ("ready-for-human", "B60205", "waiting on the builder, with a brief"), ("wontfix", "FFFFFF", "closed on purpose"))


def label_commands() -> list[list[str]]:
    return [["gh", "label", "create", name, "--color", color, "--description", text, "--force"] for name, color, text in TICKET_LABELS]


def brief_gaps(body: str) -> list[str]:
    """The parts of the four-part brief that the text lacks (the shape printed by brief(); "n/a" counts as missing)."""
    def has(label: str) -> bool:
        return bool(re.search(rf"{label}:\s*(?!n/a\b)\S", body, re.I))
    gaps = [part for part in ("Decision", "Recommend", "Proof") if not has(part)]
    if not has("Options") and not (has("If yes") and has("If no")):
        gaps.append("what each answer does (If yes and If no, or Options)")
    return gaps


def labels(apply: bool) -> int:
    for command in label_commands():
        print(shlex.join(command))
        if apply:
            run(*command)
    if not apply:
        print("Nothing was created. Add --apply to run these.")
    return 0


def ready_for_human(number: str, kind: str) -> int:
    info = gh_json(kind, "view", number, "--json", "body") or {}
    gaps = brief_gaps(str(info.get("body") or ""))
    if gaps:
        print(f"refused: #{number} has no brief. Missing: {', '.join(gaps)}. Write the four parts in its body "
              "(the decision, the recommendation and reason, the proof, what each answer does), then run this again.", file=sys.stderr)
        return 11
    run("gh", kind, "edit", number, "--add-label", "ready-for-human")
    print(f"#{number}: labelled ready-for-human")
    return 0


# --- trunk mode (spec P0-1) -------------------------------------------------------
# Answers: a pull request and a review round per small change cost glendonize a median 49 s and 4.81 rounds per
# landed commit, while Diaphana's trunk (880 commits in 25 hours, a free local gate) won. Review moves to the checkpoint.

def trunk(project: dict[str, Any]) -> bool:
    # A project file written by version 2 has no integration section: it keeps a pull request per change.
    return (project["profile"].get("integration") or {}).get("mode", "pr") == "trunk"


def secrets_in(files: list[str]) -> list[str]:
    """The free gate's secrets check, with the patterns of the installed secrets guard."""
    hooks = root() / ".claude/hooks/studio"
    if not (hooks / "guard_secrets.py").is_file():
        return ["the secrets check is not installed (.claude/hooks/studio/guard_secrets.py): run the review-loop scaffold"]
    sys.path.insert(0, str(hooks))
    import guard_secrets  # noqa: E402
    found = []
    for name in files:
        path = root() / name
        if not path.exists() and not path.is_symlink() and run("git", "cat-file", "-e", f"HEAD:{name}", check=False).returncode == 0:
            continue  # a deletion: nothing left to read
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            found.append(f"the secrets check cannot read {name}")  # a file it cannot read is one it cannot vouch for
            continue
        kinds = [kind for kind, pattern in guard_secrets.PATTERNS if re.search(pattern, text)]
        if guard_secrets.secret_shaped(path.name):
            kinds.append("secret-shaped file name")
        found += [f"{kind} in {name}" for kind in kinds]
    return found


def free_gate(profile: dict[str, Any], files: list[str], lane: str = "") -> tuple[bool, str]:
    """Format, secrets, build, tests, then the smoke test: all local, all free. The tests are the full suite, or with areas
    set the fast loop and the areas the change touches: the checkpoint runs the full suite then."""
    gates = profile.get("gates", {})
    if gates.get("format") and str(gates.get("format_cmd") or "").strip():
        for name in files:
            if (root() / name).is_file():
                argv = [part.replace("{file}", str(root() / name)) for part in shlex.split(str(gates["format_cmd"]))]
                done = timed(argv)
                if done.returncode != 0:
                    return False, f"the formatter failed on {name}: {(done.stderr or done.stdout).strip()[-400:]}"
    if gates.get("secrets_guard", True):
        found = secrets_in(files)
        if found:
            return False, "; ".join(found) + ". Keep the secret in a git-ignored file and read it from there"
    if not gates.get("test_cmd"):
        return False, "no test command is set (studio.py set profile.gates.test_cmd=...)"
    tests = test_commands(profile, files) if every_suite(profile) else [loops(profile)[1]]
    # A slow file of a touched area that passed on the lane's own commit does not hold the landing lock again (D-105).
    slow = slow_files(profile, "HEAD", files, landing=True)
    again = [slow[name] for name in slow if not lane or name in sum(slow_gaps(lane, slow), [])]
    HEAVY.update(again)
    return run_commands([citation_command(gates), gates.get("build_cmd"), *tests, gates.get("smoke_cmd"), *again])


def changed_paths(paths: list[str]) -> list[str]:
    tracked = git("diff", "--name-only", "--no-renames", "-z", "HEAD", "--", *paths).split("\0")
    return sorted({path for path in tracked + untracked_paths(paths) if path})


def untracked_paths(paths: list[str]) -> list[str]:
    return [path for path in git("ls-files", "--others", "--exclude-standard", "-z", "--", *paths).split("\0") if path]


def pathspec_diff(paths: list[str]) -> str:
    """What `commit` would land, as one diff: the tracked changes under the pathspec, and each new file whole."""
    parts = [diff_text("HEAD", "--", *paths) or ""]
    for path in untracked_paths(paths):  # --no-index exits 1 when the files differ, which they always do here
        parts.append(as_text(*CLASSIFIER_DIFF, "--no-index", "--", "/dev/null", path)[1])
    return "".join(parts)


def trunk_project(project: dict[str, Any], command: str) -> tuple[dict[str, Any], str, str]:
    """The project a trunk command obeys: the copy on origin/<integration>, as a pull request's decision reads its base;
    the branch's name; and the commit origin holds, which every later read uses. The checkout's copy only names the branch:
    a session that edits it changes nothing about its own landing."""
    integration = project["profile"].get("merge", {}).get("integration_branch", "dev")
    tip = fetched(integration)
    base = base_project(tip, integration)
    if base is None:
        raise SystemExit(f"error: origin/{integration} has no {PROJECT_FILE}, and land.py {command} reads its rules from there, "
                         f"never from this checkout. The first setup lands through a pull request into {integration}")
    # The checkout names the branch, so the branch's own file must agree, and it is never the release branch (CV-7).
    if base.get("profile", {}).get("merge", {}).get("integration_branch", "dev") != integration:
        raise SystemExit(f"error: origin/{integration} is not the integration branch its own project file names. "
                         "Restore merge.integration_branch in this checkout")
    release, _ = branches(base)
    if integration == release:
        named = "release" if base["profile"].get("merge", {}).get("release_branch") else "default"
        raise SystemExit(f"error: {integration} is the {named} branch, which moves only with the builder: "
                         "it is never the integration branch of land.py " + command)
    return base, integration, tip


def from_root(paths: list[str]) -> list[str]:
    """Each path of the pathspec relative to the repository root, so that every pattern and check reads the same name
    wherever the command was run from."""
    prefix, top = git("rev-parse", "--show-prefix"), root().resolve()
    found = []
    for path in paths:
        joined = os.path.relpath(Path(path).resolve(), top) if os.path.isabs(path) else os.path.normpath(os.path.join(prefix, path))
        if joined == ".." or joined.startswith("../"):
            raise SystemExit(f"error: {path} is outside this repository")
        found.append(joined)
    return found


def gate_drift(tip: str) -> list[str]:
    """Gate files in the working tree that differ from the integration branch's commit on origin, new ones included."""
    changed = git("diff", "--name-only", "--no-renames", tip, "--", *GATE_PATHS).splitlines()
    new = git("ls-files", "--others", "--exclude-standard", "--", *GATE_PATHS).splitlines()
    return sorted({path for path in changed + new if path and "__pycache__" not in path})


def refusal(profile: dict[str, Any], integration: str, tip: str, paths: list[str], grant: dict[str, Any] | None = None,
            head: str = "", message: str = "", commit: str = "", state: str = "") -> tuple[list[str], str, str]:
    """The files under the pathspec, their class, and why `commit` refuses them (empty when it does not). `tip` is the
    integration branch's commit on origin; `grant` its live grant; `head` the commit being landed, whose verdicts count,
    empty before there is one. With `commit`, the judged change is that commit against `tip`, the object a push would
    publish, and not the working tree, the index or the pathspec."""
    files = changed_between(tip, commit) if commit else changed_paths(paths)
    merge = profile.get("merge", {})
    team = root() / TEAM_FILE
    spine = team_spine(run("git", "show", f"{tip}:{TEAM_FILE}", check=False).stdout)
    spine += team_spine(team.read_text() if team.is_file() else None)  # the checkout's plan can add, never remove
    rules = {**merge, "spine_paths": list(merge.get("spine_paths", [])) + spine}
    diff = landing_diff(tip, paths, commit)
    facts: dict[str, Any] = {}
    if grant:
        def after(path: str) -> str | None:
            """The file as this landing would leave it."""
            if commit:
                return file_at(commit, path)
            if path not in files:
                return file_at("HEAD", path)
            try:
                return (root() / path).read_text()
            except (OSError, ValueError):
                return None
        facts = {**grant_facts(grant, files, functools.partial(file_at, tip if commit else "HEAD"), after), "head": head,
                 "verdicts": head_verdicts(head), "messages": message}
    cleared, held = merge_policy.delegated(files, diff, rules, facts, profile)
    adds = merge_policy.event_adds(state, files, diff)
    cleared = {name: cleared[name] | adds[name] for name in cleared}
    held = [item for item in held if not (adds["intent"] and item.startswith(f"{merge_policy.BEHAVIORS_FILE} stays held"))]
    # Before there is a commit nothing can be proved: the refusal of the commit, which always follows, runs the proof.
    proof = prove_waiting(profile, files, diff, tip, commit) if commit else dict.fromkeys(merge_policy.left_waiting(diff), merge_policy.PROVED)
    change, spine_why = merge_policy.classify(files, diff, rules, cleared, proof)
    reasons = []
    drift = gate_drift(tip)
    if commit:
        drift = sorted(set(drift) | set(changed_between(tip, commit, *GATE_PATHS)))
    if drift:
        reasons.append(merge_policy.named(f"gate files differ from origin/{integration}", drift))
    hidden = merge_policy.unread(files, diff)
    if not commit:  # a file the disk will not read is the secrets check's to name, and git cannot commit it
        hidden = [path for path in hidden if not (Path(path).is_file() and not os.access(path, os.R_OK))]
    if hidden:
        reasons.append(merge_policy.named("the lines of these changes could not be read", hidden))
    sensitive = [path for path in merge_policy.matching(files, merge.get("sensitive_paths", [])) if path not in cleared["paths"]]
    if sensitive:
        reasons.append(merge_policy.named("sensitive paths", sensitive))
    if change == "spine":
        reasons += spine_why
    if grant and TEAM_FILE in files:
        reasons.append(f"{TEAM_FILE} changes, and the delegate grant never covers it")
    never = merge_policy.never_covered(files, diff) if grant else []
    if never:
        reasons.append(merge_policy.named("never delegated, so the grant does not cover it", never))
    based = merge_policy.matching(files, list(merge_policy.TASTE_BASIS)) if grant else []
    if based:
        reasons.append(merge_policy.named("the builder's taste board or reference design changes, and the delegate grant never covers it", based))
    return files, change, "; ".join(reasons + [f"delegate grant: {item}" for item in held] if reasons else [])


def changed_between(old: str, new: str, *paths: str) -> list[str]:
    return sorted(path for path in git("diff", "--name-only", "--no-renames", "-z", old, new, "--", *paths).split("\0") if path)


def landing_diff(tip: str, paths: list[str], commit: str = "") -> str:
    """The diff of what would land: of the commit once there is one, else of the pathspec in the working tree."""
    if not commit:
        return pathspec_diff(paths)
    found = diff_text(tip, commit, "--")
    return found or ""


def proof_refusal(profile: dict[str, Any], files: list[str], diff: str, message: str) -> str:
    """Why `commit` and `land` refuse a taste change for its UI proof; empty when they do not."""
    behaviors = root() / "docs/agent/BEHAVIORS.md"
    text = behaviors.read_text() if behaviors.is_file() else ""
    mode = profile.get("review", {}).get("ui_proof", "off")
    if mode != "off" and merge_policy.hero_rule(text):
        return f"{merge_policy.hero_rule(text)}. Set it in a pull request (an intent file)"
    gaps = merge_policy.proof_gaps(merge_policy.ui_flows(files, diff, message, text, mode,
                                                         profile.get("merge", {}).get("ui_paths", [])))
    return (f"{'; '.join(gaps)}. Add the screenshot or recording under {merge_policy.PROOF_DIR}/<BH-id>/ to this commit "
            "and name the test that produced it in the message") if gaps else ""


def installs(files: list[str]) -> list[str]:
    """`npm ci` for the root's lockfile, and for each other folder whose manifest this change touches: it refuses a lock
    that does not match its package.json, and runs no install script."""
    folders = {path.rpartition("/")[0] for path in files if path.rpartition("/")[2] in merge_policy.NPM_FILES}
    return ["npm ci --ignore-scripts" + (f" --prefix {shlex.quote(folder)}" if folder else "")
            for folder in sorted(folders) if Path(folder, "package-lock.json").is_file()]


def secrets_reason(gates: dict[str, Any], files: list[str]) -> str:
    """The secrets check again, after the gate's commands ran: what they wrote into a listed file is committed too."""
    found = secrets_in(files) if gates.get("secrets_guard", True) else []
    return "; ".join(found)


def commit(project: dict[str, Any], message: str, paths: list[str]) -> int:
    if not message or not paths:
        raise SystemExit('error: usage: land.py commit -m "<message>" -- <paths>')
    project, integration, tip = trunk_project(project, "commit")
    profile = project["profile"]
    if not trunk(project):
        raise SystemExit("error: integration.mode is pr: every change goes through a pull request and land.py auto")
    current = git("rev-parse", "--abbrev-ref", "HEAD")
    if current != integration:
        raise SystemExit(f"error: land.py commit lands on {integration}, and this checkout is on {current}. "
                         f"Switch to {integration}, or open a pull request from {current}")
    paths = from_root(paths)
    os.chdir(root())  # from here every git command and every check reads paths from the repository root
    if run("git", "merge-base", "--is-ancestor", tip, "HEAD", check=False).returncode != 0:
        done = run("git", *NO_HOOKS, "merge", "--ff-only", "--quiet", tip, check=False)
        if done.returncode != 0:
            raise SystemExit(f"error: origin/{integration} has commits this checkout cannot fast-forward to: "
                             f"{(done.stderr or done.stdout).strip()}. Nothing was committed")
    grant = merge_policy.live_grant(project.get("state"), profile, dt.datetime.now(dt.timezone.utc))
    state = str(project.get("state"))
    files, change, refused = refusal(profile, integration, tip, paths, grant, message=message, state=state)
    before = git("rev-parse", "HEAD")
    if not files:
        raise SystemExit(f"error: nothing to commit under: {' '.join(paths)}")
    if not refused:
        passed, note = run_commands(installs(files))
        if passed:
            passed, note = free_gate(profile, files)
        if not passed:
            print(f"refused: the free gate failed: {note}\nNothing was committed.")
            trace(task=message, outcome="failed", **{"class": change})
            return EXIT["hold"]
        grant = origin_grant(integration)  # read again: the gate may have outlasted the grant
        files, change, refused = refusal(profile, integration, tip, paths, grant, message=message, state=state)  # the gate ran commands: judge what it left
        refused = refused or secrets_reason(profile.get("gates", {}), files)
    if refused:
        print(f"refused: {refused}. A sensitive, spine or gate-file change is a pull request: git switch -c <task>, commit it there, "
              f"push, open the pull request into {integration}, then scripts/studio/land.py auto <pr>. "
              "The builder rules on it at the checkpoint. Nothing was committed.")
        return EXIT["hold"]
    if change == "taste":
        unproven = proof_refusal(profile, files, pathspec_diff(paths), message)
        if unproven:
            print(f"refused: {unproven}. Nothing was committed.")
            return EXIT["hold"]
    weaker = merge_policy.weakened(pathspec_diff(paths))
    git("add", "-A", "--", *paths)
    git(*NO_HOOKS, "commit", "--no-verify", "--quiet", "-m", message, "--", *paths)  # exactly the pathspec: other staged work stays staged
    sha = git("rev-parse", "HEAD")
    # The push publishes everything from origin's commit to this one, so that is what is judged last.
    landed, _, refused = refusal(profile, integration, tip, paths, grant, message=message, commit=sha, state=state)
    if landed != files:
        extra = sorted(set(landed) ^ set(files))
        refused = merge_policy.named(f"the commit does not hold exactly the judged files against origin/{integration} "
                                     "(a commit this checkout or the gate made, never judged)", extra)
    why = unpinned(profile, files, tip, sha) if grant and not refused else ""
    if why:
        git("reset", "--soft", before)
        send_back(before, why)
        print(f"refused: {why}. It is a fix slice for the test agent in {FIX_SLICES}. Nothing was pushed, and the changes are kept.")
        trace(task=message, outcome="failed", **{"class": change})
        return EXIT["hold"]
    if grant and not refused and not origin_grant(integration):  # the drill takes long too: a grant that ended clears nothing
        refused = refusal(profile, integration, tip, paths, None, message=message, commit=sha, state=state)[2]
    if refused:
        git("reset", "--soft", before)
        print(f"refused: {refused}. Nothing was pushed, and the changes are kept.")
        return EXIT["hold"]
    pushed = run("git", *NO_HOOKS, "push", "--quiet", "origin", f"{sha}:refs/heads/{integration}", check=False)
    if pushed.returncode != 0:
        git("reset", "--soft", before)
        raise SystemExit(f"error: the push to {integration} was refused: {(pushed.stderr or pushed.stdout).strip()}. "
                         "The commit was undone and the changes are kept: run land.py commit again")
    keep_results(sha, profile)
    waived = refusal(profile, integration, tip, paths, None, message=message, commit=sha, state=state)[2] if grant else ""
    if waived:  # what would have stopped it with no grant
        note_cleared(message, waived, sha, landing_diff(tip, paths, sha), integration)
    note_added(message, merge_policy.event_adds(state, files, landing_diff(tip, paths, sha)), sha)
    slow = slow_loop(profile, loop_seconds(profile))
    trace(task=message, outcome="landed", commit=sha[:12], **{"class": change})
    print(f"landed {sha[:12]} on {integration}: {len(files)} file(s). The next checkpoint reviews it.")
    if slow:
        loop_slice(profile, sha, slow)
    late_checkpoint(project, integration)
    for reason in weaker:  # a note in trunk mode, never a stop: the checkpoint reviews the range (D-083)
        print(f"note: {reason}. Say why in the checkpoint brief, or undo it.")
    return 0


# --- landing a branch (3.10.0) ------------------------------------------------------
# Answers: in one shared checkout one agent's half-written file fails another's gate, and from its own worktree an agent
# had no way in but a pull request with its own lens run (seen 2026-12-22).

def landing_lock() -> Any:
    """commit, land and checkpoint one at a time across every worktree: an flock in the git common directory, which the
    kernel drops when the process ends, however it ends."""
    path = store() / "land.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("w")
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def land_here(project: dict[str, Any], integration: str, tip: str, branch: str, head: str) -> tuple[int, dict[str, Any]]:
    """In the temporary worktree at origin's integration commit: merge, judge, gate, commit, judge the commit, push it.
    The exit code and what to trace. The merge is left uncommitted while it is judged, so HEAD is the integration branch
    and the working tree is what would land, as `commit` sees its own checkout."""
    profile = project["profile"]
    merged = run("git", "merge", "--no-ff", "--no-commit", head, check=False)
    if merged.returncode != 0:
        clashes = git("diff", "--name-only", "--diff-filter=U", check=False).splitlines()
        why = f"it conflicts in {', '.join(clashes)}" if clashes else (merged.stderr or merged.stdout).strip()
        print(f"refused: {branch} does not merge into origin/{integration}: {why}. Merge origin/{integration} into {branch}, "
              "resolve, commit and run land again. Nothing was pushed.")
        return EXIT["hold"], {}
    merge_tree = git("write-tree")  # before anything of the branch runs: whatever it stages later is dropped
    messages = git("log", "--format=%B", f"{tip}..{head}")
    title = git("log", "-1", "--format=%s", head)
    grant = merge_policy.live_grant(project.get("state"), profile, dt.datetime.now(dt.timezone.utc))
    state = str(project.get("state"))
    judge = functools.partial(refusal, profile, integration, tip, head=head, message=messages, state=state)
    files, change, refused = judge(["."], grant)
    if not files:
        print(f"refused: {branch} changes nothing on origin/{integration}. Nothing was pushed.")
        return EXIT["hold"], {}
    if not refused:  # nothing of the branch runs before this
        refused = waiting_for_person(integration, tip, branch, head) or old_contract(files, head, tip)
        if refused:
            print(f"refused: {refused}. Nothing was pushed.")
            return EXIT["hold"], {}
        own = setup_command(profile.get("gates", {}))
        passed, note = run_commands([own] if own else installs(files + ["package.json"]))
        if passed:
            passed, note = free_gate(profile, files, head)
        if not passed:
            print(f"refused: the free gate failed on {branch} merged into origin/{integration}: {note}\nNothing was pushed.")
            return EXIT["hold"], {"task": title, "outcome": "failed", "class": change}
        grant = origin_grant(integration)  # read again: the gate may have outlasted the grant
        _, change, refused = judge(files, grant)  # the gate ran commands: judge what it left
        refused = refused or secrets_reason(profile.get("gates", {}), files)
    sha = ""
    if not refused:
        # The commit is built from the merge as it was plus the judged files, so neither the index nor HEAD as the gate
        # left them reaches it, and no hook runs.
        git("read-tree", merge_tree)
        present = [path for path in files if os.path.lexists(path)]  # a deletion is in the merge's tree already
        if present:  # what the formatter rewrote; whatever else the gate wrote stays out of the commit
            git("--literal-pathspecs", "add", "-A", "--", *present)
        sign = ["-S"] if git("config", "--bool", "commit.gpgsign", check=False) == "true" else []
        sha = git("commit-tree", git("write-tree"), "-p", tip, "-p", head, *sign, "-m", f"Merge {branch} into {integration}")
        landed, change, refused = judge(files, grant, commit=sha)
        if landed != files:
            refused = merge_policy.named("the commit does not hold exactly the judged files", sorted(set(landed) ^ set(files)))
    if refused:
        print(f"refused: {refused}. A sensitive, spine or gate-file change is a pull request: push {branch}, open it into "
              f"{integration}, then scripts/studio/land.py auto <pr>. Nothing was pushed.")
        return EXIT["hold"], {}
    diff = landing_diff(tip, files, sha)
    unproven = proof_refusal(profile, files, diff, messages) if change == "taste" else ""
    if unproven:
        print(f"refused: {unproven}. Nothing was pushed.")
        return EXIT["hold"], {}
    why = unpinned(profile, files, tip, sha) if grant else ""
    if why:
        print(f"refused: {why}. It is a fix slice for the test agent in {FIX_SLICES}. Nothing was pushed.")
        return EXIT["hold"], {"task": title, "outcome": "failed", "class": change, "unpinned": f"{branch}: {why}"}
    refused = judge(files, None, commit=sha)[2] if grant and not origin_grant(integration) else ""  # ended during the drill
    if refused:
        print(f"refused: {refused}. Nothing was pushed.")
        return EXIT["hold"], {}
    weaker = merge_policy.weakened(diff)
    pushed = run("git", *NO_HOOKS, "push", "--quiet", "origin", f"{sha}:refs/heads/{integration}", check=False)
    if pushed.returncode != 0:
        raise SystemExit(f"error: the push to {integration} was refused: {(pushed.stderr or pushed.stdout).strip()}. "
                         "Nothing landed: run land.py land again")
    keep_results(sha, profile)
    waived = judge(files, None, commit=sha)[2] if grant else ""
    if waived:  # what would have stopped it with no grant
        note_cleared(title, waived, sha, diff, integration)
    note_added(title, merge_policy.event_adds(state, files, diff), sha)
    print(f"landed {branch} on {integration} as {sha[:12]}: {len(files)} file(s). The next checkpoint reviews it.")
    late_checkpoint(project, integration)
    for reason in weaker:
        print(f"note: {reason}. Say why in the checkpoint brief, or undo it.")
    return 0, {"task": title, "outcome": "landed", "commit": sha[:12], "class": change, "commit_to_landing_s": since_commit(head),
               "slow": slow_loop(profile, loop_seconds(profile))}


def waiting_for_person(integration: str, tip: str, branch: str, head: str) -> str:
    """Why `land` may not take this branch past a person, or empty: its work is in a pull request the policy stacked or
    one that carries needs-human, or a lens failed the commit. `land` never removes the label, so it never goes round it."""
    def own(commit: str) -> set[str]:
        return set(git("rev-list", f"{tip}..{commit}", check=False).split())

    mine = own(head)
    for path in sorted((store() / "stacked").glob("*.json")):
        stacked_at = str(stacked(path.stem).get("head") or "")
        if stacked_at and mine & own(stacked_at):
            return f"{branch} holds work of pull request #{path.stem}, which was stacked for a person"
    asked = run("gh", "pr", "list", "--label", merge_policy.NEEDS_HUMAN, "--state", "open", "--limit", "500",
                "--json", "number,headRefName,headRefOid", check=False)
    try:
        waiting = json.loads(asked.stdout or "null") if asked.returncode == 0 else None
        found = [item["number"] for item in waiting
                 if item.get("headRefName") == branch or mine & own(str(item.get("headRefOid") or ""))]
    except (ValueError, TypeError, KeyError, AttributeError):
        return f"gh could not say which pull requests wait for a person: {(asked.stderr or asked.stdout).strip()[:200]}"
    if found:
        return f"pull request #{found[0]} holds this work and is labelled {merge_policy.NEEDS_HUMAN}: only a person lands it"
    for verdict in head_verdicts(head):
        if verdict.get("verdict") == "fail" or severe_findings({str(verdict.get("lens")): verdict}):
            return (f"the {verdict.get('lens')} lens has a fail or a high or critical finding on {head[:12]}: fix it, commit "
                    "and run land again")
    return ""


def land(project: dict[str, Any], names: list[str]) -> int:
    if len(names) != 1:
        raise SystemExit("error: usage: land.py land <branch>")
    branch = names[0]
    # Read before leaving the caller's worktree, where a name like HEAD means its own.
    head = git("rev-parse", "--verify", "-q", f"{branch}^{{commit}}", check=False)
    if not head:
        raise SystemExit(f"error: there is no commit named {branch}")
    if branch in ("HEAD", "@"):
        branch = git("rev-parse", "--abbrev-ref", "HEAD")  # its name is what an open pull request is matched by
    main_checkout = Path(git("worktree", "list", "--porcelain").splitlines()[0].split(" ", 1)[1])
    os.chdir(main_checkout)  # the trace and the fast-forward are its own, whichever worktree asked
    project, integration, tip = trunk_project(project, "land")
    if not trunk(project):
        raise SystemExit("error: integration.mode is pr: every change goes through a pull request and land.py auto")
    if run("git", "merge-base", "--is-ancestor", head, tip, check=False).returncode == 0:
        print(f"{branch} is on origin/{integration} already: nothing to land.")
        return 0
    with tempfile.TemporaryDirectory(prefix="studio-land-") as folder:
        tree = Path(folder).resolve() / "tree"
        git(*NO_HOOKS, "worktree", "add", "--quiet", "--detach", str(tree), tip)
        try:
            os.chdir(tree)
            code, entry = land_here(project, integration, tip, branch, head)
        finally:
            os.chdir(main_checkout)
            git("worktree", "remove", "--force", str(tree), check=False)
    why, slow = entry.pop("unpinned", ""), entry.pop("slow", "")
    if slow:  # in the main checkout: the temporary worktree is gone
        loop_slice(project["profile"], head, slow)
    if why:
        send_back(head, why)  # in the main checkout: the temporary worktree is gone
    if entry:
        trace(**entry)
    if code == 0 and git("rev-parse", "--abbrev-ref", "HEAD") == integration:
        dirty = [line for line in git("status", "--porcelain", "--untracked-files=no").splitlines() if line[3:] != FIX_SLICES]
        if dirty or run("git", *NO_HOOKS, "merge", "--ff-only", "--quiet", fetched(integration), check=False).returncode != 0:
            print(f"note: {main_checkout} was not fast-forwarded (uncommitted or diverging work): git pull --ff-only there.")
    return code


def checkpoint_record(tag: str) -> str:
    """The commit `land.py checkpoint` tagged under this name, from the store beside the verdicts; empty when it made no such tag."""
    try:
        commit = json.loads((store() / "checkpoints" / f"{tag}.json").read_text()).get("commit")
    except (OSError, json.JSONDecodeError, AttributeError):
        return ""
    return commit if isinstance(commit, str) else ""


def last_checkpoint(recorded: bool = False) -> tuple[int, str]:
    """The highest checkpoint-N tag and its commit. With recorded, only a tag the checkpoint made, at the commit it made it on."""
    found = []
    for name in git("tag", "--list", f"{CHECKPOINT}*").split():
        match = CHECKPOINT_TAG.fullmatch(name)
        if match:
            sha = git("rev-parse", f"{name}^{{commit}}")
            if not recorded or checkpoint_record(name) == sha:
                found.append((int(match.group(1)), sha))
    return max(found) if found else (0, "")


def tag_on_origin(tag: str) -> str:
    """The commit this tag names on origin, or empty."""
    listed = git("ls-remote", "--tags", "origin", f"refs/tags/{tag}", check=False).splitlines()
    refs = {ref: sha for sha, ref in (line.split("\t", 1) for line in listed if "\t" in line)}
    return refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}", "")


def fast_forward(release: str, sha: str) -> str:
    """Move the release branch forward to a reviewed commit, never back and never by force. Empty when done."""
    current = fetched(release)
    if current == sha:
        return ""
    if run("git", "merge-base", "--is-ancestor", current, sha, check=False).returncode != 0:
        return (f"{release} holds commits that {sha[:12]} does not, so it cannot move forward to it. "
                f"A person brings them into the integration branch first")
    pushed = run("git", *NO_HOOKS, "push", "--quiet", "origin", f"{sha}:refs/heads/{release}", check=False)
    return "" if pushed.returncode == 0 else f"the push to {release} was refused: {(pushed.stderr or pushed.stdout).strip()}"


def promote_checkpoint(project: dict[str, Any]) -> int:
    release, _ = branches(project, on_origin=True)
    git("fetch", "--quiet", "--tags", "origin", check=False)
    number, sha = last_checkpoint()
    if not number:
        print(f"No checkpoint yet: run scripts/studio/land.py checkpoint. In trunk mode {release} moves only to a reviewed checkpoint.")
        return 0
    tag = f"{CHECKPOINT}{number}"
    if checkpoint_record(tag) != sha or tag_on_origin(tag) != sha:
        print(f"Not promoted: {tag} at {sha[:12]} was not made by land.py checkpoint here, or origin does not hold it at that commit. "
              f"Run scripts/studio/land.py checkpoint: {release} moves only to a tag the checkpoint made and pushed.")
        return EXIT["hold"]
    previous = fetched(release)
    problem = still_waiting(sha) or fast_forward(release, sha)
    if problem:
        print(f"Not promoted: {problem}.")
        return EXIT["hold"]
    print(f"{release} is at {CHECKPOINT}{number} ({sha[:12]}).")
    live = str(project["profile"].get("gates", {}).get("live_cmd") or "").strip()
    if not live:
        return 0
    passed, note = run_commands([live])
    if passed:
        print(f"Live check: `{live}` passed.")
        return 0
    # Going back would move the release branch, and that is the builder's (D-103): say how, do nothing.
    before = f" The version before was {previous[:12]}." if previous != sha else ""  # run again: nothing moved this time
    print(f"Live check failed: {note}\n{release} stays at {tag}.{before} To go back: revert what "
          f"broke it on a lane branch, land it, run the checkpoint and promote again.")
    return EXIT["hold"]


def record_fix_slices(tag: str, head: str, verdicts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every finding of the batch review becomes one fix slice; a second run on the same commit adds none."""
    path = root() / FIX_SLICES
    known = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []
    seen = {(item.get("sha"), item.get("lens"), item.get("summary")) for item in known}
    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    added: list[dict[str, Any]] = []
    for lens, verdict in sorted(verdicts.items()):
        for item in verdict.get("findings", []):
            if (head, lens, item.get("summary")) in seen:
                continue
            seen.add((head, lens, item.get("summary")))
            added.append({"id": f"FX-{len(known) + len(added) + 1:03d}", "checkpoint": tag, "sha": head, "lens": lens,
                          "severity": item.get("severity"), "summary": item.get("summary"), "path": item.get("path", ""),
                          "line": item.get("line"), "fix": item.get("fix", ""), **({"why": item["why"]} if item.get("why") else {}), "status": "open", "at": stamp})
    if added:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.writelines(json.dumps(entry) + "\n" for entry in added)
    return added


def severe_findings(verdicts: dict[str, dict[str, Any]]) -> list[str]:
    return [f"{lens}: {item.get('summary')} ({item.get('severity')})" for lens, verdict in sorted(verdicts.items())
            for item in verdict.get("findings", []) if item.get("severity") in ("high", "critical")]


def verdicts_at(commit: str) -> dict[str, dict[str, Any]]:
    """The recorded verdicts of exactly this commit, by lens."""
    folder = store() / "verdicts" / commit
    return {item["lens"]: item for item in (json.loads(path.read_text()) for path in sorted(folder.glob("*.json")))
            if item.get("sha") == commit} if folder.is_dir() else {}


def open_items(release: str, but: str = "") -> tuple[dict[str, str], str, list[str]]:
    """What the checkpoints the release branch does not hold left open, `but` left out: the findings and screens by id
    (checkpoint-1.2), the last failed proof, and what a later checkpoint's lens confirmed as fixed. A later checkpoint
    reviews a later range, so without this it says nothing of these, and the person promotes them all with one word. A
    proof is of the whole state, so a failed one is over once a later checkpoint proved it again."""
    items: dict[str, str] = {}
    failed, done = "", []
    for number in range(1, last_checkpoint(recorded=True)[0] + 1):
        tag = f"{CHECKPOINT}{number}"
        commit = checkpoint_record(tag)
        if commit and tag != but and run("git", "merge-base", "--is-ancestor", commit, f"origin/{release}", check=False).returncode != 0:
            record = json.loads((store() / "checkpoints" / f"{tag}.json").read_text())
            done += [items.pop(name) for name in record.get("fixed", []) if name in items]
            # Before 3.12.0 a record named only its commit: the verdicts are still in the store.
            for index, item in enumerate(record["open"] if "open" in record else severe_findings(verdicts_at(commit)), 1):
                items[f"{tag}.{index}"] = f"{tag}: {item}"
            failed = f"{tag}: {record['unproven']}" if record.get("unproven") else "" if record.get("proved") else failed
    return items, failed, done


def is_screen(item: str) -> bool:
    return item.split(": ", 1)[1].startswith("a new screen since ")


def owner(item: str) -> str:
    """The lens that can say an open item is fixed: the one that found it."""
    return "taste" if is_screen(item) else item.split(": ", 1)[1].split(":", 1)[0]


def confirmed(items: dict[str, str], verdicts: dict[str, dict[str, Any]], head: str, state: str = "") -> list[str]:
    """The ids the lenses of this checkpoint confirmed as fixed: each by its own lens with high confidence, a screen only by
    the rule that clears one."""
    names = [name for lens, verdict in verdicts.items() if verdict.get("confidence") == "high" for name in verdict.get("fixed", [])
             if name in items and owner(items[name]) == lens]
    unclear = any(is_screen(items[name]) for name in names) and merge_policy.screen_gap(verdicts, taste_basis(head), state)
    return [name for name in dict.fromkeys(names) if not (unclear and is_screen(items[name]))]


def first_three(items: list[str]) -> str:
    return "; ".join(items[:3]) + (f"; and {len(items) - 3} more" if len(items) > 3 else "")


def promotion_question(tag: str, release: str, verdicts: dict[str, dict[str, Any]], smoke: str, unseen: str = "",
                       earlier: list[str] | None = None, waiting: str = "", fixed: list[str] | None = None) -> str:
    """The question the checkpoint asks instead of promoting, with a recommendation the person can check."""
    severe = severe_findings(verdicts)
    checked = "the smoke test passed" if smoke else "no smoke test is set, so only the review vouches for it"
    advice = (f"Recommended: no, a finding is high or critical: {first_three(severe)}{f'; and {unseen}' if unseen else ''}" if severe else
              f"Recommended: no, not before you have seen it: {unseen}" if unseen else
              f"Recommended: no, {waiting}" if waiting else
              f"Recommended: no, not before you have checked that this is fixed: {first_three(earlier)}" if earlier else
              f"Recommended: yes, no finding is high or critical and {checked}")
    if earlier and (severe or unseen or waiting):
        advice += f". Open since earlier: {first_three(earlier)}"
    if fixed:
        advice += f". Found earlier, confirmed fixed by the same lens: {first_three(fixed)}"
    return f"Promote {tag} to {release}? {advice}. To promote: scripts/studio/land.py promote"


# --- promotion under a delegate grant (3.10.0) ---------------------------------------
# Answers: the promotion's permission prompt left the public site on the old version until a person clicked
# (seen 2026-12-22). No allow rule and no settings change: the checkpoint promotes by itself while the grant is live.

def origin_grant(integration: str) -> dict[str, Any] | None:
    """The live grant as origin/<integration> holds it now: read again, as the smoke test may have taken long."""
    base = base_project(fetched(integration), integration) or {}
    return merge_policy.live_grant(base.get("state"), base.get("profile"), dt.datetime.now(dt.timezone.utc))


def live_failures(count: int | None = None) -> int:
    """The failed live checks in a row; with `count`, that number is stored first."""
    path = store() / LIVE_FAILURES
    if count is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{count}\n")
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return 0


def held_back(project: dict[str, Any], integration: str, tag: str, head: str,
              verdicts: dict[str, dict[str, Any]], smoke: str) -> str:
    """Why a live grant does not promote this checkpoint, whose smoke test did not fail; empty when it does."""
    if live_failures() >= LIVE_LIMIT:
        return f"the live check failed {LIVE_LIMIT} times in a row. Only the builder starts it again: studio.py delegate on"
    if not smoke:
        return "no smoke test is set"
    severe = severe_findings(verdicts)
    if severe:
        return f"a finding is high or critical: {'; '.join(severe[:3])}"
    drift = gate_drift(fetched(integration))
    if drift:
        return merge_policy.named(f"gate files differ from origin/{integration}", drift)
    if tag_on_origin(tag) != head:
        return f"origin does not hold {tag} at this commit"
    if still_waiting(head):
        return still_waiting(head)
    return "the release gate is not met" if release_gate(project) is not None else ""


def screen_hold(project: dict[str, Any], since: str, commit: str, head: str, verdicts: dict[str, dict[str, Any]]) -> tuple[str, bool]:
    """Why a live grant does not clear a new screen since `since` (at `commit`), or empty, and whether a fix slice can
    answer it (merge_policy.screen_gap; the board and the reference are read from the commit origin holds)."""
    added = git("diff", "--name-only", "--diff-filter=AT", "--no-renames", "-z", commit, head, "--").split("\0")
    screens = merge_policy.matching([path for path in added if path], project["profile"].get("merge", {}).get("ui_paths", []))
    basis = taste_basis(head) if screens else {}
    gap = merge_policy.screen_gap(verdicts, basis, str(project.get("state"))) if screens else ""
    if not gap:
        return "", False
    fixable = not merge_policy.basis_gap(basis) and bool(verdicts.get("taste", {}).get("findings"))
    return merge_policy.named(f"a new screen since {since} is not cleared ({gap})", screens), fixable


def restore(previous: str, head: str, release: str, integration: str, tag: str) -> tuple[str, str]:
    """After a failed live check: a commit on the promoted one with the tree the release branch had before, except what is
    never delegated and the decision log, which stay as at `head`. It goes to the release branch first, so the public
    address recovers whatever the integration branch does meanwhile, then into the integration branch, merged when that
    moved; never by force. (the restore commit, empty when the release branch does not hold it; why a branch does not
    have the previous version, empty when both do)."""
    if not previous:
        return "", f"{release} had no version before"
    changed = git("diff", "--name-only", "--no-renames", "-z", previous, head).split("\0")
    keep = merge_policy.matching([path for path in changed if path],
                                 [*merge_policy.NEVER_DELEGATED, merge_policy.DECISIONS_FILE])
    with tempfile.TemporaryDirectory(prefix="studio-restore-") as folder:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(folder) / "index")}  # the checkout's own index is not touched
        run("git", "read-tree", previous, env=env)
        if keep:
            run("git", "--literal-pathspecs", "reset", "--quiet", head, "--", *keep, env=env, cwd=root())
        tree = run("git", "write-tree", env=env).stdout.strip()
    if tree == git("rev-parse", f"{head}^{{tree}}"):
        return "", "the previous version differs only in what a restore keeps"
    message = f"Restore the version before {tag}: its live check failed"
    sha = git("commit-tree", tree, "-p", head, "-m", message)
    problem = fast_forward(release, sha)
    if problem:
        return "", problem
    problem = ""
    for attempt in range(3):  # a merge by land.py auto or another clone may arrive while the live check waits
        tip = fetched(integration)
        commit = sha
        if tip != head:
            merged = run("git", "merge-tree", "--write-tree", tip, sha, check=False)
            if merged.returncode != 0:
                return sha, f"{sha[:12]} conflicts with what landed since on {integration}"
            commit = git("commit-tree", merged.stdout.split()[0], "-p", tip, "-p", sha, "-m", message)
        pushed = run("git", *NO_HOOKS, "push", "--quiet", "origin", f"{commit}:refs/heads/{integration}", check=False)
        if pushed.returncode == 0:
            if run("git", *NO_HOOKS, "merge", "--ff-only", "--quiet", commit, check=False).returncode != 0:
                print(f"note: this checkout was not fast-forwarded to {commit[:12]}: git pull --ff-only.")
            return sha, ""
        problem = f"the push to {integration} was refused: {(pushed.stderr or pushed.stdout).strip()}"
    return sha, problem


def promote_granted(gates: dict[str, Any], release: str, integration: str, tag: str, head: str) -> tuple[list[str], int]:
    """Move the release branch to the checkpoint, check the public address, and on a failure put the previous version
    back. The report's lines and the exit code."""
    previous = fetched(release)
    problem = fast_forward(release, head)
    if problem:
        return [f"Not promoted: {problem}. The next checkpoint tries again."], EXIT["hold"]
    lines = [f"{release} is at {tag}: the builder's delegate grant is the approval."]
    live = str(gates.get("live_cmd") or "").strip()
    if not live:
        return lines + ["No live check is set: studio.py set profile.gates.live_cmd=<command>."], 0
    passed, note = run_commands([live])
    if passed:
        live_failures(0)
        return lines + [f"Live check: `{live}` passed."], 0
    failed = live_failures(live_failures() + 1)
    lines.append(f"Live check failed: {note}")
    sha, problem = restore(previous, head, release, integration, tag)
    if not sha:
        lines.append(f"The previous version was not put back: {problem}.")
    else:
        lines.append(f"{release} and {integration} hold the previous version again ({sha[:12]}). Bring the work back "
                     f"with `git revert {sha[:12]}` on a lane branch, fix it there and land it." if not problem else
                     f"{release} holds the previous version again ({sha[:12]}), but {integration} does not: {problem}. "
                     f"Merge {sha[:12]} into {integration} by pull request before the next promotion.")
        passed, note = run_commands([live])
        if passed:
            lines.append("The live check passes on the previous version.")
        else:
            failed = live_failures(failed + 1)
            lines.append(f"The live check fails on the previous version too: {note}")
    if failed >= LIVE_LIMIT:
        lines.append(f"The live check failed {failed} times in a row: nothing more is promoted until the builder runs studio.py delegate on.")
    return lines, EXIT["hold"]


# --- the lock, changed during a run (3.10.0) -----------------------------------------
# Only the builder edits lock.md, and a run of several days reads it once: a new line would go unseen. studio.py
# preflight stores the version the run starts with.
LOCK_FILE = ".product-studio/ideation/lock.md"
LOCK_READ = "lock-read.md"  # in the store: the version the last checkpoint report showed
LOCK_LINES = 20  # of each side
OLD_GRANT_SAID = "old-grant-said"  # in the store: the end of the grant with no scope that a checkpoint report named
CLEARED = "cleared.jsonl"  # in the store: each change a delegate grant cleared, until the release branch holds it
CLEARED_TITLE = "Landed by a delegate grant or as an addition at an event since the last promotion, nobody asked: {count}"


def lock_at(commit: str) -> str:
    """lock.md as this commit holds it, never the checkout; empty when it holds none."""
    shown = subprocess.run(["git", "--no-replace-objects", "cat-file", "blob", f"{commit}:{LOCK_FILE}"], capture_output=True)
    return shown.stdout.decode(errors="replace") if shown.returncode == 0 else ""


def lock_report(head: str, previous: str) -> list[str]:
    """What changed in lock.md since the version last read, or since the previous checkpoint: the store is a file any
    session can write, so it alone does not silence a change. Empty when neither differs."""
    def lines(text: str) -> list[str]:
        return [line.rstrip() for line in text.splitlines() if line.strip()]  # blank lines are no change

    try:
        read = (store() / LOCK_READ).read_text(errors="replace")
    except OSError:
        read = ""
    new = lines(lock_at(head))
    for old in (lines(text) for text in (read, lock_at(previous)) if text.strip()):
        changed = list(difflib.unified_diff(old, new, n=0, lineterm=""))[2:]
        if changed:
            report = [f"{LOCK_FILE} changed since it was last read:"]
            for mark, label in (("-", "old"), ("+", "new")):
                side = [line[1:] for line in changed if line.startswith(mark)]
                report += [f"  {label}: {line}" for line in side[:LOCK_LINES]]
                if len(side) > LOCK_LINES:
                    report.append(f"  {label}: {len(side) - LOCK_LINES} more line(s): git log -p -- {LOCK_FILE}")
            return report + ["Write a D- entry with the old and the new line, drop or rewrite the slices that no longer "
                             "fit, keep the rest and go on without asking."]
    return []


def lock_was_read(head: str) -> None:
    path = store() / LOCK_READ
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(lock_at(head))


def checkpoint(project: dict[str, Any]) -> int:
    project = trunk_project(project, "checkpoint")[0]
    profile = project["profile"]
    if not trunk(project):
        raise SystemExit("error: integration.mode is pr: each pull request is reviewed on its own, and land.py promote moves the release branch")
    release, integration = branches(project, on_origin=True)
    if git("rev-parse", "--abbrev-ref", "HEAD") != integration:
        raise SystemExit(f"error: a checkpoint reviews {integration}: switch to it first")
    git("fetch", "--quiet", "--tags", "origin", check=False)
    fetched(release)  # origin/<release> and origin/<integration> below are what origin holds
    head = git("rev-parse", "HEAD")
    remote = fetched(integration)
    if remote != head:
        raise SystemExit(f"error: this checkout is at {head[:12]} and origin/{integration} at {remote[:12]}. "
                         f"The checkpoint reviews what landed: git pull --ff-only, then run it again")
    dirty = [line[3:] for line in git("status", "--porcelain", "--untracked-files=no").splitlines() if line[3:] != FIX_SLICES]
    if dirty:
        raise SystemExit(f"error: tracked files have uncommitted changes, so the smoke test would not test {head[:12]}: "
                         f"{', '.join(dirty[:5])}. Land or restore them")
    untidy = unclean(head) if slow_gaps(head, slow_files(profile, head))[0] else ""
    if untidy:  # known now, not after a slow file ran for minutes
        raise SystemExit(f"error: the slow test files of {head[:12]} have not run, and their result needs a clean checkout: {untidy}. Remove or ignore them")
    number, _ = last_checkpoint()  # the next name follows every checkpoint tag, so it never collides with one
    reviewed, last = last_checkpoint(recorded=True)  # the range starts at the last tag a checkpoint made
    tag = f"{CHECKPOINT}{number + 1}"
    # Printed first, so it is read before any brief or question; stored as read only with the full report.
    changed = lock_report(head, last or f"origin/{release}")
    if changed:
        print("\n".join(changed))
    if last == head:
        at = run("git", "merge-base", "--is-ancestor", last, f"origin/{release}", check=False).returncode == 0
        if at or not merge_policy.promotes(origin_grant(integration)):
            print(f"Nothing landed since {CHECKPOINT}{reviewed}. " + (f"{release} is at it." if at else
                  f"{release} is not at it: the builder promotes it with scripts/studio/land.py promote."))
            items, unproved, _ = open_items(release)
            if not at and (items or unproved):
                print(f"Check first that this is fixed: {first_three([*filter(None, [unproved]), *items.values()])}.")
            return 0
        # The grant is live and the finished work never reached the release branch (a push that failed): try again.
        number, tag = reviewed - 1, f"{CHECKPOINT}{reviewed}"
    base = f"{CHECKPOINT}{reviewed}" if reviewed else f"origin/{release}"
    live = merge_policy.live_grant(project.get("state"), profile, dt.datetime.now(dt.timezone.utc))
    # A grant promotes with nobody reading the report, so everything a promotion would move is reviewed again: an
    # earlier checkpoint held for a finding is not passed over, and neither is work brought back after a restore, which
    # the release branch no longer holds though the last checkpoint is in its history.
    # Under a grant for the integration branch alone the builder reads and promotes, so each range starts at the last one:
    # the release branch may wait for days, and the whole of it would be read again at every checkpoint.
    if reviewed and merge_policy.promotes(live) and run("git", "diff", "--quiet", last, f"origin/{release}", check=False).returncode != 0:
        base = f"origin/{release}"
    # -z: a quoted name would match no UI path, so its lens would never be asked for.
    files = [path for path in git("diff", "--name-only", "--no-renames", "-z", f"{base}...{head}").split("\0") if path]
    commits = git("rev-list", "--count", f"{base}..{head}")
    lenses = merge_policy.required_lenses(profile, files, live)
    verdicts = verdicts_at(head)
    missing = [lens for lens in lenses if lens not in verdicts]
    if missing:
        print(f"Checkpoint {number + 1}: {commits} commit(s) and {len(files)} file(s) since {base}.")
        print(f"One batch review of the range {base}...{head[:12]} by these lenses: {', '.join(missing)}.")
        print(f"Brief each lens with the base {base} and the head commit {head}, and no pull request number. "
              "Each records its own verdict on this commit. Then run scripts/studio/land.py checkpoint again.")
        ask = open_items(release)[0]
        if ask:
            print("Earlier checkpoints left this open. Give each lens its own, and run a lens named here though it is not in the list "
                  "above: it reads the code at the head and names what is fixed "
                  "with verdict.py record ... --fixed <id>,<id>. What it does not name stays open.")
            print("\n".join(f"- lens {owner(item)}: {name} {item.split(': ', 1)[1].removeprefix(owner(item) + ': ')}" for name, item in ask.items()))
        return EXIT["wait"]
    added = record_fix_slices(tag, head, verdicts)
    gates = profile.get("gates", {})
    smoke = str(gates.get("smoke_cmd") or "").strip()
    failed = "the smoke test"
    smoked, smoke_note = run_commands([smoke])
    if smoked and every_suite(profile):  # what each landing left out; a failure stops the tag, so nothing promotes past it
        smoked, smoke_note = run_tests(head, every_suite(profile), reuse=False)  # a stored pass never stands for a release
        failed = "the full suite"
    if smoked:  # a stored pass counts here: these files run once per commit
        code, smoke_note = run_slow(head, slow_files(profile, head))
        if code == EXIT["wait"]:
            print(smoke_note)
            return code
        smoked, failed = not code, "the slow test files"
    proved = bool(smoked and origin_grant(integration))  # the proof ran, whatever it found
    proof = prove(profile, head, f"origin/{release}") if proved else {}
    added += record_fix_slices(tag, head, proof)
    lines = [f"Checkpoint {number + 1} at {head[:12]}: {commits} commit(s), {len(files)} file(s), reviewed by {', '.join(lenses)}."]
    lines.append(f"Fix slices: {len(added)} new in {FIX_SLICES}" + (": " + "; ".join(
        f"{item['id']} ({item['severity']}) {item['summary']}" for item in added) if added else "."))
    lines += [*review_lines(), *slow_lines()]
    if smoked and every_suite(profile):
        lines.append(f"Full suite: `{every_suite(profile)[0]}` passed.")
    lines.append(f"Smoke test: `{smoke}` passed." if smoke and smoked else f"Failed, {failed}: {smoke_note}" if not smoked else
                 "No smoke test is set: studio.py set profile.gates.smoke_cmd=<command> (the demo path, or the hero flow).")
    asks: list[str] = []
    code = 0
    trace(task=tag, verdicts={lens: str(item.get("verdict")) for lens, item in verdicts.items()},
          outcome="landed" if smoked else "failed", commit=head[:12])
    if not smoked:
        lines.append(f"Not tagged: {failed} failed. Fix it, land the fix, run the checkpoint again.")
        code = EXIT["hold"]
    else:
        if last != head:  # a promotion tried again keeps its tag
            git("tag", tag, head)
        record = store() / "checkpoints" / f"{tag}.json"  # promote trusts only a tag with this record
        record.parent.mkdir(parents=True, exist_ok=True)
        # The question names what the checkpoints before this one found, whatever range this one reviewed.
        items, unproved, fixed = open_items(release, tag)
        names = confirmed(items, verdicts, head, str(project.get("state")))
        fixed += [items.pop(name) for name in names]
        unproven = f"the {' and the '.join(proof)} check did not pass" if proof else ""
        if last == head and not proved and record.is_file():  # tried again, and the grant ended before the proof could run
            before = json.loads(record.read_text())
            proved, unproven = bool(before.get("proved")), str(before.get("unproven") or "")
        earlier = ([unproved] if unproved and not proved else []) + [*items.values()]  # the proof first: the list is cut at three
        kept = {"tag": tag, "commit": head, "open": severe_findings(verdicts), "proved": proved, "unproven": unproven, "fixed": names}
        record.write_text(json.dumps(kept) + "\n")
        run("git", "push", "--quiet", "origin", f"refs/tags/{tag}", check=False)
        grant = origin_grant(integration)
        # A grant for the integration branch alone leaves this to the builder, and so does one widened since this checkpoint
        # began: the range was the narrow one, and what an earlier checkpoint found was not reviewed again.
        granted = merge_policy.promotes(grant) and merge_policy.promotes(live)
        cleared = cleared_lines(release)
        listed = "\n     ".join([" " + CLEARED_TITLE.format(count=len(cleared)), *cleared]) if cleared else ""
        why = held_back(project, integration, tag, head, verdicts, smoke) if granted else ""
        since = (release, fetched(release)) if granted else (base, git("rev-parse", base))
        # A grant past its time counts here too: it may have run out while the lenses read.
        screen, fixable = screen_hold(project, *since, head, verdicts) if grant or profile.get("delegate") else ("", False)
        if screen:
            record.write_text(json.dumps({**kept, "open": [*kept["open"], screen]}) + "\n")
        if granted and not why and not screen and not unproven:
            promoted, code = promote_granted(gates, release, integration, tag, head)
            lines += [f"Tagged {tag}.", *promoted, *([listed.strip()] if listed else [])]
        else:
            lines.append(f"Tagged {tag}. {release} has not moved: it moves only with the builder (CV-7).")
            if granted and (why or screen or unproven):
                lines.append(f"Not promoted under the delegate grant: {why or screen or unproven}.")
            # What a fix slice answers waits for no person under a grant: it is the next work.
            if granted and fixable and not why:
                lines.append("The run goes on: the taste findings are fix slices, and the next checkpoint looks again.")
            elif granted and unproven and not why and not screen:
                lines.append("The run goes on: these are fix slices, and the next checkpoint looks again.")
            else:
                asks.append(promotion_question(tag, release, verdicts, smoke, "; ".join(filter(None, [screen, unproven])), earlier, still_waiting(head), fixed) + listed)
                if grant and not granted:
                    lines.append("The run goes on: only the builder promotes, and the question below stops nothing.")
    named = store() / OLD_GRANT_SAID
    old = merge_policy.old_grant(live, str(project.get("state")), release) if live else ""
    if old and not (named.is_file() and named.read_text() == live["until"]):
        lines.append(old)
    waiting = gh_json("pr", "list", "--label", merge_policy.NEEDS_HUMAN, "--state", "open", "--json", "number,title,url") or []
    asks += [f"Land #{item['number']} {item['title']}? " + ("A spine change: your ruling. " if stacked(item["number"]).get("class") == "spine" else "")
             + f"It waits for you: {item['url']}" for item in sorted(waiting, key=lambda entry: entry["number"])]
    lines.append(f"Questions: {min(len(asks), MAX_QUESTIONS) or 'none'}")
    lines += [f"  {index}. {text}" for index, text in enumerate(asks[:MAX_QUESTIONS], 1)]
    if len(asks) > MAX_QUESTIONS:
        lines.append(f"  {len(asks) - MAX_QUESTIONS} more: scripts/studio/land.py summary")
    spine = [index for index, text in enumerate(asks[:MAX_QUESTIONS], 1) if "A spine change" in text]
    lines += learning(spine[0] if spine else None)
    print("\n".join(lines))
    if old:
        named.write_text(live["until"])
    lock_was_read(head)
    return code


def from_base(argv: list[str], pr: str) -> int | None:
    """D-005 (Q-016): run the base branch's scripts/studio, which the pull request cannot edit, on the same arguments.

    None when this run is that copy: the marker names this file's folder, a temporary one outside the repository,
    so a marker set by hand never lets the checkout's copy decide.
    """
    here, top = Path(__file__).resolve().parent, root()
    if os.environ.get(BASE_COPY) == str(here) and top != here and top not in here.parents:
        return None
    info = gh_json("pr", "view", pr, "--json", "number,baseRefName")
    base = info["baseRefName"]
    tip = fetched(base)  # the copy that decides must be origin's, not what a tracking ref was set to
    names = [name for name in run("git", "ls-tree", "-r", "-z", "--name-only", tip, "--", "scripts/studio",
                                  check=False).stdout.split("\0") if name]
    if "scripts/studio/land.py" not in names:
        print(json.dumps({"pr": info.get("number"), "decision": "hold", "reasons": [
            f"origin/{base} has no scripts/studio/land.py to decide with: the first setup lands by a person"]}, indent=2))
        return EXIT["hold"]
    with tempfile.TemporaryDirectory(prefix="studio-base-") as folder:  # removed on success and on failure
        copy = Path(folder).resolve()
        if top == copy or top in copy.parents:
            raise SystemExit(f"error: the temporary folder {copy} is inside the repository; set TMPDIR outside it")
        for name in names:
            target = copy / Path(name).relative_to("scripts/studio")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.run(["git", "show", f"{tip}:{name}"], capture_output=True, check=True).stdout)
        return subprocess.run([sys.executable, str(copy / "land.py"), *argv], env={**os.environ, BASE_COPY: str(copy)}).returncode


PROTECTION_STEPS = (
    "Ask the builder to do this; an agent cannot and must not:\n"
    "  1. GitHub > the repository > Settings > Branches ({page}) > edit the rule for {branches} > check \"Do not allow "
    "bypassing the above settings\" > Save.\n"
    "  2. Give the agent a fine-grained personal access token for this repository only, with no Administration permission: "
    "Settings > Developer settings > Personal access tokens > Fine-grained tokens; Contents and Pull requests read and "
    "write, Metadata read. Then run: gh auth login --with-token. Administration set to Read-only also keeps the agent "
    "from changing the rules, and lets this check read step 1; no read call can tell Read-only from Read and write, so "
    "only the token's page shows which it is.\n"
    "Check again with: python3 scripts/studio/land.py protection")
NO_TOKEN_ACCESS = "Resource not accessible by personal access token"


def gh_get(path: str, head: bool = False) -> subprocess.CompletedProcess[str] | None:
    """A read-only call to the GitHub API, with the response headers first when head; None when gh is not installed or
    does not answer in 15 seconds."""
    try:
        return subprocess.run(["gh", "api", "--method", "GET", *(["-i"] if head else []), path], capture_output=True,
                              text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None


def gh_read(path: str, head: bool = False) -> tuple[Any, str, dict[str, str]]:
    """(the parsed answer or None, what gh said, the response headers by lower-case name; empty unless head)."""
    done = gh_get(path, head)
    if done is None:
        return None, "gh is not installed or did not answer", {}
    body, headers = done.stdout, {}
    if head and done.stdout.startswith("HTTP/"):
        top, body = (re.split(r"\r?\n\r?\n", done.stdout, maxsplit=1) + [""])[:2]
        for line in top.splitlines()[1:]:
            name, colon, value = line.partition(":")
            if colon:
                headers[name.strip().lower()] = value.strip()
    said = " ".join((body + " " + done.stderr).split())
    try:
        return (json.loads(body) if done.returncode == 0 else None), said, headers
    except ValueError:
        return None, said, headers


def token_power(repo: dict[str, Any], headers: dict[str, str]) -> tuple[str, bool]:
    """D-035: (what the token is, whether it can change the branch rules), from the token, not from permissions.admin,
    which is the account's role. A classic token sends X-OAuth-Scopes; with repo (public_repo on a public repository)
    or an admin: scope, on a repository the account administers, it has full Administration. A fine-grained token sends
    no X-OAuth-Scopes; what it may do is learned from what it can read (protection_gaps)."""
    if "x-oauth-scopes" not in headers:
        return "fine-grained", False
    scopes = [scope.strip() for scope in headers["x-oauth-scopes"].split(",") if scope.strip()]
    admin = (repo.get("permissions") or {}).get("admin") is True
    wide = "repo" in scopes or ("public_repo" in scopes and repo.get("private") is False) or any(
        scope.startswith("admin:") for scope in scopes)
    return f"classic ({', '.join(scopes) or 'no scopes'})", admin and wide


def protection_gaps(project: dict[str, Any]) -> dict[str, Any] | str:
    """D-033, D-035: what is missing (gaps), what could not be read (unread), the settings found on (on), what the token
    is (token, empty when it is a gap), the branches read (names) and the settings page (page); or why it could not
    check. GET calls only. branches/<b>/protection/enforce_admins needs the Administration permission: a token that
    reads it has Administration, read-only or read and write, and no read call tells those two apart; a token refused
    it cannot read the bypass setting at all, and the builder looks at the page. The branch's
    required_status_checks.enforcement_level is not read for it (D-035)."""
    repo, said, headers = gh_read("repos/{owner}/{repo}", head=True)
    if not isinstance(repo, dict):
        return one_line(said or "gh gave no answer", 160)
    full = str(repo.get("full_name") or "")
    page = f"https://github.com/{full}/settings/branches" if full else "the repository's Settings > Branches"
    kind, power = token_power(repo, headers)
    merge = project.get("profile", {}).get("merge") or {}
    default = str(repo.get("default_branch") or "main")
    names = list(dict.fromkeys((str(merge.get("integration_branch") or "dev"), str(merge.get("release_branch") or default), default)))
    gaps: list[str] = []
    unread: list[str] = []
    on: list[str] = []
    token, readable, refused = "", False, False
    for name in names:
        admins, said, _ = gh_read(f"repos/{{owner}}/{{repo}}/branches/{name}/protection/enforce_admins")
        if isinstance(admins, dict):
            readable = True
            if admins.get("enabled") is True:
                on.append(f"\"Do not allow bypassing the above settings\" is on for {name}")
            else:
                gaps.append(f"\"Do not allow bypassing the above settings\" is off for {name}: an admin, or an agent with the admin's token, can merge past it")
            continue
        if "Branch not protected" in said:
            readable = True
            gaps.append(f"{name} has no branch protection rule")
            continue
        if not ("Branch not found" in said or any(words in said for words in (NO_TOKEN_ACCESS, "Resource not accessible", "HTTP 403"))):
            return one_line(f"branch {name} protection: {said or 'no answer'}", 160)
        refused = refused or NO_TOKEN_ACCESS in said
        branch, said, _ = gh_read(f"repos/{{owner}}/{{repo}}/branches/{name}")
        if not isinstance(branch, dict):
            if "Branch not found" in said:
                gaps.append(f"{name} does not exist on GitHub")
                continue
            return one_line(f"the branch {name}: {said or 'no answer'}", 160)
        if not branch.get("protected"):
            gaps.append(f"{name} has no branch protection rule")
            continue
        unread.append(f"whether admins may bypass the rule for {name}: the token gh uses cannot read that setting. Look at "
                      f"{page}: the rule for {name} must have \"Do not allow bypassing the above settings\" checked")
    if power:
        gaps.append(f"the token gh uses is a classic token, {kind}, and your account is an admin of this repository, so the "
                    "token can change the branch rules: an agent using it can turn them off. Use a fine-grained token (step 2)")
    elif kind == "fine-grained" and readable:
        token = ("the token gh uses is a fine-grained token that can read the branch rules, so it has the Administration "
                 "permission, Read-only or Read and write. No read call can tell those two apart, so this check cannot "
                 "prove it cannot change the rules: the token's page (Settings > Developer settings > Personal access "
                 "tokens > Fine-grained tokens) must say Administration: Read-only")
    elif kind == "fine-grained" and refused:
        token = "the token gh uses is a fine-grained token with no Administration permission: GitHub refused it the branch rules"
    elif kind == "fine-grained":
        token = "the token gh uses is a fine-grained token that could not read the branch rules"
    else:
        token = f"the token gh uses is a classic token, {kind}, that cannot change the branch rules"
    return {"gaps": gaps, "unread": unread, "on": on, "token": token, "names": names, "page": page}


def protection(project: dict[str, Any], out: Any = sys.stdout) -> int:
    """`land.py protection`: OK, or what is missing with the steps for the builder, or what it could not read. Changes
    nothing. Exit 0 OK, 1 something is missing, 2 gh failed or a setting could not be read (D-033, D-035)."""
    found = protection_gaps(project)
    if isinstance(found, str):
        print(f"protection: could not check ({found}). Nothing was changed. Run python3 scripts/studio/land.py protection when gh works.", file=out)
        return 2
    gaps, unread, names = found["gaps"], found["unread"], found["names"]
    tail = found["on"] + [found["token"]] if found["token"] else found["on"]
    if not gaps and not unread:
        print(f"protection: OK. Admins cannot bypass the rules on {' and '.join(names)}.", file=out)
        print(f"- {found['token']}", file=out)
        return 0
    print("protection: NOT OK" if gaps else "protection: could not check all of it. Nothing was changed.", file=out)
    for line in gaps + [f"could not read {line}" for line in unread] + tail:
        print(f"- {line}", file=out)
    if gaps:
        print(PROTECTION_STEPS.format(branches=", then for ".join(names), page=found["page"]), file=out)
    return 1 if gaps else 2


def protection_note(project: dict[str, Any]) -> None:
    """D-033: `auto` checks once before it decides and tells the builder on stderr. It never changes the decision and
    never fails the run: a check it could not make is said and skipped."""
    try:
        quiet = io.StringIO()
        if protection(project, quiet):
            print(quiet.getvalue().rstrip(), file=sys.stderr)
    except Exception as error:  # noqa: BLE001 - a report never stops a merge decision
        print(f"protection: could not check ({type(error).__name__}). Nothing was changed.", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("auto", "approved", "status", "lenses", "summary", "inbox", "labels", "ready-for-human", "promote", "release", "commit", "land", "checkpoint", "protection", "verify", "suites"))
    parser.add_argument("--show", action="store_true", help="verify: print the stored results of this commit, run nothing")
    parser.add_argument("--all", action="store_true", help="verify: every slow test file (an area's slow entry) that has no result on this commit")
    parser.add_argument("--stage", type=int, help="release: the stage the release is at")
    parser.add_argument("--crash-free", type=float, help="release: crash-free sessions at this stage, in percent")
    parser.add_argument("--apply", action="store_true", help="labels: create the labels instead of printing the commands")
    parser.add_argument("--issue", action="store_true", help="ready-for-human: the number is an issue, not a pull request")
    parser.add_argument("-m", "--message", default="", help="commit: the commit message")
    parser.add_argument("prs", nargs="*", help="pull request numbers; for commit, the paths after --; for land, the branch")
    # Split at the first "--" ourselves: argparse before 3.12 rejects it after a nargs="*" positional.
    argv = sys.argv[1:]
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    args.prs = args.prs + tail
    os.environ.update(SHARD="1", SHARDS="1")  # an area's command may name them for CI; here it runs whole
    os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"  # a refs/replace entry would show other content under origin's commit id
    if args.command in ("auto", "approved", "status", "lenses") and args.prs:
        code = from_base(sys.argv[1:], args.prs[0])  # approved: the bottom pull request's base decides for all
        if code is not None:
            return code
    project = load_project()
    if args.command == "summary":
        return summary(project)
    if args.command == "inbox":
        return inbox()
    if args.command == "labels":
        return labels(args.apply)
    if args.command == "ready-for-human":
        if len(args.prs) != 1:
            parser.error("ready-for-human needs one number")
        return ready_for_human(args.prs[0], "issue" if args.issue else "pr")
    if args.command == "promote":
        return promote(project)
    if args.command == "release":
        return release(project, args.stage, args.crash_free)
    if args.command in ("commit", "land", "checkpoint"):
        with landing_lock():
            if args.command == "commit":
                return commit(project, args.message, args.prs)
            return land(project, args.prs) if args.command == "land" else checkpoint(project)
    if args.command == "protection":
        return protection(project)
    if args.command == "suites":
        return ci_suites(project["profile"], args.prs, str(project.get("state")))
    if args.command == "verify":
        return verify(project, args.show, args.prs, args.all)
    if not args.prs or (args.command != "approved" and len(args.prs) != 1):
        parser.error(f"{args.command} needs a pull request number")
    if args.command == "lenses":
        return lenses(args.prs[0], project)
    if args.command == "auto":
        protection_note(project)  # D-033: once, before deciding; it only reports
    code = 0
    for pr in args.prs:
        code = act(pr, project, approved=args.command == "approved", dry_run=args.command == "status")
        if code:
            break
    return code


if __name__ == "__main__":
    raise SystemExit(main())
