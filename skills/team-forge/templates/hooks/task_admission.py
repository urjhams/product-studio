#!/usr/bin/env python3
"""TaskCreated: admit a team task only when it is anchored and owned.

Also refuses (exit 2) a task whose lane or slice is blocked by an open Q- in docs/agent/OPEN_QUESTIONS.md, and
names the act that would settle it. It answers a missing decision stopping every lane: a Q- stops only its branch.
An A- never blocks.

Enforces (exit 2) that the task subject plus description cites (a) an anchor: a behavior BH-###,
a demo step DS-##, or contract:<name> naming a "## " heading in docs/agent/CONTRACTS.md, and
(b) a path owned by a lane in .product-studio/team.json. No team file means no-op.
"""
from __future__ import annotations

import re

from _common import TEAM_FILE, block, load_json, matches_any, project_root, read_input

ID_ANCHOR = re.compile(r"(?<![A-Za-z0-9])(?:BH-\d{3}|DS-\d{2})(?!\d)")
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


def parked(text: str, team: dict, root) -> str:
    """The first open Q- whose lane owns a cited path, or whose lane or slice name the task text says."""
    paths = cited_paths(text)
    for qid, blocks, settle in open_questions(root):
        lane = next((l for l in team.get("lanes", []) if norm(str(l.get("name", ""))) == norm(blocks)), None)
        owns = lane and any(matches_any(p, lane.get("paths", [])) for p in paths)
        named = re.search(rf"(?<![\w-]){re.escape(blocks)}(?![\w-])", text, re.IGNORECASE)
        if owns or named:
            return f"{qid} blocks {blocks}. Settle it first: {settle}. Then close it with studio.py park --close {qid} --answer \"...\"."
    return ""


def main() -> None:
    data = read_input()
    root = project_root(data)
    team = load_json(root, TEAM_FILE)
    if not team:
        return
    text = f"{data.get('task_subject') or ''}\n{data.get('task_description') or ''}"
    reason = parked(text, team, root)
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
