# Prototype build

## Gates and review: on, in trunk mode

Light automated gates and review lenses are ON. Agents run them, so they cost tokens, not the builder's time. As in the event state, review happens at the checkpoint, not per change.

- Integration: `trunk`. A leaf slice lands on the integration branch (`dev` by default) with `scripts/studio/land.py commit -m "<message>" -- <paths>`, after the free gate (format, secrets, build, tests, then the smoke test). No pull request.
- A sensitive path or a spine change (an intent file, a `BH-` tagged test, or an irreversible class such as a schema, a migration, auth or payments) is refused by `land.py commit` and goes through a pull request and the merge policy, `trunk_gate`, which stacks it for the builder. A stacked spine change is named in the checkpoint report for the builder's ruling.
- `review.verifier` is `off`: no verifier agent; the lead triages the batch.
- A leaf finding (`profile.review.leaf_doubt` is `next_slice`) becomes a fix slice for the next slice: no fixer loop, nothing stacks.
- Review: `checkpoint`, daily. `scripts/studio/land.py checkpoint` asks for one batch review of the range since the last `checkpoint-N` tag, turns findings into fix slices (`.product-studio/fix-slices.jsonl`), runs the smoke test, tags `checkpoint-N+1`, and reports with at most 3 questions. The first asks the builder to promote the tag to testers.
- Lenses: validation-impact, correctness, security; taste when the range touches UI. The validation-impact lens asks whether the change serves the validation question.
- Smoke test: the hero flow, `profile.gates.smoke_cmd`. While it is empty, the report says so.
- Light hooks: format, verify on stop, secrets guard, git guard, merge guard.
- Work never happens on the default branch. It moves only when the builder runs `land.py promote`, forward to the last checkpoint tag.

## Real user data

The secret deny rules hold from the first day. The Bash sandbox is on (`profile.isolation.sandbox` is `on`). The day testers' data is collected (accounts, recordings, anything that is not fake), the builder runs `python3 scripts/studio/studio.py set profile.isolation.real_user_data=true` and the review-loop scaffold again. From then on the sandbox is `required` (`failIfUnavailable`) and Bash reaches only the allowlist (`rules-more.md`, Isolation), and tests use fake data only.

## Overnight runs

Research, ideation follow-ups and leaf lanes may run unattended overnight, as in the event state. Nothing waits in a session: a slice lands through `land.py commit` or is refused, and a sensitive change is stacked. The default branch does not move overnight. The builder wakes to one report, the last checkpoint's, and promotes from it. Answer on a pull request: `land.py inbox`.

## What is off

- Guardrails: `off`. No linter scaffold, ban list, debt ratchet or instruction-file size cap.
- Licence check: `studio.py licences` flags an `NC`, `research-only` or `copyleft` asset and exits 0. `graduate` to `production` needs it gone.
- CI: not required. The local gate is the gate.
- Release process: none. No verifier agent and no revert-and-rerun check.

The safety floor stays: no secrets in the repository, test data labelled as fake.

## Done bar

- The hero flow passes the completion bar in every state.
- The validation evidence is written down: the kill metric, measured with the testers, against its target.
- The live demo passes the stranger test.
- The taste gate passed on the hero flow.
- The default branch has the version testers get: the integration branch was promoted.

## Exit

When the testers have answered the question, or the timebox ends, the builder types `/product-studio:graduate`. It reaches one verdict, citing the validation evidence: Continue (start production), Redirect, Cut or Stop. Continue may move the project to `production`; what production keeps is the validated intent, not the code.

What a prototype leaves for production is validated intent, not code: the `BH-` behaviours, the decisions, the taste board and the evidence from users. `graduate` decides whether any of the code is kept or rewritten.

## Differences from the event state

| Setting | Event | Prototype |
|---|---|---|
| Goal | one demo moment for judges, fixed deadline | answer one validation question with real users, timeboxed |
| Rubric | the event rubric, plus partner technology | the validation question and its kill metric |
| Lenses | demo-impact, correctness, security, taste | validation-impact, correctness, security, taste |
| Checkpoint | every 3 hours | daily |
| Smoke test | the demo path | the hero flow |
| Timebox | the event deadline | `timebox_days: 14` |
| Done bar | the demo landed | the validation evidence is written down |
| Exit | `graduate` | `graduate` with the validation evidence: Continue (start production), Redirect, Cut or Stop |
