# Step 6. Lock

**6. Lock.** Write `lock.md` (the decision, kill criteria, the spike, the slice scope, the time allocation, side-challenge decisions), `live-demo.md` version 0 and `completion-bar.md` for the hero flow, and copy the picked idea's map to `leverage-map.md`. In the `event` state, add `video-recording.md` only if the track brief requires a video. Decide the open lock choices (spike pass rule, time allocation, side challenge) in a grill round too (see *How to ask* in `references/steps/5-score-and-pick.md`). Then run `python3 scripts/ideation.py check --lock`, and `python3 scripts/ideation.py attribution` to write `docs/ATTRIBUTION.md` from the leverage map (it fails on a borrowed row with no licence class). It fails on a missing document, an empty field, a demo script without a reset step, an empty taste board, or a taste-board row with no "what we take", tokens or date.

## Handoff

`lock.md` is the handoff document. Its Handoff section lists what `team-forge` reads: the lock, the leverage map, the completion bar, the taste board, the roster and the time left.

1. `python3 scripts/ideation.py check --lock` passes.
2. `python3 scripts/studio/studio.py phase ideation-lab --next team-forge`.
3. Tell the builder in three lines: the idea, the spike with its pass rule, and that `team-forge` is next. Then stop. This skill does not start the next phase.
