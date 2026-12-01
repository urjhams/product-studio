#!/usr/bin/env python3
"""TaskCreated: admit a team task only when it is anchored and owned.

Also refuses (exit 2) a task whose lane or slice is blocked by an open Q- in docs/agent/OPEN_QUESTIONS.md, and
names the act that would settle it. It answers a missing decision stopping every lane: a Q- stops only its branch.
An A- never blocks. This check runs with or without a team file. `Blocks:` is matched by its tokens: an id in it
(BH-###, DS-##, FX-###, slice-N) blocks a task that cites that id; a lane name in it blocks a task that names the
lane or cites a path the lane owns. Answers: a blocked lane was admitted with no team file, and `Blocks: slice BH-001`
did not stop a task citing BH-001 (review of P0, F8).

Also refuses a task that cites a slice in team.json with gate_failures of 3 or more: that slice failed the same gate
three times, so it goes back to Decide to attack the premise, not the code (spec P1-8). It answers a fixer looping on a
slice whose premise is wrong.

Enforces (exit 2) that the task subject plus description cites (a) an anchor: a behavior BH-###,
a demo step DS-##, or contract:<name> naming a "## " heading in docs/agent/CONTRACTS.md, and
(b) a path owned by a lane in .product-studio/team.json. With no team file, only the parked check runs.
"""
from __future__ import annotations

import re

from _common import TEAM_FILE, block, load_json, matches_any, project_root, read_input

ID_ANCHOR = re.compile(r"(?<![A-Za-z0-9])(?:BH-\d{3}|DS-\d{2})(?!\d)")
# What `Blocks:` can name, the same pattern as studio.py park.
BLOCK_ID = re.compile(r"(?<![\w-])(?:BH-\d{3}|DS-\d{2}|FX-\d{3}|slice-\d+)(?![\w-])", re.IGNORECASE)
RULE = "Which step of the live demo does this task improve? If none, it goes to the backlog."


def norm(name: str) -> str:
    return re.sub(r"[\s_-]+", "-", name.strip().strip("`").lower())


def contract_anchor(text: str, root) -> bool:
    try:
        lines = (root / "docs/agent/CONTRACTS.md").read_text().splitlines()
    except OSError:
        return False
    headings = {norm(line[3:]) for line in lines if line.startswith("## ")}
    names = (norm(m.rstrip(".,;:)")) for m in re.findall(r"contract:([^\s]+)", text, re.IGNORECASE))
    return any(name in headings for name in names)


def cited_paths(text: str) -> list[str]:
    tokens = (t.strip("`'\".,;:()[]<>") for t in text.split())
    return [t.removeprefix("./") for t in tokens if ("/" in t or re.search(r"\.[A-Za-z0-9]+$", t)) and not t.lower().startswith("contract:")]


def open_questions(root) -> list[tuple[str, str, str]]:
    """(id, blocks, settling act) for each open Q-. Same file format as studio.py park."""
    try:
        body = (root / "docs/agent/OPEN_QUESTIONS.md").read_text()
    except OSError:
        return []
    found = []
    for entry in re.split(r"^(?=## Q-\d+ )", body, flags=re.MULTILINE):
        head = re.match(r"## (Q-\d+) ", entry)
        blocks = re.search(r"^- Blocks: (.+)$", entry, re.MULTILINE)
        settle = re.search(r"^- Settled by: (.+)$", entry, re.MULTILINE)
        if head and blocks and re.search(r"^- Status: open$", entry, re.MULTILINE):
            found.append((head.group(1), blocks.group(1).strip(), settle.group(1).strip() if settle else "not recorded"))
    return found


def said(name: str, text: str) -> bool:
    return bool(name) and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text, re.IGNORECASE) is not None


def parked(text: str, team: dict, root) -> str:
    """The first open Q- that blocks this task: an id in its Blocks the task cites, a lane in its Blocks that the task
    names or whose path it cites, or the whole Blocks text said in the task."""
    paths = cited_paths(text)
    cited = {found.lower() for found in BLOCK_ID.findall(text)}
    for qid, blocks, settle in open_questions(root):
        ids = {found.lower() for found in BLOCK_ID.findall(blocks)}
        lanes = [l for l in team.get("lanes", []) if isinstance(l, dict)
                 and (said(str(l.get("name", "")), blocks) or norm(str(l.get("name", ""))) == norm(blocks))]
        owns = any(said(str(l.get("name", "")), text) or any(matches_any(p, l.get("paths", [])) for p in paths) for l in lanes)
        if ids & cited or owns or said(blocks, text):
            return f"{qid} blocks {blocks}. Settle it first: {settle}. Then close it with studio.py park --close {qid} --answer \"...\"."
    return ""


def exhausted(text: str, team: dict) -> str:
    """The first cited slice that failed its gate 3 times or more."""
    for item in team.get("slices", []) if isinstance(team.get("slices"), list) else []:
        failures = item.get("gate_failures") if isinstance(item, dict) else None
        if isinstance(failures, int) and not isinstance(failures, bool) and failures >= 3 and said(str(item.get("id") or ""), text):
            return f"Slice {item['id']} failed its gate {failures} times: back to Decide: attack the premise, not the code."
    return ""


def main() -> None:
    data = read_input()
    root = project_root(data)
    team = load_json(root, TEAM_FILE)
    text = f"{data.get('task_subject') or ''}\n{data.get('task_description') or ''}"
    reason = parked(text, team, root)  # before the team check: a parked question blocks with or without a team file
    if reason:
        block(f"Task not admitted. {reason}", root=root, tool="TaskCreated", key=str(data.get("task_subject") or "")[:40],
              event="task_admission")
        return
    if not team:
        return
    reason = exhausted(text, team)
    if reason:
        block(f"Task not admitted. {reason}", root=root, tool="TaskCreated", key=str(data.get("task_subject") or "")[:40],
              event="task_admission")
        return
    missing = []
    if not (ID_ANCHOR.search(text) or contract_anchor(text, root)):
        missing.append("an anchor (a behavior BH-###, a demo step DS-##, or contract:<name> from docs/agent/CONTRACTS.md)")
    patterns = [p for lane in team.get("lanes", []) for p in lane.get("paths", [])]
    if patterns and not any(matches_any(p, patterns) for p in cited_paths(text)):
        missing.append("a path owned by a lane in .product-studio/team.json")
    if missing:
        block(f"Task not admitted. It does not cite {' and '.join(missing)}. {RULE}",
              root=root, tool="TaskCreated", key=str(data.get("task_subject") or "")[:40], event="task_admission")


if __name__ == "__main__":
    main()
