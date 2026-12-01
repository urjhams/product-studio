---
name: graduate
description: Decide what happens to a project after the event or the MVP, with evidence. Use when the user says the hackathon, the demo or the MVP is over and asks whether to continue, what to keep or throw away, for an architecture review, ADRs, a tech stack evaluation, a risk list or a two-week plan, or wants to move the project to the production state. Also runs the one audit round that is due after a project state change, and installs the production guardrails. Runs this one phase only and ends with a report as the handoff document. Not for building or reviewing a task (review-loop), planning lanes (team-forge), finding an idea (ideation-lab), or first-time setup (product-studio).
---

# Graduate

An event or an MVP ends with a demo and a pile of fast decisions. This skill turns that into a verdict and a plan that rest on evidence: what the judges or the users showed, what the code really is, and what the sources say about the stack. It runs this one phase only and ends with a report.

Paths that start with `references/` or `templates/` are inside this skill's directory. `scripts/studio/...`, `scripts/check.sh`, `docs/...` and `.product-studio/...` are inside the project. `../product-studio/` is the sibling skill.

## Two entries

| The builder says | Do |
|---|---|
| "The event is over", "the MVP is out", "should I continue", "what do I keep" | the whole path below, steps 1 to 8 |
| "An audit round is due", or the session card says so | only the audit round, step 8 |

## 1. Start

1. Read the project: `python3 scripts/studio/studio.py show`. No project file: ask the state and the plan profile first (`../product-studio/references/setup.md`). An existing repository that never used the studio can still graduate: run setup, then go on.
2. **Discover tools**: which search and fetch tools this session has, against `studio.py show capabilities.research`. Every outside claim in this phase needs a source with its access date. What could not be opened is written as not verified.
3. **Read the budget**: `studio.py show capabilities.budget`. Research and review here are done by small batches of subagents on the mid tier, at low or medium effort. One strong-tier read is worth paying for: the verdict.
4. If `ideation-lab` created a field expert, it can answer one question here: what the field needs before a real launch.

## 2. Gather the evidence

Write it down before judging. Nothing here is opinion.

| Evidence | Where |
|---|---|
| What the judges or the users did and said | the builder, in their words; scores, feedback, placements, recordings |
| What the lock promised | `.product-studio/ideation/lock.md`, `live-demo.md`, `completion-bar.md` |
| What was decided, and what was assumed | `docs/agent/DECISIONS.md`: every `D-###` and every `A-###` still open |
| Where the time went | `git log --date=iso`, grouped by day and by lane; rework and reverts |
| What kept blocking | `python3 scripts/studio/studio.py friction` |
| What is still stacked | `scripts/studio/land.py summary` |

Ask the builder what they do not have yet, one question at a time, with your guess.

## 3. The verdict

Fix the rule before reading the code, so the code cannot argue for itself.

| Verdict | It means | It needs |
|---|---|---|
| **Continue** | the idea and the core hold; build the next slice | a lived problem confirmed by someone outside the team, and a hero flow that worked |
| **Redirect** | the problem is real, the solution or the fit missed | evidence of the problem, and a named reason the solution missed: track fit, invisible value, the wrong user |
| **Cut** | one part is worth keeping, the product is not | the part, named, with who would use it |
| **Stop** | no confirmed problem, or no path worth two more weeks | the missing evidence, stated plainly |

**From a prototype**, the verdict cites the validation evidence: the validation question and the kill metric written at lock, what the testers did, and the number against the target. Continue means start production. Redirect, Cut and Stop read as above. The evidence has to exist before the verdict does: a prototype with no measurement gets a measurement first, not a verdict. What production keeps is validated intent, not code: the `BH-` behaviours, the decisions, the taste board and the evidence from users. The architecture review in step 4 decides which code, if any, is kept.

Give your verdict with the three facts that drove it, and let the builder decide. Record it: `studio.py decide "Verdict: <verdict>" --why "<the three facts>"`. On **Stop**, write the report's first two sections and end there.

## 4. Architecture review

Follow `references/architecture-review.md`: build the inventory from the code and not from the README, find where demo shortcuts leaked into the core, test each hot path at ten times the load, and classify every part as keep, rewrite or throw away with one line of evidence. A finding with no file path and no measurement is deleted.

## 5. Decisions as ADRs

Follow `references/adr.md`. A decision gets an ADR when it adds a dependency, draws a boundary, rejects a plausible alternative, changes the stack or the model, or is expensive to reverse. Each alternative carries a source. Start from `templates/ADR.md`, save as `docs/decisions/NNN-<slug>.md`, and add one line to the decision log with `studio.py decide`.

## 6. Tech stack evaluation

Follow `references/stack-evaluation.md`. Write the criteria and the decision rule first. The default is keep: only a failed criterion justifies a change, and a change needs an ADR. No rewrite for taste or for a wish to learn something.

## 7. Risks and the two-week plan

- The top five risks from the review, each with its first sign and a mitigation.
- `templates/two-week-plan.md`: ten working days. Days 1 to 3 retire the top risk. Every task names a risk or a user outcome, or it is removed.
- Write the report from `templates/REPORT.md` to `docs/graduation/REPORT.md`, with the plan beside it.

## 8. Changing state, and the audit round

Moving to `production` is a decision, not a default. A project that continues as a prototype stays in `prototype`.

1. `python3 scripts/studio/studio.py set state=production`, then `studio.py decide "State: production" --why "<verdict and evidence>"`. The merge policy becomes `ask`, CI becomes required, guardrails become `standard`, and one audit round becomes due.
2. Run the scaffold again for every installed module, so the agents, the hooks and the permissions follow the new profile (`../review-loop/SKILL.md`, Install).
3. **The audit round.** Follow `references/audit-round.md`: audit the top weaknesses with numbers, add the guardrails with today's debt recorded and not fixed, then pay it down in small pull requests.
   ```sh
   python3 ../product-studio/scripts/scaffold.py --dest . --module templates/guardrails/swift
   scripts/check.sh --baseline
   ```
   The module refuses while guardrails are `off`. Only a Swift template exists so far: another stack gets the written rules, and its template is added after a real repository has run it. The check needs `swiftlint`. If it is missing, name it and ask. Never install it yourself.
4. Run `python3 scripts/studio/studio.py licences` (`references/audit-round.md`, Licences). It must exit 0 in `production`.
5. **Project CI.** Run `python3 scripts/studio/studio.py ci-gate --template <this skill's directory>/templates/studio-gate.yml` from the project root. With no CI it writes `.github/workflows/studio-gate.yml`: it fetches the integration branch and runs the project gate and `studio.py licences` against the fetched ref. With a workflow or another CI it edits nothing and prints the steps to add. `.github` is a sensitive path (except under merge policy `auto_on_approve`, where only `.claude/**` and `scripts/studio/**` stack): land the file as a pull request for the builder, and ask them to make the check `studio-gate` required for the integration branch in the repository settings. Until then it only reports.
6. Close the round: `python3 scripts/studio/studio.py audit --done`. Then the one retro (`../product-studio/references/friction.md`, The retro): `studio.py retro --due`.
7. **The learning mission.** Read `docs/learning/MISSION.md` with the builder and write what changed. From an event, where the growth loop was off, write it now from `../product-studio/templates/learning/MISSION.md` (`../product-studio/references/growth-loop.md`).

The audit round is the same when a project moves between any two states: apply the new state's bar once to what already exists, record each accepted gap as a `D-###`, then close it.

This bundle does not give a project a production process. Release management, alerting, data migrations and on-call are the builder's to plan. `../product-studio/references/production-state.md` says what the state does change.

## Handoff

`docs/graduation/REPORT.md` is the handoff document.

1. `python3 scripts/studio/studio.py phase graduate --next review-loop` (or `--next ideation-lab` after a Redirect, or no next after a Stop).
2. Tell the builder in four lines: the verdict, the top risk, what day 1 of the plan is, and what explicitly does not change. Then stop.

## What is enforced

| Rule | Mechanism | Label |
|---|---|---|
| A state change makes one audit round due | `studio.py set state=...` | enforced |
| Guardrails are not installed in a state that has them off | the module's `requires` rule | enforced |
| A violation count can fall and never rise | `scripts/check.sh` and the ratchet file | enforced where it runs; ci-enforced once CI runs it |
| The verdict rule is fixed before the code is read; every claim has a source | this file | advisory |

## Reference map

| Read | When |
|---|---|
| `references/architecture-review.md` | step 4 |
| `references/adr.md` | step 5, and any later decision that needs an ADR |
| `references/stack-evaluation.md` | step 6 |
| `references/audit-round.md` | step 8, and whenever `studio.py audit` says a round is due |
| `templates/REPORT.md`, `ADR.md`, `two-week-plan.md` | the documents this phase writes |
| `templates/guardrails/` | the production guardrails: lint, hazard bans, a debt ratchet |
