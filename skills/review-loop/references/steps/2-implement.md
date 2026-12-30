# Step 2. Implement

**2. Implement.** Cite what the task serves: a `BH-###`, a `DS-##` demo step or a contract. A task that serves none of them goes to the backlog. Write the least code that passes: no abstraction, file or dependency the task does not need (the ponytail plugin, when installed, says more).

When the behaviour's id is in `docs/agent/waiting-tests.txt`, its test is written and approved: build until it passes, take the id off the list in the same change, and touch no `BH-` test, fixture or test setup (`../team-forge/references/contract-pr.md`).

When the task is a bug, read `references/bug-fix.md` before changing code: reproduce, localize, reduce, fix the cause, and a guard test that fails without the fix.

Before a task the classifier would call spine is built, and when `.claude/agents/lens-doubt.md` exists, the session that builds it spawns `lens-doubt` with the task's behaviour, check and plan only; it writes the surviving objections into the plan under "Doubt" and never hands the reply to a builder agent.
