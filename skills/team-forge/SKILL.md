---
name: team-forge
description: Turn a locked idea or an existing brief into a delivery setup for one project. Use when the user has a lock.md or a brief and asks to plan lanes, split work between agents or people, choose between subagents, an agent team, a dynamic workflow or worktree sessions, write TEAM.md or CONTRACTS.md, or generate the project's agent roles, hooks and settings. Also use when several people, or one person with several agents, must agree who owns which files so their agents do not collide. Gives every role a model tier and an effort from the plan profile. Runs this one phase only and ends with docs/agent/TEAM.md as the handoff document. Not for finding or locking an idea (ideation-lab), delivering or reviewing a task once lanes exist (review-loop), first-time project setup (product-studio), or a verdict after the event (graduate).
---

# Team Forge

This skill turns a locked idea into a setup that several agents, or several people with their agents, can build in at the same time without waiting on each other: lanes with file ownership, contracts between lanes, a decision log, role definitions, hooks and settings. It runs this one phase only and ends with `docs/agent/TEAM.md` as the handoff document.

Paths that start with `references/` or `templates/` are inside this skill's directory. `scripts/studio/...`, `docs/agent/...` and `.product-studio/...` are inside the project. `../product-studio/` and `../review-loop/` are sibling skills.

## Inputs

| Input | Where it comes from | If it is missing |
|---|---|---|
| The lock, the leverage map, the completion bar | `.product-studio/ideation/` (from `ideation-lab`) | Take the builder's brief. Ask for the hero flow, the demo steps and the riskiest part, one question at a time. |
| The taste board | `~/.product-studio/taste-board.md`, or the project copy | Ask the builder to fill it before any UI lane starts. |
| The roster | the builder: solo, or people with their skills | Assume solo and say so. |
| The time left | the lock, or the builder | Ask. Nothing is planned without it. |
| The plan profile and the budget | `python3 scripts/studio/studio.py show capabilities.budget` | No project file: run setup with `product-studio` first. |
| The state | `studio.py show state`, then its reference in `../product-studio/references/`: `<state>-state.md`, and `<state>-build.md` for `event` and `prototype` | The same. |

## 1. Research before generating

This step is required. The mechanisms below are young and change between versions.

1. **The host.** Run `claude --version`. Check whether agent teams are on (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` in the environment or in settings) and whether dynamic workflows are available in this session. Read `references/mechanisms.md` for the limits that were verified, and check anything this plan depends on against the current documentation. On a host that is not Claude Code, only subagents or separate sessions apply, and the hooks are advisory.
2. **The repository.** Find the stack, the test command, the build command, the formatter, whether CI exists, the default branch, and whether the integration branch exists. Set what you find: `python3 scripts/studio/studio.py set "profile.gates.test_cmd=<cmd>" "profile.gates.build_cmd=<cmd>" "profile.gates.format_cmd=<cmd> {file}"`.
3. **Tools.** `python3 scripts/studio/studio.py discover --write`. Never install anything to make a plan work: name it and ask.
4. **Record it**: `studio.py decide "<what was found and chosen>" --why "<evidence>"`.

## 2. Plan the lanes

A lane is a slice of the work with one owner and its own files.

- Cut lanes from the leverage map (what is built), the completion bar (the states of the hero flow) and the live demo steps. A borrowed component is a task inside a lane, not a lane.
- **No two lanes own the same files.** An owned path is one exact file or a whole directory (`dir/**`). A shared file, such as a dependency manifest or the project file, belongs to exactly one lane, usually the lead's.
- **The design-polish lane starts at hour 0.** It owns the visual layer, the completion bar and the live demo path, with the project's design tool, and with the `design-taste-frontend` skill whenever the session has it. It is not a last-day pass.
- **Spike first.** Start with one or two agents on the riskiest assumption from the lock. The pass rule is written before the spike runs. Fan out only after it passes.
- **Time allocation** from the lock, as clock times: 60% build, 15% eval, 25% demo polish and rehearsal by default.
- **Task admission**: which step of the live demo does this task improve? If none, it goes to the backlog.

Write the plan to `.product-studio/team.json`. The scripts and the hooks read this file:

```json
{
  "spike": {"what": "<the riskiest assumption>", "pass_rule": "<observable, with a number>", "status": "pending", "lanes": ["core"]},
  "time": {"hours": 20, "build": 60, "eval": 15, "demo": 25},
  "lanes": [
    {"name": "core", "owner": "agent", "agent": "builder-core", "paths": ["Sources/Core/**", "Package.swift"],
     "test_cmd": "swift test", "mechanism": "subagent"},
    {"name": "ui", "owner": "agent", "agent": "design-polish", "paths": ["App/Views/**"],
     "test_cmd": "", "mechanism": "subagent", "starts_at_hour": 0}
  ]
}
```

Slices go in `"slices"`: `{"id", "behaviour" (one sentence), "check", "est_min" (10 to 40), "owner" (a lane), "depends_on" (slice ids), "kept_by_builder"}`, plus optional `feature`, `riskiest`, `status` (`active` while a builder agent works on it) and `gate_failures`. `team_check.py` fails a slice with no check, a bad `est_min`, a non-lane owner, more than 10 slices in a feature or two active slices for one builder agent, and warns when the first slice is not the riskiest. `--stacked <lane>=<n>` fails a lane at 5 stacked pull requests. Task admission refuses a slice with `gate_failures` of 3 or more. `owner` of a lane is `agent` or a person's name. `mechanism` is one of `inline`, `subagent`, `agent-team`, `workflow`, `session`, `person`. A project with no UI sets `"no_ui_reason"` in place of a design-polish lane. A path whose change `git revert` cannot undo (a schema, a migration, auth, payments, deletion of user data), and that the default spine paths miss, goes in `"spine_paths"` (a list of globs) and in the Spine section of `TEAM.md`.

## 3. Choose the mechanism for each lane

| Mechanism | Choose it when | Plan profile |
|---|---|---|
| Subagents | focused work where only the result matters; each builder in its own worktree | `max` and `pro` |
| An agent team | teammates must discuss and challenge each other; interactive sessions only | `max`, when the flag is on |
| A dynamic workflow | a large fan-out planned in code, or cross-checked work | `max`; on `pro` only with the builder's approval for one high-value task |
| Separate sessions in git worktrees | long-lived independent lanes, or one lane per person | `max` and `pro` |
| Inline, in sequence | gated work, or anything over budget | always |

The criteria and the verified limits are in `references/mechanisms.md`. Write the mechanism and the one-line reason for it in the Parallelism table of `TEAM.md`.

**The budget is a hard input.** Stay inside `capabilities.budget.concurrency`. At `guard_pct` percent of the usage window, stop fanning out, finish inline and report. When a workflow or a team is unavailable or over budget, use the `pro` column and record it: `studio.py decide "Ran <lane> with subagents in batches" --why "<what was unavailable>"`.

## 4. Generate

Run these in order, from the project root. Each one fills its templates from the project file, never overwrites a file it did not write, and can be run again after a change.

If a command stops with "cannot write" on a path under `.claude/`, the host or its sandbox protects that folder. Do not generate the files somewhere else and do not copy them in by another route: give the builder the exact command to run in their own terminal, and go on with what does not depend on it.

A lane name is lower-case letters, digits and hyphens: the lane step puts it into file paths. The plan check validates the lane names and the owned paths, so it runs as soon as the team module is installed, before any lane is scaffolded.

```sh
python3 ../product-studio/scripts/scaffold.py --dest . --module ../review-loop/templates
python3 ../product-studio/scripts/scaffold.py --dest . --module templates
python3 scripts/studio/team_check.py
# once per lane an agent builds:
python3 ../product-studio/scripts/scaffold.py --dest . --module templates/lane --set LANE=<name> --set "LANE_PATHS=<paths>" --set "LANE_TEST_CMD=<command>"
# only when a lane uses an agent team:
python3 ../product-studio/scripts/scaffold.py --dest . --module templates/agent-team
# the final check:
python3 scripts/studio/team_check.py
```

| Generated | What it is |
|---|---|
| `docs/agent/TEAM.md` | lanes and owners, the file-ownership map, the spike, the mechanism per lane, checkpoints, the time allocation, the task admission rule, the backlog |
| `docs/agent/CONTRACTS.md` | the interfaces lanes build against, and the decision rules fixed before a result is seen. A model or stack swap stays behind a contract |
| `docs/agent/BEHAVIORS.md` | one `BH-###` per state of the hero flow, copied from the completion bar |
| `docs/agent/handoff/<lane>.md` | what a lane finished, what is next, what blocks it |
| `.claude/agents/` | `lead`, `builder-<lane>`, `eval`, `design-polish`, `researcher`, plus the review lenses and the fixer from `review-loop` |
| `.claude/hooks/studio/` and `.claude/settings.json` | the hooks below, and allow rules for the project's own scripts and each lane's test command |
| `scripts/studio/team_check.py` | the plan check |

Then fill what a script cannot: the tables in `TEAM.md` (lanes, parallelism, checkpoints as clock times, time allocation), the contracts with their fixtures, and the behaviors from the completion bar. Run `python3 scripts/studio/team_check.py` again: it also checks that `TEAM.md` lists the same lanes as the plan.

The generated agents, hooks and settings reach the integration branch through a pull request the builder approves, as in `../review-loop/SKILL.md` ("Install, once per project").

## Roles

Every role gets its model and its effort from the plan profile when the file is generated. Choose the tier before writing a brief: the lowest that fits the job.

| Role | Job | Writes code | Cost note |
|---|---|---|---|
| `lead` | integrates between checkpoints, admits tasks, records decisions, lands pull requests | no | a wrong call here costs every lane: the strong tier on `max` |
| `builder-<lane>` | builds one lane, inside its owned paths, in its own worktree when run as a subagent | yes | most of the usage: the mid tier, medium effort |
| `eval` | runs tests and measurements, reports numbers, applies the rules fixed in advance | no | low effort |
| `design-polish` | the visual layer, the completion bar, the live demo path, from hour 0 | yes | the mid tier; the judgment on its screens is the taste lens |
| `researcher` | one question per brief, every claim sourced | no | low effort |
| `lens-*`, `fixer` | review and fixes, from `review-loop`. The taste lens is the taste critic: read-only, it judges screenshots against the taste board | lenses no | the taste lens is the one reviewer on the strong tier |
| `expert-<slug>` | a field expert, if `ideation-lab` created one | no | on request |

Read the table with `studio.py show capabilities.budget.roles`. A plugin agent ignores `hooks`, `mcpServers` and `permissionMode` in its file, which is why these roles are generated into the project.

## Hooks and settings

| Hook | Event | What it holds | Label |
|---|---|---|---|
| `task_admission` | `TaskCreated` | a task cites a contract, a `BH-###` or a demo step, and an owned path | ci-enforced, agent teams |
| `task_done` | `TaskCompleted` | that lane's tests pass, or the failing output comes back | ci-enforced, agent teams |
| `teammate_idle` | `TeammateIdle` | no uncommitted changes, and a handoff note is written | ci-enforced, agent teams |
| `guard_git` | `PreToolUse` on Bash | no force push to a shared branch, no `reset --hard` there, no branch deletion, no work on a shared branch | ci-enforced |
| `format` | `PostToolUse` on edits | the formatter runs on the file just written | ci-enforced |
| `team_check.py` | run by hand and at checkpoints | no two lanes own the same files; the mechanism fits the plan profile; design-polish starts at hour 0; the spike has a pass rule | enforced |

- The agent teams flag is set only when a lane uses a team (the `agent-team` module). The module refuses on a plan profile without teams.
- Leave `teammateMode` at its default. Change it only if the builder asks for split panes: it is their terminal.
- The three task hooks fire only inside agent teams. With subagents or separate sessions, the lead applies the same three rules by hand.
- On a host without hooks, everything in this table except `team_check.py` is advisory. Say so once.

## Protocols

The full text is in `references/protocols.md`. The short form:

- **Decision log.** Each decision is written once: `studio.py decide`. A change is a new entry, "D-012 supersedes D-007, affected lanes: ui, core", made with `--supersedes D-007 --lanes ui,core` and broadcast at the next checkpoint. Nothing is decided again without new data.
- **Change by blast radius.** Local: the lane continues. Contract: pause the affected lanes, update `CONTRACTS.md`, resume. Foundation (stack or model): stop all lanes, and the lead re-plans.
- **Rules before results.** A test result becomes a planned branch when the rule was written first. They live in `CONTRACTS.md`.
- **Fan-out gate.** Before more than the spike lanes and design-polish run: `python3 scripts/studio/team_check.py --fan-out`. It fails until the spike is marked passed in the plan.

## A team of people

- Each person owns one or more lanes. The owner in the plan is their name, and the mechanism is `person` or `session`.
- Each person's agents follow the same `TEAM.md`, the same contracts and the same decision log.
- The lead can be a person. That person records decisions and runs the checkpoints.
- Two people never own the same paths. A contract changes only through the contract protocol, so everyone's agents hear about it at the next checkpoint.

## Handoff

`docs/agent/TEAM.md` is the handoff document.

1. `python3 scripts/studio/team_check.py` passes.
2. `python3 scripts/studio/studio.py phase team-forge --next review-loop`.
3. Tell the builder in four lines: the lanes and who owns them, the spike and its pass rule, the first checkpoint, and that each task is delivered with `review-loop`. Then stop. This skill starts no lane.

## Reference map

| Read | When |
|---|---|
| `references/mechanisms.md` | before choosing a mechanism |
| `references/roles.md` | slicing, spawning an agent, an agent that is stuck, or people on the team |
| `references/protocols.md` | writing the checkpoints, and whenever a decision or a contract changes |
| `references/decision-map.md` | large unclear work, before any code. In production, also fill `docs/agent/FACTORY.md`: all five answers for each task |
| `../product-studio/references/plan-profile.md` | before spawning anything |
| `../review-loop/SKILL.md` | how a task is delivered once the lanes exist |
