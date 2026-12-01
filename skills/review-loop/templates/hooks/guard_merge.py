#!/usr/bin/env python3
"""PreToolUse hook for Bash and for file edits: one way to merge, and honest verdicts.

A pull request lands only through `scripts/studio/land.py`, which runs the merge
policy first. This hook blocks every other route: `gh pr merge`, approving a pull
request, every write through `gh api` (an agent reads through it), and changing the two
labels that carry a person's decision (`needs-human` and `human-approved`).

The policy reads review verdicts, so those are guarded too: only a lens agent
(`agent_type` starting with `lens-`) may run `verdict.py record`, only the verifier agent may run `verdict.py verify`, and nothing
touches the verdict store directly, not even by asking git where its directory is or by working from inside it. A session that could record its own pass
would be reviewing its own work.

It also refuses `land.py auto`, `approved` and `status` while the checkout's `scripts/studio` differs from
`origin/<integration>` (D-005): `land.py` hands the decision to the base branch's copy, which an edited one may not.
"""
from __future__ import annotations

import re
from pathlib import Path

from _common import STDIN_SHELL_REASON, block, command_key, git, hook_cwd, named, profile, project_root, read_input, reads_stdin_shell, segments

HUMAN_LABELS = ("needs-human", "human-approved")
STORE = re.compile(r"\.git/studio\b|studio/(verdicts|rounds|stacked|verifications)\b")
GIT_DIR_ASKED = re.compile(r"--(git-common-dir|git-dir|absolute-git-dir)\b")
STORE_PART = re.compile(r"(?<![\w.-])(verdicts|rounds|stacked|verifications)(?![\w.-])")
WRITING_TOOLS = ("Bash", "Write", "Edit", "NotebookEdit")
VALUE_FLAGS = {"-R", "--repo", "--hostname"}
API_VALUE_FLAGS = {"--method", "--field", "--raw-field", "--input", "--header", "--jq", "--template", "--cache", "--preview", "--hostname"}
READ_ONLY = ("gh api is read-only for an agent: it reads through the API (a GET with no fields) and changes "
             "pull requests only through gh pr commands and scripts/studio/land.py")
LENS_ONLY = ("Blocked by the merge guard: only a review lens records a verdict, for the commit it reviewed. "
             "Spawn the lens agent (lens-<name>) and let it record its own.")
VERIFIER_ONLY = ("Blocked by the merge guard: only the verifier agent records a verifier result, for the commit it checked. "
                 "Spawn the verifier agent and let it record its own.")
ADVICE = "Run `scripts/studio/land.py auto <pr>`: it merges when the policy allows and stacks the pull request when it does not."
DECIDES = {"auto", "approved", "status"}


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


def gh_args(words: list[str]) -> list[str] | None:
    """The words after gh in a simple command, or None when it is not a gh command."""
    for index, word in enumerate(words):
        if named(word, "gh"):
            return words[index + 1:]
    if words[0].startswith("$"):
        return words[1:]  # `$GH pr merge`: the command word is a variable, so treat it as gh
    # `$(which gh) pr merge 5` leaves `pr merge 5` once the substitution is split off.
    return words if words[:2] == ["pr", "merge"] else None


def subcommand(args: list[str]) -> list[str]:
    """gh's subcommand path: the words that are neither a flag nor the value of one that takes a value."""
    path: list[str] = []
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in VALUE_FLAGS:
            skip = True
        elif not arg.startswith("-"):
            path.append(arg)
    return path


def api_reason(args: list[str]) -> str:
    """gh api is an allowlist: a GET with no fields passes. A graphql query with fields passes while it is no mutation."""
    rest = args[args.index("api") + 1:]
    method, fields, upload, endpoint = "", False, False, ""
    index = 0
    while index < len(rest):
        word = rest[index]
        index += 1
        name, equals, value = word.partition("=")
        if word.startswith("--"):
            if name == "--method":
                method = value if equals else (rest[index] if index < len(rest) else "")
            fields = fields or name in ("--field", "--raw-field")
            upload = upload or name == "--input"
            if not equals and name in API_VALUE_FLAGS:
                index += 1
        elif word.startswith("-") and len(word) > 1:
            for position, letter in enumerate(word[1:], 1):
                if letter in "fFXqtHp":  # these take a value: the rest of the word, or the next word
                    value = word[position + 1:].lstrip("=") if letter == "X" else word[position + 1:]
                    if not value:
                        value = rest[index] if index < len(rest) else ""
                        index += 1
                    fields = fields or letter in "fF"
                    method = value if letter == "X" else method
                    break
        elif not endpoint:
            endpoint = word
    if method.upper() not in ("", "GET") or upload:
        return READ_ONLY
    if fields and (endpoint.strip("/") != "graphql" or any(
            "mutation" in arg.lower() or re.search(r"query=[$@]", arg) for arg in rest)):
        return READ_ONLY  # a query read from a file or a variable could hide a mutation
    return ""


def records_a_verdict(words: list[str]) -> bool:
    """`record` beside a word that names the verdict script or store, glob spellings included."""
    return "record" in words and any(
        "verd" in word.lower() or ("studio/" in word and re.search(r"[*?\[]", word)) for word in words)


def verifies(words: list[str]) -> bool:
    """`verify` right after a word that names the verdict script."""
    return any(word == "verify" and "verd" in words[index - 1].lower() for index, word in enumerate(words) if index)


def check(words: list[str]) -> str:
    args = gh_args(words)
    if args is None:
        return ""
    path = subcommand(args)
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
    if not (inside or hidden) and not any(key in (command + target).lower() for key in ("gh", "verd", "studio", "merge", "rounds", "stacked")):
        return
    root = project_root(data)
    if profile(root).get("gates", {}).get("merge_guard") is False:
        return
    if inside:
        block("Blocked by the merge guard: the verdict store is in the git directory. Leave the git directory "
              "(cd back to the project root) before you run a command or edit a file.", root=root, tool=tool, key="inside .git")
    if hidden:
        block(f"Blocked by the merge guard: {STDIN_SHELL_REASON}.", root=root, tool=tool, key=command_key(command))
    if STORE.search(command) or STORE.search(target) or (GIT_DIR_ASKED.search(command) and STORE_PART.search(command)):
        block("Blocked by the merge guard: the verdict store is written only by scripts/studio/verdict.py. "
              "Read it with `python3 scripts/studio/verdict.py show`.", root=root, tool=tool, key="verdict store")
    # A plugin agent reports `plugin:name`; the name is what counts.
    is_lens = str(data.get("agent_type") or "").rsplit(":", 1)[-1].startswith("lens-")
    is_verifier = str(data.get("agent_type") or "").rsplit(":", 1)[-1] == "verifier"
    parsed = segments(command)
    if parsed is None:
        if re.search(r"\bgh\s+pr\s+(merge|review)\b|/pulls/\d+/merge", command):
            block(f"Blocked: this command has unbalanced quotes and looks like a merge. {ADVICE}",
                  root=root, tool="Bash", key=command_key(command))
        if re.search(r"verdict\.py\s+record\b", command) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        if re.search(r"verdict\.py\s+verify\b", command) and not is_verifier:
            block(VERIFIER_ONLY, root=root, tool="Bash", key="verdict.py verify")
        return
    for words in parsed:
        if records_a_verdict(words) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        if verifies(words) and not is_verifier:
            block(VERIFIER_ONLY, root=root, tool="Bash", key="verdict.py verify")
        reason = check(words)
        if reason:
            block(f"Blocked by the merge guard: {reason}. {ADVICE}", root=root, tool="Bash", key=command_key(" ".join(words)))
        refusal = drifted(root, words)
        if refusal:
            block(refusal, root=root, tool="Bash", key=command_key(" ".join(words)))


if __name__ == "__main__":
    main()
