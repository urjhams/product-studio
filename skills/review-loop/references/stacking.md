# Stacking

How pull requests that wait for a person are kept in order, how a stack is checked and landed, and how finished work reaches the default branch.

## The shape

```text
main        the default branch. Moves only when a person approves.
  dev       the integration branch. Everything the policy lands, lands here.
    task-a      merged by land.py auto
    task-b      stacked: needs-human
      task-c    builds on task-b, base = task-b: a stack of two
    task-d      independent, base = dev: lands on its own
```

After a long run the builder finds a stack or a branch to look at, not a changed default branch.

## Which tool

| Tool | Status here | Use |
|---|---|---|
| Chained branches: each pull request's base is the branch below it | needs nothing; the default | what `land.py` lands |
| GitHub native stacks through the `gh stack` extension | generally available since 2026-10-06; not installed by this bundle | optional, see below |
| git-spice, stax, Graphite | each needs an install, Graphite also an account | not used |

`studio.py show capabilities.stacking` says what `discover` found: `chained`, or `gh-stack` when the extension is there. Never install it without asking. The command is `gh extension install github/gh-stack`, from GitHub's own page, to be checked there.

A native stack cannot be merged with `gh pr merge`, which is what `land.py` runs. So this version lands chained branches only. With the extension installed, the builder can still view and move through the same branches with it. Wiring `gh stack merge` into `land.py` is not done: it could not be tested without the extension.

## Building a stack

1. `scripts/studio/land.py auto <n>` returned 10: the pull request is labelled `needs-human`, and `land.py` recorded its head commit in `<git dir>/studio/stacked/<n>.json`.
2. An independent task: branch from the integration branch, base the pull request on it. It can land on its own.
3. A task that needs the stacked work: `git switch -c <next> <stacked-branch>`, then `gh pr create --base <stacked-branch>`. The policy stacks it too, because its base is another open pull request.
4. Keep a stack short. Three layers is already a lot to review at once. Prefer independent tasks.

## What the person gets

One message, from `scripts/studio/land.py summary`: every waiting pull request with its base, the command to check out the tail of each stack and run it, and whether the default branch is behind the integration branch. Each pull request body says why it was not merged, the gap against the taste board for a UI change, and how to run it.

```sh
gh pr checkout <tail>      # the top of the stack contains everything below it
<build command>
<test command>
```

## Landing a stack

The person approves a layer in the conversation, or with the label `human-approved` on GitHub. The label counts only while the head is still the commit that was stacked. If the agent pushed after the label, `land.py auto` holds the pull request (exit 11) and says it changed after it was stacked: look again, then use `land.py approved <n>`. Layers above a changed one are not affected: each pull request has its own record.

Bottom first, after the person approved: `scripts/studio/land.py approved <bottom> <next> <top>`. The script stops at the first one that does not merge.

- With merge commits, which is the default (`profile.merge.method`), the next layer needs no rebase.
- After a squash, the next layer still holds the old commits: `git rebase --onto <base> <old-branch> <next>`, push, and run the lenses again on the new commit.
- `land.py` merges without deleting the branch, retargets each pull request above it to the merged base itself, and only then deletes the task branch. Never delete a branch before the pull requests based on it are retargeted: GitHub closes them, and a closed pull request whose base is gone cannot be reopened. The `guard_git` hook blocks remote branch deletion for this reason.
- With no CI, the tests run locally on the exact head commit, so check out each layer before landing it: `gh pr checkout <n>`.

## Promoting to the default branch

The branch meant here is `profile.merge.release_branch` when it is set, and the GitHub default branch when it is not (`merge-policy.md`). `scripts/studio/land.py promote` opens one pull request from the integration branch into the default branch, or finds the open one, and says how many commits the default branch is behind. It lands when the builder approves: `scripts/studio/land.py approved <n>`. The integration branch is never deleted by a merge.

Do it before a submission, before a release, and after any late fix. In the `event` state the session is reminded at every start while the default branch is behind.

## Without GitHub

With no remote or no `gh`, there are no pull requests. Keep task branches and merge nothing on your own: tell the builder which branches wait, in the same one message.
