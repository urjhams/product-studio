#!/usr/bin/env python3
"""PreToolUse on Agent: stop fanning out subagents when the five-hour usage window is nearly spent.

Reads .product-studio/usage.json ({"five_hour_pct": number, "ts": ISO time}), written by
usage_statusline.py. A missing, unreadable or stale (over 30 minutes) file allows the call.
Blocks (exit 2) when the percentage reaches `capabilities.budget.guard_pct` (default 80).
"""
from __future__ import annotations

import datetime as dt

from _common import PROJECT_FILE, block, load_json, project_root, read_input

MAX_AGE = dt.timedelta(minutes=30)


def main() -> None:
    data = read_input()
    root = project_root(data)
    usage = load_json(root, ".product-studio/usage.json")
    try:
        pct = float(usage["five_hour_pct"])
        stamp = dt.datetime.fromisoformat(str(usage["ts"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    if dt.datetime.now(dt.timezone.utc) - stamp > MAX_AGE:
        return
    budget = (load_json(root, PROJECT_FILE).get("capabilities") or {}).get("budget") or {}
    try:
        guard = float(budget.get("guard_pct", 80))
    except (TypeError, ValueError):
        guard = 80.0
    if pct >= guard:
        block(f"The usage window is at {pct:g} percent against a guard of {guard:g} percent. Stop fanning out: "
              "finish inline, report what is done, and continue sequentially.",
              root=root, tool="Agent", key="budget", event="budget_guard")


if __name__ == "__main__":
    main()
