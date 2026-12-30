# Install, once per project: what the scaffold writes and how it lands

| Installed | What it is |
|---|---|
| `scripts/studio/heavy.py` (`studio.py heavy -- <command>`) | one heavy run at a time on this machine; what a run starts ends with it |
| `scripts/studio/land.py`, `merge_policy.py`, `verdict.py` | the one way to merge, the decision as a pure function, and the verdict record |
| `scripts/studio/mutation_check.py`, `planted_bugs.py` | revert-and-rerun and planted bugs: in production, and in event and prototype for a delegate grant |
| `.claude/hooks/studio/` | `guard_git`, `guard_merge`, `guard_secrets`, `friction_log` |
| `.claude/agents/` | five lens agents, two merged lens agents, the `fixer`, and `lens-doubt` (a plan-time agent, not a lens) when `profile.review.doubt` is `spine` |
| `.claude/settings.json` | the hooks, a deny rule for `gh pr merge`, deny rules for reading and editing secret files (`.env`, keys, keychains), the Bash sandbox and its network allowlist where the state applies it (`profile.isolation`), allow rules for the project's own read-only scripts, one allow rule for `scripts/studio/land.py auto` when the merge policy merges on its own, and in trunk mode allow rules for `land.py commit`, `land.py land` and `land.py checkpoint` an ask rule for `land.py promote` and `worktree.baseRef` `head` (agent worktrees start from the checkout's commit) |
| `docs/agent/pr-body.md` | the pull request body |
| `docs/agent/release.md` | production only: rollback plan, flags, stages and the crash-free thresholds that `land.py promote` requires filled |

Create the integration branch if it does not exist: `git branch <integration> <default>`, then `git push -u origin <integration>`. Its name is `studio.py show profile.merge.integration_branch` (`dev` by default).

Then land the generated files themselves:

1. Commit `.product-studio/`, `scripts/studio/`, `.claude/`, `docs/agent/` and `AGENTS.md` (if pinned) on a branch, open a pull request into the integration branch, and ask the builder to approve it. It lands with `scripts/studio/land.py approved <n>`.

The policy is read from the base branch, so until this lands every pull request is stacked. A later change to these files lands the same way.
