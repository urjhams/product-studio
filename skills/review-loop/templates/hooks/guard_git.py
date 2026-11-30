#!/usr/bin/env python3
"""PreToolUse hook for Bash: block destructive git.

Blocked: committing on a shared branch (branch first), a force push or a delete
aimed at a shared branch, any remote branch delete, pushing another branch straight onto a shared branch (a merge that skips
the pull request), pushing a shared branch to a commit the remote does not have, `reset --hard` and
`rebase` on a shared branch, moving a shared branch by force, and force-deleting a local branch. Everything else passes untouched.
"""
from __future__ import annotations

import re

from pathlib import Path

from _common import block, command_key, git, hook_cwd, named, profile, project_root, read_input, segments

DEFAULT_PROTECTED = ["main", "master", "dev", "develop"]
VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}


def protected_branches(root) -> set[str]:
    names = set(profile(root).get("merge", {}).get("protected_branches") or DEFAULT_PROTECTED)
    head = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head:
        names.add(head.split("/", 1)[-1])
    return names


def split_git(words: list[str], cwd: Path) -> tuple[str, list[str], Path]:
    """The subcommand, its arguments, and the checkout git acts on (`-C` moves it), past git's own options."""
    where = cwd
    index = 1
    while index < len(words) and words[index].startswith("-"):
        if words[index] == "-C" and index + 1 < len(words):
            where = where / words[index + 1]
        index += 2 if words[index] in VALUE_OPTIONS else 1
    return (words[index], words[index + 1:], where) if index < len(words) else ("", [], where)


def check_push(args: list[str], root, shared: set[str]) -> str:
    flags = [arg for arg in args if arg.startswith("-")]
    force = any(flag in ("-f", "--force", "--force-if-includes") or flag.startswith("--force-with-lease") for flag in flags)
    delete = any(flag in ("-d", "--delete") for flag in flags)
    plain: list[str] = []
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in PUSH_VALUE_OPTIONS:
            skip = True
        elif not arg.startswith("-"):
            plain.append(arg)
    refspecs = plain[1:]
    if any(flag in ("--all", "--mirror") for flag in flags) and force:
        return "a forced push of every branch rewrites shared branches"
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if not refspecs:
        refspecs = [current] if current else []
    for spec in refspecs:
        forced = force or spec.startswith("+")
        source, _, target = spec.lstrip("+").partition(":")
        target = (target or source).removeprefix("refs/heads/")
        source = source.removeprefix("refs/heads/")
        removing = delete or (":" in spec and not source)
        if removing:
            return f"deleting the remote branch {target} closes any pull request on it; land.py removes a branch after its merge"
        if target in shared and forced:
            return f"a force push to {target} rewrites history other work is built on"
        if target in shared and source not in ("", target) and not (source == "HEAD" and current == target):
            return f"pushing {source} straight to {target} is a merge that skips the pull request: use scripts/studio/land.py"
        if target in shared:
            remote = plain[0] if plain else git(root, "config", f"branch.{current}.remote") or "origin"
            if remote in git(root, "remote").split():
                tracked = git(root, "rev-parse", "--verify", "-q", f"refs/remotes/{remote}/{target}").split()
            else:
                # A URL or a path names no remote, so any remote-tracking copy of the branch stands in for it.
                tracked = git(root, "for-each-ref", "--format=%(objectname)", f"refs/remotes/*/{target}").split()
            if tracked and git(root, "rev-parse", "--verify", "-q", f"{source}^{{commit}}") not in tracked:
                return (f"a shared branch on the remote moves only through scripts/studio/land.py, and local {target} is not "
                        f"the commit {remote} has: branch first (git switch -c <task-branch>), open a pull request, then land it")
    return ""


def check(words: list[str], cwd: Path, shared: set[str], gates: dict) -> str:
    sub, args, root = split_git(words, cwd)
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if sub == "push":
        return check_push(args, root, shared)
    if current in shared and gates.get("branch_first", True) and git(root, "rev-parse", "--verify", "-q", "HEAD"):
        writes = sub in ("commit", "cherry-pick", "revert", "am") or (sub == "merge" and "--ff-only" not in args and "--abort" not in args)
        if writes:
            return (f"{current} is a shared branch: branch first (git switch -c <task-branch>), "
                    "then open a pull request and land it with scripts/studio/land.py")
    if sub == "reset" and "--hard" in args and current in shared:
        return f"reset --hard on {current} throws away work on a shared branch"
    if sub == "rebase" and current in shared:
        return f"rebasing {current} rewrites a shared branch: branch first (git switch -c <task-branch>) and rebase that"
    if sub == "branch":
        names = [arg for arg in args if not arg.startswith("-")]
        if any(arg in ("-D", "--delete", "-d") or re.fullmatch(r"-[a-zA-Z]*[dD][a-zA-Z]*", arg) for arg in args):
            if any(name in shared for name in names):
                return "deleting a shared branch"
            if "-D" in args or ("--force" in args) or any(re.fullmatch(r"-[a-zA-Z]*D[a-zA-Z]*", arg) for arg in args):
                return "force-deleting a branch can drop unmerged work: use -d, which refuses when the branch is not merged"
        if any(arg in ("-f", "--force", "-M") for arg in args) and names and names[0] in shared:
            return f"moving the shared branch {names[0]} by force"
    if sub in ("checkout", "switch") and any(arg in ("-B", "-C") for arg in args):
        names = [arg for arg in args if not arg.startswith("-")]
        if names and names[0] in shared:
            return f"resetting the shared branch {names[0]} to another commit"
    if sub == "update-ref" and "-d" in args and any(arg.removeprefix("refs/heads/") in shared for arg in args):
        return "deleting a shared branch"
    return ""


def main() -> None:
    data = read_input()
    command = str(data.get("tool_input", {}).get("command", ""))
    if "git" not in command:
        return
    root = project_root(data)
    gates = profile(root).get("gates", {})
    if gates.get("git_guard") is False:
        return
    shared = protected_branches(root)
    parsed = segments(command)
    if parsed is None:
        if re.search(r"git\b.*\b(push\b.*(--force|-f\b|--delete|\s:)|reset\s+--hard|branch\s+-D)", command):
            block("Blocked: this command has unbalanced quotes and looks like destructive git. Run it as one plain command.",
                  root=root, tool="Bash", key=command_key(command))
        return
    cwd = hook_cwd(data)
    for words in parsed:
        start = next((index for index, word in enumerate(words) if named(word, "git")), None)
        if start is None:
            continue
        reason = check(words[start:], cwd, shared, gates)
        if reason:
            block(f"Blocked by the git guard: {reason}.", root=root, tool="Bash", key=command_key(" ".join(words)))


if __name__ == "__main__":
    main()
