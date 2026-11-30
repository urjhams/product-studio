#!/usr/bin/env python3
"""TaskCreated: admit a team task only when it is anchored and owned.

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


def main() -> None:
    data = read_input()
    root = project_root(data)
    team = load_json(root, TEAM_FILE)
    if not team:
        return
    text = f"{data.get('task_subject') or ''}\n{data.get('task_description') or ''}"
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
