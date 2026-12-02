# The plan file, what is generated, hooks and settings

## The plan file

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

## What is generated

| Generated | What it is |
|---|---|
| `docs/agent/TEAM.md` | lanes and owners, the file-ownership map, the spike, the mechanism per lane, checkpoints, the time allocation, the task admission rule, the backlog |
| `docs/agent/CONTRACTS.md` | the interfaces lanes build against, and the decision rules fixed before a result is seen. A model or stack swap stays behind a contract |
| `docs/agent/BEHAVIORS.md` | one `BH-###` per state of the hero flow, copied from the completion bar |
| `docs/agent/handoff/<lane>.md` | what a lane finished, what is next, what blocks it |
| `.claude/agents/` | `lead`, `builder-<lane>`, `eval`, `design-polish`, `researcher`, plus the review lenses and the fixer from `review-loop` |
| `.claude/hooks/studio/` and `.claude/settings.json` | the hooks below, and allow rules for the project's own scripts and each lane's test command |
| `scripts/studio/team_check.py` | the plan check |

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
