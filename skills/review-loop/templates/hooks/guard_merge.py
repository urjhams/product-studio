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

from _common import block, command_key, has_run, profile, project_root, read_input, segments

HUMAN_LABELS = ("needs-human", "human-approved")
STORE = re.compile(r"studio/(verdicts|rounds)\b")
LENS_ONLY = ("Blocked by the merge guard: only a review lens records a verdict, for the commit it reviewed. "
             "Spawn the lens agent (lens-<name>) and let it record its own.")
ADVICE = "Run `scripts/studio/land.py auto <pr>`: it merges when the policy allows and stacks the pull request when it does not."


def check(words: list[str]) -> str:
    if "gh" not in words:
        return ""
    words = words[words.index("gh"):]
    if has_run(words, ("pr", "merge")):
        return "a direct `gh pr merge` skips the merge policy"
    if has_run(words, ("pr", "review")) and any(word in ("--approve", "-a") for word in words):
        return "an agent does not approve a pull request"
    if has_run(words, ("pr", "edit")) or has_run(words, ("issue", "edit")):
        for index, word in enumerate(words):
            name, _, value = word.partition("=")
            if name in ("--add-label", "--remove-label"):
                labels = value or (words[index + 1] if index + 1 < len(words) else "")
                touched = [label for label in HUMAN_LABELS if label in labels.split(",")]
                if "human-approved" in touched or (name == "--remove-label" and "needs-human" in touched):
                    return f"the label {touched[0]} records a person's decision; only a person changes it"
    if words[1:2] == ["api"]:
        text = " ".join(words)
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
    if "gh" not in command and "verdict" not in command and "studio/" not in command + target:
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
        if "record" in words and any(word.endswith("verdict.py") for word in words) and not is_lens:
            block(LENS_ONLY, root=root, tool="Bash", key="verdict.py record")
        reason = check(words)
        if reason:
            block(f"Blocked by the merge guard: {reason}. {ADVICE}", root=root, tool="Bash", key=command_key(" ".join(words)))


if __name__ == "__main__":
    main()
