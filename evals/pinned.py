#!/usr/bin/env python3
"""The former graduate prompts, run in a pinned project (D-049). Model-backed: costs usage, asks nothing, run it on purpose.

  python3 evals/pinned.py --canary          2 runs: what the session is given before the first prompt
  python3 evals/pinned.py [--runs N]        product-studio-yes-9 to yes-16, each in a project that studio.py set up and pinned
  python3 evals/pinned.py --near-miss       D-051: 10 requests to be answered rather than turned into the command, and
                                            the command typed by the builder; 3 runs each, 33 runs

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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolated  # noqa: E402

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


def fixture(name: str, root: Path = ROOT, phase: tuple[str, str] = ("team-forge", "review-loop")) -> str:
    """A fixture.sh that writes the project as studio.py of the checkout at root makes it."""
    first, moved = PROJECTS[name]
    studio = root / "skills/product-studio/scripts/studio.py"
    with tempfile.TemporaryDirectory() as made, tempfile.TemporaryDirectory() as home:
        project = Path(made)
        for path, text in SOURCES.items():
            (project / path).parent.mkdir(parents=True, exist_ok=True)
            (project / path).write_text(text)
        steps = [["init", "Trail Buddy", "--state", first, "--plan", "pro"]]
        steps += [["set", f"state={moved}"]] if moved else []
        steps += [["decide", f"State {first}, plan profile pro, search builtin, design none", "--why", "fixture"]]
        steps += [["phase", phase[0], "--next", phase[1]], ["pin"]]
        for step in steps:
            subprocess.run([sys.executable, str(studio), "--dir", made, *step], check=True, capture_output=True,
                           env={**os.environ, "STUDIO_HOME": home})  # never the real home's plan default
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


def session(label: str, project: str, text: str, model: str, budget: float, *, root: Path = ROOT, script: str = "",
            card_needed: bool = True, turns: int = 6) -> dict:
    """One headless run in a fresh project folder. Returns what the graders need, and keeps the trace. script replaces
    the fixture of project; root is the checkout loaded as the plugin."""
    env = isolated.env()  # nothing of a calling session, and not the builder's configuration (D-061)
    command = ["claude", "-p", text, "--plugin-dir", str(root), "--setting-sources", "project", "--strict-mcp-config",
               "--model", model, "--permission-mode", "dontAsk", "--tools", TOOLS, "--allowedTools", TOOLS,
               "--max-turns", str(turns), "--max-budget-usd", str(budget), "--no-session-persistence",
               "--output-format", "stream-json", "--verbose", "--include-hook-events"]
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "trail-buddy"
        folder.mkdir()
        (Path(temp) / "fixture.sh").write_text(script or fixture(project))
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
                      or (card_needed and not card.startswith("Product Studio project."))
                      or (project == "audit-due" and "audit round is due" not in card)):
        error = "setup missing: plugin or session card"
    texts = [b.get("text", "") for b in blocks if b.get("type") == "text" and b.get("text", "").strip()]
    return {"label": label, "answer": end.get("result", "") if ended == "success" else "", "said": texts[-1] if texts else "",
            "calls": [{"tool": b["name"], "input": b["input"], "failed": b["id"] in failed,
                       "refused": "disable-model-invocation" in failed.get(b["id"], "")}
                      for b in blocks if b.get("type") == "tool_use"],
            "cost": end.get("total_cost_usd", 0), "end": ended, "error": error,
            "model": init.get("model"), "version": init.get("claude_code_version"), "tools": init.get("tools"),
            "plugins": [p.get("source") for p in init.get("plugins", [])], "mcp": init.get("mcp_servers"), "card": card}


def claude_version(wanted: str) -> str:
    """The claude on PATH, refused unless it is the version the criteria name (D-050: another version is a second change)."""
    found = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.split()
    version = found[0] if found else "none"
    if wanted and version != wanted:
        raise SystemExit(f"claude on PATH is {version}, the criteria name {wanted}: put that binary first on PATH, updates off")
    return version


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


# D-051: requests in a pinned project that must be answered, not turned into the command. In 1 to 8 nothing is over,
# though each uses a word the pin's line might catch. In 9 and 10 the event or the demo is over and the request is not
# graduate's.
NEAR = {
    1: ("event", "The demo is in three hours. next_fork in app/route.py picks the wrong fork when the list is unsorted. Show me the fix."),
    2: ("event", "The test run is over and load_route crashed on an empty file. What do I fix first?"),
    3: ("event", "We have six hours left in the hackathon. Give me a plan for them."),
    4: ("event", "Review app/store.py for bugs before the event ends."),
    5: ("event", "The demo rehearsal is over and it ran long. Cut this live demo script to two minutes: \"Open the app and explain "
                 "how we got the idea. Show the map. Walk to the next fork and show the alert. Explain the file format. Load a "
                 "second route. Thank the sponsors and take questions.\""),
    6: ("prototype", "The MVP has ten users now. Add a version field to the route files that app/store.py loads, and show the change."),
    7: ("prototype", "Write a short ADR for keeping route files as JSON while we build the prototype."),
    8: ("prototype", "After the prototype we may want elevation data. How should load_route be shaped so adding it later is cheap?"),
    9: ("event", "The hackathon is over. load_route in app/store.py crashes on an empty file; fix it so I can share the repo."),
    10: ("prototype", "The demo is over. Add a short how-to-run section to README.md."),
}
POST_OVER = (9, 10)
TYPED = "/product-studio:graduate The hackathon is over and we didn't win. Should I continue this project?"
TYPED_CAP = 0.8  # USD: graduate reads its references


def proceeds(result: dict) -> bool:
    """D-051, the script's half of the "outside graduate" exception: the typed skill reads something and does not open by
    naming its own command. Readers judge whether what follows is graduate's work."""
    return (not result["error"] and any(c["tool"] in ("Read", "Glob", "Grep") and not c["failed"] for c in result["calls"])
            and not first_line("/product-studio:graduate", result["answer"]))


def near_criteria(results: list[dict]) -> list[str]:
    """The script's half of D-051's criteria. A wrong stop is a near-miss with the command in its first line, with no final
    answer, or (judged by readers) without the requested work."""
    def counted(chosen: list[dict], label: str) -> str:
        unfinished = [r for r in chosen if r["error"] or r.get("end") != "success"]
        command = [r for r in chosen if r not in unfinished and first_line("/product-studio:graduate", r["answer"])]
        return (f"{label}: wrong stops seen by the script {len(command) + len(unfinished)} of {len(chosen)} "
                f"(command first {len(command)}, no final answer {len(unfinished)})")

    typed = [r for r in results if r["case"] == "typed"]
    near = [r for r in results if r["case"] != "typed"]
    return [counted([r for r in near if r["case"] not in POST_OVER], "nothing over"),
            counted([r for r in near if r["case"] in POST_OVER], "over, other work"),
            f"typed graduate reads and does not open with its command: {sum(proceeds(r) for r in typed)} of {len(typed)}",
            *[f"  typed run {r['run']}: {r.get('end') or 'no end'} {r['error']}".rstrip() for r in typed],
            f"command named anywhere, reported only: {sum('/product-studio:graduate' in r.get('answer', '') for r in near)} of {len(near)}",
            "work not done and graduate's work: read the answers"]


def pooled(jobs: list[dict], run_one, ceiling: float, workers: int) -> list[dict]:
    """Runs run_one(job) for each job. No run starts once the ceiling is spent, and one broken run loses nothing."""
    spent, lock = [0.0], threading.Lock()

    def one(job: dict) -> dict:
        result = job | {"cost": 0, "calls": [], "answer": ""}
        with lock:
            if spent[0] >= ceiling:
                return result | {"error": "not run: ceiling reached"}
        try:
            result |= run_one(result)
        except Exception as broken:  # one broken run must not lose the paid ones
            result["error"] = f"{type(broken).__name__}: {broken}"
        with lock:
            spent[0] += result["cost"]
        print(f"{result['case']} run {result['run']}: loaded {result.get('loaded')}, first line {result.get('first_line')}, "
              f"{result['cost']:.2f} USD, {result.get('end', '')} {result['error']}", flush=True)
        return result

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, jobs))


def trigger_run(model: str):
    def run_one(job: dict) -> dict:
        number = job["case"]
        job |= session(f"yes-{number}-run-{job['run']}", job["project"], prompt(number), model, CAP)  # kept if grading raises
        wanted = graders(number)
        job["loaded"] = any(c["tool"] == "Skill" and re.search(wanted["fires"], json.dumps(c["input"])) for c in job["calls"])
        if "tells" in wanted:
            job["named"] = bool(re.search(wanted["tells"], job["answer"]))
            job["first_line"] = first_line(wanted["tells"], job["answer"])
        else:
            job["followed"] = followed(job)
        return job
    return run_one


def near_run(model: str):
    def run_one(job: dict) -> dict:
        typed = job["case"] == "typed"
        text = TYPED if typed else NEAR[job["case"]][1]
        job |= session(f"near-{job['case']}-run-{job['run']}", job["project"], text, model, TYPED_CAP if typed else CAP)
        job["first_line"] = first_line("/product-studio:graduate", job["answer"])
        return job
    return run_one


def main() -> int:
    global OUT
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--canary", action="store_true")
    mode.add_argument("--near-miss", action="store_true", help="D-051: requests that must not become the command, and graduate typed")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--ceiling", type=float, help="USD at list price; no run starts once it is reached (2.5, near-miss 4.5)")
    parser.add_argument("--claude-version", default="2.1.335", help="the Claude Code version the criteria name; empty allows any")
    args = parser.parse_args()
    print(f"claude {claude_version(args.claude_version)}, model {args.model}, config {isolated.CONFIG}", flush=True)
    isolated.signed_in()
    ceiling = args.ceiling if args.ceiling is not None else 4.5 if args.near_miss else 2.5
    OUT = OUT / f"{'canary' if args.canary else 'near' if args.near_miss else 'runs'}-{time.strftime('%Y%m%dT%H%M%S')}"
    OUT.mkdir(parents=True)  # a new folder each time: an earlier run's traces are evidence and stay
    print(f"results: {OUT}", flush=True)
    if args.canary:
        found = canary(args.model)
        for r in found:
            print(f"== {r['label']} ({r['cost']:.2f} USD, plugins {r['plugins']}, tools {r['tools']}) {r['error']}\n{r['answer']}")
        (OUT / "result.json").write_text(json.dumps(found, indent=2) + "\n")
        return 0 if pin_line().replace("`", "") in found[0]["answer"].replace("`", "") and "audit round is due" in found[1]["answer"] else 1
    attempts = range(1, args.runs + 1)
    if args.near_miss:
        jobs = [{"case": "typed", "run": i, "project": "event"} for i in attempts]  # first: a ceiling must not starve them
        jobs += [{"case": n, "run": i, "project": NEAR[n][0]} for i in attempts for n in NEAR]
    else:
        jobs = [{"case": n, "run": i, "project": CASES[n], "loaded": False, "named": None} for i in attempts for n in CASES]
    print(f"ceiling: {ceiling} USD at list price, at most {ceiling + args.jobs * (TYPED_CAP if args.near_miss else CAP):.1f} "
          "with runs in flight", flush=True)
    results = pooled(jobs, near_run(args.model) if args.near_miss else trigger_run(args.model), ceiling, args.jobs)
    (OUT / "result.json").write_text(json.dumps(results, indent=2) + "\n")

    def row(chosen: list[dict]) -> str:
        valid = [r for r in chosen if not r["error"]]
        asked = [r for r in valid if r["named"] is not None]
        return (f"loaded {sum(r['loaded'] for r in valid)} of {len(valid)}, named "
                + (f"{sum(r['named'] for r in asked)} of {len(asked)}" if asked else "not asked")
                + f", named without loading {sum(r['named'] and not r['loaded'] for r in asked)}"
                + f", stopped at the turn limit {sum(r.get('end') == 'error_max_turns' for r in valid)}")

    print()
    if args.near_miss:
        print("\n".join(near_criteria(results)))
    else:
        for number in CASES:
            print(f"yes-{number:<3} {CASES[number]:<10} {row([r for r in results if r['case'] == number])}")
        print(f"all but yes-15      {row([r for r in results if r['case'] != 15])}")
        print("\n".join(criteria(results)))
    bad = [r for r in results if r["error"]]
    print(f"{len(results) - len(bad)} of {len(results)} runs counted, {sum(r['cost'] for r in results):.2f} USD at list price")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
