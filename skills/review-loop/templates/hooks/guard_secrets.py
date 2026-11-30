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

On Bash it reads the words of each command and also every quoted string and every fragment between quotes,
parentheses, commas and colons, so a path inside an interpreter one-liner is seen. It follows `cd <dir>` and
`-C <dir>` when it resolves later paths, and expands `~`, `~user`, `$HOME`, `${HOME}` and `$USER`. A recursive
read, copy or archive of a directory (`cp -r`, `tar`, `zip`, `rsync`, `scp -r`, `grep -r`, `rg` with `--hidden`,
`--no-ignore` or `-u`) is refused when the directory holds a file a deny rule names, found by a walk that stops at
the first hit, skips `.git` and `node_modules`, and gives up (and allows) after 20,000 entries.
Answers: the independent review of P0 read `.env` and `~/.ssh` past this hook eight ways (review of P0, F6).
The limit: a guard on the command text cannot be complete (a variable, a script file, a program that builds the path
at run time). The sandbox is what holds, and an event or a prototype without real user data runs with no sandbox.
"""
from __future__ import annotations

import getpass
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
FRAGMENT = re.compile(r"[\"'(),:]")  # what separates a path from the code around it in a one-liner
WALK_LIMIT = 20_000
WALK_SKIP = {".git", "node_modules"}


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


def expand(path: str) -> str:
    """The path the shell would pass: $HOME, ${HOME}, $USER and ${USER} anywhere, ~ and ~user at the start."""
    user = os.environ.get("USER") or getpass.getuser()
    path = re.sub(r"\$(?:\{(HOME|USER)\}|(HOME|USER)(?![A-Za-z0-9_]))",
                  lambda found: str(Path.home()) if (found.group(1) or found.group(2)) == "HOME" else user, path)
    if path == f"~{user}" or path.startswith(f"~{user}/"):
        return str(Path.home()) + path[len(user) + 1:]
    return os.path.expanduser(path) if path.startswith("~") else path


def denied(path: str, patterns: list[str], root: Path, cwd: Path) -> str:
    """The deny pattern this path falls under, or "". A directory falls under it when a file inside it would."""
    expanded = expand(path)
    full = os.path.normpath(expanded if os.path.isabs(expanded) else os.path.join(cwd, expanded))
    if Path(full).name.lower() in EXAMPLES:
        return ""
    for pattern in patterns:
        if any(glob_match(candidate, absolute(pattern, root)) for candidate in (full, full + "/x")):
            return pattern
    return ""


def pieces(word: str) -> list[str]:
    """What in one word could name a path: the word, the value of --opt=value, and an @file or redirect target."""
    return [part for part in dict.fromkeys((word, word.split("=", 1)[-1], word.lstrip("@<>"))) if part]


def located(command: str, cwd: Path) -> list[tuple[list[str], Path]]:
    """Each simple command with the directory it runs in, following `cd` and `pushd` along the line."""
    found: list[tuple[list[str], Path]] = []
    here = cwd
    for simple in segments(command) or [command.split()]:
        if simple and os.path.basename(simple[0]) in ("cd", "pushd"):
            target = next((word for word in simple[1:] if not word.startswith("-")), "~")
            here = Path(os.path.normpath(os.path.join(here, expand(target))))
        found.append((simple, here))
    return found


def placed(simple: list[str], here: Path) -> list[tuple[str, Path]]:
    """Each word with the directory it is read from: after `-C <dir>` (git, tar, make) that directory."""
    found: list[tuple[str, Path]] = []
    for index, word in enumerate(simple):
        found.append((word, here))
        if word == "-C" and index + 1 < len(simple):
            here = Path(os.path.normpath(os.path.join(here, expand(simple[index + 1]))))
    return found


def words(command: str) -> list[str]:
    """Every word of the command that could name a path: arguments, redirect targets, --opt=value and @file."""
    found = [word for simple in (segments(command) or [command.split()]) for word in simple]
    return [part for part in dict.fromkeys(part for word in found for part in pieces(word))]


def fragments(command: str) -> list[str]:
    """Every quoted string and every fragment between quotes, parentheses, commas and colons: `open('.env')` names .env."""
    return [part for part in dict.fromkeys(part.strip() for part in FRAGMENT.split(command)) if part]


def bash_secret(command: str, patterns: list[str], root: Path, cwd: Path) -> str:
    places = located(command, cwd)
    checks = [(part, base) for simple, here in places for word, base in placed(simple, here) for part in pieces(word)]
    folders = list(dict.fromkeys([cwd] + [here for _, here in places]))
    checks += [(part, folder) for part in fragments(command) for folder in folders]
    for word, base in dict.fromkeys(checks):
        # A glob is expanded the way the shell would, so `cat .en*` is the same read as `cat .env`.
        matches = glob.glob(os.path.join(base, expand(word))) if glob.has_magic(word) else []
        for candidate in [word, *matches]:
            pattern = denied(candidate, patterns, root, base)
            if pattern:
                return pattern
    return ""


def recursive(name: str, options: list[str]) -> bool:
    """True when this command reads, copies or archives a directory operand whole."""
    short = "".join(option[1:] for option in options if option.startswith("-") and not option.startswith("--"))
    if name in ("tar", "zip", "rsync"):
        return True
    if name == "cp":
        return bool(set(short) & set("rRa")) or any(option in ("--recursive", "--archive") for option in options)
    if name == "scp":
        return "r" in short
    if name in ("grep", "egrep", "fgrep"):
        return bool(set(short) & set("rR")) or any(option in ("--recursive", "--dereference-recursive") for option in options)
    if name == "rg":  # rg is recursive, but skips hidden and git-ignored files unless told not to
        return "u" in short or any(option == "--hidden" or option.startswith("--no-ignore") for option in options)
    return False


def walk(top: Path, patterns: list[str], root: Path) -> str:
    """The deny pattern of the first file under top a rule names, or "". Bounded: it gives up after WALK_LIMIT entries."""
    seen = 0
    for folder, folders, files in os.walk(top):
        folders[:] = [name for name in folders if name not in WALK_SKIP]
        for name in folders + files:
            seen += 1
            if seen > WALK_LIMIT:
                return ""
            pattern = denied(os.path.join(folder, name), patterns, root, root)
            if pattern:
                return pattern
    return ""


def recursive_secret(command: str, patterns: list[str], root: Path, cwd: Path) -> tuple[str, str]:
    """(directory, pattern) for a recursive read, copy or archive of a directory that holds a denied file."""
    for simple, here in located(command, cwd):
        name = os.path.basename(simple[0]) if simple else ""
        words_here = placed(simple, here)[1:]
        if not recursive(name, [word for word, _ in words_here]):
            continue
        operands, skip = [], False
        for word, base in words_here:
            if skip:
                skip = False
            elif word == "-C":
                skip = True  # its value is where the next operands are read from, not an operand
            elif not word.startswith("-"):
                operands.append((word, base))
        if name in ("cp", "scp", "rsync") and len(operands) > 1:
            operands = operands[:-1]  # the last operand is where the copy goes
        if name in ("grep", "egrep", "fgrep", "rg") and len(operands) <= 1:
            operands.append((".", here))  # with no directory named, they search the one they run in
        for word, base in operands:
            folder = Path(os.path.normpath(os.path.join(base, expand(word))))
            pattern = walk(folder, patterns, root) if folder.is_dir() else ""
            if pattern:
                return str(folder), pattern
    return "", ""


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
        folder, pattern = recursive_secret(str(tool_input.get("command") or ""), patterns, root, cwd)
        if pattern:
            block(f"Blocked: this command reads, copies or archives {folder} whole, and it holds a file the deny rules "
                  f"protect ({pattern}). Search with git grep, which reads only tracked files, or name the files you need.",
                  root=root, tool=tool, key=pattern, event="guard_secrets")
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
