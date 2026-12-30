# Event build

## Gates and review: on, in trunk mode

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. They catch a broken demo path before a judge does. Review happens at the checkpoint, not per change: a review round per small commit costs minutes and rounds an event does not have, and a trunk with a free local gate is how a winning team landed 880 commits in about 25 hours.

- Integration: `trunk` (`profile.integration.mode`). A leaf slice lands on the integration branch (`dev` by default) with `scripts/studio/land.py commit -m "<message>" -- <paths>`. It runs the free gate (format, secrets, build, tests, then the smoke test) and commits exactly those paths. No pull request.
- A sensitive path (auth, payments, dependency manifests, CI, the loop's own files) or a spine change is refused by `land.py commit`. A spine change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`, `.product-studio/ideation/lock.md`), a test tagged with a `BH-` id (adding a `BH-` test or a behaviour, and nothing else about them, lands like a leaf and is named in the next report), or an irreversible class (a schema, a migration, a cache format, auth, payments, a permission prompt). It goes through a pull request and the merge policy, `trunk_gate`, which stacks it for the builder. A stacked spine change is named in the checkpoint report for the builder's ruling. A UI change with no spine lands, and the taste lens judges it at the checkpoint.
- `review.mutation` is `off`: no revert-and-rerun, except under a delegate grant.
- `gates.citations` is `off`.
- A leaf finding (`profile.review.leaf_doubt` is `next_slice`) becomes a fix slice for the next slice; the change that fixes one sets its `status` to `done` in `.product-studio/fix-slices.jsonl`, and every report counts the open ones. A pull request gets one fixer round; then it lands with its medium findings as fix slices when the smoke test passes, and a high one holds it.
- Review: `checkpoint` (`profile.review.timing`). `scripts/studio/land.py checkpoint` prints the range since the last `checkpoint-N` tag for one batch review. The lenses run once on that range and record their verdicts. Run the checkpoint again: findings become fix slices in `.product-studio/fix-slices.jsonl`, the smoke test runs, the commit is tagged `checkpoint-N+1`, and the report asks at most 3 questions. The first is whether to promote the tag, recommended when the smoke test passed and no finding is high or critical.
- Lenses: demo-impact, correctness, security; taste when the range touches UI.
- Smoke test: the demo path, `profile.gates.smoke_cmd`. It is the one gate that matters. While it is empty, the report says so.
- Light hooks: secrets guard, git guard, merge guard. The git guard blocks a plain `git commit` on the integration branch and names `land.py commit`.
- Work never happens on the default branch. It moves only when the builder runs `land.py promote`, and only forward to the last checkpoint tag. Without a delegate grant the checkpoint never moves it, so an overnight run cannot. A grant (`studio.py delegate on`) covers the integration branch only, unless it says `--scope release`: then it is that approval, and the checkpoint promotes. Judges open the default branch: promote before submitting.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` is silent. Every licence class is allowed and recorded in `docs/ATTRIBUTION.md`.
- CI and a release process: none.
- Growth loop: `off` until `graduate`.

The safety floor stays: no secrets in the repository, validation where bad input crashes the demo path. The secret deny rules hold (`rules-more.md`, Isolation). The Bash sandbox is on (`profile.isolation.sandbox` is `on`): it warns and continues if it cannot start.

## The state's rules for the build phase

Moved from `event-state.md`; they apply while the project is in build.

| Rule | What it says |
|---|---|
| Demo | A live talk while running the real product is the default pitch. No slides. A video is a recording of that live demo with voice, made only if the event requires one. |
| Default branch | Judges open the default branch. Work lands on the integration branch. Every checkpoint report asks the builder to promote, with a recommendation; the builder runs `scripts/studio/land.py promote`, whose permission prompt is the approval, and the default branch moves forward to the checkpoint tag. Run a checkpoint and promote before submitting, and again after any late fix. |
| Checkpoint | Every 3 hours, plus the rehearsal on the evening of day 1. At each: integrate, one batch review, one report that asks to promote. |

## Done bar

- The hero flow passes the completion bar in every state.
- The live demo was rehearsed end to end by the evening of day 1 and passes the stranger test.
- The taste gate passed on the hero flow.
- Fixtures are seeded, the demo runs with no network, and reset to demo state is one step.
- The fallback for the live part exists and was rehearsed.
- Tracks were re-read on the morning and the evening of day 1.
- The default branch has the final work: the integration branch was promoted before submitting.
- The submission checklist (`templates/submission/checklist.md`) is complete. `templates/submission/`, for an event submission: README skeleton, partner technology table, checklist.

## Exit

When the event is over, the builder types `/product-studio:graduate`. The event state is not one a product stays in.
