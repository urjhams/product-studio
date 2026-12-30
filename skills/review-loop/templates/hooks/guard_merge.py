#!/usr/bin/env python3
"""PreToolUse hook for Bash and for file edits: one way to merge, and honest verdicts.

A pull request lands only through `scripts/studio/land.py`, which runs the merge
policy first. This hook blocks every other route: `gh pr merge`, approving a pull
request, every write through `gh api` (an agent reads through it), and changing the two
labels that carry a person's decision (`needs-human` and `human-approved`). `studio.py delegate` is asked, never blocked;
matching command text cannot see every way to run it, so `delegate on` also reads a word from the terminal.

The policy reads review verdicts and the lenses read stored test results (D-094), so those are guarded too: only a lens agent
(`agent_type` starting with `lens-`) may run `verdict.py record`, and nothing
touches the verdict store directly, not even by asking git where its directory is or by working from inside it. A session that could record its own pass
would be reviewing its own work.

It also refuses `land.py auto`, `approved`, `status`, `land`, `checkpoint` and `verify` while the checkout's `scripts/studio` differs
from `origin/<integration>` (D-005): `land.py` hands a pull request's decision to the base branch's copy, which an edited one may not, and `land`
and `checkpoint` (which promotes under a delegate grant of scope release) decide with the checkout's own.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from _common import (STDIN_SHELL_REASON, api_call, block, command_key, gh_args, gh_paths, git, hook_cwd, named, profile, project_root, read_input,
                     reads_stdin_shell, segments)

HUMAN_LABELS = ("needs-human", "human-approved")
READERS = ("git", "grep", "rg", "cat", "ls", "head", "tail", "wc", "diff", "cd")  # they run no script named in their words
STORE = re.compile(r"\.git/studio\b|studio/(verdicts|rounds|stacked|results|mutation|checkpoints|flaky)\b")
GIT_DIR_ASKED = re.compile(r"--(git-common-dir|git-dir|absolute-git-dir)\b")
STORE_PART = re.compile(r"(?<![\w.-])(verdicts|rounds|stacked|results|mutation|checkpoints|flaky)(?![\w.-])")
WRITING_TOOLS = ("Bash", "Write", "Edit", "NotebookEdit")
READ_ONLY = ("gh api is read-only for an agent: it reads through the API (a GET with no fields) and changes "
             "pull requests only through gh pr commands and scripts/studio/land.py")
LENS_ONLY = ("Blocked by the merge guard: only a review lens records a verdict, for the commit it reviewed. "
             "Spawn the lens agent (lens-<name>) and let it record its own.")
ADVICE = "Run `scripts/studio/land.py auto <pr>`: it merges when the policy allows and stacks the pull request when it does not."
PERSONS = re.compile(r"land\.py .*\b(?:approved|promote)\b")  # their ask rules match the start of a command
DECIDES = {"auto", "approved", "status", "land", "checkpoint", "verify"}


def drifted(root: Path, words: list[str]) -> str:
    """D-005: land.py hands a decision to the base branch's copy, but an edited land.py in the checkout may never hand it over."""
    if not (any(named(word, "land.py") for word in words) and DECIDES & set(words)):
        return ""
    integration = profile(root).get("merge", {}).get("integration_branch", "dev")
    changed = git(root, "diff", "--name-only", f"origin/{integration}", "--", "scripts/studio").split()
    # An untracked module runs too: land.py imports from its own folder before the hand-over. A .pyc never blocks.
    changed += [name for name in git(root, "ls-files", "--others", "--", "scripts/studio").split() if name.endswith(".py")]
    return (f"Blocked by the merge guard: scripts/studio in this checkout differs from origin/{integration} ({', '.join(changed[:3])}), "
            f"so this land.py may not hand the decision to the base branch's copy. Run it from a checkout whose scripts/studio "
            f"matches origin/{integration}: a pull request that changes them is stacked for a person from there.") if changed else ""


def api_reason(args: list[str]) -> str:
    """gh api is an allowlist: a GET with no fields passes. A graphql query with fields passes while it is no mutation."""
    method, fields, upload, endpoint = api_call(args)
    if method.upper() not in ("", "GET") or upload:
        return READ_ONLY
    if fields and (endpoint.strip("/") != "graphql" or any(
            "mutation" in arg.lower() or re.search(r"query=[$@]", arg) for arg in args[args.index("api") + 1:])):
        return READ_ONLY  # a query read from a file or a variable could hide a mutation
    return ""


def records_a_verdict(words: list[str]) -> bool:
    """`record` beside a word that names the verdict script or store, glob spellings included."""
    return "record" in words and any(
        "verd" in word.lower() or ("studio/" in word and re.search(r"[*?\[]", word)) for word in words)


GRANT = ("Product Studio: `studio.py delegate` turns the builder's delegate grant on or off and pushes it to the integration "
         "branch. Approving this command is the builder's approval.")


def delegates(words: list[str]) -> bool:
    """`delegate` beside a word that may run studio.py: by name, as a module, through a glob or a variable. Asking too
    often is the safe side."""
    return "delegate" in words and any(named(word, "studio.py") or word == "studio" or word.startswith("$")
                                       or re.search(r"studio/.*[*?\[]", word) for word in words)


def gives_nothing(command: str, parsed: list[list[str]] | None) -> bool:
    """A line of only `studio.py delegate off`, which takes authority away, or `delegate request`, which opens a pull request
    that waits for the builder (D-105). Written plainly: anything the shell has yet to expand is asked."""
    if not parsed or re.search(r"[$`]|[<>]\(", command):
        return False
    plain = [words for words in parsed if words[0] != "cd"]
    runs = [words[1:] if re.fullmatch(r"python[\d.]*", words[0].rsplit("/", 1)[-1]) else words for words in plain]
    return bool(runs) and all(words and named(words[0], "studio.py") and "delegate" in words
                              and words[words.index("delegate") + 1:][:1] in (["off"], ["request"]) for words in runs)


def names_a_grant(command: str, parsed: list[list[str]] | None) -> bool:
    """The command as text, for what the words do not show: `delegate` beside on or off and python or studio (a variable, a
    substitution, a copy of the script, `python3 -c`), or a subcommand of studio.py the shell has yet to expand. A line
    of readers only, such as a commit message, is not asked. Text matching is never complete: `delegate on` also reads a
    word from the terminal."""
    if re.search(r"studio\.py['\"]?\s+(?:--dir[= ]\s*\S+\s+)?['\"]?[$`]", command):
        return True
    text = command.lower()
    if not ("delegate" in text and re.search(r"(?<![\w-])(on|off)(?![\w-])", text) and re.search(r"python|studio", text)):
        return False
    return parsed is None or any(words[0].rsplit("/", 1)[-1] not in READERS for words in parsed)


def ask(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": reason}}))


def check(words: list[str]) -> str:
    args = gh_args(words)
    if args is None:
        return ""
    return next((reason for reason in (rule(path, args) for path in gh_paths(args)) if reason), "")


def rule(path: list[str], args: list[str]) -> str:
    if path[:2] == ["pr", "merge"]:
        return "a direct `gh pr merge` skips the merge policy"
    if path[:2] == ["pr", "review"] and any(word in ("--approve", "-a") for word in args):
        return "an agent does not approve a pull request"
    if path[:2] in (["pr", "edit"], ["issue", "edit"], ["pr", "create"], ["issue", "create"]):
        for index, word in enumerate(args):
            name, _, value = word.partition("=")
            if name in ("--add-label", "--remove-label", "--label", "-l"):
                labels = value or (args[index + 1] if index + 1 < len(args) else "")
                touched = [label for label in HUMAN_LABELS if label in {item.strip().lower() for item in labels.split(",")}]
                if "human-approved" in touched or (name == "--remove-label" and "needs-human" in touched):
                    return f"the label {touched[0]} records a person's decision; only a person changes it"
    if path[:2] in (["label", "delete"], ["label", "edit"]) and any(arg.strip().lower() in HUMAN_LABELS for arg in args):
        return "the labels needs-human and human-approved record a person's decision; deleting or renaming one erases it"
    if path[:2] == ["auth", "token"] or (path[:2] == ["auth", "status"] and any(arg in ("-t", "--show-token") for arg in args)):
        return "gh auth token prints a token that makes every other route around this guard possible"
    if path[:2] in (["alias", "set"], ["alias", "import"]) and (
            re.search(r"merge|pulls/|\bapi\b|label", " ".join(args), re.IGNORECASE) or any(arg.startswith("!") for arg in args)):
        return "an alias that merges, calls the API, edits a label or runs a shell skips the merge policy"
    if path[:1] == ["api"]:
        return api_reason(args)
    return ""


def main() -> None:
    data = read_input()
    tool_input = data.get("tool_input") or {}
    command = str(tool_input.get("command") or "")
    target = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    tool = str(data.get("tool_name") or "Bash")
    # The store lives in the git directory: a session working from inside it needs no path to reach it.
    inside = tool in WRITING_TOOLS and git(hook_cwd(data), "rev-parse", "--is-inside-git-dir") == "true"
    hidden = "sh" in command and reads_stdin_shell(command)
    if not (inside or hidden) and not any(key in (command + target).lower()
                                          for key in ("gh", "verd", "studio", "merge", "rounds", "stacked", "results", "mutation", "checkpoints", "flaky", "delegate")):
        return
    root = project_root(data)
    parsed = segments(command)
    # A person decides this one, whatever else the guard is set to.
    granting = not gives_nothing(command, parsed) and (
        names_a_grant(command, parsed) or (any(delegates(words) for words in parsed) if parsed is not None
                                           else re.search(r"studio\.py\b.*\bdelegate\b", command) is not None))
    if profile(root).get("gates", {}).get("merge_guard") is False:
        if granting:
            ask(GRANT)
        return
    if inside:
        block("Blocked by the merge guard: the verdict store is in the git directory. Leave the git directory "
              "(cd back to the project root) before you run a command or edit a file.", root=root, tool=tool, key="inside .git")
    if hidden:
        block(f"Blocked by the merge guard: {STDIN_SHELL_REASON}.", root=root, tool=tool, key=command_key(command))
    if STORE.search(command) or STORE.search(target) or (GIT_DIR_ASKED.search(command) and STORE_PART.search(command)):
        block("Blocked by the merge guard: the verdict store is written only by scripts/studio/verdict.py. "
              "Read it with `python3 scripts/studio/verdict.py show` or `python3 scripts/studio/land.py verify --show`.", root=root, tool=tool, key="verdict store")
    # A plugin agent reports `plugin:name`; the name is what counts.
    is_lens = str(data.get("agent_type") or "").rsplit(":", 1)[-1].startswith("lens-")
    if parsed is None:
        if re.search(r"\bgh\s+pr\s+(merge|review)\b|/pulls/\d+/merge", command):
            block(f"Blocked: this command has unbalanced quotes and looks like a merge. {ADVICE}",
                  root=root, tool="Bash", key=command_key(command))
        if re.search(r"verdict\.py\s+record\b", command) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        if granting:
            ask(GRANT)
        return
    if any(word.rsplit("/", 1)[-1] in ("heavy", "heavy.py") for words in parsed for word in words) and any(PERSONS.search(" ".join(words)) for words in parsed):
        block("Blocked by the merge guard: inside `studio.py heavy` no permission rule sees land.py, and this step is a person's. "
              "Run it on its own, without the wrapper: it takes its own turn.", root=root, tool="Bash", key="land.py in heavy")
    for words in parsed:
        if records_a_verdict(words) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        reason = check(words)
        if reason:
            block(f"Blocked by the merge guard: {reason}. {ADVICE}", root=root, tool="Bash", key=command_key(" ".join(words)))
        refusal = drifted(root, words)
        if refusal:
            block(refusal, root=root, tool="Bash", key=command_key(" ".join(words)))
    if granting:
        ask(GRANT)


if __name__ == "__main__":
    main()
