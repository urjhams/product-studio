# Fixing a bug

Read when the task is something that is broken: a bug report, a failing test or build, a crash, a behavior that worked before. Not for a lens finding, which goes to the fixer.

Failure it answers: a guess is committed as a fix, the symptom moves, and the same bug returns because no test failed without the fix.

Stop other work on that code first, and keep the evidence: the exact message, the input, the commit.

1. **Reproduce.** Make it fail on demand with one command, and see it fail. A bug you cannot reproduce is not fixed yet: write what you tried and the conditions, park it with `studio.py park`, and say so.
2. **Localize.** Find the first place where the state is wrong, not the place that crashed. It worked before: `git bisect run <the failing command>` names the commit. Check the test itself too: it can be the wrong part.
3. **Reduce.** Take away input and code until the smallest case still fails. Change one thing at a time.
4. **Fix the cause.** Say the cause in one sentence that explains every symptom. If it explains only some, go back to step 2. Two entries twice in a list is fixed in the query that doubles them, not by removing duplicates on the screen. No other cleanup in the same change.
5. **Guard.** Turn the reduced case into a test. Run it without the fix (put the old code back) and see it fail for the reason you named, then with the fix and see it pass. Then the local gates.

**The guard test's name.** Say what broke in its name or a comment. It needs no `BH-` tag. Add a tag only when no test proves that behavior yet: a new tagged test is a spine change, so it waits for the builder.

**Say in the pull request body** (in trunk mode, the commit message): the cause in one sentence, the guard test, and that it failed without the fix. Start the title with `fix:`, so the lens looks for the test.

**No test can reach it** (a system sheet, a device, a race): say why, and give the steps that show it fixed. The lens decides whether that is enough.

**After two fixes that did not hold,** stop. The premise is wrong: park it with what you know.
