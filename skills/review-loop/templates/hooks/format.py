#!/usr/bin/env python3
"""PostToolUse on Write|Edit|MultiEdit: run the project's formatter on the file just written.

Enforces nothing and never blocks. Runs `profile.gates.format_cmd` (with `{file}` replaced)
when `profile.gates.format` is true. Skips files outside the project root or missing on disk.
"""
from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from _common import profile, project_root, read_input


def main() -> None:
    data = read_input()
    root = project_root(data)
    gates = profile(root).get("gates", {})
    command = gates.get("format_cmd") or ""
    if not gates.get("format") or not str(command).strip():
        return
    raw = (data.get("tool_input") or {}).get("file_path")
    if not raw:
        return
    try:
        target = Path(raw)
        target = (target if target.is_absolute() else root / target).resolve()
        target.relative_to(root.resolve())
    except (ValueError, OSError):
        return  # outside the project root
    if not target.is_file():
        return
    try:
        argv = [part.replace("{file}", str(target)) for part in shlex.split(str(command))]
        subprocess.run(argv, cwd=root, capture_output=True, timeout=20)
    except (ValueError, OSError, subprocess.SubprocessError):
        pass  # a missing or slow formatter never blocks an edit


if __name__ == "__main__":
    main()
