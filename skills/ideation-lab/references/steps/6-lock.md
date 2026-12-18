# Step 6. Lock

**6. Lock.** Write `lock.md` (the decision, kill criteria, the spike, the slice scope, the time allocation, side-challenge decisions), `live-demo.md` version 0 and `completion-bar.md` for the hero flow, and copy the picked idea's map to `leverage-map.md`. In the `event` state, add `video-recording.md` only if the track brief requires a video. Decide the open lock choices (spike pass rule, time allocation, side challenge) in a grill round too (see *How to ask* in `references/steps/5-score-and-pick.md`). Then run `python3 scripts/ideation.py check --lock`, and `python3 scripts/ideation.py attribution` to write `docs/ATTRIBUTION.md` from the leverage map (it fails on a borrowed row with no licence class). It fails on a missing document, an empty field, a demo script without a reset step, an empty taste board, or a taste-board row with no "what we take", tokens or date. In the `event` state it also fails when `live-demo.md` does not say how judges see the demo, or says "by URL" with no address.

## How judges see it

In the `event` state, copy the answer from the track brief into `live-demo.md`. When judges open a URL, the address is reserved now and the first build checkpoint is a placeholder page answering at it, before the first feature: fill "Live since" then, and "Checked from another network" from a device that is not on the team's network. Stop deploying 30 minutes before the submission deadline. A project the judges cannot open scores like one that was not built (seen in a project: Buildathon Berlin, 2026-12-17, D-077). A project locked before this line existed is caught at the start of the next session: the session card says the line is missing, and the session asks the builder at once, writes the answer and runs `check --lock` again.

## Adopted lock: joining a team that already chose

When the builder joins a team at an event (the `event` state only) whose idea and plan already exist, steps 1 to 5 are skipped: the team chose. Write `lock.md` with "- Adopted from:" in place of the idea ID, and its "## My part" section (the template's comment lists the four lines), then `live-demo.md` (the team's demo, with how judges see it) and `completion-bar.md` for the states of the builder's own part. No scorecard and no leverage map. When the part is a UI against someone else's service, read `references/design-tools.md`, Designing against a contract, before any screen is drawn. Then `python3 scripts/ideation.py check --lock`.

## Handoff

`lock.md` is the handoff document. Its Handoff section lists what `team-forge` reads: the lock, the leverage map, the completion bar, the taste board, the roster and the time left.

1. `python3 scripts/ideation.py check --lock` passes.
2. `python3 scripts/studio/studio.py phase ideation-lab --next team-forge`.
3. Tell the builder in three lines: the idea, the spike with its pass rule, and that `team-forge` is next. Then stop. This skill does not start the next phase.
