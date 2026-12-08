# The human loop

The builder decides. The agent asks as rarely as it can. Remove the builder from the waiting path, never from the decision path: runs go on without them, and a decision waits for them.

## Questions

- Every question knowable before work goes in one batch at the start: at most 2 `AskUserQuestion` calls of up to 4 questions. A mid-run question is for a decision that depends on results.
- Each question says what it decides, what each option changes (time, cost, quality), your recommendation and why.
- Plain words, no internal ids (L1, BH-, Q-, D-, lens names, "sealed", "visual layer").

The rest is in `loop-more.md`, read before writing a report, asking with `studio.py ask` or parking a question.
