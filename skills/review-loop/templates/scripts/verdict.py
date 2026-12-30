#!/usr/bin/env python3
"""Record a review lens verdict for one exact commit.

A verdict lives outside the working tree, under the repository's git directory,
keyed by the commit it was earned on. A new commit has no verdicts: the lenses run
again. The lens that did the review records its own verdict; nobody records one for
a commit they did not review.

  verdict.py record --lens tests --verdict pass --confidence high [--findings - < the JSON list] [--fixed checkpoint-1.2]
  verdict.py record --lens tests --second 1 --verdict fail --confidence high   # another lens agent followed the steps of
                                  # finding 1 of the tests lens and saw it; pass: it did not
  verdict.py show [--sha <sha>]
  verdict.py round --pr 12        # counts fixer rounds, one per head commit; exits 1 when the limit is used up
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

LENSES = ("correctness", "tests", "security", "scope", "taste", "demo-impact")
SEVERITIES = ("low", "medium", "high", "critical")


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"error: git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def store() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio"


def pr_number(text: str) -> int:
    """7, #7 and 07 are one pull request, so one counter: another spelling never starts the rounds again (D-075)."""
    if not re.fullmatch(r"#?[0-9]+", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a pull request number")
    return int(text.lstrip("#"))


def project_limit() -> int:
    """profile.review.fixer_rounds as merge_policy.round_limit reads it: at most 3, and 2 when the file or the value cannot be
    read. Written out here, so an install that keeps a project's edited merge_policy.py does not break this script."""
    try:
        project = json.loads(Path(git("rev-parse", "--show-toplevel"), ".product-studio/project.json").read_text())
        value = project["profile"]["review"]["fixer_rounds"]
    except (OSError, KeyError, ValueError, TypeError):
        return 2
    return min(value, 3) if type(value) is int and value >= 0 else 2


def pull_head(number: int) -> str:
    """The head commit of the pull request: the session and the fixer ask from different checkouts. HEAD when gh cannot say."""
    try:
        done = subprocess.run(["gh", "pr", "view", str(number), "--json", "headRefOid"], capture_output=True, text=True)
        return json.loads(done.stdout)["headRefOid"]
    except (OSError, ValueError, KeyError, TypeError):
        return git("rev-parse", "HEAD")


def draft(number: int) -> None:
    """A fix round is a draft (D-096): CI runs the fast loop alone, and land.py takes the pull request out of draft after the
    last round, when each touched area's suite runs. Only where the project's workflow knows drafts, and never the person's own."""
    workflow = Path(git("rev-parse", "--show-toplevel")) / ".github/workflows/studio-gate.yml"
    if not workflow.is_file() or "ready_for_review" not in workflow.read_text():
        return
    gh = lambda *args: subprocess.run(["gh", "pr", *args], capture_output=True, text=True)  # noqa: E731
    try:
        seen = gh("view", str(number), "--json", "isDraft", "--jq", ".isDraft")
        if seen.returncode != 0 or seen.stdout.strip() != "false":
            return
        done = gh("ready", str(number), "--undo")
    except OSError:
        return
    if done.returncode != 0:  # a private repository on a free plan has no drafts
        print("note: GitHub did not make it a draft, so the area suites run on every push of this round")
        return
    mark = store() / "drafted" / f"{number}.json"
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps({"pr": number}) + "\n")
    print(f"#{number} is a draft while its findings are fixed: CI runs the fast loop only. land.py auto takes it out again")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("record")
    p.add_argument("--lens", required=True, choices=LENSES)
    p.add_argument("--verdict", required=True, choices=("pass", "fail"))
    p.add_argument("--confidence", required=True, choices=("high", "medium", "low"))
    p.add_argument("--findings", help="a JSON file holding a list of findings, or - for stdin")
    p.add_argument("--fixed", default="", help="comma-separated: findings of earlier checkpoints that you checked in the code at "
                   "this commit and that are fixed, by the ids land.py checkpoint printed for your lens")
    p.add_argument("--second", type=int, metavar="N", help="after round 1: answer finding N of this lens as its second reader. "
                   "fail: you followed its steps and saw it; pass: you did not")
    p = sub.add_parser("show")
    p.add_argument("--sha")
    p = sub.add_parser("round")
    p.add_argument("--pr", required=True, type=pr_number)
    p.add_argument("--limit", type=int, help="stop after fewer rounds than the project's limit (profile.review.fixer_rounds: "
                   "2 by default, at most 3); it only lowers that limit and never raises it")
    args = parser.parse_args()

    if args.command == "record":
        findings = []
        if args.findings:
            raw = sys.stdin.read() if args.findings == "-" else Path(args.findings).read_text()
            findings = json.loads(raw)
            if not isinstance(findings, list):
                raise SystemExit("error: findings must be a JSON list")
            for item in findings:
                if not isinstance(item, dict) or item.get("severity") not in SEVERITIES or not item.get("summary"):
                    raise SystemExit(f"error: each finding needs a severity ({', '.join(SEVERITIES)}) and a summary")
        blocking = [item for item in findings if item["severity"] in ("medium", "high", "critical")]
        if args.verdict == "pass" and blocking:
            raise SystemExit("error: a pass cannot carry a finding of medium severity or higher")
        fixed = [item.strip() for item in args.fixed.split(",") if item.strip()]
        if not all(re.fullmatch(r"checkpoint-[1-9][0-9]*\.[1-9][0-9]*", item) for item in fixed):
            raise SystemExit("error: --fixed takes ids as land.py checkpoint prints them, such as checkpoint-1.2")
        sha = git("rev-parse", "HEAD")
        target = store() / "verdicts" / sha / f"{args.lens}.json"
        if args.second is not None:
            listed = json.loads(target.read_text())["findings"] if target.is_file() else []
            if not 1 <= args.second <= len(listed):
                raise SystemExit(f"error: the {args.lens} lens has no finding {args.second} on {sha[:12]}")
            seen = target.parent / "second" / target.name
            answers = json.loads(seen.read_text()) if seen.is_file() else {}
            seen.parent.mkdir(parents=True, exist_ok=True)
            seen.write_text(json.dumps({**answers, listed[args.second - 1]["summary"]: args.verdict}, indent=2) + "\n")
            print(f"second reader, {args.lens} finding {args.second}: {'seen' if args.verdict == 'fail' else 'not seen'} on {sha[:12]}")
            return 0
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "lens": args.lens, "sha": sha, "verdict": args.verdict, "confidence": args.confidence,
            "findings": findings, "fixed": fixed, "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        }, indent=2) + "\n")
        print(f"{args.lens}: {args.verdict} ({args.confidence}) on {sha[:12]}")
        return 0
    if args.command == "show":
        sha = args.sha or git("rev-parse", "HEAD")
        folder = store() / "verdicts" / sha
        found = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
        print(json.dumps(found, indent=2))
        return 0
    limit = project_limit()
    if args.limit is not None:  # the session whose rounds are counted runs this, so it may only lower the limit (D-075)
        limit = min(limit, args.limit)
    counter = store() / "rounds" / f"{args.pr}.json"
    kept = json.loads(counter.read_text()) if counter.is_file() else {}
    used, heads, head = kept.get("used", 0), kept.get("heads", []), pull_head(args.pr)
    if used and heads and heads[-1] == head:  # the session and the fixer both ask: one round, counted once (D-105)
        print(f"fixer round {used} of {limit}")
        draft(args.pr)
        return 0
    if used >= limit:
        print(f"fixer rounds used up ({used} of {limit}): stop fixing, let land.py stack or hold it")
        return 1
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(json.dumps({"used": used + 1, "heads": [*heads, head]}) + "\n")
    print(f"fixer round {used + 1} of {limit}")
    draft(args.pr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
