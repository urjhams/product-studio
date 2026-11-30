#!/usr/bin/env python3
"""PreToolUse on Write|Edit|MultiEdit|NotebookEdit and on Bash: keep secrets out of tracked files and out of reach.

Write and edit: blocks (exit 2) a write to a file that git does not ignore when the text matches a known secret
pattern or the file name is secret-shaped (.env, *.pem, ...). A git-ignored target is allowed. The reason names
the kind of secret and the file, never the value. Off when `profile.gates.secrets_guard` is false.

Every tool: blocks a write, and on Bash any read or write, of a path the project's `Read(...)` and `Edit(...)`
deny rules name (`.env`, `~/.ssh/**`, `AuthKey_*.p8`, ...). The list has one source, the deny rules in
`.claude/settings.json`. This check has no off switch, as the rules have none.
Answers: a deny rule stops the Read and Edit tools but not a Bash subprocess reading the file (Claude Code docs,
sandboxing and permissions, 2026-11-30); a model-based guard missed 17% of overeager actions (spec P0-6, CV-10).
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
from pathlib import Path

from _common import block, glob_match, project_root, profile, read_input, segments

PATTERNS = [
    ("AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("private key block", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("GitHub token", r"gh[pousr]_[A-Za-z0-9]{36,}"),
    ("Slack token", r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    ("Google API key", r"AIza[0-9A-Za-z_-]{35}"),
    ("API secret key (sk-)", r"sk-[A-Za-z0-9_-]{20,}"),
    ("hard-coded credential", r'(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*["\'][A-Za-z0-9_\-/+]{24,}["\']'),
]
SECRET_NAMES = ["*.pem", "*.p8", "*.p12", "keys.env", "credentials.json"]
EXAMPLES = (".env.example", ".env.sample")  # templates with no values: readable and writable
RULE = re.compile(r"(?:Read|Edit)\((.+)\)")


def secret_shaped(name: str) -> bool:
    lower = name.lower()
    if lower in EXAMPLES:
        return False
    return lower == ".env" or lower.startswith(".env.") or any(Path(lower).match(p) for p in SECRET_NAMES)


def written_text(tool_input: dict) -> str:
    parts = [tool_input.get(k) for k in ("content", "new_string", "new_source")]
    parts += [e.get("new_string") for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def denied_patterns(root: Path) -> list[str]:
    """The paths of the Read and Edit deny rules, from the settings of the checkout and of the project directory."""
    found: list[str] = []
    for base in {root, Path(os.environ.get("CLAUDE_PROJECT_DIR") or root)}:
        try:
            deny = json.loads((base / ".claude/settings.json").read_text()).get("permissions", {}).get("deny", [])
        except (OSError, ValueError, AttributeError):
            continue
        for rule in deny if isinstance(deny, list) else []:
            match = RULE.fullmatch(str(rule))
            if match and match.group(1) not in found:
                found.append(match.group(1))
    return found


def absolute(pattern: str, root: Path) -> str:
    """A rule path as the host reads it: ~/ is home, // is the file system root, a gitignore pattern with no slash or
    a leading **/ matches at any depth (anywhere, which is wider than the host and the safe direction), any other
    is under the project."""
    if pattern.startswith("~/"):
        return str(Path.home()) + pattern[1:]
    if pattern.startswith("//"):
        return pattern[1:]
    if pattern.startswith("**/") or "/" not in pattern:
        return "**/" + pattern.removeprefix("**/")
    return str(root) + "/" + pattern.removeprefix("./").lstrip("/")


def denied(path: str, patterns: list[str], root: Path, cwd: Path) -> str:
    """The deny pattern this path falls under, or "". A directory falls under it when a file inside it would."""
    expanded = re.sub(r"^(\$HOME|\$\{HOME\}|~)(?=/|$)", lambda _: str(Path.home()), path)
    full = os.path.normpath(expanded if os.path.isabs(expanded) else os.path.join(cwd, expanded))
    if Path(full).name.lower() in EXAMPLES:
        return ""
    for pattern in patterns:
        if any(glob_match(candidate, absolute(pattern, root)) for candidate in (full, full + "/x")):
            return pattern
    return ""


def words(command: str) -> list[str]:
    """Every word of the command that could name a path: arguments, redirect targets, --opt=value and @file."""
    found = [word for simple in (segments(command) or [command.split()]) for word in simple]
    pieces = [part for word in found for part in (word, word.split("=", 1)[-1], word.lstrip("@<>"))]
    return [part for part in dict.fromkeys(pieces) if part]


def bash_secret(command: str, patterns: list[str], root: Path, cwd: Path) -> str:
    for word in words(command):
        # A glob is expanded the way the shell would, so `cat .en*` is the same read as `cat .env`.
        matches = glob.glob(os.path.join(cwd, os.path.expanduser(word))) if glob.has_magic(word) else []
        for candidate in [word, *matches]:
            pattern = denied(candidate, patterns, root, cwd)
            if pattern:
                return pattern
    return ""


def main() -> None:
    data = read_input()
    root = project_root(data)
    tool = str(data.get("tool_name") or "")
    tool_input = data.get("tool_input") or {}
    patterns = denied_patterns(root)
    if tool == "Bash":
        cwd = Path(data.get("cwd") or root)
        pattern = bash_secret(str(tool_input.get("command") or ""), patterns, root, cwd)
        if pattern:
            block(f"Blocked: this command reads or writes a path the deny rules protect ({pattern}). Keys reach scripts "
                  "as environment variables the runner injects, never as files an agent opens. If a task needs a key, "
                  "ask the builder.", root=root, tool=tool, key=pattern, event="guard_secrets")
        return
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not raw:
        return
    path = Path(raw) if Path(raw).is_absolute() else root / raw
    pattern = denied(str(path), patterns, root, root)
    if pattern:
        block(f"Blocked: {path.name} is under a deny rule ({pattern}): an agent never writes a key file. Ask the builder.",
              root=root, tool=tool, key=pattern, event="guard_secrets")
    if not profile(root).get("gates", {}).get("secrets_guard", True):
        return
    ignored = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", str(path)], capture_output=True).returncode == 0
    if ignored:
        return
    text = written_text(tool_input)
    kinds = [kind for kind, pattern in PATTERNS if re.search(pattern, text)]
    if secret_shaped(path.name):
        kinds.append("secret-shaped file name")
    if not kinds:
        return
    try:
        shown = str(path.resolve().relative_to(root.resolve()))
    except (ValueError, OSError):
        shown = path.name
    block(f"Blocked: {', '.join(kinds)} in {shown}, which git does not ignore. "
          "The builder keeps keys in a git-ignored file such as .env, which agents cannot open; scripts read them from the environment.",
          root=root, tool=tool, key=shown, event="guard_secrets")


if __name__ == "__main__":
    main()
