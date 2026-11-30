#!/usr/bin/env python3
"""Record a review lens verdict for one exact commit.

A verdict lives outside the working tree, under the repository's git directory,
keyed by the commit it was earned on. A new commit has no verdicts: the lenses run
again. The lens that did the review records its own verdict; nobody records one for
a commit they did not review.

  verdict.py record --lens tests --verdict pass --confidence high [--findings findings.json]
  verdict.py verify --lens correctness --finding 0 --result confirmed|refuted --reason "..."
  verdict.py show [--sha <sha>]
  verdict.py round --pr 12        # counts fixer rounds; exits 1 when the limit is used up
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

LENSES = ("correctness", "tests", "security", "scope", "taste", "demo-impact", "validation-impact")
SEVERITIES = ("low", "medium", "high", "critical")
RESULTS = ("confirmed", "refuted")


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"error: git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def store() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("record")
    p.add_argument("--lens", required=True, choices=LENSES)
    p.add_argument("--verdict", required=True, choices=("pass", "fail"))
    p.add_argument("--confidence", required=True, choices=("high", "medium", "low"))
    p.add_argument("--findings", help="a JSON file holding a list of findings, or - for stdin")
    p = sub.add_parser("verify", help="the verifier's result for one finding of a lens, on this commit")
    p.add_argument("--lens", required=True, choices=LENSES)
    p.add_argument("--finding", required=True, type=int, help="the position of the finding in that lens's list, from 0")
    p.add_argument("--result", required=True, choices=RESULTS)
    p.add_argument("--reason", required=True)
    p = sub.add_parser("show")
    p.add_argument("--sha")
    p = sub.add_parser("round")
    p.add_argument("--pr", required=True)
    p.add_argument("--limit", type=int)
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
        sha = git("rev-parse", "HEAD")
        target = store() / "verdicts" / sha / f"{args.lens}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "lens": args.lens, "sha": sha, "verdict": args.verdict, "confidence": args.confidence,
            "findings": findings, "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        }, indent=2) + "\n")
        print(f"{args.lens}: {args.verdict} ({args.confidence}) on {sha[:12]}")
        return 0
    if args.command == "verify":
        sha = git("rev-parse", "HEAD")
        recorded = store() / "verdicts" / sha / f"{args.lens}.json"
        if not recorded.is_file():
            raise SystemExit(f"error: no {args.lens} verdict on {sha[:12]}: nothing to verify")
        count = len(json.loads(recorded.read_text()).get("findings", []))
        if not 0 <= args.finding < count:
            raise SystemExit(f"error: the {args.lens} verdict on {sha[:12]} has {count} finding(s), numbered from 0")
        target = store() / "verifications" / sha / f"{args.lens}-{args.finding}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "lens": args.lens, "finding": args.finding, "sha": sha, "result": args.result, "reason": args.reason,
            "at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        }, indent=2) + "\n")
        print(f"{args.lens} finding {args.finding}: {args.result} on {sha[:12]}")
        return 0
    if args.command == "show":
        sha = args.sha or git("rev-parse", "HEAD")
        folder = store() / "verdicts" / sha
        found = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
        print(json.dumps(found, indent=2))
        return 0
    limit = args.limit
    if limit is None:
        try:
            project = json.loads(Path(git("rev-parse", "--show-toplevel"), ".product-studio/project.json").read_text())
            limit = int(project["profile"]["review"]["fixer_rounds"])
        except (OSError, KeyError, ValueError, json.JSONDecodeError):
            limit = 2
    counter = store() / "rounds" / f"{args.pr}.json"
    used = json.loads(counter.read_text())["used"] if counter.is_file() else 0
    if used >= limit:
        print(f"fixer rounds used up ({used} of {limit}): stop fixing, let land.py stack or hold it")
        return 1
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(json.dumps({"used": used + 1}) + "\n")
    print(f"fixer round {used + 1} of {limit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
