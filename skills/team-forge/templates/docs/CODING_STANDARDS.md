# Coding standards

The review lenses read this file on every review. `AGENTS.md` holds pointers only. A standard is a rule a person can judge; a rule a script can check goes in the gate instead.

## Standards

| Id | Standard | Why (the failure it answers) | Check |
|---|---|---|---|
| <S-01> | <one rule, one sentence> | <the incident or the review finding, with its date> | <review, or the script or lint rule that enforces it> |

## Moving a rule into a check

A mechanical violation (a banned API, an import direction, a file location) is not a standard to remember. Write the check (a lint custom rule, a script in the gate, a row in `CONSTRAINTS.md`), set its Check column, and record the move with `studio.py decide`. A standard that no review has needed for a long time is removed at the retro.
