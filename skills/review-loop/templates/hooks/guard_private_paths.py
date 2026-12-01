#!/usr/bin/env python3
"""PreToolUse on Read, Grep, Glob and Bash: keep the agent out of the paths that hold real user data.

`profile.merge.private_paths` lists the patterns (`data/users/**`). A Read, Grep or Glob that names one, or a Bash
command with a word or a quoted fragment that does, is blocked (exit 2). The guard is on when
`profile.isolation.private_guard` is `always` (production), or `on_real_user_data` and `isolation.real_user_data` is
true (a prototype once testers' data exists). With `prose`, or an empty list, it allows everything.
Answers: spec P2-15: a prototype or a product that holds real user data must not hand it to a model; the rule was prose.
The limit is the one of guard_secrets: a path built at run time gets past the text, and the Bash sandbox is what holds.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from _common import block, command_key, hook_cwd, matches_any, profile, project_root, read_input, segments

FRAGMENT = re.compile(r"[\"'(),:=]")
WILD = re.compile(r"[*?\[]")


def active(prof: dict) -> bool:
    isolation = prof.get("isolation") or {}
    mode = isolation.get("private_guard")
    return mode == "always" or (mode == "on_real_user_data" and isolation.get("real_user_data") is True)


def is_private(token: str, cwd: Path, root: Path, patterns: list[str]) -> bool:
    if not token or token.startswith("-") or token.startswith("~"):
        return False
    literal = token
    wild = WILD.search(token)
    if wild:  # a glob names a folder: test the folder it starts in
        literal = token[:wild.start()].rsplit("/", 1)[0] if "/" in token[:wild.start()] else ""
        if not literal:
            return False
    path = Path(literal) if os.path.isabs(literal) else cwd / literal
    try:
        rel = Path(os.path.normpath(path)).relative_to(os.path.normpath(root)).as_posix()
    except ValueError:
        return False
    return matches_any(rel, patterns) or matches_any(rel + "/x", patterns)

def candidates(tool: str, tool_input: dict) -> list[str]:
    if tool == "Bash":
        command = str(tool_input.get("command") or "")
        found: list[str] = []
        for words in segments(command) or [command.split()]:
            for word in words:
                found.append(word)
                found += FRAGMENT.split(word)
        return found
    return [str(tool_input[k]) for k in ("file_path", "path", "pattern", "glob") if tool_input.get(k)]


def main() -> None:
    data = read_input()
    root = project_root(data)
    prof = profile(root)
    patterns = [p for p in (prof.get("merge") or {}).get("private_paths") or [] if isinstance(p, str)]
    if not patterns or not active(prof):
        return
    tool = str(data.get("tool_name") or "")
    tool_input = data.get("tool_input") or {}
    cwd = hook_cwd(data)
    for token in candidates(tool, tool_input):
        if is_private(token, cwd, root, patterns):
            block("That path holds real user data (profile.merge.private_paths). Work from fixtures, or ask the builder "
                  "with studio.py ask \"<question>\" --interrupt security.",
                  root=root, tool=tool, key=command_key(str(tool_input.get("command") or token)), event="private_paths")


if __name__ == "__main__":
    main()
