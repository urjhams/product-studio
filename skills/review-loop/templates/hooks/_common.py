"""Shared by the Product Studio hooks in this directory. Standard library only.

A hook blocks by writing the reason to stderr and exiting 2: that is the one form
every blocking event honours. Exit 1 does not block, so a policy hook never uses it.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_FILE = ".product-studio/project.json"
TEAM_FILE = ".product-studio/team.json"
FRICTION_FILE = ".product-studio/friction.jsonl"


def read_input() -> dict[str, Any]:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def git(root: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def hook_cwd(data: dict[str, Any]) -> Path:
    return Path(data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or ".")


def project_root(data: dict[str, Any]) -> Path:
    """The checkout Claude is working in. In a worktree that is `cwd`, not CLAUDE_PROJECT_DIR."""
    start = hook_cwd(data)
    top = git(start, "rev-parse", "--show-toplevel")
    return Path(top) if top else start


def load_json(root: Path, relative: str) -> dict[str, Any]:
    try:
        loaded = json.loads((root / relative).read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def profile(root: Path) -> dict[str, Any]:
    return load_json(root, PROJECT_FILE).get("profile", {})


def glob_match(path: str, pattern: str) -> bool:
    """`**` crosses directories, `*` stays inside one. Case-insensitive, like macOS."""
    regex = re.escape(pattern).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, path, re.IGNORECASE) is not None


def matches_any(path: str, patterns: list[str]) -> bool:
    return any(glob_match(path, pattern) for pattern in patterns)


def log_friction(root: Path, event: str, tool: str, key: str, reason: str) -> None:
    """Append one line. A repeated block is a rule that is missing, and `studio.py friction` finds it."""
    try:
        path = root / FRICTION_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "event": event,
                 "tool": tool, "key": " ".join(key.split())[:80], "reason": " ".join(reason.split())[:300]}
        with path.open("a") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # logging never breaks the hook that called it


def block(reason: str, *, root: Path | None = None, tool: str = "", key: str = "", event: str = "hook-block") -> None:
    if root is not None:
        log_friction(root, event, tool, key, reason)
    print(reason, file=sys.stderr)
    raise SystemExit(2)


OPERATORS = set("();&|<>")
WRAPPERS = {"env", "command", "sudo", "nohup", "time", "exec", "builtin", "nice", "xargs"}
SHELLS = {"sh", "bash", "zsh", "dash", "eval"}


def named(word: str, name: str) -> bool:
    """True when the word is that program, however it is spelled: `gh`, `/opt/homebrew/bin/gh`."""
    return os.path.basename(word) == name


def segments(command: str) -> list[list[str]] | None:
    """Split a shell line into simple commands, each a list of words.

    Quoted text stays inside one word, so a 'gh pr merge' in a commit message is never
    taken for a command. A string handed to a shell (sh -c, eval) is opened and scanned
    too. Returns None when the quotes do not balance: the caller then matches the raw
    text, because over-blocking is the safe direction for a guard.
    """
    lexer = shlex.shlex(command.replace("`", " ; ").replace("\n", " ; "), posix=True, punctuation_chars="();&|<>")
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return None
    found: list[list[str]] = []
    current: list[str] = []
    for word in words + [";"]:
        if word and set(word) <= OPERATORS:
            if current:
                found.append(current)
            current = []
        elif word != "$":
            current.append(word)
    cleaned: list[list[str]] = []
    for words in found:
        index = 0
        while index < len(words) and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index])
                                      or os.path.basename(words[index]) in WRAPPERS or words[index].startswith("-")):
            index += 1
        simple = words[index:]
        if not simple:
            continue
        cleaned.append(simple)
        for word in simple[1:]:
            # A string handed to a shell runs, and so does a command substitution inside quotes.
            inner = [word] if os.path.basename(simple[0]) in SHELLS and " " in word else re.findall(r"\$\(([^()]*)\)", word)
            for text in inner:
                cleaned.extend(segments(text) or [text.split()])
    return cleaned


def has_run(words: list[str], run: tuple[str, ...]) -> bool:
    """True when the words contain this run in order, side by side, anywhere."""
    size = len(run)
    return any(tuple(words[index:index + size]) == run for index in range(len(words) - size + 1))


def command_key(command: str) -> str:
    """The first words of a command, enough to recognise the same block twice."""
    words = command.strip().split()
    return " ".join(words[:3])
