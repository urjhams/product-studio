# Event state

This file explains the `event` project state: a hackathon or other deadline with judges. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `event`.
## What it optimises

A product that demos itself to judges at a fixed deadline. The deliverable is one hero flow that lands in a room, once. Not maintainability or extensibility.

## Rules

| Rule | What it says |
|---|---|
| Research | Required. Cover the idea, the tracks and rubric, partner docs, libraries and design tools. Record every source with its access date. |
| Lived problem | The event does not supply the customer and the pain on open or wildcard tracks. The builder's lived problems come first. Take a given problem only when the track names one. |
| Scope | One hero flow, every state of it: empty, loading, error, success, and the live integration being unreachable. Cut onboarding, settings and anything off the flow. |
| Mock | Mock everything except the one integration that is the wow. Never fetch live on stage: seed and cache. |
| Demo | A live talk while running the real product is the default pitch. No slides. A video is a recording of that live demo with voice, made only if the event requires one. |
| Design | The design-polish lane starts at hour 0, in parallel with build. It is not a last-day pass. |
| Rehearsal | The live demo is rehearsed end to end by the evening of day 1 and passes the stranger test. |
| Track re-checks | Re-read the tracks on the morning and the evening of day 1. Tracks change: a wildcard track can appear after the event document was read. |
| Side challenges | Decide at lock which side challenges to enter. Do not reopen the decision. |
| Default branch | Judges open the default branch. Work lands on the integration branch. Every checkpoint report asks the builder to promote, with a recommendation; the builder runs `scripts/studio/land.py promote`, whose permission prompt is the approval, and the default branch moves forward to the checkpoint tag. Run a checkpoint and promote before submitting, and again after any late fix. |
| Checkpoint | Every 3 hours, plus the rehearsal on the evening of day 1. At each: integrate, one batch review, one report that asks to promote. |
| Partner keys | The demo runs with zero partner keys, and demo credentials are fixed. The day before, `studio.py prepare --event` writes `env.example` and a key check (`setup.md`). |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the demo changes while there is time. |

## Demo-ready app

- The app opens in a demoable state with seeded fixtures loaded.
- Reset to demo state is one step.
- Fixtures work with no network. Venue wifi is the most common failure.
- The one live integration has a fallback: a recorded clip, a canned response or a cached last-good result.
- Write the demo script (`DS-##` steps) before the last checkpoint, not during it.
- Fixture data is plausible but visibly fake.

## Time allocation

| Share | Use |
|---|---|
| 60% | build |
| 15% | eval |
| 25% | demo polish and rehearsal |

## Pitch and rubric

Live demo, no slides, video only if the event requires it. The rubric is the event rubric plus partner technology.
