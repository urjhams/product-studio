#!/usr/bin/env python3
"""Run this bundle's evals. A model-backed run costs usage: each one prints its ceiling first.

  run.py units                                  unit tests, the bundle validator, the official plugin validator
  run.py policy                                 the two merge decisions the replay names, from fixtures, no model call
  run.py replay event|prototype                 trunk mode: 20 leaf slices in a scratch repository, no model call (replay.py);
                                                event then runs them under a delegate grant
  run.py replay production                      pull requests: leaf lands, spine stacks or asks, taste lands with before/after
  run.py triggers [--skill NAME] [--runs N]     78 trigger cases: 8 that should and 8 that should not per skill, but graduate 0 and 8, product-studio 16 and 6
  run.py flow NAME [--runs N] [--keep-temp]     setup, ideation-max, ideation-pro, team-forge-max, team-forge-pro
  run.py loop [...]                             one full loop in a scratch project (see loop/run_loop.py)
  run.py lenses [--check] [...]                 planted bugs: what each review lens catches (see lenses.py; --check is free)
  run.py summary NAME                           print the result of an earlier run again

Trigger cases and flows go through the official `claude plugin eval` command, which runs each case in an
isolated session with only this plugin loaded. Results are written to evals/results/<name>/.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import isolated  # noqa: E402
RESULTS = HERE / "results"
SKILLS = ("product-studio", "ideation-lab", "team-forge", "review-loop", "graduate")
WRITE = ["Bash", "Write", "Edit"]
# name: (cost ceiling in USD at list price, tools granted beyond the read-only set, runs the case's fixture script)
FLOWS = {
    "setup": (3, WRITE, False),
    "ideation-max": (40, WRITE, True),
    "ideation-pro": (25, WRITE, True),
    "team-forge-max": (12, WRITE, True),
    "team-forge-pro": (12, WRITE, True),
}


def plugin_eval(name: str, *, tag: str = "", case: str = "", runs: int = 1, ceiling: float, tools: list[str] | None = None,
                scaffold: bool = False, keep: bool = False, model: str = "sonnet", jobs: int = 1) -> int:
    out = RESULTS / name
    out.mkdir(parents=True, exist_ok=True)
    command = ["claude", "plugin", "eval", str(ROOT), "--runs", str(runs), "--ablation", "none", "--model", model,
               "--no-publish", "--trust-plugin", "--max-cost-usd", str(ceiling), "--concurrency", str(jobs), "--output-dir", str(out)]
    if case:
        command += ["--case", case]
    if scaffold:
        command.append("--scaffold")
    if keep:
        command.append("--keep-temp")
    if tag:
        command += ["--tag", tag]
    if tools:
        command += ["--allow-tools", *tools]
    isolated.signed_in()
    print(f"ceiling: {ceiling} USD at list price, config {isolated.CONFIG}\n$ {' '.join(command)}", flush=True)
    code = subprocess.run(command, cwd=ROOT, env=isolated.env()).returncode  # never the builder's configuration (D-061)
    found = summary(name)  # a run that wrote no result must not end in 0
    return code or found


def summary(name: str) -> int:
    path = RESULTS / name / "aggregate-result.json"
    if not path.is_file():
        print(f"no result at {path}")
        return 1
    doc = json.loads(path.read_text())
    cases = doc.get("cases", [])
    groups: dict[str, list[float]] = {}
    failed = []
    for case in cases:
        score = case.get("aggregates", {}).get("score", 0)
        label = case["name"]
        for skill in SKILLS:
            for kind in ("yes", "no"):
                if label.startswith(f"{skill}-{kind}-"):
                    label = f"{skill}: should {'trigger' if kind == 'yes' else 'not trigger'}"
        groups.setdefault(label, []).append(score)
        if score < 1:
            runs = case.get("arms", {}).get("with", [])
            misses = sorted({g.get("name", "?") for run in runs for g in run.get("graders", []) if not g.get("passed", True)})
            errors = sorted({str(run.get("error")) for run in runs if run.get("error")})
            failed.append(f"  {case['name']}: score {score:.2f}" + (f", failed: {', '.join(misses)}" if misses else "")
                          + (f", error: {'; '.join(errors)[:160]}" if errors else ""))
    print(f"\n{name}: {sum(1 for c in cases if c.get('aggregates', {}).get('score', 0) >= 1)} of {len(cases)} case(s) at full score"
          + (f", partial ({doc.get('partialReason')})" if doc.get("partial") else "")
          + f", cost {doc.get('costUsd', 0):.2f} USD at list price, {doc.get('durationSeconds', 0):.0f} s, Claude Code {doc.get('claudeVersion', '?')}")
    for label, scores in sorted(groups.items()):
        print(f"  {label}: {sum(1 for s in scores if s >= 1)}/{len(scores)}")
    if failed:
        print("below full score:\n" + "\n".join(failed))
    return 0


def policy() -> int:
    """The two decisions the Big Berlin Hack replay names, decided from fixed facts."""
    sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
    sys.path.insert(0, str(ROOT / "skills/review-loop/templates/scripts"))
    import merge_policy
    import studio
    sha = "a" * 40
    verdict = lambda lens, result="pass", findings=(): {"lens": lens, "sha": sha, "verdict": result, "confidence": "high", "findings": list(findings)}
    clean = [verdict(lens) for lens in ("correctness", "tests", "security", "scope", "demo-impact")]
    base = {"pr": 1, "head": sha, "draft": False, "labels": [], "additions": 40, "deletions": 5, "checks": "green",
            "base_kind": "integration", "gates_intact": True}
    cases = [
        ("a pull request that touches CI configuration", {**base, "files": [".github/workflows/ci.yml"], "verdicts": clean}, "sensitive paths"),
        ("a UI pull request that fails the taste lens", {**base, "files": ["App/Views/RouteCardView.swift"], "verdicts": clean + [
            verdict("taste", "fail", [{"severity": "medium", "summary": "the fork view loses spatial continuity with the route card"}])]}, "taste"),
    ]
    profile = studio.compile_profile("event")
    code = 0
    for name, facts, word in cases:
        result = merge_policy.decide(facts, profile)
        ok = result["decision"] == "stack" and word in " ".join(result["reasons"])
        code |= 0 if ok else 1
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {result['decision']} ({'; '.join(result['reasons'])})")
    return code


def units() -> int:
    code = 0
    for command in ([sys.executable, "-m", "unittest", "discover", "-s", "tests"], [sys.executable, "scripts/validate_bundle.py", "--report", "--budget"],
                    ["claude", "plugin", "validate", ".", "--strict"]):
        print(f"$ {' '.join(command)}", flush=True)
        code |= subprocess.run(command, cwd=ROOT).returncode
    return code


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["loop"]:
        # Its options belong to loop/run_loop.py: hand them over as written.
        return subprocess.run([sys.executable, str(HERE / "loop/run_loop.py"), *argv[1:]]).returncode
    if argv[:1] == ["lenses"]:
        return subprocess.run([sys.executable, str(HERE / "lenses.py"), *argv[1:]]).returncode
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("units")
    sub.add_parser("policy")
    p = sub.add_parser("replay")
    p.add_argument("state", choices=("event", "prototype", "production"))
    p = sub.add_parser("triggers")
    p.add_argument("--skill", choices=SKILLS)
    p.add_argument("--case", default="", help="a glob over case names, such as 'review-loop-yes-*'")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--model", default="sonnet")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--ceiling", type=float, default=20)
    p = sub.add_parser("flow")
    p.add_argument("name", choices=sorted(FLOWS))
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--model", default="sonnet")
    p.add_argument("--keep-temp", action="store_true")
    p = sub.add_parser("summary")
    p.add_argument("name")
    args = parser.parse_args(argv)
    if args.command == "units":
        return units()
    if args.command == "policy":
        return policy()
    if args.command == "replay":
        sys.path.insert(0, str(HERE))
        import replay
        return replay.replay(args.state)
    if args.command == "triggers":
        name = f"triggers-{args.skill}" if args.skill else "triggers"
        if args.case:
            name = "triggers-" + args.case.replace("*", "all")
        return plugin_eval(name, tag=args.skill or "trigger", case=args.case, runs=args.runs, ceiling=args.ceiling,
                           model=args.model, jobs=args.jobs)
    if args.command == "flow":
        ceiling, tools, scaffold = FLOWS[args.name]
        return plugin_eval(args.name, case=args.name, runs=args.runs, ceiling=ceiling, tools=tools, scaffold=scaffold,
                           keep=args.keep_temp, model=args.model)
    return summary(args.name)


if __name__ == "__main__":
    raise SystemExit(main())
