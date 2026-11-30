#!/usr/bin/env python3
"""PreToolUse on Write|Edit|MultiEdit|NotebookEdit: keep secrets out of tracked files.

Blocks (exit 2) a write to a file that git does not ignore when the text matches a known secret
pattern or the file name is secret-shaped (.env, *.pem, ...). A git-ignored target is allowed.
The reason names the kind of secret and the file, never the value. Off when
`profile.gates.secrets_guard` is false.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from _common import block, project_root, profile, read_input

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


def secret_shaped(name: str) -> bool:
    lower = name.lower()
    if lower in (".env.example", ".env.sample"):
        return False
    return lower == ".env" or lower.startswith(".env.") or any(Path(lower).match(p) for p in SECRET_NAMES)


def written_text(tool_input: dict) -> str:
    parts = [tool_input.get(k) for k in ("content", "new_string", "new_source")]
    parts += [e.get("new_string") for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def main() -> None:
    data = read_input()
    root = project_root(data)
    if not profile(root).get("gates", {}).get("secrets_guard", True):
        return
    tool_input = data.get("tool_input") or {}
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not raw:
        return
    path = Path(raw) if Path(raw).is_absolute() else root / raw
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
          "Put the secret in a git-ignored file (for example .env or keys.env) and read it from there.",
          root=root, tool=str(data.get("tool_name") or ""), key=shown, event="guard_secrets")


if __name__ == "__main__":
    main()
