#!/usr/bin/env python3
"""PermissionRequest, PermissionDenied and PostToolUseFailure: record one friction entry.

Enforces nothing and never blocks. From the third equal failure within two minutes it tells the agent to stop asking and how to
wait (D-098). Failure answered: an agent of a builder's web project asked for the same missing file 738 times in 123 minutes,
and the log held only the tool's name. Each entry feeds `studio.py friction`, which finds the
permission prompt or failure that repeats and should become a rule. No-op when
`profile.gates.friction_log` is false.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from _common import FRICTION_FILE, command_key, log_friction, profile, project_root, read_input

SAME, WITHIN = 3, 120  # this many equal failures within these seconds are an agent that waits by asking
ADVICE = ("The same call has failed {count} times in two minutes. Stop asking. If you wait for a result, run its command in the foreground "
          "with a timeout, up to ten minutes. If it takes longer or another agent makes it, hand over what you have and end: the lead "
          "runs it in the background and is told when it ends. If you do not wait for anything, change the call.")


def short_reason(data: dict) -> str:
    for field in ("reason", "error", "tool_response"):
        value = data.get(field)
        if not value:
            continue
        text = value if isinstance(value, str) else json.dumps(value, default=str)
        return " ".join(text.split())[:200]
    return ""


def file_key(path: str, root: Path) -> str:
    """The file, from the project root. A long one keeps its end, where the name is."""
    try:
        path = Path(path).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        pass
    return path if len(path) <= 80 else "..." + path[-77:]


def equal_failures(root: Path) -> int:
    """How many of the newest entries, the last one included, are the same failure of the same call within WITHIN seconds."""
    try:
        with (root / FRICTION_FILE).open("rb") as handle:
            handle.seek(max(0, handle.seek(0, 2) - 65536))
            lines = handle.read().decode(errors="replace").splitlines()
        last = json.loads(lines[-1])
        count = 0
        for line in reversed(lines):
            try:
                item = json.loads(line)
                late = dt.datetime.fromisoformat(last["ts"]) - dt.datetime.fromisoformat(item["ts"])
            except (ValueError, KeyError, TypeError):
                continue
            if late.total_seconds() > WITHIN:
                break
            count += all(item.get(key) == last.get(key) for key in ("event", "tool", "key", "call", "reason"))
        return count
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return 0


def main() -> None:
    data = read_input()
    root = project_root(data)
    if not profile(root).get("gates", {}).get("friction_log", True):
        return
    tool = str(data.get("tool_name") or "")
    tool_input = data.get("tool_input") or {}
    path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    key = command_key(str(tool_input.get("command") or "")) if tool == "Bash" else file_key(path, root) if path else tool
    event = str(data.get("hook_event_name") or "hook")
    reason = short_reason(data)
    # The key is a command's first words: a hash tells `pytest a.py` from `pytest b.py` and stores no more of the command.
    asked = path or tool_input.get("command") or json.dumps(tool_input, sort_keys=True, default=str)
    call = hashlib.sha256(str(asked).encode(errors="replace")).hexdigest()[:12]
    log_friction(root, event, tool, key, f"{event}: {reason}" if reason else event, call)
    count = equal_failures(root) if event == "PostToolUseFailure" else 0
    if count >= SAME:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": ADVICE.format(count=count)}}))


if __name__ == "__main__":
    main()
