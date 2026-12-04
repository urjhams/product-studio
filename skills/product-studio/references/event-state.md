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
| Rehearsal | The live demo is rehearsed end to end by the evening of day 1 and passes the stranger test. |
| Track re-checks | Re-read the tracks on the morning and the evening of day 1. Tracks change: a wildcard track can appear after the event document was read. |
| Side challenges | Decide at lock which side challenges to enter. Do not reopen the decision. |
| Partner keys | The demo runs with zero partner keys, and demo credentials are fixed. The day before, `studio.py prepare --event` writes `env.example` and a key check (`setup-write.md`, Event: the day before). |
| Spike | The riskiest real integration goes in the first spike. If it cannot work, the demo changes while there is time. |

Write the demo script (`DS-##` steps) before the last checkpoint, not during it.

The demo-ready app, the time allocation and overnight runs: `event-more.md`, read when the demo script is written, when the time is allocated and before a run is left overnight.

## Pitch and rubric

Live demo, no slides, video only if the event requires it. The rubric is the event rubric plus partner technology.
