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
| Default branch | Work lands on the integration branch. Promote it when a version is ready for testers: `scripts/studio/land.py promote` opens the pull request, the builder approves, `land.py approved <pr>` lands it. |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the question changes while there is time. |
| Options | Ship opinionated defaults. Add a user-facing option only when testers differ in a way the spec can name, and record it as `D-###`. Otherwise it goes to the backlog. |

## Differences from the event state

| Setting | Event | Prototype |
|---|---|---|
| Goal | one demo moment for judges, fixed deadline | answer one validation question with real users, timeboxed |
| Rubric | the event rubric, plus partner technology | the validation question and its kill metric |
| Lenses | correctness, tests, security, scope, taste, demo-impact | validation-impact, correctness, security, taste |
| Timebox | the event deadline | `timebox_days: 14` |
| Done bar | the demo landed | the validation evidence is written down |
| Exit | `graduate` | `graduate` with the validation evidence: Continue (start production), Redirect, Cut or Stop |

Machinery the prototype will have, held by later layers of the v3 plan and not built at this commit:
- A daily checkpoint that the lenses review: trunk mode (layer 08).
- Promotion to testers as one step: the checkpoint (layer 08).
- UI proof for the hero flow, on the simulator: layer 24.
- A data guard that asks for the sandbox and an allowlist once real user data appears: the isolation floor (layer 13).
- An overnight report each morning: the human loop (layer 10).

## Gates and review: on

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time.

- Merge policy: `stack_on_doubt`.
- Lenses: validation-impact, correctness, security, taste. The validation-impact lens asks whether the change serves the validation question.
- Light hooks: format, verify on stop, secrets guard, git guard, merge guard.
- Every change goes through a pull request and the merge policy. Work happens on a task branch, never on the default branch. Pull requests target the integration branch (`dev` by default). The default branch moves only when a person approves.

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
