# Step 5. Review lenses

**5. Review lenses.** See "Review lenses" in SKILL.md. Start them when the pull request is open, not when CI is green: the merge needs both. Each lens records its own verdict for the exact head commit. The tests lens reads the result `land.py verify` stored for that commit instead of running the loop again.
