#!/usr/bin/env python3
"""PreToolUse hook for Bash and for file edits: one way to merge, and honest verdicts.

A pull request lands only through `scripts/studio/land.py`, which runs the merge
policy first. This hook blocks every other route: `gh pr merge`, approving a pull
request, the merge endpoints of the API, and changing the two labels that carry a
person's decision (`needs-human` and `human-approved`).

The policy reads review verdicts, so those are guarded too: only a lens agent
(`agent_type` starting with `lens-`) may run `verdict.py record`, and nothing
touches the verdict store directly. A session that could record its own pass
would be reviewing its own work.
"""
from __future__ import annotations

import re

from _common import block, command_key, named, profile, project_root, read_input, segments

HUMAN_LABELS = ("needs-human", "human-approved")
STORE = re.compile(r"\.git/studio\b|studio/(verdicts|rounds|stacked)\b")
VALUE_FLAGS = {"-R", "--repo", "--hostname"}
LENS_ONLY = ("Blocked by the merge guard: only a review lens records a verdict, for the commit it reviewed. "
             "Spawn the lens agent (lens-<name>) and let it record its own.")
ADVICE = "Run `scripts/studio/land.py auto <pr>`: it merges when the policy allows and stacks the pull request when it does not."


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


def records_a_verdict(words: list[str]) -> bool:
    """`record` beside a word that names the verdict script or store, glob spellings included."""
    return "record" in words and any(
        "verd" in word.lower() or ("studio/" in word and re.search(r"[*?\[]", word)) for word in words)


def check(words: list[str]) -> str:
    args = gh_args(words)
    if args is None:
        return ""
    path = subcommand(args)
    if path[:2] == ["pr", "merge"]:
        return "a direct `gh pr merge` skips the merge policy"
    if path[:2] == ["pr", "review"] and any(word in ("--approve", "-a") for word in args):
        return "an agent does not approve a pull request"
    if path[:2] in (["pr", "edit"], ["issue", "edit"]):
        for index, word in enumerate(args):
            name, _, value = word.partition("=")
            if name in ("--add-label", "--remove-label"):
                labels = value or (args[index + 1] if index + 1 < len(args) else "")
                touched = [label for label in HUMAN_LABELS if label in labels.split(",")]
                if "human-approved" in touched or (name == "--remove-label" and "needs-human" in touched):
                    return f"the label {touched[0]} records a person's decision; only a person changes it"
    if path[:2] in (["alias", "set"], ["alias", "import"]) and re.search(r"merge|pulls/", " ".join(args), re.IGNORECASE):
        return "an alias that merges skips the merge policy"
    if path[:1] == ["api"]:
        text = " ".join(args)
        if re.search(r"/pulls/\d+/merge\b|mergePullRequest|enablePullRequestAutoMerge|/pulls/\d+/reviews\b", text):
            return "merging or approving through the API skips the merge policy"
        if re.search(r"/labels\b", text) and any(label in text for label in HUMAN_LABELS):
            return "the labels needs-human and human-approved record a person's decision"
    return ""


def main() -> None:
    data = read_input()
    tool_input = data.get("tool_input") or {}
    command = str(tool_input.get("command") or "")
    target = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    if not any(key in (command + target).lower() for key in ("gh", "verd", "studio", "merge")):
        return
    root = project_root(data)
    if profile(root).get("gates", {}).get("merge_guard") is False:
        return
    tool = str(data.get("tool_name") or "Bash")
    if STORE.search(command) or STORE.search(target):
        block("Blocked by the merge guard: the verdict store is written only by scripts/studio/verdict.py. "
              "Read it with `python3 scripts/studio/verdict.py show`.", root=root, tool=tool, key="verdict store")
    # A plugin agent reports `plugin:name`; the name is what counts.
    is_lens = str(data.get("agent_type") or "").rsplit(":", 1)[-1].startswith("lens-")
    parsed = segments(command)
    if parsed is None:
        if re.search(r"\bgh\s+pr\s+(merge|review)\b|/pulls/\d+/merge", command):
            block(f"Blocked: this command has unbalanced quotes and looks like a merge. {ADVICE}",
                  root=root, tool="Bash", key=command_key(command))
        if re.search(r"verdict\.py\s+record\b", command) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        return
    for words in parsed:
        if records_a_verdict(words) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        reason = check(words)
        if reason:
            block(f"Blocked by the merge guard: {reason}. {ADVICE}", root=root, tool="Bash", key=command_key(" ".join(words)))


if __name__ == "__main__":
    main()
