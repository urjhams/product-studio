# Prototype state

This file explains the `prototype` project state: a quick proof of concept, built to answer one validation question with real users. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `prototype`.

A prototype is not the first version of the product. It starts from the event model: one flow, a short timebox, light gates, no CI.

## What it optimises

An answer. The deliverable is one hero flow that testers can use, and the evidence for or against the validation question. Not maintainability, not the edges, not extensibility.

## Rules

| Rule | What it says |
|---|---|
| Validation question | Written at lock, with the testers, a kill metric ("7 of 10 finish the flow"), a return reason and a deletion test. Without them the lock fails (`ideation.py check --lock`). |
| Timebox | `timebox_days` in the profile, 14 by default. When it ends, the builder types `/product-studio:graduate` with the evidence, even if the question is not answered. |
| Research | Required. Cover the idea, the testers, libraries and design tools. Record every source with its access date. Agents do the reading, so it costs tokens, not the builder's time. |
| Lived problem | The builder's lived problems come first. |
| Scope | One hero flow, every state of it: empty, loading, error, success, and an integration being unreachable. Cut onboarding, settings and anything off the flow. |
| Mock | Mock everything except the one integration the question depends on. |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the question changes while there is time. |

Overnight runs and the old name `mvp`: `prototype-more.md`, read before a run is left overnight and when a project file or a command says `mvp`. Real user data is in `prototype-build.md`, read in build or later.

Growth loop (`profile.learning`): `on`. The report may offer one lesson and one explain-back; `studio.py learning off` stops it (`growth-more.md`).

## Pitch and rubric

A live walk through the real product, no slides, no video. The rubric is the validation question and its kill metric.
