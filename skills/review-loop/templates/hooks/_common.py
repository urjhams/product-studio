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


def log_friction(root: Path, event: str, tool: str, key: str, reason: str, call: str = "") -> None:
    """Append one line. A repeated block is a rule that is missing, and `studio.py friction` finds it."""
    try:
        path = root / FRICTION_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "event": event,
                 "tool": tool, "key": " ".join(key.split())[:80], "reason": " ".join(reason.split())[:300]}
        if call:
            entry["call"] = call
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


HEREDOC_DATA = {"cat", "git"}  # programs that read a here-document as data, never as commands
WORD_END = set(" \t\n;&|()<>")
ANSI_C = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "v": "\v",
          "\\": "\\", "'": "'", '"': '"', "?": "?"}


def ansi_c(command: str, index: int) -> tuple[str, int] | None:
    """The text of a `$'...'` word that opens at index (its quote), as the shell expands it, and where the word ends.
    None when it does not close."""
    out: list[str] = []
    while index + 1 < len(command):
        index += 1
        char = command[index]
        if char == "'":
            return "".join(out), index + 1
        if char != "\\" or index + 1 >= len(command):
            out.append(char)
            continue
        index += 1
        code = command[index]
        number = None
        if code in "xuU":
            digits = re.match(r"[0-9A-Fa-f]{1,%d}" % {"x": 2, "u": 4, "U": 8}[code], command[index + 1:])
            if digits:
                number, index = int(digits.group(0), 16), index + digits.end()
        elif code in "01234567":
            digits = re.match(r"[0-7]{1,3}", command[index:])
            number, index = int(digits.group(0), 8), index + digits.end() - 1
        elif code == "c" and index + 1 < len(command):
            number, index = ord(command[index + 1]) & 31, index + 1
        if number is not None:
            out.append(chr(min(number, 0x10FFFF)))
        else:
            out.append(ANSI_C.get(code, "\\" + code))
    return None


def shell_text(command: str) -> str:
    """The line as the shell reads it, for scan: comments dropped, a line continuation joined, a backtick
    substitution written as `$( )`, and the body of a quoted here-document fed to cat or git dropped, since nothing
    in it runs (the Claude Code commit form `git commit -m "$(cat <<'EOF' ... EOF)"`). Anything it cannot read is
    kept as text, which only blocks more."""
    out: list[str] = []
    modes = ["code"]  # code, sub (inside $( )), tick (inside backticks), single, double
    depth = [0]
    start = 0  # where the current simple command starts in out
    pending: list[tuple[str, bool]] = []
    index = 0
    while index < len(command):
        char, mode = command[index], modes[-1]
        after = command[index + 1:index + 2]
        index += 1
        if mode == "single":
            if char == "'":
                modes.pop()
            out.append(char)
            continue
        if char == "\\" and after == "\n":
            index += 1  # a line continuation
            continue
        if mode == "double":
            if char == "\\":
                out.append(char + after)
                index += 1
            elif char == '"':
                modes.pop()
                out.append(char)
            elif char == "$" and after == "(":
                modes.append("sub")
                depth.append(0)
                out.append("$(")
                index += 1
                start = len(out)
            elif char == "`":
                modes.append("tick")
                out.append("$(")
                start = len(out)
            else:
                out.append(char)
            continue
        if char == "\\" and after == "`":
            char, after = "`", command[index + 1:index + 2]  # an escaped backtick still opens or closes one: over-blocking is safe
            index += 1
        elif char == "\\":
            out.append(char + after)
            index += 1
            continue
        if char == "$" and after == "'":
            expanded = ansi_c(command, index)
            if expanded is not None:  # `$'--ad\x6din'` is `--admin` to the shell
                out.append("'" + expanded[0].replace("'", "'\"'\"'") + "'")
                index = expanded[1]
                continue
        elif char == "$" and after == '"':
            continue  # `$"..."` is a double-quoted word the shell may translate: the same word here
        if char == "#" and (not out or out[-1][-1:] in WORD_END):
            while index < len(command) and command[index] != "\n":
                index += 1  # a comment, to the end of its line
            continue
        if char in "'\"":
            modes.append("single" if char == "'" else "double")
            out.append(char)
        elif char == "`":
            if mode == "tick":
                modes.pop()
                out.append(" ) ")
            else:
                modes.append("tick")
                out.append(" $( ")
            start = len(out)
        elif char == "$" and after == "(":
            modes.append("sub")
            depth.append(0)
            out.append("$(")
            index += 1
            start = len(out)
        elif char == "(" and mode == "sub":
            depth[-1] += 1
            out.append(char)
        elif char == ")" and mode == "sub" and depth[-1] == 0:
            modes.pop()
            depth.pop()
            out.append(char)
            start = len(out)
        elif char == "<" and after == "<" and command[index + 1:index + 2] != "<" and out[-1:] != ["<"]:
            found = re.match(r"<(-?)[ \t]*([^\s;&|()<>]+)", command[index:])
            if not found:
                out.append(char)
                continue
            raw = found.group(2)
            index += found.end()
            out.append("<<" + found.group(1) + " " + raw)
            reader = strip_prefix("".join(out[start:]).split())
            if re.search(r"['\"\\]", raw) and reader and os.path.basename(reader[0]) in HEREDOC_DATA:
                pending.append((raw.replace("'", "").replace('"', "").replace("\\", ""), found.group(1) == "-"))
        elif char == "\n" and pending:
            out.append(char)
            start = len(out)
            for delimiter, tabs in pending:
                lines = command[index:].split("\n")
                ends = [number for number, line in enumerate(lines) if (line.lstrip("\t") if tabs else line) == delimiter]
                if ends:  # no end line: the body stays as text
                    index += sum(len(line) + 1 for line in lines[:ends[0] + 1])
            pending = []
        else:
            out.append(char)
            if char in ";&|()\n":
                start = len(out)
    return "".join(out)


def scan(command: str) -> tuple[list[tuple[list[str], bool]], bool] | None:
    """Split a line into simple commands, each with whether a pipe or a redirect from a file feeds it, and whether the
    line has a here-string or a here-document. None when the quotes do not balance.

    A command substitution in the place of the command word, as in `$(which gh) pr merge`, leaves a `$` as the first
    word of what follows it, so the guards read that command as one named by a variable."""
    lexer = shlex.shlex(shell_text(command).replace("\n", " ; "), posix=True, punctuation_chars="();&|<>")
    lexer.whitespace_split = True
    lexer.commenters = ""  # shell_text dropped the comments; a `#` inside a word is not one
    try:
        words = list(lexer)
    except ValueError:
        return None
    found: list[tuple[list[str], bool]] = []
    current: list[str] = []
    piped = fed = leads = False
    opened: list[bool] = []  # for each open parenthesis: is it a substitution in the place of the command word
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
            named_by = False
            for char in word:
                if char == "(":
                    opened.append(leads)
                    leads = False
                elif char == ")":
                    named_by = opened.pop() if opened else False
                else:
                    named_by = False
            if named_by:
                current = ["$"]
        elif word == "$":
            leads = all(os.path.basename(word) == "timeout" or re.fullmatch(r"[\d.]+[smhd]?", word) for word in strip_prefix(current))
        else:
            leads = False
            current.append(word)
    simple = [(strip_prefix(words), piped) for words, piped in found]
    return [(words, piped) for words, piped in simple if words and words != ["$"]], fed


def inner_texts(simple: list[str]) -> list[str]:
    """Text that runs inside a simple command: a string handed to a shell, or a command substitution in a word."""
    texts: list[str] = []
    after = simple.index("--") + 1 if "--" in simple else 0
    if after and any(os.path.basename(word) in ("heavy", "heavy.py") for word in simple[:after]):  # studio.py heavy -- <command>
        texts.append(simple[after] if len(simple) == after + 1 else shlex.join(simple[after:]))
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
            cleaned.extend(words for words in segments(text) or [text.split()] if words)  # `bash -c "  "` holds no command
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


GH_VALUE_FLAGS = {"-R", "--repo", "--hostname"}
GH_FLAGS_ALONE = {"-h", "--help", "--version"}
API_VALUE_FLAGS = {"--method", "--field", "--raw-field", "--input", "--header", "--jq", "--template", "--cache", "--preview", "--hostname"}


def gh_args(words: list[str]) -> list[str] | None:
    """The words after gh in a simple command, or None when it is not a gh command."""
    for index, word in enumerate(words):
        if named(word, "gh"):
            return words[index + 1:]
    if words[0].startswith("$"):
        return words[1:]  # `$GH pr merge`, and `$(which gh) pr merge`, which scan leaves as `$ pr merge`
    return None


def subcommand(args: list[str], eager: bool = False) -> list[str]:
    """gh's subcommand path: the words that are neither a flag nor the value of one that takes a value.

    Plain, only -R, --repo and --hostname take a value. Eager reads it as gh does while it looks for the subcommand:
    any `-x` or `--name` with no `=`, other than --help and --version, takes the next word, so `gh -X DELETE api` is
    an api call."""
    path: list[str] = []
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in GH_VALUE_FLAGS or (eager and arg.startswith("-") and "=" not in arg and arg not in GH_FLAGS_ALONE
                                       and (len(arg) == 2 or arg.startswith("--"))):
            skip = True
        elif not arg.startswith("-"):
            path.append(arg)
    return path


def gh_paths(args: list[str]) -> list[list[str]]:
    """Both readings of the subcommand path. A rule that matches either one holds: over-blocking is the safe side."""
    plain, eager = subcommand(args), subcommand(args, eager=True)
    return [plain] if plain == eager else [plain, eager]


def api_call(args: list[str]) -> tuple[str, bool, bool, str]:
    """A gh api call as (method, fields, upload, endpoint): -X and --method in any spelling, -f, -F and --field, read
    from every flag of the call, those before `api` too (`gh -X DELETE api ...`). The endpoint is the first plain word
    after `api`."""
    first = args.index("api")
    method, fields, upload, endpoint = "", False, False, ""
    index = 0
    while index < len(args):
        word = args[index]
        index += 1
        name, equals, value = word.partition("=")
        if index - 1 == first:
            continue
        if word.startswith("--"):
            if name == "--method":
                method = value if equals else (args[index] if index < len(args) else "")
            fields = fields or name in ("--field", "--raw-field")
            upload = upload or name == "--input"
            if not equals and name in API_VALUE_FLAGS:
                index += 1
        elif word.startswith("-") and len(word) > 1:
            for position, letter in enumerate(word[1:], 1):
                if letter in "fFXqtHp":  # these take a value: the rest of the word, or the next word
                    value = word[position + 1:].lstrip("=") if letter == "X" else word[position + 1:]
                    if not value:
                        value = args[index] if index < len(args) else ""
                        index += 1
                    fields = fields or letter in "fF"
                    method = value if letter == "X" else method
                    break
        elif not endpoint and index - 1 > first:
            endpoint = word
    return method, fields, upload, endpoint


def has_run(words: list[str], run: tuple[str, ...]) -> bool:
    """True when the words contain this run in order, side by side, anywhere."""
    size = len(run)
    return any(tuple(words[index:index + size]) == run for index in range(len(words) - size + 1))


def command_key(command: str) -> str:
    """The first words of a command, enough to recognise the same block twice."""
    words = command.strip().split()
    return " ".join(words[:3])
