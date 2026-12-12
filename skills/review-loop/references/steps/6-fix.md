# Step 6. Fix

**6. Fix.** If a lens fails: `python3 scripts/studio/verdict.py round --pr <n>`. Exit 0 means a fixer round is allowed: spawn the `fixer` with the findings, push, and run the lenses again on the new commit. Exit 1 means the rounds are used up (2 by default, at most 3): stop fixing.
