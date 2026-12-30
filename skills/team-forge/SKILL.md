---
name: team-forge
description: Turn a locked idea or an existing brief into a delivery setup for one project. Use when the user has a lock.md or a brief and asks to plan lanes, split work between agents or people, choose between subagents, a dynamic workflow or worktree sessions, write TEAM.md or CONTRACTS.md, or generate the project's agent roles, hooks and settings. Also use when several people, or one person with several agents, must agree who owns which files so their agents do not collide. Gives every role a model tier and an effort from the plan profile. Runs this one phase only and ends with docs/agent/TEAM.md as the handoff document. Not for finding or locking an idea (ideation-lab), delivering or reviewing a task once lanes exist (review-loop), first-time project setup (product-studio), or a verdict after the event (graduate).
---

# Team Forge

This skill turns a locked idea into a setup that several agents, or several people with their agents, can build in at the same time without waiting on each other: lanes with file ownership, contracts between lanes, a decision log, role definitions, hooks and settings. It runs this one phase only and ends with `docs/agent/TEAM.md` as the handoff document.

Paths that start with `references/` or `templates/` are inside this skill's directory. `scripts/studio/...`, `docs/agent/...` and `.product-studio/...` are inside the project. `../product-studio/` and `../review-loop/` are sibling skills.

## Inputs

| Input | Where it comes from | If it is missing |
|---|---|---|
| The lock, the leverage map, the completion bar | `.product-studio/ideation/` (from `ideation-lab`) | Take the builder's brief. Ask for the hero flow, the demo steps and the riskiest part, in one batch (`../product-studio/references/human-loop.md`, Questions). |
| The taste board | `~/.product-studio/taste-board.md`, or the project copy | Ask the builder to fill it before any UI lane starts. With a project copy and `.product-studio/reference/` both there, no lane explores design directions. |
| The roster | the builder: solo, or people with their skills | Assume solo and say so. |
| The time left | the lock, or the builder | Ask. Nothing is planned without it. |
| The plan profile and the budget | `python3 scripts/studio/studio.py show capabilities.budget` | No project file: run setup with `product-studio` first. |
| The state | `studio.py show state`, then its reference in `../product-studio/references/`: `<state>-state.md`, and `<state>-build.md` for `event` and `prototype` | The same. |

## Steps

Each step's detail is in its own file: read it before the step.

| Step | What | Detail |
|---|---|---|
| 1. Research before generating | required: the host, the repository, the tools, a recorded decision | `references/steps/1-research.md`, read before step 1 |
| 2. Plan the lanes | lanes from the leverage map, spike first, `.product-studio/team.json` | `references/steps/2-plan-the-lanes.md`, read before step 2 |
| 3. Choose the mechanism for each lane | one mechanism per lane, inside the budget | `references/steps/3-choose-the-mechanism.md`, read before step 3 |
| 4. Generate | the scaffolds, `team_check.py`, the tables of `TEAM.md` | `references/steps/4-generate.md`, read before step 4 |

## Protocols

The full text is in `references/protocols.md`. The short form:

- **Decision log.** Each decision is written once: `studio.py decide`. A change is a new entry, "D-012 supersedes D-007, affected lanes: ui, core", made with `--supersedes D-007 --lanes ui,core` and broadcast at the next checkpoint. Nothing is decided again without new data.
- **Change by blast radius.** Local: the lane continues. Contract: pause the affected lanes, update `CONTRACTS.md`, resume. Foundation (stack or model): stop all lanes, and the lead re-plans.
- **Rules before results.** A test result becomes a planned branch when the rule was written first. They live in `CONTRACTS.md`. Each invariant there names its test: `references/invariants.md`, read when you write one.
- **Fan-out gate.** Before more than the spike lanes run: `python3 scripts/studio/team_check.py --fan-out`. It fails until the spike is marked passed in the plan.

## Handoff

`docs/agent/TEAM.md` is the handoff document.

1. `python3 scripts/studio/team_check.py` passes.
2. `python3 scripts/studio/studio.py phase team-forge --next review-loop`.
3. Tell the builder in four lines: the lanes and who owns them, the spike and its pass rule, the first checkpoint, and that each task is delivered with `review-loop`. Then stop. This skill starts no lane.

## Reference map

| Read | When |
|---|---|
| `references/mechanisms.md` | before choosing a mechanism |
| `references/roles.md` | the role table (step 4), a team of people (step 2), slicing, spawning an agent, or an agent that is stuck |
| `references/plan-and-hooks.md` | writing `team.json` (step 2), and what step 4 generates, with the hooks and settings |
| `references/contract-pr.md` | before the first `BH-` test of a phase (step 4): one approval for its behaviours, contracts and tests |
| `references/protocols.md` | writing the checkpoints, and whenever a decision or a contract changes |
| `references/decision-map.md` | large unclear work, before any code. In production, also fill `docs/agent/FACTORY.md`: all five answers for each task |
| `../product-studio/references/plan-profile.md` | before spawning anything |
| `../review-loop/SKILL.md` | how a task is delivered once the lanes exist |
