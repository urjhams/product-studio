#!/usr/bin/env python3
"""PermissionRequest, PermissionDenied and PostToolUseFailure: record one friction entry.

Enforces nothing and never blocks. Each entry feeds `studio.py friction`, which finds the
permission prompt or failure that repeats and should become a rule. No-op when
`profile.gates.friction_log` is false.
"""
from __future__ import annotations

import json

from _common import command_key, log_friction, profile, project_root, read_input


def short_reason(data: dict) -> str:
    for field in ("reason", "error", "tool_response"):
        value = data.get(field)
        if not value:
            continue
        text = value if isinstance(value, str) else json.dumps(value, default=str)
        return " ".join(text.split())[:200]
    return ""


def main() -> None:
    data = read_input()
    root = project_root(data)
    if not profile(root).get("gates", {}).get("friction_log", True):
        return
    tool = str(data.get("tool_name") or "")
    tool_input = data.get("tool_input") or {}
    key = command_key(str(tool_input.get("command") or "")) if tool == "Bash" else tool
    event = str(data.get("hook_event_name") or "hook")
    reason = short_reason(data)
    log_friction(root, event, tool, key, f"{event}: {reason}" if reason else event)


if __name__ == "__main__":
    main()
