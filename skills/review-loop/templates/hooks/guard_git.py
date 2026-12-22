#!/usr/bin/env python3
"""PreToolUse hook for Bash: block destructive git.

Blocked: committing on a shared branch (branch first), a force push or a delete
aimed at a shared branch, any remote branch delete, pushing another branch straight onto a shared branch (a merge that skips
the pull request), pushing a shared branch to a commit the remote does not have, any push that can carry such a
branch (`--all`, a glob, no refspec) while a local shared branch is ahead of its remote copy, `--mirror` and `--prune`,
a push on a line that first moves a branch or the checkout (`gh pr checkout` too), `reset --hard` and `rebase` on a
shared branch, moving a shared branch by force, and force-deleting a local branch. The one way back is allowed: `reset
--hard` or `branch -f` onto the shared branch's own remote copy. Everything else passes untouched.

The admin bypass is the safety floor (D-030): `gh pr merge --admin`, and a `gh api` write to branch protection or a
ruleset, are blocked before any gate is read, so neither `git_guard` nor `merge_guard` set to false lets them through.
It reads a word as the shell joins it (`--ad''min`, `$'\\x2d-admin'`), and `--admin` handed on through xargs or through a
variable set on the same line. It reads command text only, so it cannot be complete: a variable set by an earlier
command, or a script in a file, still passes. The control is the repository setting and the token (D-030, D-032).

In trunk mode a leaf slice lands on the integration branch through `scripts/studio/land.py commit`, which runs the
free gate first. That script is not a git command, so this guard lets it through; a direct `git commit` on a shared
branch is still blocked, and the reason names the script.
"""
from __future__ import annotations

import re

from pathlib import Path

from _common import (STDIN_SHELL_REASON, api_call, block, command_key, gh_args, gh_paths, git, hook_cwd, named, profile, project_root, read_input,
                     reads_stdin_shell, segments, shell_text)

DEFAULT_PROTECTED = ["main", "master", "dev", "develop"]
VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
PUSH_VALUE_OPTIONS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
# Branch protection and its parts (required_status_checks, enforce_admins, ...), and repository or organisation rulesets.
PROTECTION = re.compile(r"(?:^|/)(?:(?:repos/[^/?]+/[^/?]+|repositories/\d+)/(?:branches/[^?]+/protection|rulesets)"
                        r"|(?:orgs|enterprises)/[^/?]+/rulesets)(?:[/?]|$)", re.I)
GRAPHQL = re.compile(r"(?:^|/)graphql/?$", re.I)
RULE_MUTATION = re.compile(r"(?:create|update|delete)(?:BranchProtectionRule|RepositoryRuleset)\b", re.I)
FLOOR_WORDS = re.compile(r"--admin|protection|ruleset", re.I)
UNQUOTED = str.maketrans("", "", "'\"\\")  # `--ad''min` and `--ad\min` are `--admin` to the shell
FLOOR_RAW = re.compile(r"\bgh\b.*--admin|branches/\S*/protection|rulesets\b|BranchProtectionRule|RepositoryRuleset", re.I)
MOVERS = {"checkout", "switch", "merge", "pull", "rebase", "reset", "cherry-pick", "commit", "revert", "am", "branch",
          "update-ref", "symbolic-ref", "fetch", "stash", "worktree"}


def protected_branches(root) -> set[str]:
    names = set(profile(root).get("merge", {}).get("protected_branches") or DEFAULT_PROTECTED)
    release = profile(root).get("merge", {}).get("release_branch")
    if release:
        names.add(str(release))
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


def long_flag(flag: str, name: str) -> bool:
    """git takes any unique prefix of a long option, so `--mirr` is `--mirror`."""
    given = flag.split("=", 1)[0]
    return given.startswith("--") and len(given) > 2 and name.startswith(given)


def short_flag(flag: str, letter: str) -> bool:
    """True for `-f` and for a cluster that holds it, `-uf`."""
    return re.fullmatch(r"-[A-Za-z0-9]+", flag) is not None and letter in flag


def own_copy(root, ref: str, name: str) -> bool:
    """True when the ref is a remote-tracking copy of the branch itself: origin/main, refs/remotes/o/main, @{u}."""
    full = git(root, "rev-parse", "--symbolic-full-name", ref)
    return re.fullmatch(rf"refs/remotes/[^/]+/{re.escape(name)}", full) is not None


def unlanded(root, shared: set[str]) -> str:
    """The first shared branch whose local copy holds a commit that no remote-tracking copy of it has."""
    copies = git(root, "for-each-ref", "--format=%(objectname) %(refname)", "refs/remotes").splitlines()
    for name in sorted(shared):
        found = [re.fullmatch(rf"(\S+) refs/remotes/([^/]+)/{re.escape(name)}", line) for line in copies]
        tips = [(match.group(1), match.group(2)) for match in found if match]
        local = git(root, "rev-parse", "--verify", "-q", f"refs/heads/{name}")
        # rev-list prints the commits of local that no copy reaches: none means local is equal to or behind a copy.
        if tips and local and git(root, "rev-list", "-n", "1", local, "--not", *[sha for sha, _ in tips]):
            copy = f"{tips[0][1]}/{name}"
            return (f"local {name} holds commits that no remote copy has, and a shared branch moves only through "
                    f"scripts/studio/land.py. Keep the commits with `git branch <task-branch>`, then put {name} back on its "
                    f"remote copy with `git reset --hard {copy}` (while on {name}) or `git branch -f {name} {copy}` "
                    "(from another branch), then switch to the task branch and push it")
    return ""


def check_push(args: list[str], root, shared: set[str]) -> str:
    flags = [arg for arg in args if arg.startswith("-")]
    force = any(short_flag(flag, "f") or any(long_flag(flag, name) for name in ("--force", "--force-with-lease", "--force-if-includes"))
                for flag in flags)
    delete = any(short_flag(flag, "d") or long_flag(flag, "--delete") for flag in flags)
    every = any(long_flag(flag, "--all") for flag in flags)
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
    if any(long_flag(flag, "--mirror") for flag in flags):
        return "--mirror makes the remote copy of every branch equal to the local one, shared branches included"
    if any(long_flag(flag, "--prune") for flag in flags):
        return "--prune deletes every remote branch that has no local counterpart, shared branches included"
    if every and force:
        return "a forced push of every branch rewrites shared branches"
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    # These pushes can carry a shared branch whatever they name, so the state of every shared branch is judged.
    open_ended = every or not refspecs or any(re.search(r"[*?\[]", spec) for spec in refspecs)
    stale = unlanded(root, shared) if open_ended else ""
    if stale:
        return stale
    if not refspecs:
        refspecs = [current] if current else []
    for spec in refspecs:
        forced = force or spec.startswith("+")
        source, _, target = spec.lstrip("+").partition(":")
        if source in ("HEAD", "@") and current not in ("", "HEAD"):
            source = current
        target = (target or source).removeprefix("refs/heads/").removeprefix("heads/")
        source = source.removeprefix("refs/heads/").removeprefix("heads/")
        removing = delete or (":" in spec and not source)
        if removing:
            return f"deleting the remote branch {target} closes any pull request on it; land.py removes a branch after its merge"
        if target in shared and forced:
            return f"a force push to {target} rewrites history other work is built on"
        if target in shared and source not in ("", target):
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


def forges_origin(sub: str, args: list[str]) -> str:
    """What moves the record of origin in this clone, or where origin is: land.py asks origin itself, and these would
    still misdirect every other reader of the tracking refs, or the push."""
    plain = [arg for arg in args if not arg.startswith("-")]
    if sub == "update-ref" and ("--stdin" in args or any(arg.startswith(("refs/remotes/", "refs/replace/")) for arg in plain)):
        return "writing a remote-tracking or replace ref by hand forges what origin holds: git fetch writes them"
    if sub == "replace" and set(args) - {"-l", "--list"}:
        return "git replace shows other content under a commit's own id"
    if sub == "remote" and plain[:1] == ["set-url"]:
        return "the address of a remote is the builder's to change"
    if sub == "config":
        writes = (plain[:1] in (["set"], ["unset"], ["rename-section"], ["remove-section"], ["edit"]) or len(plain) > 1
                  and plain[0] not in ("get", "list")
                  or any(arg in ("--unset", "--unset-all", "--add", "--replace-all", "--remove-section", "--rename-section",
                                 "--edit", "-e") for arg in args))
        reads = any(arg.startswith("--get") or arg in ("--list", "-l") for arg in args)
        if writes and not reads and any(re.match(r"(?i)(remote|url)(\.|$)", arg) for arg in plain):
            return "the remotes and URL rewrites in git config are the builder's to change"
    return ""


def check(words: list[str], cwd: Path, shared: set[str], gates: dict, trunk: bool = False) -> str:
    sub, args, root = split_git(words, cwd)
    forged = forges_origin(sub, args)
    if forged:
        return forged
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if sub == "push":
        return check_push(args, root, shared)
    if current in shared and gates.get("branch_first", True) and git(root, "rev-parse", "--verify", "-q", "HEAD"):
        writes = sub in ("commit", "cherry-pick", "revert", "am") or (sub == "merge" and "--ff-only" not in args and "--abort" not in args)
        if writes and trunk:
            return (f"{current} is a shared branch: a leaf slice lands on it with scripts/studio/land.py commit -m <message> -- <paths>, "
                    "which runs the free gate; a sensitive or spine change branches first (git switch -c <task-branch>) and opens a pull request")
        if writes:
            return (f"{current} is a shared branch: branch first (git switch -c <task-branch>), "
                    "then open a pull request and land it with scripts/studio/land.py")
    if sub == "reset" and "--hard" in args and current in shared:
        refs = [arg for arg in args if not arg.startswith("-")]
        if len(refs) == 1 and set(args) - set(refs) == {"--hard"} and own_copy(root, refs[0], current):
            return ""  # the one way back: put a shared branch on its own remote copy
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
            if len(names) == 2 and set(args) - set(names) <= {"-f", "--force"} and names[0] != current and own_copy(root, names[1], names[0]):
                return ""  # the same way back, from another branch
            return f"moving the shared branch {names[0]} by force"
    if sub in ("checkout", "switch") and any(arg in ("-B", "-C") for arg in args):
        names = [arg for arg in args if not arg.startswith("-")]
        if names and names[0] in shared:
            return f"resetting the shared branch {names[0]} to another commit"
    if sub == "update-ref" and "-d" in args and any(arg.removeprefix("refs/heads/") in shared for arg in args):
        return "deleting a shared branch"
    return ""


def gh_checkout(words: list[str]) -> bool:
    """True for `gh pr checkout`, which moves the checkout like git checkout."""
    start = next((index for index, word in enumerate(words) if named(word, "gh")), None)
    if start is None:
        return False
    path: list[str] = []
    skip = False
    for arg in words[start + 1:]:
        if skip:
            skip = False
        elif arg in ("-R", "--repo", "--hostname"):
            skip = True
        elif not arg.startswith("-"):
            path.append(arg)
    return path[:2] == ["pr", "checkout"]


def bypass(words: list[str]) -> str:
    """The safety floor: a merge or a protection change that goes past the branch protection of the repository."""
    args = gh_args(words)
    if args is None:
        return ""
    paths = gh_paths(args)
    if any(path[:2] == ["pr", "merge"] for path in paths) and any(arg.split("=", 1)[0].strip() == "--admin" for arg in args):
        return "`gh pr merge --admin` merges past the branch protection and its required checks"
    if any(path[:1] == ["api"] for path in paths):
        method, fields, upload, endpoint = api_call(args)
        writes = method.upper() not in ("", "GET") or fields or upload
        if writes and (PROTECTION.search(endpoint) or (GRAPHQL.search(endpoint) and any(RULE_MUTATION.search(arg) for arg in args))):
            return "an agent never writes or deletes branch protection or a ruleset: that setting is the builder's"
    return ""


def floor(command: str, parsed: list[list[str]] | None) -> str:
    """D-030: read before any gate, so no profile value switches it off."""
    plain = command.translate(UNQUOTED) + "\n" + shell_text(command).translate(UNQUOTED)  # `$'\x2d-admin'` read as well
    if parsed is None:
        return "this command has unbalanced quotes and names an admin merge or a protection rule" if FLOOR_RAW.search(plain) else ""
    if FLOOR_WORDS.search(plain) and reads_stdin_shell(command):
        return STDIN_SHELL_REASON
    reason = next((reason for reason in map(bypass, parsed) if reason), "")
    if not reason and "--admin" in plain and re.search(r"\bxargs\b", plain):
        # `echo --admin | xargs gh pr merge 7`, and a bare gh fed the whole call: `printf "pr merge 7 --admin" | xargs gh`
        fed = ["pr", "merge"] if re.search(r"\bpr\W+merge\b", plain) else []
        bare = [words for words in parsed if gh_args(words) is not None and not any(gh_paths(gh_args(words)))]
        if any(bypass(words + ["--admin"]) for words in parsed) or any(bypass(words + fed + ["--admin"]) for words in bare):
            reason = "`--admin` reaches `gh pr merge` through xargs"
    if not reason and "--admin" in plain:
        # `x=--admin; gh pr merge 7 $x`: a word the shell expands may hold the flag the line spells elsewhere.
        if any(bypass(words + ["--admin"]) for words in parsed if any("$" in word for word in gh_args(words) or [])):
            reason = "`--admin` can reach `gh pr merge` through a variable on this line"
    return reason


def ask_builder(root: Path) -> str:
    """D-033: what the agent asks the builder to do, step by step, so the floor is not the only thing in the way."""
    try:  # never let a strange project file turn the block into a crash, which would let the command run
        merge = profile(root)["merge"]
        integration, release = str(merge["integration_branch"]), str(merge.get("release_branch") or "")
    except Exception:
        integration, release = "dev", ""
    default = (git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "origin/main").split("/", 1)[-1]
    return ("Ask the builder to close this path on GitHub: (1) the repository's Settings > Branches > edit the rule for "
            f"{', then for '.join(dict.fromkeys((integration, release or default, default)))} > check \"Do not allow bypassing the above settings\" > "
            "Save; (2) give the agent a fine-grained personal access token for this repository only, with no Administration "
            "permission (Settings > Developer settings > Personal access tokens > Fine-grained tokens: Contents and Pull "
            "requests read and write, Metadata read), then run gh auth login --with-token. "
            "python3 scripts/studio/land.py protection checks both.")


def main() -> None:
    data = read_input()
    command = str(data.get("tool_input", {}).get("command", ""))
    # The floor reads every command: a pre-filter on the raw text would miss `--ad''min`, which the shell joins back.
    try:
        parsed = segments(command)
        reason = floor(command, parsed)
    except Exception:  # the floor fails closed: exit 1 would let the command run
        parsed, reason = None, "the floor could not read this command"
    if reason:
        root = project_root(data)
        block(f"Blocked by the safety floor: {reason}. The builder merges a red pull request, or changes protection, by hand. "
              + ask_builder(root), root=root, tool="Bash", key=command_key(command))
    if "git" not in command and "sh" not in command:
        return
    root = project_root(data)
    rules = profile(root)
    gates = rules.get("gates", {})
    trunk = (rules.get("integration") or {}).get("mode") == "trunk"
    if gates.get("git_guard") is False:
        return
    if reads_stdin_shell(command):
        block(f"Blocked by the git guard: {STDIN_SHELL_REASON}.", root=root, tool="Bash", key=command_key(command))
    if "git" not in command:
        return
    shared = protected_branches(root)
    if parsed is None:
        if re.search(r"git\b.*\b(push\b.*(--force|-f\b|--delete|--mirror|--prune|\s:)|reset\s+--hard|branch\s+-D)", command):
            block("Blocked: this command has unbalanced quotes and looks like destructive git. Run it as one plain command.",
                  root=root, tool="Bash", key=command_key(command))
        return
    cwd = hook_cwd(data)
    calls = []
    for words in parsed:
        start = next((index for index, word in enumerate(words) if named(word, "git")), None)
        if start is not None:
            calls.append(words[start:])
    for words in calls:
        reason = check(words, cwd, shared, gates, trunk)
        if reason:
            block(f"Blocked by the git guard: {reason}.", root=root, tool="Bash", key=command_key(" ".join(words)))
    subs = [split_git(words, cwd)[0] for words in calls]
    if "push" in subs and (any(sub in MOVERS for sub in subs) or any(gh_checkout(words) for words in parsed)):
        block("Blocked by the git guard: a push is judged on the state it will push, and this line changes that state first: "
              "run the push as its own command.", root=root, tool="Bash", key=command_key(command))


if __name__ == "__main__":
    main()
