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
| Partner keys | The demo runs with zero partner keys, and demo credentials are fixed. The day before, `studio.py prepare --event` writes `.env.example` and a key check (`setup.md`). |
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

## Gates and review: on, in trunk mode

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. They catch a broken demo path before a judge does. Review happens at the checkpoint, not per change: a review round per small commit costs minutes and rounds an event does not have, and a trunk with a free local gate is how a winning team landed 880 commits in about 25 hours.

- Integration: `trunk` (`profile.integration.mode`). A leaf slice lands on the integration branch (`dev` by default) with `scripts/studio/land.py commit -m "<message>" -- <paths>`. It runs the free gate (format, secrets, build, tests, then the smoke test) and commits exactly those paths. No pull request.
- A sensitive path (auth, payments, dependency manifests, CI, the loop's own files) or a spine change is refused by `land.py commit`. A spine change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`), a test tagged with a `BH-` id, or an irreversible class (a schema, a migration, a cache format, auth, payments, a permission prompt). It goes through a pull request and the merge policy, `trunk_gate`, which stacks it for the builder. A stacked spine change is named in the checkpoint report for the builder's ruling. A UI change with no spine lands, and the taste lens judges it at the checkpoint.
- `review.verifier` is `off`: no verifier agent; the lead triages the batch.
- `review.mutation` is `off`: no revert-and-rerun.
- `gates.citations` is `off`.
- A leaf finding (`profile.review.leaf_doubt` is `next_slice`) becomes a fix slice for the next slice: no fixer loop, nothing stacks.
- Review: `checkpoint` (`profile.review.timing`). `scripts/studio/land.py checkpoint` prints the range since the last `checkpoint-N` tag for one batch review. The lenses run once on that range and record their verdicts. Run the checkpoint again: findings become fix slices in `.product-studio/fix-slices.jsonl`, the smoke test runs, the commit is tagged `checkpoint-N+1`, and the report asks at most 3 questions. The first is whether to promote the tag, recommended when the smoke test passed and no finding is high or critical.
- Lenses: demo-impact, correctness, security; taste when the range touches UI.
- Smoke test: the demo path, `profile.gates.smoke_cmd`. It is the one gate that matters. While it is empty, the report says so.
- Light hooks: format, verify on stop, secrets guard, git guard, merge guard. The git guard blocks a plain `git commit` on the integration branch and names `land.py commit`.
- Work never happens on the default branch. It moves only when the builder runs `land.py promote`, and only forward to the last checkpoint tag. The checkpoint never moves it, so an overnight run cannot.

## Overnight runs

Research, ideation follow-ups and leaf lanes may run unattended while the builder sleeps. Nothing waits in a session: a slice lands through `land.py commit` or is refused with its reason, and a sensitive change is stacked. The default branch does not move overnight. The builder wakes to one report, the last checkpoint's, and promotes from it.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` is silent. An `NC` or `research-only` asset is allowed and recorded in `docs/ATTRIBUTION.md`.
- CI and a release process: none.
- Growth loop: `off` until `graduate`.

The safety floor stays: no secrets in the repository, validation where bad input crashes the demo path. The secret deny rules hold (`house-rules.md`, Isolation). The Bash sandbox is recommended, not required (`profile.isolation.sandbox` is `recommended`): to turn it on, `studio.py set profile.isolation.sandbox=required` and run the review-loop scaffold again.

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
