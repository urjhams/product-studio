# Step 7. Decide

**7. Decide.** `scripts/studio/land.py auto <n>`. Nothing else merges.

| Exit | Meaning | Next |
|---|---|---|
| 0 | merged into its base | next task |
| 10 | stacked: labelled `needs-human`, the body says why and how to run it | next independent task; tell the person once, at the end |
| 11 | held: the policy does not merge on its own, or the label is there | next independent task |
| 12 | waiting for checks | come back later; do not poll in a tight loop |
| 13 | fix: a leaf whose only doubt is a lens finding, when `profile.review.leaf_doubt` is `verifier_fixer` | step 6, then step 7 again; never stack it |

When the run ends, or when a stack is ready: `scripts/studio/land.py summary`. It prints one message with every waiting pull request and the command to check out the tail. Send that one message, not one per pull request.

Every `auto`, `approved`, `commit` and `checkpoint` decision appends one line to `.product-studio/runs.jsonl` (outcome, class, verdicts, commit, rework rounds), a git-ignored file. The auto-land rate of the report reads it. `studio.py runs --last n` prints it.
