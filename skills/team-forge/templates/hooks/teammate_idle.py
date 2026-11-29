#!/usr/bin/env python3
"""TeammateIdle: a teammate goes idle only with a clean tree and a handoff note.

Blocks (exit 2) when the working tree has uncommitted changes (paths under .product-studio/ are
ignored) or docs/agent/handoff/<lane>.md is missing. The lane comes from teammate_name matched
against a lane's agent or name in .product-studio/team.json, else the name itself.
No team file means no-op.
"""
from __future__ import annotations

import re
import subprocess

from _common import TEAM_FILE, block, load_json, project_root, read_input


def changed_paths(root) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall", "--", ".", ":(exclude).product-studio"],
                          capture_output=True, text=True)
    return [line[3:].split(" -> ")[-1] for line in done.stdout.splitlines()] if done.returncode == 0 else []


def main() -> None:
    data = read_input()
    root = project_root(data)
    team = load_json(root, TEAM_FILE)
    if not team:
        return
    name = str(data.get("teammate_name") or "")
    lane = next((l.get("name") for l in team.get("lanes", [])
                 if isinstance(l, dict) and name and name in (l.get("agent"), l.get("name"))), None) or name
    lane = re.sub(r"[^A-Za-z0-9._-]", "_", str(lane))
    problems = []
    changed = changed_paths(root)
    if changed:
        problems.append("The working tree has uncommitted changes: " + ", ".join(changed[:10])
                        + (f" and {len(changed) - 10} more" if len(changed) > 10 else "")
                        + ". Commit or discard them before going idle.")
    if lane and not (root / "docs/agent/handoff" / f"{lane}.md").is_file():
        problems.append(f"Write docs/agent/handoff/{lane}.md: what is done, what is next, what blocks you.")
    if problems:
        block(" ".join(problems), root=root, tool="TeammateIdle", key=name, event="teammate_idle")


if __name__ == "__main__":
    main()
