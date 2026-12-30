# Team

This file says who owns what, how the work runs in parallel and when the lanes meet.

## Lanes

| Lane | Owner | Agent | Owned paths | Test command |
|---|---|---|---|---|
| <lane> | <person name or agent role> | <agent name> | <glob, glob> | <command> |

No two lanes own the same files. `python3 scripts/studio/team_check.py` fails when they do.

## Spine

A spine path is a class `git revert` cannot undo: a schema, a migration, a cache format, auth, payments, a permission prompt. A change to one, to an intent file (BEHAVIORS, CONTRACTS, CONSTRAINTS, GLOSSARY, the lock) or to a `BH-` tagged test is always a pull request a person rules on, and never lands on its own. The defaults apply in every project (`python3 scripts/studio/studio.py show profile.merge.spine_paths`). Add this project's own to `spine_paths` in `.product-studio/team.json`, and list them here.

| Spine path | What breaks if it goes wrong, and why it is hard to undo |
|---|---|
| <glob> | <one line> |

## Start

Start with 1 or 2 agents on the riskiest spike. Fan out only after the spike passes. The spike and its pass rule come from `.product-studio/ideation/lock.md`. The result goes in `leverage-map.md` (Spike, Result), never in lock.md.

- Spike: <the riskiest spike from lock.md>
- Pass rule: <the pass rule from lock.md>

## Parallelism

| Lane | Mechanism | Criterion that chose it (one line) |
|---|---|---|
| <lane> | <subagent, dynamic workflow, separate session> | <one line> |

- Concurrency cap: {{CONCURRENCY}} (plan profile `{{PLAN_PROFILE}}`).
- Budget guard at {{GUARD_PCT}}%: stop fanning out, finish the work inline, report to the builder. Claude Code waits for a usage limit's reset by itself: build no wait.
- How to wait: a command of under ten minutes runs in the foreground with its timeout set. A longer one is started in the background by the lead, who goes on or ends the turn until it reports. Never ask again and again whether it has finished or its file is there.
- A full suite and a browser, simulator or emulator run go through `python3 scripts/studio/studio.py heavy -- <command>`: one at a time on this machine, and what it starts ends with it.

## Checkpoints

| Time | What must run | Who integrates | What is broadcast |
|---|---|---|---|
| <date and clock time, as 2026-12-30 14:00> | <what must work by then> | <lead or person> | <superseding decisions, affected lanes> |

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

## People

Use this section when the team has more than one person.

| Person | Lane | Agents they run |
|---|---|---|
| <name> | <lane> | <agent definitions> |

Each person's agents follow this file and `docs/agent/DECISIONS.md`. The lead can be a person.
