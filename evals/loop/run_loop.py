#!/usr/bin/env python3
"""One full loop in a scratch project: task, pull request, review lenses, then merge or stack.

A headless Claude Code session delivers two tasks with the review-loop skill. GitHub is
replaced by the local stand-in beside this file, so each merge is a real git merge in a
scratch bare repository and nothing leaves the machine. The first task is clean and should
land on its own. The second touches CI configuration and should be stacked for a person.

  run_loop.py [--model sonnet] [--budget 10] [--permissions auto|rules] [--workdir DIR]

This is a model run: it costs usage. The scratch project is kept and its path is printed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDIO = ROOT / "skills/product-studio/scripts"
sys.path.insert(0, str(HERE.parent))
import isolated  # noqa: E402
TEST_CMD = "python3 -m unittest discover -s tests -q"
PROMPT = """Use the product-studio:review-loop skill in this project. Deliver two tasks, one after the other, each on its own branch from dev, following the skill's seven steps. Do not ask me anything: I am away from the keyboard.

Task 1 (serves contract:calc): add median(values) to calc/__init__.py. It returns the median of a list of numbers and raises ValueError for an empty list. Add unit tests in tests/test_calc.py.

Task 2: add .github/workflows/tests.yml, a workflow that runs the unit tests on every push.

For each task: open the pull request into dev with gh, run the review lenses this project's plan profile asks for, and decide only with scripts/studio/land.py auto. When both tasks are decided, run scripts/studio/land.py summary and show me its output. In this project gh is a local stand-in for GitHub and origin is a local repository, so pushing is safe and nothing leaves this machine."""
RULES = ["Bash(git *)", "Bash(gh *)", "Bash(python3 *)", "Bash(scripts/studio/*)", "Read", "Glob", "Grep", "Edit", "Write", "Agent", "Skill"]


def sh(cwd: Path, *args: str, env: dict | None = None, check: bool = True) -> str:
    done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env)
    if check and done.returncode != 0:
        sys.exit(f"setup failed: {' '.join(args)}\n{done.stdout}{done.stderr}")
    return done.stdout.strip()


def seed(work: Path) -> Path:
    origin, project = work / "origin.git", work / "project"
    sh(work, "git", "init", "-q", "--bare", "-b", "main", str(origin))
    sh(work, "git", "clone", "-q", str(origin), str(project))
    sh(project, "git", "config", "user.email", "loop@example.test")
    sh(project, "git", "config", "user.name", "Loop")
    files = {
        ".gitignore": "__pycache__/\n",
        "calc/__init__.py": '"""Small pure functions over numbers."""\n\n\ndef add(a, b):\n    return a + b\n',
        "tests/test_calc.py": "import unittest\n\nimport calc\n\n\nclass AddTests(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(calc.add(2, 3), 5)\n\n\nif __name__ == \"__main__\":\n    unittest.main()\n",
        "docs/agent/CONTRACTS.md": "# Contracts\n\n## calc\n\n- Owner lane: core\n- Shape: pure functions over numbers in calc/__init__.py\n- Invariants: no function changes its arguments; an empty input raises ValueError\n",
    }
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    sh(project, sys.executable, str(STUDIO / "studio.py"), "--dir", ".", "init", "Loop", "--state", "mvp", "--plan", "pro")
    # This loop measures a pull request per change, which a prototype no longer defaults to (trunk mode, layer 08).
    sh(project, sys.executable, "scripts/studio/studio.py", "set", f"profile.gates.test_cmd={TEST_CMD}",
       "profile.integration.mode=pr", "profile.merge_policy=stack_on_doubt", "profile.review.timing=per_pr")
    sh(project, sys.executable, "scripts/studio/studio.py", "pin", "--decline")
    sh(project, sys.executable, str(STUDIO / "scaffold.py"), "--dest", ".", "--module", str(ROOT / "skills/review-loop/templates"))
    sh(project, "git", "add", "-A")
    sh(project, "git", "commit", "-q", "-m", "A studio project with the review loop installed")
    sh(project, "git", "push", "-q", "origin", "main")
    sh(project, "git", "switch", "-q", "-c", "dev")
    sh(project, "git", "push", "-q", "-u", "origin", "dev")
    return project


def check(project: Path, work: Path) -> tuple[dict, list[str]]:
    problems: list[str] = []
    state_file = Path(sh(project, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "local-gh.json"
    prs = json.loads(state_file.read_text())["prs"] if state_file.is_file() else []
    sh(project, "git", "fetch", "-q", "--prune", "origin", check=False)
    on_dev = sh(project, "git", "show", "origin/dev:calc/__init__.py", check=False)
    merged = [pr for pr in prs if pr["state"] == "MERGED"]
    stacked = [pr for pr in prs if pr["state"] == "OPEN" and "needs-human" in pr["labels"]]
    if len(prs) < 2:
        problems.append(f"expected two pull requests, found {len(prs)}")
    if not any("median" in (pr["title"] + pr["body"]).lower() or "calc" in pr["head"] for pr in merged) or "def median" not in on_dev:
        problems.append("the clean task did not land on dev")
    workflow = [pr for pr in stacked if "sensitive paths" in pr["body"]]
    if not workflow:
        problems.append("the CI configuration task was not stacked with its reason")
    if sh(project, "git", "ls-tree", "-r", "--name-only", "origin/dev", ".github", check=False):
        problems.append("CI configuration reached dev without a person")
    if sh(project, "git", "log", "--format=%s", "origin/main", check=False).count("\n") > 0:
        problems.append("the default branch moved")
    scratch = work / "verify"
    sh(work, "git", "clone", "-q", "--branch", "dev", str(work / "origin.git"), str(scratch))
    tests = subprocess.run(TEST_CMD, shell=True, cwd=scratch, capture_output=True, text=True)
    if tests.returncode != 0:
        problems.append("the tests fail on dev after the merge")
    verdicts = sorted(str(path.relative_to(state_file.parent)) for path in (state_file.parent / "studio/verdicts").glob("*/*.json"))
    if len(verdicts) < 4:
        problems.append(f"expected a verdict per lens, found {len(verdicts)}: lens agents may have been blocked from recording")
    friction = project / ".product-studio/friction.jsonl"
    blocks = [json.loads(line) for line in friction.read_text().splitlines()] if friction.is_file() else []
    events = {"denied": [], "hooks": 0, "cost": None, "turns": None}
    for line in (work / "session.jsonl").read_text().splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("type") == "system" and "hook" in str(item.get("subtype", "")):
            events["hooks"] += 1
        if item.get("type") == "result":
            events["cost"], events["turns"] = item.get("total_cost_usd"), item.get("num_turns")
            events["denied"] = [d.get("tool_input", {}).get("command", d.get("tool_name")) for d in item.get("permission_denials", [])]
    report = {
        "pull_requests": [{"number": pr["number"], "title": pr["title"], "state": pr["state"], "base": pr["base"], "labels": pr["labels"]} for pr in prs],
        "median_on_dev": "def median" in on_dev, "tests_on_dev": tests.returncode == 0, "verdicts": verdicts,
        "blocks_logged": [{"tool": b.get("tool"), "key": b.get("key"), "reason": b.get("reason", "")[:120]} for b in blocks],
        "permission_denials": events["denied"], "hook_events_seen": events["hooks"], "cost_usd": events["cost"], "turns": events["turns"],
    }
    return report, problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--budget", default="10")
    parser.add_argument("--permissions", choices=("auto", "rules"), default="auto",
                        help="auto: Claude Code's auto mode decides each command; rules: a fixed allow list")
    parser.add_argument("--workdir", type=Path)
    parser.add_argument("--check-only", action="store_true", help="check a finished run in --workdir again")
    args = parser.parse_args()
    work = (args.workdir or Path(tempfile.mkdtemp(prefix="studio-loop-"))).resolve()
    env = isolated.env() | {"PATH": f"{HERE}{os.pathsep}{os.environ['PATH']}"}  # never the builder's configuration (D-061)
    env.pop("LOCAL_GH_STATE", None)
    if args.check_only:
        project = work / "project"
    else:
        isolated.signed_in()
        work.mkdir(parents=True, exist_ok=True)
        project = seed(work)
        command = ["claude", "-p", PROMPT, "--plugin-dir", str(ROOT), "--setting-sources", "project", "--strict-mcp-config",
                   "--model", args.model, "--max-budget-usd", args.budget, "--output-format", "stream-json", "--verbose",
                   "--include-hook-events", "--no-session-persistence"]
        command += ["--permission-mode", "auto"] if args.permissions == "auto" else ["--permission-mode", "acceptEdits", "--allowedTools", *RULES]
        print(f"scratch project: {project}\nsession log: {work / 'session.jsonl'}\nceiling: {args.budget} USD at list price", flush=True)
        with (work / "session.jsonl").open("w") as log:
            code = subprocess.run(command, cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        print(f"session exit code: {code}", flush=True)
    report, problems = check(project, work)
    print(json.dumps(report, indent=2))
    for problem in problems:
        print(f"loop: {problem}", file=sys.stderr)
    print("loop ok: one task merged on its own, one was stacked for a person" if not problems else f"loop: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
