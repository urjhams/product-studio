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


def log_friction(root: Path, event: str, tool: str, key: str, reason: str, hook: str = "") -> None:
    """Append one line. A repeated block is a rule that is missing, and `studio.py friction` finds it."""
    try:
        path = root / FRICTION_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "event": event,
                 "tool": tool, "key": " ".join(key.split())[:80], "reason": " ".join(reason.split())[:300]}
        if hook:
            entry["hook"] = hook  # which hook blocked: the instruction audit reads the last day each one fired
        with path.open("a") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # logging never breaks the hook that called it


def block(reason: str, *, root: Path | None = None, tool: str = "", key: str = "", event: str = "hook-block") -> None:
    if root is not None:
        log_friction(root, event, tool, key, reason, hook=Path(sys.argv[0]).stem)
    print(reason, file=sys.stderr)
    raise SystemExit(2)


OPERATORS = set("();&|<>")
WRAPPERS = {"env", "command", "sudo", "nohup", "time", "exec", "builtin", "nice", "xargs"}
SHELLS = {"sh", "bash", "zsh", "dash", "eval"}
STDIN_SHELLS = {"sh", "bash", "zsh", "dash"}
STDIN_SHELL_REASON = ("a shell that reads its commands from standard input hides them from the guards, "
                      "run the commands directly")


def named(word: str, name: str) -> bool:
    """True when the word is that program, however it is spelled: `gh`, `/opt/homebrew/bin/gh`."""
    return os.path.basename(word) == name


def strip_prefix(words: list[str]) -> list[str]:
    """The command itself: past variable assignments, wrappers such as env and sudo, and their options."""
    index = 0
    while index < len(words) and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index]) or words[index] in ("{", "!")
                                  or os.path.basename(words[index]) in WRAPPERS or words[index].startswith("-")):
        index += 1
    return words[index:]


def scan(command: str) -> tuple[list[tuple[list[str], bool]], bool] | None:
    """Split a line into simple commands, each with whether a pipe or a redirect from a file feeds it, and whether the
    line has a here-string or a here-document. None when the quotes do not balance."""
    lexer = shlex.shlex(command.replace("`", " ; ").replace("\n", " ; "), posix=True, punctuation_chars="();&|<>")
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return None
    found: list[tuple[list[str], bool]] = []
    current: list[str] = []
    piped = fed = False
    for word in words + [";"]:
        if word and set(word) <= OPERATORS:
            if current:
                if "<" in word and current[-1] == "0":
                    current = current[:-1]  # `sh 0< file`: the 0 names the descriptor, not a script
                found.append((current, piped or "<" in word))  # a file read on standard input feeds a shell like a pipe
                piped = False
            current = []
            flat = word.replace("(", "").replace(")", "")
            piped = flat in ("|", "|&") or (piped and not flat)
            fed = fed or "<<" in word or "<(" in word
        elif word != "$":
            current.append(word)
    simple = [(strip_prefix(words), piped) for words, piped in found]
    return [(words, piped) for words, piped in simple if words], fed


def inner_texts(simple: list[str]) -> list[str]:
    """Text that runs inside a simple command: a string handed to a shell, or a command substitution in a word."""
    texts: list[str] = []
    for word in simple[1:]:
        texts.extend([word] if os.path.basename(simple[0]) in SHELLS and " " in word else re.findall(r"\$\(([^()]*)\)", word))
    return texts


def segments(command: str) -> list[list[str]] | None:
    """Split a shell line into simple commands, each a list of words.

    Quoted text stays inside one word, so a 'gh pr merge' in a commit message is never
    taken for a command. A string handed to a shell (sh -c, eval) is opened and scanned
    too. Returns None when the quotes do not balance: the caller then matches the raw
    text, because over-blocking is the safe direction for a guard.
    """
    scanned = scan(command)
    if scanned is None:
        return None
    cleaned: list[list[str]] = []
    for simple, _ in scanned[0]:
        cleaned.append(simple)
        for text in inner_texts(simple):
            cleaned.extend(segments(text) or [text.split()])
    return cleaned


def runs_stdin_shell(simple: list[str]) -> bool:
    """A shell with no -c and no script argument reads its commands from standard input."""
    if os.path.basename(simple[0]) not in STDIN_SHELLS:
        return False
    reads_stdin = skip = False
    for arg in simple[1:]:
        if skip:
            skip = False
        elif arg in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            skip = True
        elif arg[:1] in ("-", "+") and not arg.startswith("--"):
            if "c" in arg[1:]:
                return False
            reads_stdin = reads_stdin or "s" in arg[1:]
        elif not arg.startswith("--"):
            return reads_stdin  # the first plain word is the script
    return True


def reads_stdin_shell(command: str) -> bool:
    """True when a pipe, a file, a here-string or a here-document feeds a shell that has no -c and no script to run."""
    scanned = scan(command)
    if scanned is None:
        return False
    found, fed = scanned
    return any((runs_stdin_shell(simple) and (piped or fed)) or any(reads_stdin_shell(text) for text in inner_texts(simple))
               for simple, piped in found)


def has_run(words: list[str], run: tuple[str, ...]) -> bool:
    """True when the words contain this run in order, side by side, anywhere."""
    size = len(run)
    return any(tuple(words[index:index + size]) == run for index in range(len(words) - size + 1))


def command_key(command: str) -> str:
    """The first words of a command, enough to recognise the same block twice."""
    words = command.strip().split()
    return " ".join(words[:3])
