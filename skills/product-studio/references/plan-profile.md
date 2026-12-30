# Plan profile

The plan profile is the parallelism and model budget. It is asked once (never again when the project file has it), stored as `capabilities.plan_profile`, and compiled into `capabilities.budget`. Every skill reads the compiled numbers. With no stored answer on this machine nothing is guessed; `prepare`, which cannot ask, uses `pro`.

| | `max` | `pro` |
|---|---|---|
| Orchestration | dynamic workflows allowed for substantive tasks | an orchestrator plus small batches of subagents; a workflow only when the builder approves it for one high-value task |
| Agents at once (`concurrency`) | 4 | 2 |
| Ideation divergers (`divergers`, `diverger_run`) | 4 lenses, in parallel | 2 lenses, one after the other |
| Review lenses (`lens_groups`, `lens_run`) | one agent per lens, security with scope, in parallel | two merged agents: correctness with tests, security with scope |
| Taste lens | on UI pull requests | on UI pull requests |
| Strong model | diverger, critic, lead, taste lens | critic and taste lens only |
| Guard (`guard_pct`) | stop and report at 80% of the usage window | stop and report at 60%, and prefer sequential work |

Read a value with `python3 scripts/studio/studio.py show capabilities.budget.<field>`.

## Model tier and effort come first

Before a brief is written, the tier and the effort are chosen. A strong model on a lookup, or high effort on a rename, spends quota for nothing.

| Tier | Model | Use for |
|---|---|---|
| small | `haiku` | locate and extract, mechanical edits, log scanning |
| mid | `sonnet` | building, reviewing, research with judgment |
| strong | `opus` | where judgment decides the result: the critic, the taste lens, integration on `max` |

Effort: `low` for lookups, `medium` by default, `high` for judges.

- The per-role table is `show capabilities.budget.roles`. Generated agent files get their `model` and `effort` from it.
- Every spawn names a model and an effort, including one-off subagents. If the role is not in the table, pick the lowest tier that fits and say why in one line.
- In `event` and `prototype` the install sets `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`: an agent with no named model runs on it, not on the session's model. It sets `CLAUDE_CODE_SUBAGENT_EFFORT=medium` beside it, for an agent with no named effort (Claude Code 2.1.315 or newer; `preflight` fails below it). It does not reach forks, forked skills and teammates: name their effort. A value the project's settings already have stays. Never set `CLAUDE_CODE_EFFORT_LEVEL`: it would also override the security lens. The strong tier stays `opus`, also when the session runs on a stronger model.
- To map the strong tier to another model: `studio.py set budget.models.strong=<alias>`. One place, every role follows.
- Subagent frontmatter has no `temperature` field and ignores unknown fields without an error. Variety comes from structure: different lenses, fresh contexts, a separate critic.

Label: the validator fails an agent definition in this bundle that lacks `model` or `effort` (`enforced`). For a spawn at run time the rule is `advisory`.

## Bench: routing from this project's own runs

`studio.py bench` says "not enough runs" below 30 recorded slices (`studio.py run --model role=id --outcome ...`). With enough it prints counts per role and model: landed, stacked, failed, rework rounds, tokens. Models of a role are tied when their landed counts differ by at most `--margin` (default 2). `bench --plan role=model` prints the replay plan and a token estimate, then stops: the replay is paid, so it is a `money` interrupt. A default in this file changes only through `studio.py decide` that cites the table; bench changes nothing.

## Degrading

When a workflow is not available, is switched off, or would pass the guard, use the `pro` column for that step: small batches of subagents, sequential where possible. Record it once: `studio.py decide "Ran <step> in the pro column" --why "<what was unavailable>"`.

## The guard

The guard is `advisory`: watch the usage window and stop fanning out at the percentage. At the limit itself Claude Code waits for the reset and goes on by itself: build no wait.

## Under Ultracode

The workflow's own concurrency limit applies, not `concurrency`. Count writers separately: at most as many as there are lanes with their own files.

The lead session of a delegate run is `profile.lead`: `model` (`fable` or `opus`), `effort` and `ultracode`, set with `studio.py set` and printed by `studio.py preflight`. The effort is `medium`; the plan and the contract pull request get `high`, typed as `/effort high` before them.

## Plan profile and agents

- **Choose the model tier and the effort before writing a brief.** Small for lookups and mechanical work, mid for building and review, strong only where judgment decides the result (the critic, the taste lens, the lead on `max`). The table is `python3 scripts/studio/studio.py show capabilities.budget.roles`.
- Every agent definition and every spawn names both. Nothing inherits a strong model or a high effort by default.
- Stay inside `capabilities.budget.concurrency`. At `guard_pct` percent of the usage window, stop fanning out, finish inline and report.
- When a workflow is unavailable or over budget, fall back to the `pro` column and record that you did (`studio.py decide`).
