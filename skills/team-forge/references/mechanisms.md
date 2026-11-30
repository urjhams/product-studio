# Parallelism mechanisms

This file says how to choose the parallelism mechanism for each lane.

## Three questions

1. Who holds the plan: one lead, or the workers together?
2. Do the workers need to talk to each other?
3. Do they touch the same files?

## Table

| Mechanism | Use when | Limits | Plan profile |
|---|---|---|---|
| Subagent | Focused work where only the result matters. Can run in its own git worktree with frontmatter `isolation: worktree`. | Writers in the same working tree run one at a time. | `pro` and `max` |
| Agent team | Workers share findings and challenge each other. | Experimental, needs env `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. Interactive sessions only. One team per session, no nested teams. Teammates are not isolated in worktrees, so partition files. Permissions come from the lead. Recommended size 3 to 5. Token use is several times a single session. | `max` |
| Dynamic workflow | A script runs many subagents. Work outgrows a handful of subagents or needs cross-checking. | Uses meaningfully more tokens. | `max`: allowed for substantive tasks. `pro`: only when the builder approves it for one high-value task. |
| Separate sessions in git worktrees | Long-lived independent lanes. | Each session is managed by hand. | `pro` and `max` |
| One session or subagents in sequence | Sequential, gated work. | No parallel speed-up. | `pro` and `max` |

## Choosing

- Same files and no talk needed: one lane, one session.
- Different files, only results matter: subagents, each in a worktree when they write.
- Different files, findings must be shared or challenged: agent team, with owned paths partitioned.
- Many similar tasks or cross-checks: dynamic workflow, within the plan profile.
- Independent long-running lanes: separate sessions in worktrees.

Write the chosen mechanism and the one-line criterion in the Parallelism table of `docs/agent/TEAM.md`.

## Default

Start with the riskiest spike and 1 or 2 agents. Fan out only after the spike passes.

## Degradation

When a mechanism is unavailable or over budget, fall back to the `pro` column: subagents in small batches, with a sequential bias. Record the fallback with `python3 scripts/studio/studio.py decide`. An unknown plan profile counts as `pro`.
