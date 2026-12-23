# Step 3. Choose the mechanism for each lane

| Mechanism | Choose it when | Plan profile |
|---|---|---|
| Subagents | focused work where only the result matters; each builder in its own worktree | `max` and `pro` |
| A dynamic workflow | a large fan-out planned in code, or cross-checked work | `max`; on `pro` only with the builder's approval for one high-value task |
| Separate sessions in git worktrees | long-lived independent lanes, or one lane per person | `max` and `pro` |
| Inline, in sequence | gated work, or anything over budget | always |

The verified limits are in `references/mechanisms.md`; the criteria follow below. Write the mechanism and the one-line reason for it in the Parallelism table of `TEAM.md`.

**The budget is a hard input.** Stay inside `capabilities.budget.concurrency`. At `guard_pct` percent of the usage window, stop fanning out, finish inline and report. Claude Code waits for a usage limit's reset by itself: build no wait. Under Ultracode the workflow's own limit replaces `concurrency`, with at most as many writers as there are lanes with their own files. When a workflow is unavailable or over budget, use the `pro` column and record it: `studio.py decide "Ran <lane> with subagents in batches" --why "<what was unavailable>"`.

## Choosing

- Same files: one lane, one session.
- Different files: subagents, each in a worktree when they write.
- Many similar tasks or cross-checks: dynamic workflow, within the plan profile.
- Independent long-running lanes: separate sessions in worktrees.

Write the chosen mechanism and the one-line criterion in the Parallelism table of `docs/agent/TEAM.md`.

## Default

Start with the riskiest spike and 1 or 2 agents. Fan out only after the spike passes.

## Degradation

When a mechanism is unavailable or over budget, fall back to the `pro` column: subagents in small batches, with a sequential bias. Record the fallback with `python3 scripts/studio/studio.py decide`. An unknown plan profile counts as `pro`.
