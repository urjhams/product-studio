# Team

This file says who owns what, how the work runs in parallel and when the lanes meet.

## Lanes

| Lane | Owner | Agent definition | Owned paths | Test command |
|---|---|---|---|---|
| <lane> | <person name or agent role> | <.claude/agents/builder-lane.md> | <glob, glob> | <command> |

No two lanes own the same files. `python3 scripts/studio/team_check.py` fails when they do.

## Start

Start with 1 or 2 agents on the riskiest spike. Fan out only after the spike passes. The spike and its pass rule come from `.product-studio/ideation/lock.md`.

- Spike: <the riskiest spike from lock.md>
- Pass rule: <the pass rule from lock.md>

## Parallelism

| Lane | Mechanism | Criterion that chose it (one line) |
|---|---|---|
| <lane> | <subagent, agent team, dynamic workflow, separate session> | <one line> |

- Concurrency cap: {{CONCURRENCY}} (plan profile `{{PLAN_PROFILE}}`).
- Budget guard at {{GUARD_PCT}}%: stop fanning out, finish the work inline, report to the builder.

## Checkpoints

| Time | What must run | Who integrates | What is broadcast |
|---|---|---|---|
| <clock time> | <what must work by then> | <lead or person> | <superseding decisions, affected lanes> |

## Time allocation

Default split is 60/15/25.

| Part | Share | Clock time |
|---|---|---|
| Build | <60%> | <from - to> |
| Eval | <15%> | <from - to> |
| Demo polish and rehearsal | <25%> | <from - to> |

## Task admission

Which step of the live demo does this task improve? If none, it goes to the backlog.

## Backlog

| Task | Why not now |
|---|---|
| <task> | <no live demo step improved> |

## Design-polish lane

The design-polish lane starts at hour 0. It owns the visual layer, the completion bar and the live demo path. It never adds features.

## People

Use this section when the team has more than one person.

| Person | Lane | Agents they run |
|---|---|---|
| <name> | <lane> | <agent definitions> |

Each person's agents follow this file and `docs/agent/DECISIONS.md`. The lead can be a person.
