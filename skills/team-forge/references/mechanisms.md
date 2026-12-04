# Parallelism mechanisms

This file holds the verified limits of each parallelism mechanism; how to choose one for each lane is read before step 3 (`steps/3-choose-the-mechanism.md`).

## Table

| Mechanism | Use when | Limits | Plan profile |
|---|---|---|---|
| Subagent | Focused work where only the result matters. Can run in its own git worktree with frontmatter `isolation: worktree`. | Writers in the same working tree run one at a time. | `pro` and `max` |
| Agent team | Workers share findings and challenge each other. | Experimental, needs env `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. Interactive sessions only. One team per session, no nested teams. Teammates are not isolated in worktrees, so partition files. Permissions come from the lead. Recommended size 3 to 5. Token use is several times a single session. | `max` |
| Dynamic workflow | A script runs many subagents. Work outgrows a handful of subagents or needs cross-checking. | Uses meaningfully more tokens. | `max`: allowed for substantive tasks. `pro`: only when the builder approves it for one high-value task. |
| Separate sessions in git worktrees | Long-lived independent lanes. | Each session is managed by hand. | `pro` and `max` |
| One session or subagents in sequence | Sequential, gated work. | No parallel speed-up. | `pro` and `max` |
