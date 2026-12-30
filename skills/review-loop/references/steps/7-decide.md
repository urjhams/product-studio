# Step 7. Decide

**7. Decide.** `scripts/studio/land.py auto <n>`. Nothing else merges.

| Exit | Meaning | Next |
|---|---|---|
| 0 | merged into its base | next task |
| 10 | stacked: labelled `needs-human`, the body says why and how to run it | next independent task; tell the person once, at the end |
| 11 | held: the policy does not merge on its own, or the label is there | next independent task |
| 12 | waiting for checks, for a second reader of a late finding (it names the finding), for the slow test files that have not run on this commit (one agent runs `land.py verify --all`), or just out of draft | come back later; do not poll in a tight loop |
| 13 | fix: a leaf whose only doubt is a lens finding, when `profile.review.leaf_doubt` is `fixer`, or a taste finding under a delegate grant | step 6, then step 7 again; never stack it |

When the run ends, or when a stack is ready: `scripts/studio/land.py summary`. It prints one message with every waiting pull request and the command to check out the tail. Send that one message, not one per pull request.

Every `auto`, `approved`, `commit` and `checkpoint` decision appends one line to `.product-studio/runs.jsonl` (outcome, class, verdicts, commit, rework rounds), a git-ignored file. A stacked line lists its `doubts`. A landing a person approved says `by: person`, and after a stack also `unchanged` (the head is still the stacked commit) and `waited_minutes`. The line also holds what the run measured: `gates` (each command with its seconds and whether it passed), `drill_s`, and on a landing `commit_to_landing_s`. It goes to the main checkout's file, whichever worktree ran it. The line of a landed or stacked pull request holds `review`: the high and medium findings of each round and the hours from first to last verdict. The report sums the last 20 and says when the first review is too weak (at least 3 high findings, and a quarter of all of them, came later). The auto-land rate and the trust ramp read the file and count only landings by the policy. `studio.py runs --last n` prints it.
