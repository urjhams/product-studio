# Step 3. Choose the mechanism for each lane

| Mechanism | Choose it when | Plan profile |
|---|---|---|
| Subagents | focused work where only the result matters; each builder in its own worktree | `max` and `pro` |
| An agent team | teammates must discuss and challenge each other; interactive sessions only | `max`, when the flag is on |
| A dynamic workflow | a large fan-out planned in code, or cross-checked work | `max`; on `pro` only with the builder's approval for one high-value task |
| Separate sessions in git worktrees | long-lived independent lanes, or one lane per person | `max` and `pro` |
| Inline, in sequence | gated work, or anything over budget | always |

The verified limits are in `references/mechanisms.md`; the criteria follow below. Write the mechanism and the one-line reason for it in the Parallelism table of `TEAM.md`.

**The budget is a hard input.** Stay inside `capabilities.budget.concurrency`. At `guard_pct` percent of the usage window, stop fanning out, finish inline and report. When a workflow or a team is unavailable or over budget, use the `pro` column and record it: `studio.py decide "Ran <lane> with subagents in batches" --why "<what was unavailable>"`.

## Three questions

1. Who holds the plan: one lead, or the workers together?
2. Do the workers need to talk to each other?
3. Do they touch the same files?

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
