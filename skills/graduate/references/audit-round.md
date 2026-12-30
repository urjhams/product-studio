# Audit round

The one audit round that is due after a project state change, and how the guardrails are installed for `production`. Adapted from "All Code Is Slop (Except Mine)" by Lauren Tan.

`graduate` runs it at its step 8. When `studio.py audit` says a round is due, `product-studio` runs it from this file before other work. Paths here that start with `../` or `templates/` start from the `graduate` skill's directory; `scripts/...`, `docs/...` and `.product-studio/...` are in the project.

The audit round is the same when a project moves between any two states: apply the new state's bar once to what already exists, record each accepted gap as a `D-###`, then close it.

## Why

An agent treats the codebase as its source of truth. Every anti-pattern, dead branch and noisy comment present today is copied tomorrow. A rule written in prose is skimmed. The fix is to clean the input, replace prose with checks that fail, and make the wrong code hard to write.

## Levels

`profile.guardrails` in `.product-studio/project.json` sets the level. Read it with `python3 scripts/studio/studio.py show profile.guardrails`.

| Level | Default for | What is installed |
|---|---|---|
| `off` | `event`, `prototype` | Nothing. No linter, no ban list, no size cap. |
| `standard` | `production` | Lint with hazard bans, an empty or baselined debt ratchet, an `AGENTS.md` cap of 100 lines, a golden-reference pointer, lint in CI. |

A demo is not asked to carry machinery it will never maintain. A product that will be maintained is asked for it once, in one round.

## The five rules

1. **The codebase is the context.** One folder convention, no duplicated logic, no dead code. Comments say why, never what. Name one or two golden reference files as copy targets.
2. **Checks over prompts.** Keep `AGENTS.md` under 100 lines. Every formatting, naming, import and architecture rule becomes a lint rule, a formatter setting or a type check. A rule an agent can break without a failing command does not exist.
3. **A pit of success.** Commands mutate, queries return data. Small typed units with a file-length cap. Ban hazards by name in the linter config.
4. **Verification is most of the work.** A test for every logic change.5. **Order of work on an existing repo** (below).

## Order of work

1. **Audit** the top three to five weaknesses, with numbers (counts per rule, longest files, duplicated blocks). Use `architecture-review.md`.
2. **Add the guardrails with today's debt recorded, not fixed.** Install the stack's module (today: `swift`) with `python3 ../product-studio/scripts/scaffold.py --dest . --module templates/guardrails/swift`. It writes `scripts/check.sh`, the linter configuration for the level and an empty ratchet file. Then run `scripts/check.sh --baseline` once and review the ratchet diff before committing. The module refuses while guardrails are `off`. The check needs `swiftlint`. If it is missing, name it and ask. Never install it yourself.
3. **Pay it down in small pull requests** that each stay green. Each one records its fall with `scripts/check.sh --update`.

A stack with no template gets the written rules and nothing else; add its template after a real repository has run it.

## Ratchet, not baseline

Record existing violations per rule in a committed file. A count may fall, never rise, and a fall must be recorded so it cannot come back. A stale entry fails loudly. This works with any linter. Ceiling: moving a violation to another file keeps the count, so review still reads the diff. `--baseline` is the only command that may raise a count; `--update` only tightens.

## Licences

Before the round closes, run `python3 scripts/studio/studio.py licences`. It must exit 0 in `production`. In `production` it exits non-zero while `docs/ATTRIBUTION.md` lists an `NC` or `research-only` asset, or a `copyleft` one (a GPL, AGPL, EUPL, OSL or SSPL name counts unless the text says "not", "compatible", an OR with a non-copyleft licence, or the linking, Classpath or GCC Runtime Library exception) in a closed-source distributed app that no Licence exception line names with the builder's reason (the library when the row names one, else the component), in lock.md as landed on the integration branch (`origin/<integration>`, local ref): replace the asset or get a licence, then rewrite the file with `ideation.py attribution`. In production a change to `docs/ATTRIBUTION.md` is a pull request for the builder, and a row on the integration branch counts until the change that drops it has landed. This answers the failure of shipping a borrowed asset whose licence forbids it (spec P2-14).

## Project CI

Run `python3 scripts/studio/studio.py ci-gate --template <the graduate skill's directory>/templates/studio-gate.yml` from the project root. With no CI it writes `.github/workflows/studio-gate.yml`: it fetches the integration branch and runs the project gate and `studio.py licences` against the fetched ref. With a workflow or another CI it edits nothing and prints the steps to add. `.github` is a sensitive path: land the file as a pull request for the builder, and ask them to make the check `studio-gate` required for the integration branch in the repository settings. Until then it only reports.

In production the gate runs `profile.testing.fast_cmd` on every pull request and the full suite on a manual run (add a nightly `schedule` if wanted). With `profile.testing.areas` set, the suite of each area the change touches runs in a job of its own, and a pull request into the release branch runs the full suite; a project that already has a workflow copies the jobs `area` and `studio-gate` from the template. Pin each tool the project gate installs to a version with a checksum, and keep the gate's commands in the project file, so the same gate runs on a laptop and in CI. Parallel UI runs are measured, not guessed: try 1, 2 and 3 workers and keep the highest count that stays green (Miseo: 2 clones cut 2,775 s to about 1,570 s; 3 timed out on a 16 GB Mac). A hang backstop waits for the runner's real final line, such as `** TEST SUCCEEDED **`, not a guessed duration (D-070).

## Close the round

When the baseline is committed and CI runs `scripts/check.sh`, run:

```
python3 scripts/studio/studio.py audit --done
```

Then the one retro (`../product-studio/references/friction.md`, The retro): `studio.py retro --due`.
