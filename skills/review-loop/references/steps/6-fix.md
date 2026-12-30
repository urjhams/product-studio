# Step 6. Fix

**6. Fix.** If a lens fails: `python3 scripts/studio/verdict.py round --pr <n>`. Exit 0 means a fixer round is allowed: spawn the `fixer` with the findings (it runs the tests of what it touches), push, and run the lenses again on the new commit. Exit 1 means the rounds are used up (2 by default, at most 3): stop fixing. With the `studio-gate.yml` of 3.11.0 the round makes the pull request a draft, where CI runs only the fast loop; step 7 takes it out of draft after the last round (exit 12) and the area suites run once, on that head.
