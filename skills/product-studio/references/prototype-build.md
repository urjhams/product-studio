# Prototype build

## Gates and review: on, in trunk mode

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. As in the event state, review happens at the checkpoint, not per change.

- Integration: `trunk`. A leaf slice lands on the integration branch (`dev` by default) with `scripts/studio/land.py commit -m "<message>" -- <paths>`, after the free gate (format, secrets, build, tests, then the smoke test). No pull request.
- A sensitive path or a spine change (an intent file, a `BH-` tagged test, or an irreversible class such as a schema, a migration, auth or payments) is refused by `land.py commit` and goes through a pull request and the merge policy, `trunk_gate`, which stacks it for the builder. A stacked spine change is named in the checkpoint report for the builder's ruling.
- A leaf finding (`profile.review.leaf_doubt` is `next_slice`) becomes a fix slice for the next slice. A pull request gets one fixer round; then it lands with its medium findings as fix slices when the smoke test passes, and a high one holds it.
- Review: `checkpoint`, daily. `scripts/studio/land.py checkpoint` asks for one batch review of the range since the last `checkpoint-N` tag, turns findings into fix slices (`.product-studio/fix-slices.jsonl`), runs the smoke test, tags `checkpoint-N+1`, and reports with at most 3 questions. The first asks the builder to promote the tag to testers.
- Lenses: correctness, security; taste when the range touches UI.
- Smoke test: the hero flow, `profile.gates.smoke_cmd`. While it is empty, the report says so.
- Light hooks: secrets guard, git guard, merge guard.
- Work never happens on the default branch. It moves only when the builder runs `land.py promote`, forward to the last checkpoint tag, or when the checkpoint promotes under a delegate grant with `--scope release` (`studio.py delegate`), which is that approval.

## Real user data

The secret deny rules hold from the first day. The Bash sandbox is on (`profile.isolation.sandbox` is `on`). The day testers' data is collected (accounts, recordings, anything that is not fake), the builder runs `python3 scripts/studio/studio.py set profile.isolation.real_user_data=true` and the review-loop scaffold again. From then on the sandbox is `required` (`failIfUnavailable`) and Bash reaches only the allowlist (`rules-more.md`, Isolation), and tests use fake data only.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` flags an `NC`, `research-only` or `copyleft` asset and exits 0. `graduate` to `production` needs it gone.
- CI: not required. The local gate is the gate.
- Release process: none. No revert-and-rerun check.

The safety floor stays: no secrets in the repository, test data labelled as fake.

## The state's rules for the build phase

Moved from `prototype-state.md`; they apply while the project is in build.

| Rule | What it says |
|---|---|
| Demo | A live walk through the real product is the pitch to testers. No slides, no video. |
| Default branch | Testers install from the default branch. Work lands on the integration branch. The daily checkpoint report asks the builder to promote; `scripts/studio/land.py promote`, whose permission prompt is the approval, moves the default branch forward to the checkpoint tag. |
| Checkpoint | Daily, plus a tester session at the end of each week. At each: integrate, one batch review, a report with the validation metric so far that asks to promote to testers. |
| Options | Ship opinionated defaults. Add a user-facing option only when testers differ in a way the spec can name, and record it as `D-###`. Otherwise it goes to the backlog. |

## Done bar

- The hero flow passes the completion bar in every state.
- The validation evidence is written down: the kill metric, measured with the testers as the lock's "Measured by" line says, against its target. What that line records works before the first tester session.
- The live demo passes the stranger test.
- The taste gate passed on the hero flow.
- The default branch has the version testers get: the integration branch was promoted.

## Exit

When the testers have answered the question, or the timebox ends, the builder types `/product-studio:graduate`. It reaches one verdict, citing the validation evidence: Continue (start production), Measure first, Redirect, Cut or Stop. Continue may move the project to `production`; what production keeps is the validated intent, not the code.

What a prototype leaves for production is validated intent, not code: the `BH-` behaviours, the decisions, the taste board and the evidence from users. `graduate` decides whether any of the code is kept or rewritten.

The differences from the event state, as a table: `prototype-more.md`, read when the builder compares the two states.
