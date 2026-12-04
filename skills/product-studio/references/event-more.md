# Event, the rest

Read when the demo script is written, when the time is allocated, and before a run is left overnight.

## Demo-ready app

- The app opens in a demoable state with seeded fixtures loaded.
- Reset to demo state is one step.
- Fixtures work with no network. Venue wifi is the most common failure.
- The one live integration has a fallback: a recorded clip, a canned response or a cached last-good result.
- Fixture data is plausible but visibly fake.

## Time allocation

| Share | Use |
|---|---|
| 60% | build |
| 15% | eval |
| 25% | demo polish and rehearsal |

## Overnight runs

Research, ideation follow-ups and leaf lanes may run unattended while the builder sleeps. Nothing waits in a session: a slice lands through `land.py commit` or is refused with its reason, and a sensitive change is stacked. The default branch does not move overnight. The builder wakes to one report, the last checkpoint's, and promotes from it.
