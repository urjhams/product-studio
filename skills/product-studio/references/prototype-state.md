# Prototype state

This file explains the `prototype` project state: a quick proof of concept, built to answer one validation question with real users. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `prototype`. The old name of this state is `mvp`: a project file or a command that says `mvp` is read as `prototype`.

A prototype is not the first version of the product. It starts from the event model: one flow, a short timebox, light gates, no CI.

## What it optimises

An answer. The deliverable is one hero flow that testers can use, and the evidence for or against the validation question. Not maintainability, not the edges, not extensibility.

What a prototype leaves for production is validated intent, not code: the `BH-` behaviours, the decisions, the taste board and the evidence from users. `graduate` decides whether any of the code is kept or rewritten.

## Rules

| Rule | What it says |
|---|---|
| Validation question | Written at lock, with the testers and a kill metric: for example "7 of 10 testers finish the hero flow unaided". Without them the lock fails (`ideation.py check --lock`). |
| Timebox | `timebox_days` in the profile, 14 by default. When it ends, run `graduate` with the evidence, even if the question is not answered. |
| Research | Required. Cover the idea, the testers, libraries and design tools. Record every source with its access date. Agents do the reading, so it costs tokens, not the builder's time. |
| Lived problem | The builder's lived problems come first. |
| Scope | One hero flow, every state of it: empty, loading, error, success, and an integration being unreachable. Cut onboarding, settings and anything off the flow. |
| Mock | Mock everything except the one integration the question depends on. |
| Demo | A live walk through the real product is the pitch to testers. No slides, no video. |
| Design | The design-polish lane starts at hour 0, in parallel with build. |
| Default branch | Testers install from the default branch. Work lands on the integration branch. The daily checkpoint report asks the builder to promote; `scripts/studio/land.py promote`, whose permission prompt is the approval, moves the default branch forward to the checkpoint tag. |
| Checkpoint | Daily, plus a tester session at the end of each week. At each: integrate, one batch review, a report with the validation metric so far that asks to promote to testers. |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the question changes while there is time. |
| Options | Ship opinionated defaults. Add a user-facing option only when testers differ in a way the spec can name, and record it as `D-###`. Otherwise it goes to the backlog. |

## Differences from the event state

| Setting | Event | Prototype |
|---|---|---|
| Goal | one demo moment for judges, fixed deadline | answer one validation question with real users, timeboxed |
| Rubric | the event rubric, plus partner technology | the validation question and its kill metric |
| Lenses | demo-impact, correctness, security, taste | validation-impact, correctness, security, taste |
| Checkpoint | every 3 hours | daily |
| Smoke test | the demo path | the hero flow |
| Timebox | the event deadline | `timebox_days: 14` |
| Done bar | the demo landed | the validation evidence is written down |
| Exit | `graduate` | `graduate` with the validation evidence: Continue (start production), Redirect, Cut or Stop |

Machinery the prototype will have, held by later layers of the v3 plan and not built at this commit:
- UI proof for the hero flow, on the simulator: layer 24.
- An overnight report each morning: the human loop (layer 10).

## Gates and review: on, in trunk mode

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. As in the event state, review happens at the checkpoint, not per change.

- Integration: `trunk`. A leaf slice lands on the integration branch (`dev` by default) with `scripts/studio/land.py commit -m "<message>" -- <paths>`, after the free gate (format, secrets, build, tests, then the smoke test). No pull request.
- A sensitive path or a spine change (an intent file, a `BH-` tagged test, or an irreversible class such as a schema, a migration, auth or payments) is refused by `land.py commit` and goes through a pull request and the merge policy, `trunk_gate`, which stacks it for the builder. A stacked spine change is named in the checkpoint report for the builder's ruling.
- `review.verifier` is `off`: no verifier agent; the lead triages the batch.
- A leaf finding (`profile.review.leaf_doubt` is `next_slice`) becomes a fix slice for the next slice: no fixer loop, nothing stacks.
- Review: `checkpoint`, daily. `scripts/studio/land.py checkpoint` asks for one batch review of the range since the last `checkpoint-N` tag, turns findings into fix slices (`.product-studio/fix-slices.jsonl`), runs the smoke test, tags `checkpoint-N+1`, and reports with at most 3 questions. The first asks the builder to promote the tag to testers.
- Lenses: validation-impact, correctness, security; taste when the range touches UI. The validation-impact lens asks whether the change serves the validation question.
- Smoke test: the hero flow, `profile.gates.smoke_cmd`. While it is empty, the report says so.
- Light hooks: format, verify on stop, secrets guard, git guard, merge guard.
- Work never happens on the default branch. It moves only when the builder runs `land.py promote`, forward to the last checkpoint tag.

## Real user data

The secret deny rules hold from the first day. The Bash sandbox waits for real user data (`profile.isolation.sandbox` is `on_real_user_data`). The day testers' data is collected (accounts, recordings, anything that is not fake), the builder runs `python3 scripts/studio/studio.py set profile.isolation.real_user_data=true` and the review-loop scaffold again. From then on Bash runs in the sandbox with `failIfUnavailable` and reaches only the allowlist (`house-rules.md`, Isolation), and tests use fake data only.

## Overnight runs

Research, ideation follow-ups and leaf lanes may run unattended overnight, as in the event state. Nothing waits in a session: a slice lands through `land.py commit` or is refused, and a sensitive change is stacked. The default branch does not move overnight. The builder wakes to one report, the last checkpoint's, and promotes from it. Answer on a pull request: `land.py inbox`.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` prints a flag for an `NC` or `research-only` asset and exits 0. `graduate` to `production` needs it gone.
- CI: not required. The local gate is the gate.
- Release process: none. No verifier agent and no revert-and-rerun check.

The safety floor stays: no secrets in the repository, test data labelled as fake.

## Pitch and rubric

A live walk through the real product, no slides, no video. The rubric is the validation question and its kill metric.

## Done bar

- The hero flow passes the completion bar in every state.
- The validation evidence is written down: the kill metric, measured with the testers, against its target.
- The live demo passes the stranger test.
- The taste gate passed on the hero flow.
- The default branch has the version testers get: the integration branch was promoted.

## Exit

When the testers have answered the question, or the timebox ends, run `graduate`. It reaches one verdict, citing the validation evidence: Continue (start production), Redirect, Cut or Stop. Continue may move the project to `production`; what production keeps is the validated intent, not the code.
