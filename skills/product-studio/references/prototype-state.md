# Prototype state

This file explains the `prototype` project state: a quick proof of concept, built to answer one validation question with real users. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `prototype`. The old name of this state is `mvp`: a project file or a command that says `mvp` is read as `prototype`.

A prototype is not the first version of the product. It starts from the event model: one flow, a short timebox, light gates, no CI.

## What it optimises

An answer. The deliverable is one hero flow that testers can use, and the evidence for or against the validation question. Not maintainability, not the edges, not extensibility.

What a prototype leaves for production is validated intent, not code: the `BH-` behaviours, the decisions, the taste board and the evidence from users. `graduate` decides whether any of the code is kept or rewritten.

## Rules

| Rule | What it says |
|---|---|
| Validation question | Written at lock, with the testers, a kill metric ("7 of 10 finish the flow"), a return reason and a deletion test. Without them the lock fails (`ideation.py check --lock`). |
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

Growth loop (`profile.learning`): `on`. The report may offer one lesson and one explain-back; `studio.py learning off` stops it (`growth-more.md`).

## Pitch and rubric

A live walk through the real product, no slides, no video. The rubric is the validation question and its kill metric.
