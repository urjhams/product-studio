# Step 5. Review lenses

**5. Review lenses.** See "Review lenses" in SKILL.md. First `scripts/studio/land.py lenses <n>`: it names the lenses of this round and what each reads, or says to split the change (exit 11), and then no lens runs. Put its lines for a lens in that lens's brief. Start them when the pull request is open, not when CI is green: the merge needs both. Each lens records its own verdict for the exact head commit. The tests lens reads the result `land.py verify` stored for that commit instead of running the loop again.
