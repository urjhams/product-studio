#!/usr/bin/env python3
"""Status line command (not a hook): show project state and five-hour usage, and record the usage.

Reads the status line JSON on stdin, writes .product-studio/usage.json in the project root when
`rate_limits.five_hour.used_percentage` is present (budget_guard.py reads it), and prints
`studio <state> | 5h <N>%`. Never fails: any error still exits 0.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from _common import PROJECT_FILE, load_json, project_root, read_input


def main() -> None:
    data = read_input()
    work = data.get("cwd") or (data.get("workspace") or {}).get("current_dir") or "."
    root = project_root({"cwd": work})
    state = load_json(root, PROJECT_FILE).get("state") or "?"
    pct = ((data.get("rate_limits") or {}).get("five_hour") or {}).get("used_percentage")
    if isinstance(pct, (int, float)) and not isinstance(pct, bool):
        stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
        target = Path(root, ".product-studio", "usage.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"five_hour_pct": pct, "ts": stamp}))
        shown = f"{round(pct)}%"
    else:
        shown = "n/a"
    print(f"studio {state} | 5h {shown}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # a status line must never break the UI
        print("studio ? | 5h n/a")
    sys.exit(0)
