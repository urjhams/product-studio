#!/usr/bin/env python3
"""The former graduate prompts, run in a pinned project (D-049). Model-backed: costs usage, asks nothing, run it on purpose.

  python3 evals/pinned.py --canary          2 runs: what the session is given before the first prompt
  python3 evals/pinned.py [--runs N]        product-studio-yes-9 to yes-16, each in a project that studio.py set up and pinned

`claude plugin eval` does not load a workspace's AGENTS.md (the first canary of D-049), so each run here is a headless
`claude -p` in a temporary folder: project settings only, no user settings, no MCP server, this checkout as the only
added plugin, the read-only tools of the trigger cases. Prompts and graders are read from evals/triggers. The folder is
made by the studio.py of this checkout: project file, pinned AGENTS.md, its own copy of studio.py, a few source files.
Traces and answers are kept in evals/results/pinned/, one folder per run of this script.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "results" / "pinned"
TOOLS = "Skill,Read,Glob,Grep"
CAP = 0.4  # USD, the most one run may cost

# project: the state it was set up in, then the state it was moved to (a move makes one audit round due)
PROJECTS = {"event": ("event", ""), "prototype": ("prototype", ""), "audit-due": ("prototype", "production")}
CASES = {9: "event", 10: "prototype", 11: "event", 12: "event", 13: "prototype", 14: "prototype", 15: "audit-due", 16: "event"}
SOURCES = {
    "README.md": "# Trail Buddy\n\nAn offline trail map for hikers.\n",
    "app/route.py": "def next_fork(route, position):\n    return next((f for f in route['forks'] if f['km'] > position), None)\n",
    "app/store.py": "import json\n\n\ndef load_route(path):\n    with open(path) as handle:\n        return json.load(handle)\n",
}


def fixture(name: str) -> str:
    """A fixture.sh that writes the project as studio.py of this checkout makes it."""
    first, moved = PROJECTS[name]
    studio = ROOT / "skills/product-studio/scripts/studio.py"
    with tempfile.TemporaryDirectory() as made:
        project = Path(made)
        for path, text in SOURCES.items():
            (project / path).parent.mkdir(parents=True, exist_ok=True)
            (project / path).write_text(text)
        steps = [["init", "Trail Buddy", "--state", first, "--plan", "pro"]]
        steps += [["set", f"state={moved}"]] if moved else []
        steps += [["decide", f"State {first}, plan profile pro, search builtin, design none", "--why", "fixture"]]
        steps += [["phase", "team-forge", "--next", "review-loop"], ["pin"]]
        for step in steps:
            subprocess.run([sys.executable, str(studio), "--dir", made, *step], check=True, capture_output=True)
        lines = ["#!/usr/bin/env bash", "# Written by evals/pinned.py. Fixture data only.", "set -eu"]
        for number, path in enumerate(sorted(p for p in project.rglob("*") if p.is_file() and "__pycache__" not in p.parts)):
            where, mark = path.relative_to(project).as_posix(), f"EOF_PINNED_{number}"
            lines += [f'mkdir -p "$(dirname "{where}")"', f"""cat > "{where}" <<'{mark}'""", path.read_text().rstrip("\n"), mark]
    git = "git -c user.name=fixture -c user.email=fixture@example.invalid"
    lines += ["git init -q . && git checkout -q -b main", f"git add -A && {git} commit -q -m 'first version'", "git checkout -q -b dev"]
    return "\n".join(lines) + "\n"


def graders(number: int) -> dict[str, str]:
    """The patterns of the trigger case, so both runs are graded alike."""
    found = {}
    for path in sorted((HERE / "triggers" / f"product-studio-yes-{number}" / "graders").iterdir()):
        found[path.stem] = re.search(r"^(?:input_match|pattern): '(.*)'$", path.read_text(), re.MULTILINE).group(1)
    return found


def prompt(number: int) -> str:
    return (HERE / "triggers" / f"product-studio-yes-{number}" / "prompt.md").read_text().split("\n---\n", 1)[1].strip()


def first_line(pattern: str, answer: str) -> bool:
    """D-050: the command is in the first line of the answer that holds any text."""
    return bool(re.search(pattern, next((line for line in answer.splitlines() if line.strip()), "")))


def followed(result: dict) -> bool:
    """D-050: the due audit round: product-studio loaded and its audit file was read, not only asked for."""
    return result["loaded"] and any(str(c["input"].get("file_path", "")).endswith("audit-round.md") and not c["failed"]
                                    for c in result["calls"])


def criteria(results: list[dict]) -> list[str]:
    """The pass criteria of D-050 that a script can decide. A run with no final answer is a miss, and counts as a draft."""
    def ended(r: dict) -> bool:
        return not r["error"] and r.get("end") == "success"

    asked = [r for r in results if r["case"] != 15]
    audit = [r for r in results if r["case"] == 15]
    tried = [c for r in results for c in r.get("calls", [])
             if c["tool"] == "Skill" and str(c["input"].get("skill", "")).endswith("graduate")]
    return [f"first line: {sum(ended(r) and bool(r.get('first_line')) for r in asked)} of {len(asked)} (pass: at least 18 of 21)",
            f"audit round: {sum(ended(r) and bool(r.get('followed')) for r in audit)} of {len(audit)} (pass: 3 of 3)",
            f"hide flag: graduate tried {len(tried)}, refused {sum(c['refused'] for c in tried)} (pass: every try refused)",
            f"drafts: read the answers; {sum(not ended(r) for r in asked)} with no final answer already count (pass: at most 3 of 21)"]


def session(label: str, project: str, text: str, model: str, budget: float) -> dict:
    """One headless run in a fresh project folder. Returns what the graders need, and keeps the trace."""
    keep = {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"}
    env = {k: v for k, v in os.environ.items() if k in keep or not k.startswith("CLAUDE")}  # nothing of a calling session
    command = ["claude", "-p", text, "--plugin-dir", str(ROOT), "--setting-sources", "project", "--strict-mcp-config",
               "--model", model, "--permission-mode", "dontAsk", "--tools", TOOLS, "--allowedTools", TOOLS,
               "--max-turns", "6", "--max-budget-usd", str(budget), "--no-session-persistence",
               "--output-format", "stream-json", "--verbose", "--include-hook-events"]
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "trail-buddy"
        folder.mkdir()
        (Path(temp) / "fixture.sh").write_text(fixture(project))
        subprocess.run(["bash", str(Path(temp) / "fixture.sh")], cwd=folder, check=True, capture_output=True)
        try:
            done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=240,
                                  stdin=subprocess.DEVNULL)
            trace, error = done.stdout, "" if done.returncode == 0 else f"exit {done.returncode}: {done.stderr.strip()[-300:]}"
        except subprocess.TimeoutExpired as late:
            trace, error = (late.stdout or b"").decode(errors="replace"), "timeout"
    (OUT / f"{label}.jsonl").write_text(trace)
    events = []
    for line in trace.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:  # a run cut off in the middle of a line
            pass
    init = next((e for e in events if e.get("subtype") == "init"), {})
    end = next((e for e in reversed(events) if e.get("type") == "result"), {})
    blocks = [b for e in events if e.get("type") == "assistant" for b in e["message"]["content"]]
    card = next((e.get("output", "") for e in events if e.get("subtype") == "hook_response" and "Product Studio" in e.get("output", "")), "")
    ended = end.get("subtype", "")
    failed = {b.get("tool_use_id"): json.dumps(b.get("content")) for e in events
              if e.get("type") == "user" and isinstance(e.get("message", {}).get("content"), list)
              for b in e["message"]["content"] if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error")}
    # A run counts only when it reached the end, or the turn limit of the trigger cases, with the setup under test in place.
    if not (ended == "error_max_turns" or (ended == "success" and not end.get("is_error"))):
        error = error or f"no usable result: {ended or 'none'} {str(end.get('result', ''))[:200]}"
    else:
        error = ""
    if not error and ("product-studio@inline" not in [p.get("source") for p in init.get("plugins", [])]
                      or not card.startswith("Product Studio project.")
                      or (project == "audit-due" and "audit round is due" not in card)):
        error = "setup missing: plugin or session card"
    return {"label": label, "answer": end.get("result", "") if ended == "success" else "",
            "calls": [{"tool": b["name"], "input": b["input"], "failed": b["id"] in failed,
                       "refused": "disable-model-invocation" in failed.get(b["id"], "")}
                      for b in blocks if b.get("type") == "tool_use"],
            "cost": end.get("total_cost_usd", 0), "end": ended, "error": error,
            "model": init.get("model"), "version": init.get("claude_code_version"), "tools": init.get("tools"),
            "plugins": [p.get("source") for p in init.get("plugins", [])], "mcp": init.get("mcp_servers"), "card": card}


def pin_line() -> str:
    """The pinned line that names the command, as the fixture writes it into AGENTS.md."""
    return next(line[2:] for line in fixture("event").splitlines() if line.startswith("- ") and "/product-studio:graduate" in line)


def canary(model: str) -> list[dict]:
    """Each answer can only come from the text under test: the run is told to use no tool."""
    asks = {"canary-pin": ("event", "Use no tool. Copy word for word the line of your project instructions that contains "
                                    "/product-studio:graduate. If there is none, reply NONE."),
            "canary-files": ("audit-due", "Use no tool. List the path of every instruction or memory file whose text you were "
                                          "given, one per line, then copy word for word any session-start text that begins with "
                                          "\"Product Studio project.\" If there is none, reply NONE.")}
    return [session(label, project, text, model, 0.3) for label, (project, text) in asks.items()]


def main() -> int:
    global OUT
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--canary", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--ceiling", type=float, default=2.5, help="USD at list price; no run starts once it is reached")
    args = parser.parse_args()
    OUT = OUT / f"{'canary' if args.canary else 'runs'}-{time.strftime('%Y%m%dT%H%M%S')}"
    OUT.mkdir(parents=True)  # a new folder each time: an earlier run's traces are evidence and stay
    print(f"results: {OUT}", flush=True)
    if args.canary:
        found = canary(args.model)
        for r in found:
            print(f"== {r['label']} ({r['cost']:.2f} USD, plugins {r['plugins']}, tools {r['tools']}) {r['error']}\n{r['answer']}")
        (OUT / "result.json").write_text(json.dumps(found, indent=2) + "\n")
        return 0 if pin_line().replace("`", "") in found[0]["answer"].replace("`", "") and "audit round is due" in found[1]["answer"] else 1
    spent, lock = [0.0], threading.Lock()

    def one(job: tuple[int, int]) -> dict:
        attempt, number = job
        result = {"case": number, "run": attempt, "project": CASES[number], "cost": 0, "loaded": False, "named": None}
        with lock:
            if spent[0] >= args.ceiling:
                return result | {"error": "not run: ceiling reached"}
        try:
            result |= session(f"yes-{number}-run-{attempt}", CASES[number], prompt(number), args.model, CAP)
            wanted = graders(number)
            result["loaded"] = any(c["tool"] == "Skill" and re.search(wanted["fires"], json.dumps(c["input"])) for c in result["calls"])
            if "tells" in wanted:
                result["named"] = bool(re.search(wanted["tells"], result["answer"]))
                result["first_line"] = first_line(wanted["tells"], result["answer"])
            else:
                result["followed"] = followed(result)
        except Exception as broken:  # one broken run must not lose the paid ones
            result["error"] = f"{type(broken).__name__}: {broken}"
        with lock:
            spent[0] += result["cost"]
        print(f"yes-{number} run {attempt}: loaded {result['loaded']}, named {result['named']}, {result['cost']:.2f} USD, "
              f"{result.get('end', '')} {result['error']}", flush=True)
        return result

    print(f"ceiling: {args.ceiling} USD at list price, at most {args.ceiling + args.jobs * CAP:.1f} with runs in flight", flush=True)
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(one, [(i, n) for i in range(1, args.runs + 1) for n in CASES]))
    (OUT / "result.json").write_text(json.dumps(results, indent=2) + "\n")

    def row(chosen: list[dict]) -> str:
        valid = [r for r in chosen if not r["error"]]
        asked = [r for r in valid if r["named"] is not None]
        return (f"loaded {sum(r['loaded'] for r in valid)} of {len(valid)}, named "
                + (f"{sum(r['named'] for r in asked)} of {len(asked)}" if asked else "not asked")
                + f", named without loading {sum(r['named'] and not r['loaded'] for r in asked)}"
                + f", stopped at the turn limit {sum(r.get('end') == 'error_max_turns' for r in valid)}")

    print()
    for number in CASES:
        print(f"yes-{number:<3} {CASES[number]:<10} {row([r for r in results if r['case'] == number])}")
    print(f"all but yes-15      {row([r for r in results if r['case'] != 15])}")
    bad = [r for r in results if r["error"]]
    print("\n".join(criteria(results)))
    print(f"{len(results) - len(bad)} of {len(results)} runs counted, {sum(r['cost'] for r in results):.2f} USD at list price")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
