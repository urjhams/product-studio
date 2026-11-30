# Event state

This file explains the `event` project state: a hackathon or other deadline with judges. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `event`.

## What it optimises

A product that demos itself to judges at a fixed deadline. The deliverable is one hero flow that lands in a room, once, on someone else's schedule. Not maintainability, not the edges, not extensibility.

## Rules

| Rule | What it says |
|---|---|
| Research | Required. Cover the idea, the tracks and rubric, partner docs, libraries and design tools. Record every source with its access date. Agents do the reading, so it costs tokens, not the builder's time. |
| Lived problem | The event does not supply the customer and the pain on open or wildcard tracks. The builder's lived problems come first. Take a given problem only when the track names one. |
| Scope | One hero flow, every state of it: empty, loading, error, success, and the live integration being unreachable. Cut onboarding, settings and anything off the flow. |
| Mock | Mock everything except the one integration that is the wow. Never fetch live on stage: seed and cache. |
| Demo | A live talk while running the real product is the default pitch. No slides. A video is a recording of that live demo with voice, made only if the event requires one. |
| Design | The design-polish lane starts at hour 0, in parallel with build. It is not a last-day pass. |
| Rehearsal | The live demo is rehearsed end to end by the evening of day 1 and passes the stranger test. |
| Track re-checks | Re-read the tracks on the morning and the evening of day 1. Tracks change: a wildcard track can appear after the event document was read. |
| Side challenges | Decide at lock which side challenges to enter. Do not reopen the decision. |
| Default branch | Judges open the default branch. Work lands on the integration branch, so promote it before submitting: `scripts/studio/land.py promote` opens the pull request, the builder approves, `land.py approved <pr>` lands it. Do it at the last checkpoint, and again after any late fix. |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the demo changes while there is time. |

## Demo-ready app

- The app opens in a demoable state with seeded fixtures loaded.
- Reset to demo state is one step.
- Fixtures work with no network. Venue wifi is the most common failure.
- The one live integration has a fallback: a recorded clip, a canned response or a cached last-good result.
- Write the demo script (`DS-##` steps) before the last checkpoint, not during it.
- Fixture data is plausible but visibly fake. A screenshot outlives the demo.

## Time allocation

| Share | Use |
|---|---|
| 60% | build |
| 15% | eval |
| 25% | demo polish and rehearsal |

## Gates and review: on

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. They catch a broken demo path before a judge does.

- Merge policy: `stack_on_doubt`.
- Lenses: correctness, tests, security, scope, taste, demo-impact.
- Light hooks: format, verify on stop, secrets guard, git guard, merge guard.
- Every change goes through a pull request and the merge policy. Work happens on a task branch, never on the default branch. Pull requests target the integration branch (`dev` by default). The default branch moves only when a person approves.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` is silent. An `NC` or `research-only` asset is allowed and recorded in `docs/ATTRIBUTION.md`.
- CI: not required.
- Release process: none.

The safety floor stays: no secrets in the repository, validation where bad input crashes the demo path.

## Pitch and rubric

Live demo, no slides, video only if the event requires it. The rubric is the event rubric plus partner technology.

## Done bar

- The hero flow passes the completion bar in every state.
- The live demo was rehearsed end to end by the evening of day 1 and passes the stranger test.
- The taste gate passed on the hero flow.
- Fixtures are seeded, the demo runs with no network, and reset to demo state is one step.
- The fallback for the live part exists and was rehearsed.
- Tracks were re-read on the morning and the evening of day 1.
- The default branch has the final work: the integration branch was promoted before submitting.
- The submission checklist (`templates/submission/checklist.md`) is complete.

## Exit

When the event is over, run `graduate`. The event state is not one a product stays in.
