#!/usr/bin/env python3
"""PreToolUse on Bash: deny a command that runs a paid script the builder has not cleared.

A paid script carries a label in its first 40 lines: `# studio:paid <usd>` (also `//` and `--` comments).
The command is read the way the other Bash guards read it, and every word that names a file inside the project is
opened. A labelled script runs only when `.product-studio/paid-ok` names it, one project-relative path per line
(text after `#` is a note). The builder writes that file; this hook never does, and the agent asks first with
`studio.py ask "<question>" --interrupt money`. Off when `profile.budget.paid_guard` is false (production turns it on).
Answers: spec P2-15 and CV-7: no irreversible or paid action outside its budget rule.
A Bash command that names the marker file in any way (a redirect, tee, cp, mv, sed, a one-liner) is denied too.
The limit: an agent that edits the label out of a script is not seen by this guard; in production that script change is a pull request the lenses read.
A script that starts another paid script, or a program that builds the path at run time, is not seen either.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from _common import block, command_key, hook_cwd, profile, project_root, read_input, segments

LABEL = re.compile(r"^\s*(?:#|//|--)\s*studio:paid\s+\$?([0-9]+(?:\.[0-9]+)?)\b")
MARKER = ".product-studio/paid-ok"
HEAD_LINES = 40
MAX_BYTES = 1_000_000


def paid_label(path: Path) -> str | None:
    """The labelled amount in a script's first lines, or None."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            return None
        with path.open(errors="ignore") as handle:
            for _, line in zip(range(HEAD_LINES), handle):
                found = LABEL.match(line)
                if found:
                    return found.group(1)
    except OSError:
        pass
    return None


def cleared(root: Path) -> set[str]:
    try:
        lines = (root / MARKER).read_text().splitlines()
    except OSError:
        return set()
    return {Path(line.split("#", 1)[0].strip()).as_posix().removeprefix("./") for line in lines if line.split("#", 1)[0].strip()}


def main() -> None:
    data = read_input()
    root = project_root(data)
    if not (profile(root).get("budget") or {}).get("paid_guard"):
        return
    command = str((data.get("tool_input") or {}).get("command") or "")
    cwd = hook_cwd(data)
    allowed = cleared(root)
    for words in segments(command) or [command.split()]:
        for word in words:
            if any(os.path.basename(part) == os.path.basename(MARKER) for part in re.split(r"[\"'(),:=;&|<>]", word)):
                block(f"{MARKER} is the builder's approval to spend money. The builder writes that file themselves, outside the session; "
                      f"ask with studio.py ask \"<question>\" --interrupt money.",
                      root=root, tool="Bash", key=command_key(command), event="paid_run")
            if not word or word.startswith("-"):
                continue
            path = (cwd / word) if not Path(word).is_absolute() else Path(word)
            try:
                rel = path.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                continue
            usd = paid_label(root / rel)
            if usd is not None and rel not in allowed:
                block(f"{rel} is a paid script (labelled {usd} USD) and the builder has not cleared it. Ask with "
                      f"studio.py ask \"<question>\" --interrupt money. The builder clears it by naming the script in {MARKER}.",
                      root=root, tool="Bash", key=command_key(command), event="paid_run")


if __name__ == "__main__":
    main()
