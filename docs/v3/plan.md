# Product Studio v3: build plan

Written by the orchestrator on 2026-11-30, on top of commit c575844 (version 2.0.0). One entry per stack layer. Each layer is one branch with one change, built on the layer before it, so a failure names its layer.

The spec is the record of the reasoning and is read once, by the orchestrator. An implementer gets its layer's slice of the spec (the line ranges below) and pointers, never the whole spec (spec §8.1).

History of this plan:
- 2026-11-30, at c575844: first plan, from spec rev 2 (28 layers). Layers 01 and 02 were built from it.
- 2026-11-30, at 9dd2e03: the builder replaced the spec twice (rev 6, then rev 8). This plan follows rev 8, and `docs/v3/spec.md` is rev 8. The sections behind layers 01 and 02 (the ruling store of P0-3, P1-11) did not change, so both layers stand. What changed: CV-9 and CV-10, `mvp` renamed `prototype` and rebuilt on the event model (§2, §2.1b, P0-7), the isolation floor (P0-6), the runner map and the run trace (§4.11, §4.12), P1-21 to P1-23, P2-17, and eval items 10 to 12.
- 2026-11-30, at 035ef54 (layer 15a, `v3/15a-p0-review-fixes`): an independent review of the P0 layers broke five of seven safety claims. All ten findings and Q-017 were closed with a test each.
- 2026-12-01, at e843b4e (after layer 36): the builder reviewed the stack before any push. Layers 37 to 46 answer that review: two defects the final gate missed (37, 38), a guard on the budget cuts (39), the builder's rulings on Q-014, Q-015, Q-004, Q-007 with Q-008, and Q-016 (40 to 44, recorded as D-001 to D-005 in `docs/v3/DECISIONS.md`), a leak in the tests (45), and one decision of the orchestrator's that waits for a ruling (46, Q-035). These layers have no spec slice: each was built from the builder's words or from a failure, and its commit message says what it did.
- One choice against the spec's order: P0-7 (the rename) is built as layer 04, before the rest of order 0, so that every later layer writes `prototype` once. The gates of §8.2 are unchanged.

| Layer | Branch | Change | Spec |
|---|---|---|---|
| 00 | `v3/00-plan` | the first plan, the spec, the open questions | §8.1 |
| 01 | `v3/01-rulings` | Ruling store, ask, and approval parsing (built from rev 2; unchanged in rev 8) | P0-3 (store and approval parts) |
| 02 | `v3/02-ideation-seal` | Ideation: sealed rough idea, past winners, grill rounds (built from rev 2; unchanged in rev 8) | P1-11 |
| 03 | `v3/03-plan-rev8` | this plan and the spec, brought to rev 8 | §8.1 |
| 04 | `v3/04-prototype` | Rename mvp to prototype, built on the event model | P0-7 |
| 05 | `v3/05-glossary` | Glossary and the wait-what command | P1-16 |
| 06 | `v3/06-taste-recipes` | Taste recipes and the kit page | P2-13 |
| 07 | `v3/07-attribution` | Attribution from the leverage map | P2-14 |
| 08 | `v3/08-trunk-mode` | Event trunk mode | P0-1 |
| 09 | `v3/09-spine-leaf` | Spine and leaf | P0-2 |
| 10 | `v3/10-human-loop` | Human loop: touchpoints, interrupt classes, report | P0-3 (rest) |
| 11 | `v3/11-parking` | Parking: open questions that block only their branch | P0-4 |
| 12 | `v3/12-behavior-spine` | Behaviour-based spine, taste class, replays | P0-5 |
| 13 | `v3/13-isolation` | Isolation floor: sandbox, secret deny rules, dependency spine | P0-6 |
| 14 | `v3/14-traces` | Run trace: runs.jsonl | §4.12 |
| 15 | `v3/15-context-budget` | Context budget with ceilings | §8.3 |
| 15a | `v3/15a-p0-review-fixes` | Fixes from an independent review of the P0 layers: ten findings and Q-017 | review of 15 |
| 16 | `v3/16-verifier` | Verifier agent between finding and fixer | P1-5 |
| 17 | `v3/17-mutation-check` | Revert-and-rerun for spine ranges | P1-6 |
| 18 | `v3/18-citation-check` | Citation check for decision and behaviour ids | P1-7 |
| 19 | `v3/19-slicing-wip` | Slicing, WIP limits and the context pack | P1-8 |
| 20 | `v3/20-constraints` | CONSTRAINTS.md: the quality bar as numbers | P1-13 |
| 21 | `v3/21-briefs` | Brief format and asynchronous re-entry | P1-14 |
| 22 | `v3/22-factory` | Factory document and ticket states | P1-17 |
| 23 | `v3/23-doubt-source` | Doubt pass at plan time and source-driven framework code | P1-18 |
| 24 | `v3/24-ui-proof` | UI proof on the simulator | P1-21 |
| 25 | `v3/25-metrics` | Human-load metrics | P1-9 |
| 26 | `v3/26-ledger` | Mechanism ledger | P1-10 |
| 27 | `v3/27-event-kit` | Event kit: prepare the day before | P1-12 |
| 28 | `v3/28-growth-loop` | Growth loop | P1-15 |
| 29 | `v3/29-trust-release` | Trust ramp and release gate | P1-19 |
| 30 | `v3/30-retro-memory` | Retro sampling, dated memory, coding standards | P1-20 |
| 31 | `v3/31-instruction-audit` | Instruction audit on model change | P1-22 |
| 32 | `v3/32-self-patch` | The factory patches itself through the stack; consolidation | P1-23 |
| 33 | `v3/33-paid-private` | Paid calls and private data paths by state | P2-15 |
| 34 | `v3/34-learning-mode` | Learning mode: teach-back after a grill round | P2-16 |
| 35 | `v3/35-bench` | Model routing from the project's own traces | P2-17 |
| 36 | `v3/36-release-3` | Version 3.0.0: manifests, README, results | release |
| 37 | `v3/37-python-floor` | Python 3.9 declared as the minimum; `land.py` splits at `--` itself | the builder's review |
| 38 | `v3/38-replay-metrics` | The replays install `studio.py` and fail on "Human load: unavailable" | the builder's review |
| 39 | `v3/39-protected-lines` | Protected lines no ceiling may cut; a warning at 90% of a ceiling | the builder's review (Q-034) |
| 40 | `v3/40-env-example` | The key template is `env.example`; no `.env` path is readable | D-001 (Q-014) |
| 41 | `v3/41-sandbox-every-state` | The sandbox is on in every state; the event allowlist comes from the track brief | D-002 (Q-015) |
| 42 | `v3/42-constraints-have-checks` | Every constraint number has a check; production says it runs five lenses | D-003 (Q-004) |
| 43 | `v3/43-fixer-routing` | Only a confirmed finding inside the diff reaches the fixer | D-004 (Q-007, Q-008) |
| 44 | `v3/44-base-copy-policy` | `land.py` decides a pull request with the base branch's copy of the scripts | D-005 (Q-016) |
| 45 | `v3/45-test-temp-cleanup` | The event kit tests remove their scratch folders | the disk incident |
| 46 | `v3/46-constraints-release-gate` | `promote` and `release` stop on a `block` constraint with no bar | Q-035 |
| 47 | `v3/47-plan-results` | this plan and the results, brought to layer 46 | record |
| 48 | `v3/48-routing-production-only` | The D-004 routing applies only where there is a fixer | D-004, narrowed |

## v3.1 (2026-12-01)

Built on d6bc6b8, the merge of pull request #18 (the v3 stack) into `dev`. The builder's order, word for word: "v3.1, after PR v3 → dev merges. Record each as a D- entry. Re-run validate_bundle.py --budget; touch no SKILL.md if the budget cannot absorb it." and "No new review lens (the Q-004 ruling applies)." One layer per item, each built from the item's words, which its D- entry in `docs/v3/DECISIONS.md` holds unchanged. No spec slice.

| v3.1 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.1-01 | `v3.1/01-win-state` | The completion bar gets BH-012 Win; every not-applicable state needs a reason | D-006 |
| 3.1-02 | `v3.1/02-first-value` | BH-001 in prototype and production: value within N seconds of first launch, no account, no key, sample data labelled; BH-001 counts as a hero row for UI proof | D-007 |
| 3.1-03 | `v3.1/03-copyleft` | Licence class `copyleft`, the Embeds column, and the licence check on a closed-source distributed app | D-008 |
| 3.1-04 | `v3.1/04-return-deletion` | A prototype lock names a return reason and a deletion test | D-009 |
| 3.1-05 | `v3.1/05-ai-tier` | The leverage map has an AI tier section; the lock checks each row | D-010 |
| 3.1-06 | `v3.1/06-genre` | The lock names an optional genre; the taste lens reads its statements | D-011 |
| 3.1-07 | `v3.1/07-plan-results` | this plan and the results, brought to v3.1 | record |
| 3.1-08 | `v3.1/08-embedded-copyleft` | The licence check reads GPL and AGPL in the Licence and Embeds cells | D-008, orchestrator's decision |
| 3.1-09 | `v3.1/09-licence-exception` | The copyleft exception has its own lock line, Licence exception; Overruled gate waives idea gates only | D-012 |
| 3.1-10 | `v3.1/10-bh001-hero-rule` | BH-001 is hero by rule: `- Hero: no` on it is a doubt on a pull request and refuses a trunk UI commit; the BEHAVIORS template writes `- Hero: yes` | D-013 |
| 3.1-11 | `v3.1/11-lgpl-flag` | LGPL in the Licence or Embeds cell is flagged with its obligation, never blocked | D-014 |
| 3.1-12 | `v3.1/12-no-ai-component` | an empty AI tier table passes only with the line `No AI component.`; rows and the line together fail | D-015 |
| 3.1-13 | `v3.1/13-release-3-1` | version 3.1.0 in the three manifests, and a README section "Migrating from 3.0.0" that lists what a lock written under 3.0.0 must add | D-016 |
| 3.1-14 | `v3.1/14-lock-is-the-builders` | lock.md is an intent file, so a change to it is spine; in production `studio.py licences` reads the exemptions from `origin/<integration>` and fails closed when it cannot | D-017 |
| 3.1-15 | `v3.1/15-attribution-is-the-builders` | `docs/ATTRIBUTION.md` is a spine path in production; in production `studio.py licences` also counts a risky row of the table on `origin/<integration>` that the checkout drops or changes | D-018 |

## v3.2 (2026-12-01)

Built on b82e07c, the merge of pull request #19 (the v3.1 stack) into `dev`. The rules of the order, word for word: "Record each as a D- entry. No ceiling is raised in v3.2. Skill descriptions and when_to_use stay unchanged (triggering is checked only by paid evals)." One layer per item, each built from the item's words, which its D- entry holds. From layer 3.2-01 on, every push to a pull request runs `gate.yml` in CI. Merged into `dev` as pull request #21 (230ae22).

| v3.2 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.2-01 | `v3.2/01-ci` | A CI gate for this repository: `gate.yml`, the jobs `suite` and `floor`, no model call; the two checks required on `dev` and `main` | D-019 |
| 3.2-02 | `v3.2/02-ideation-budget` | ideation-lab reads 4,660 and 4,795 tokens before work: the build sections of a state file move to `<state>-build.md` | D-020 |
| 3.2-02b | `v3.2/02b-team-forge-budget` | team-forge is counted with the state files it reads; its role table and its people section move to `roles.md` | D-022 |
| 3.2-03 | `v3.2/03-licence` | The licence check reads what a licence text says; a Licence exception names the library | D-021 |
| 3.2-04 | `v3.2/04-project-ci` | A production project with no CI gets `studio-gate.yml` from `studio.py ci-gate` | D-023 |
| 3.2-05 | `v3.2/05-small-items` | The spike result in the leverage map, the BH-001 proof wait, version 3.2.0, `persist-credentials: false`, no `pull_request_target`, NC blocks in the map, the seal grader | D-024 |

## v3.3 (2026-12-01 to 2026-12-02)

Built on 230ae22, the merge of pull request #21 into `dev`. Layers 01 to 04 are notes 1 to 4 of the v3.2 review, put to the builder with their cost and answered "ok go as your recommended" and then "oh actually then go build notes 1 to 4 after that". The rest are items 1 to 4 of the v3.3 order and the builder's answers of 2026-12-02. The rules, word for word: "continue on the v3.3 branch, one commit per item, record each as a D- entry. No ceiling is raised. Skill descriptions and when_to_use stay unchanged." The commits are those of the stack `v3.3/10-stack` and this layer, one per row, in the order below; a branch named in the table may hold an earlier copy of its commit. Numbers 02 and 08 are not layers: 02 was a first attempt at D-026, held and rebuilt as 05, and 08 an earlier top of the stack.

| v3.3 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.3-01 | `v3.3/01-team-forge-production` | team-forge is counted in production too; the plan file, the generated table and the hooks move to `plan-and-hooks.md` | D-025 |
| 3.3-03 | `v3.3/03-gate-reads-base` | `studio-gate.yml` reads the project file from the fetched branch, not from the pull request | D-027 |
| 3.3-04 | `v3.3/04-auto-on-approve` | Merge policy `auto_on_approve` holds a change to `.github/**` and to the project file | D-028 |
| 3.3-05 | `v3.3/05-first-run-budget` | The first run of product-studio is counted with every file it reads; what it does not need moves to four files read later | D-026 |
| 3.3-06 | `v3.3/06-policy-keys-2` | Under `auto_on_approve` a change to the project file lands only when every changed key is routine state; `land.py` and `merge_policy.py` call one classifier | D-029 (narrows D-028) |
| 3.3-07 | `v3.3/07-admin-bypass-2` | The safety floor blocks `gh pr merge --admin` and a write to branch protection or a ruleset; gh by another name is gh | D-030 |
| 3.3-09 | `v3.3/09-ideation-first-run-r` | The first run of ideation-lab and graduate is counted; the gate fails on a file read before work that no row counts | D-031 |
| 3.3-11 | `v3.3/11-release-r` | Version 3.3.0 in the three manifests, the README section "Migrating from 3.2.0" (with the hand copy of `studio.py`), this plan and the results brought to v3.3, and the floor reads `$'...'` | D-032 |
| 3.3-12 | `v3.3/12-ask-the-builder-r` | A held project file change says why plainly, a floor block gives the builder the steps, and `land.py protection` checks the repository setting and the token | D-033 |

## v3.3.1 (2026-12-02)

Built on 4f502b9, the merge of pull request #22 into `dev`, which holds 3.3.0. Layers 01 and 02 are items 1 and 2 of the offer put to the builder on 2026-12-02, layer 03 the release. The ruling, word for word: "go 3.3.1". The rules of v3.3 still hold: one commit per item, each recorded as a D- entry, no ceiling raised, skill descriptions and when_to_use unchanged. The three commits are on one branch, `v3.3.1`, in the order below.

| v3.3.1 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.3.1-01 | `v3.3.1` | The review-loop install replaces a project's `scripts/studio/studio.py` when it is byte for byte a released 3.x copy, and keeps an edited one or a 2.0.0 one with one line | D-034 |
| 3.3.1-02 | `v3.3.1` | `land.py protection` judges the token by what it is, not by the account's admin role, and says "could not check" when the token cannot read the bypass setting | D-035 |
| 3.3.1-03 | `v3.3.1` | Version 3.3.1 in the three manifests, the README section "Migrating from 3.3.0", this plan and the results brought to 3.3.1 | D-036 |

## v3.4 (2026-12-03)

Built on 00be9a0, the merge of pull request #24 into `dev`, which holds 3.3.1: the budget order of 2026-12-03, items A to G, then the release. Target: every token row of the budget at or below 85 percent of its ceiling, with no ceiling raised. Item B was built first, since item A alone broke a ceiling. The commits are on one branch, `v3.4`, in the order below.

| v3.4 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.4-01 | `v3.4` | Item B: each step of ideation-lab has its own file, read before that step | D-037 |
| 3.4-02 | `v3.4` | Item A: product-studio's setup section moves into `setup.md` | D-038 |
| 3.4-03 | `v3.4` | Item G: product-studio reads a build file only in build or later | D-039 |
| 3.4-04 | `v3.4` | Item C: `production-state.md` splits, and team-forge reads the state file only | D-040 |
| 3.4-05 | `v3.4` | Item D: writing the project file and the pin move to `setup-write.md` | D-041 |
| 3.4-06 | `v3.4` | Item E: only the builder starts `graduate`; `product-studio` runs a due audit round | D-042 |
| 3.4-07 | `v3.4` | Item F: the pin loses its routing table; the ruling on agent briefs | D-043, D-044 |
| 3.4-08 | `v3.4` | The findings of the branch's review, closed | D-045 |
| 3.4-09 | `v3.4` | The paid `ideation-pro` flow, recorded | D-046 |
| 3.4-10 | `v3.4` | Version 3.4.0 in the three manifests, the README section "Migrating from 3.3.1", this plan and the results brought to 3.4.0 | D-047 |

## v3.4.1 (2026-12-03 to 2026-12-04)

Built on 56b9790, `main` at 3.4.0: the orders about the trigger evals for 3.4.0, then the pin's line about `graduate`.

| v3.4.1 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.4.1-01 | `evals-3.4.0-triggers` | `graduate`'s former trigger prompts become `product-studio`'s; the trigger run | D-048 |
| 3.4.1-02 | `evals-3.4.0-triggers` | `evals/pinned.py`: the same prompts in a pinned project | D-049 |
| 3.4.1-03 | `pin-graduate-first-line` | The pin asks for the command in the first line; criteria before the run | D-050 |
| 3.4.1-04 | `pin-graduate-first-line` | The near-miss gate, which that line failed | D-051 |
| 3.4.1-05 | `pin-graduate-first-line` | The line fires on what is asked; both gates pass | D-052 |
| 3.4.1-06 | `pin-graduate-first-line` | Version 3.4.1 in the three manifests, the README section "Migrating from 3.4.0", this plan and the results | D-053 |

## v3.5.0 (2026-12-04)

Built on 2ea30ce, the merge of pull request #29 into `dev`, which holds 3.4.1: the 3.5.0 order of 2026-12-04, items 1 to 6, the builder's ruling on Q-037 and its addendum, then the release. One commit per item on the branch `v3.5`, merged through pull request #31.

| v3.5 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.5-01 | `v3.5` | Item 1: the crowded-listing test, measured before any change; item 2 not due | D-054 |
| 3.5-02 | `v3.5` | Item 5: the pin's graduate line also catches ADRs after the event or prototype | D-055 |
| 3.5-03 | `v3.5` | Item 3: the budget in real tokens, calibrated per kind of text | D-056 |
| 3.5-04 | `v3.5` | Item 4: cut to fit, review-loop and team-forge split by step | D-057 |
| 3.5-05 | `v3.5` | Item 6: one reviewer agent per paid gate or release | D-058 |
| 3.5-06 | `v3.5` | Q-037: the always-loaded ceiling converted to 2,100 real tokens, the row frozen in characters; D-044 enforced | D-059, D-044 |
| 3.5-07 | `release-3.5.0` | Version 3.5.0 in the three manifests, the README section "Migrating from 3.4.1", this plan and the results | D-060 |

## v3.5.1 (2026-12-04)

Built on 45f5562, `dev` at 3.5.0: the follow-up of D-059, then the release. Merged through pull request #34 and the release pull request.

| v3.5.1 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.5.1-01 | `isolated-config` | The model-backed evals run in their own Claude Code configuration folder; the crowded test and the trigger eval re-run there | D-061 |
| 3.5.1-02 | `release-3.5.1` | Version 3.5.1 in the three manifests, the README section "Migrating from 3.5.0", this plan and the results | D-062 |

## v3.6.0 (2026-12-08)

Built on `dev` at 3.5.1: `dev` was first fast-forwarded to `main` (16c17ed, the merge of pull request #36), since the release merges into `main` had never come back to it. The 3.6.0 plan of 2026-12-07, PRs 1 to 5, the builder's ruling on lens-doubt of 2026-12-08, then the release. One branch and one pull request into `dev` per layer, each stacked on the one before.

| v3.6 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.6-01 | `v3.6-01-safety`, #37 | Nested Swift manifests, fastlane and agent files are sensitive at any depth; graduate's Measure first, and the recommendation recorded against the choice | D-063 |
| 3.6-02 | `v3.6-02-evidence`, #38 | Evidence seen in a project, in the bundle or elsewhere; a kind, safety or convenience, on every mechanism | D-064 |
| 3.6-03 | `v3.6-03-removal`, #39 | The removal review: 15 convenience mechanisms with no observed use removed, the verifier among them (14 after lens-doubt returned in 3.6-06) | D-065 |
| 3.6-04 | `v3.6-04-questions`, #40 | One standard for questions in every skill; the pin offer in setup; the plan default per machine | D-066 |
| 3.6-05 | `v3.6-05-records`, #41 | The delivery half frozen until a real project uses it; open questions Q-038 to Q-043 | D-067 |
| 3.6-06 | `v3.6-06-doubt`, #42 | lens-doubt restored as safety and spawned at review-loop step 2; `guard_secrets` folds a leading `//`; tests set USER and skip root-only permission checks | D-064 and D-065 addenda, Q-044 |
| 3.6-07 | `release-3.6.0` | Version 3.6.0 in the three manifests, the README section "Migrating from 3.5.1", the release checklist, this plan and the results | D-068 |

## v3.7.0 (2026-12-11)

Built on `dev` at 3.6.0. The builder's request of 2026-12-11 (rules R1 to R10 from Miseo), written for the version 2 layout and mapped to version 3 by the builder's choice, then the release.

| v3.7 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.7-01 | `feat/e2e-test-rules`, #47 | Two test loops (`testing.fast_cmd`, `testing.e2e_trigger`), journey tests in place of most UI tests, planted bugs, UI-test hygiene, the fast loop in `land.py`, the lenses and the CI gate | D-070 |
| 3.7-02 | `release-3.7.0` | Version 3.7.0 in the three manifests, the README section "Migrating from 3.6.0", this plan and the results | D-071 |

## v3.8.0 (2026-12-12)

Built on `dev` at 3.7.0: one setting by the builder's order, then the release.

| v3.8 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.8-01 | `feat/release-branch`, #51 | `merge.release_branch`, the branch testers get and `promote` moves; empty means the GitHub default branch | D-072 |
| 3.8-02 | `release-3.8.0` | Version 3.8.0 in the three manifests, the README section "Migrating from 3.7.0", this plan and the results | D-073 |

## v3.8.1 (2026-12-12)

Built on `dev` at 3.8.0: two bug fixes in the delivery half by the builder's order, then the release.

| v3.8.1 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.8.1-01 | `fix/person-landings-round-cap`, #55 | A landing a person approved is not counted as the policy's; the fixer round limit is at most 3 and `--limit` only lowers it | D-074, D-075 |
| 3.8.1-02 | `release-3.8.1` | Version 3.8.1 in the three manifests, the README section "Migrating from 3.8.0", this plan and the results | D-076 |

## v3.9.0 (2026-12-20)

Built on `dev` at 3.8.1 with D-077: the gaps found against addyosmani/agent-skills 0.6.20, one issue and one pull request each, stacked, then the release.

| v3.9 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.9-01 | `v3.9/01-exposure`, issue #60 | `graduate` asks what a deployed project exposes | D-078, D-079 |
| 3.9-02 | `v3.9/02-measured-by`, issue #61 | A prototype lock says how its kill metric is measured | D-080 |
| 3.9-03 | `v3.9/03-lens-eval`, issue #62 | `evals/lenses.py`: planted bugs and clean changes for the review lenses | D-081 |
| 3.9-04 | `v3.9/04-bug-method`, issue #63 | `bug-fix.md`, and the lenses look for a guard test | D-082 |
| 3.9-05 | `v3.9/05-weakened-checks`, issue #64 | The merge policy flags a change that weakens the checks | D-083 |
| 3.9-06 | `v3.9/06-quality-bars`, issue #65 | Coverage and performance bars that run, a reason for each one not set | D-084 |
| 3.9-07 | `v3.9/07-web-proof`, issue #66 | A browser path for the UI proof | D-085 |
| 3.9-08 | `v3.9/08-release`, issue #67 | Version 3.9.0 in the three manifests, the README section "Migrating from 3.8.1", this plan and the results | D-086 |

## v3.10.0 (2026-12-22)

Built on `dev` at 3.9.0: delegate mode for `event` and `prototype`, from the builder's written request, one branch each, stacked, then the release. No GitHub issue was opened.

| v3.10 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.10-01 | `v3.10/01-grant` | `studio.py delegate on\|off`, the grant read from origin, its ask rule | D-090 |
| 3.10-02 | `v3.10/02-policy` | The merge policy reads the grant | D-090 |
| 3.10-03 | `v3.10/03-land-worktree` | `land.py land <branch>`, one landing at a time | D-090 |
| 3.10-04 | `v3.10/04-worktree-base` | Trunk mode starts agent worktrees from HEAD | D-090 |
| 3.10-05 | `v3.10/05-promote` | The checkpoint promotes under a grant, `gates.live_cmd`, the restore | D-090 |
| 3.10-06 | `v3.10/06-models` | Unnamed subagents on `sonnet`; the usage guard under a grant (reworded in 3.10-15) | D-090 |
| 3.10-07 | `v3.10/07-preflight` | `studio.py preflight`, the run prompt and the `/goal` line | D-090 |
| 3.10-08 | `v3.10/08-release` | The replay with a grant, version 3.10.0, README, this plan and the results | D-091 |
| 3.10-09 | `v3.10/09-review-fixes` | The 14 faults of the review of the first 3.10.0 commit | D-091 |
| 3.10-10 | `v3.10/10-screens-taste` | A grant clears a new screen the taste lens passed; a taste finding goes to the fixer | D-090 |
| 3.10-11 | `v3.10/11-reference` | The taste lens judges against the board and reference design on origin | D-090 |
| 3.10-12 | `v3.10/12-lock-change` | The checkpoint reports a changed `lock.md` | D-090 |
| 3.10-13 | `v3.10/13-tests-proof` | Under a grant the tests lens counts and unpinned product code does not land | D-090 |
| 3.10-14 | `v3.10/14-replay-release` | The four follow-up cases replayed, the documents brought up to them | D-091 |
| 3.10-15 | `v3.10/15-lead-model` | The lead model, effort and Ultracode from the profile; `preflight` checks the session; no second wait for a usage limit | D-090 |
| 3.10-16 | `v3.10/16-stub-drill` | Revert-and-rerun also stubs each new function, so a test that only checks it exists does not pin it | D-090 |

## v3.11.0 (2026-12-30)

Built on `dev` at 3.10.0 from the builder's written order, "less waiting", and its additions of the same day: nine items, one branch for each part, stacked. The layer's id is the item of the order.

| v3.11 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.11-01 | `v3.11/01-timings` | `land.py` measures its commands, the drill and the time to landing | D-093 |
| 3.11-01b | `v3.11/01b-metrics` | `studio.py metrics` says where the time goes | D-093 |
| 3.11-04a | `v3.11/04a-stored-result` | `land.py verify`, one stored test result per commit | D-094 |
| 3.11-04b | `v3.11/04b-lenses-read-it` | The tests lens reads the stored result | D-094 |
| 3.11-07a | `v3.11/07a-waiting-rule` | Taking a proved id off the waiting list is not spine | D-095 |
| 3.11-07b | `v3.11/07b-put-back` | The proof by putting the id back; nothing promoted while one waits | D-095 |
| 3.11-07c | `v3.11/07c-contract-pr` | The contract pull request, readers for pytest and Vitest | D-095 |
| 3.11-03a | `v3.11/03a-areas` | `profile.testing.areas`; the full suite before a release | D-096 |
| 3.11-03b | `v3.11/03b-ci-template` | A CI job for each touched area | D-096 |
| 3.11-02a | `v3.11/02a-budgets` | The two budgets and a first measurement | D-097 |
| 3.11-02b | `v3.11/02b-over-budget` | What a landing says over budget | D-097 |
| 3.11-01c | `v3.11/01c-round-cost` | What a review round costs | D-093 |
| 3.11-03c | `v3.11/03c-ci-economy` | Cancelled older runs, skipped areas named, shards | D-096 |
| 3.11-03d | `v3.11/03d-remembered-pass` | A remembered pass, never in production | D-096 |
| 3.11-03e | `v3.11/03e-fix-rounds` | Review beside CI; a fix round is a draft | D-096 |
| 3.11-09a | `v3.11/09a-heavy` | `heavy.py`: one heavy run, and it ends what it starts | D-101 |
| 3.11-09b | `v3.11/09b-landings-use-it` | `land.py`, the drill and the planted bugs use it | D-101 |
| 3.11-09c | `v3.11/09c-leftovers` | Leftovers of a killed run | D-101 |
| 3.11-09d | `v3.11/09d-briefs` | The briefs name the wrapper and say how to wait | D-101 |
| 3.11-07d | `v3.11/07d-waiting-full-suite` | Waiting tests run in the full suite only | D-095 |
| 3.11-05a | `v3.11/05a-same-failure` | Advice at the third equal failure; chains with minutes | D-098 |
| 3.11-06 | `v3.11/06-effort` | Effort `medium` unless named | D-099 |
| 3.11-08 | `v3.11/08-stale-plan` | A stale team plan warns | D-100 |
| 3.11-10 | `v3.11/10-review-fixes` | The seven findings of the release review | D-095, D-096, D-098, D-101 |
| 3.11-11 | `v3.11/11-release` | Version 3.11.0, README, this plan and the results | D-102 |

## v3.12.0 (2026-12-30)

Built on `dev` at 3.11.0 from the builder's order, a delegate grant for the integration branch only. One branch each, stacked.

| v3.12 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.12-01 | `v3.12/01-scope` | The grant names its scope; the checkpoint promotes only under `release` | D-103 |
| 3.12-02 | `v3.12/02-range` | Under the narrow scope each checkpoint reviews what landed since the last | D-103 |
| 3.12-03 | `v3.12/03-question` | The promotion question names what every waiting checkpoint left open | D-103 |
| 3.12-04 | `v3.12/04-run-text` | The run's prompt and goal leave promotion out; `promote` runs the live check | D-103 |
| 3.12-05 | `v3.12/05-replay-docs` | A night under the narrow grant in `replay event`; the documents | D-103 |
| 3.12-06 | `v3.12/06-review-fixes` | The findings of the release review | D-103 |
| 3.12-08 | `v3.12/08-confirmed-fixed` | The lens that found it confirms an earlier finding as fixed | D-103 |
| 3.12-09 | `v3.12/09-late-review` | The findings of a second look at 3.12-06 and 3.12-08 | D-103 |
| 3.12-07 | `v3.12/07-release` | Version 3.12.0, README, this plan and the results | D-104 |

## v3.13.0 (2026-12-30)

Built on `dev` at 3.12.0 from the builder's order of four items, and one addition: slow test files run once per commit. One branch each, stacked.

| v3.13 layer | Branch | Change | Ruling |
|---|---|---|---|
| 3.13-01 | `v3.13/01-old-grants` | A grant with no scope never moves the release branch; old scripts on origin warn | D-105 |
| 3.13-02 | `v3.13/02-production-grant` | A grant in production: narrow, 14 days, dead when the state changes | D-105 |
| 3.13-03 | `v3.13/03-ask-and-end` | An agent may ask for a grant; anyone may end one | D-105 |
| 3.13-04 | `v3.13/04-nothing-silent` | What a grant cleared is listed; a changed contract is told with the way back | D-105 |
| 3.13-05 | `v3.13/05-invariants` | Each invariant names its test and a planted bug | D-105 |
| 3.13-06 | `v3.13/06-completion-bar` | Three more rows in the completion bar, one line in the production done bar | D-105 |
| 3.13-07 | `v3.13/07-later-rounds` | Later rounds read only the fix; the size stop before the first lens | D-105 |
| 3.13-08 | `v3.13/08-what-blocks` | What still blocks after round 1; the second reader | D-105 |
| 3.13-09 | `v3.13/09-event-rounds` | One fixer round at an event and in a prototype, then fix slices | D-105 |
| 3.13-09b | `v3.13/09b-event-landings` | An event lands what only adds; the late checkpoint | D-105 |
| 3.13-10 | `v3.13/10-report` | Rounds, findings and open fix slices in the report | D-105 |
| 3.13-10b | `v3.13/10b-slow-files` | Slow test files run once per commit | D-105 |
| 3.13-11 | `v3.13/11-replays` | The replays of every case of the order; the README text | D-105 |
| 3.13-11b | `v3.13/11b-review-fixes` | The findings of the release review | D-105 |
| 3.13-12 | `v3.13/12-release` | Version 3.13.0, README, this plan and the results | D-106 |

## Conventions (every implementer reads this part, then only its own layer)

- **Read only** this part, your layer's entry, your spec slice and the files your entry points at. Do not open `docs/v3/spec.md`.
- **Where things live.** `skills/<skill>/SKILL.md` is what the model loads: under 500 lines, 200 is the target; detail goes in `references/`, and the validator fails a reference that SKILL.md never names. `skills/<skill>/templates/` is what a project gets: a `module.json` lists each file and `scaffold.py` installs it (scripts land in `scripts/studio/`, hooks in `.claude/hooks/studio/`, agents in `.claude/agents/`). `skills/product-studio/scripts/studio.py` is copied into every project.
- **States.** The state ids are `event`, `prototype` and `production`. `mvp` is the old name of `prototype`: it is read as an alias and never written (from layer 04 on). A prototype starts from the event model, not from production.
- **State decides defaults.** `PRESETS` in `studio.py` compile into `profile`. Scripts read the profile, never the state label. A project file written by version 2 must still load: a new field gets its default when the file is loaded or recompiled.
- **Production-only machinery** lives in `references/production-*.md` and in a module, or a module entry with a `when` condition on the profile. Nothing an event or prototype session loads may name it or install it.
- **Python.** Standard library only. Match the file you edit: type hints, short comments that say why, pure functions for decisions.
- **Tests.** `tests/test_*.py`, unittest style, table-driven where a rule has cases. No model call, no network, no real GitHub: `tests/test_land.py` shows the scratch repository and the fake `gh`.
- **Gate.** `python3 -m pytest -q` (about 3 minutes; run a single file while you work) and `python3 scripts/validate_bundle.py`. Both green on the final commit, after any amend.
- **Every new hook, lens, agent or rule names the failure it answers**, with its source from your slice. Until layer 26 adds the `answers` field, write it as one line in the file's docstring or first comment.
- **Words.** Plain English, short sentences, the style of the files beside yours. Never "currently": a claim about code carries its date or commit. When a default changes, the README table and the state reference change in the same layer.
- **Smallest change that satisfies the slice.** No option nobody asked for, no abstraction with one use, no file "for later".
- **Never:** install anything, call the network, push, touch the real GitHub remote, or run a model-backed eval (`evals/run.py triggers | flow | loop`): those cost money.
- **A question the slice does not answer:** take the most conservative choice, append a `Q-` entry to `docs/v3/OPEN_QUESTIONS.md` (the question, what you chose, the act that would settle it), and continue.
- **Git.** `git switch -c <branch>` from the current HEAD. One commit, conventional message, body says what and why, ending with the co-author line your session's attribution rule gives. Leave the tree clean.


## Order 0: ideation first

Gate before the next order: unit tests and the validator pass, and the anchoring test (spec §7.3) is in them. The two model-backed ideation flows were updated but not run: see Q-001.

### Layer 01: Ruling store, ask, and approval parsing

- **Branch:** `v3/01-rulings`
- **Implements:** P0-3 (store and approval parts)
- **Spec slice:** `docs/v3/spec.md` lines 78-89, 226-229, 245, 578, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (main(), decide(), FRICTION); tests/test_studio.py; skills/product-studio/SKILL.md; skills/product-studio/references/house-rules.md
- **Decided by the orchestrator, so the layer needs no question:** Build `studio.py rule "<question>" "<answer>" [--approval] [--decide --why ...]` appending to `.product-studio/rulings.jsonl` (verbatim answer, date, commit), and `studio.py ask "<question>" --recommend "<rec>" --why "<reason>"` which searches the store first (normalised text match) and exits non-zero printing the stored answer when the question was already ruled. `ask` refuses a question without a recommendation (CV-1). With `--approval`, parse the answer with one pure function: only an unambiguous yes ("yes", "approve", "approved", "go", "ship it", "lgtm") is approved; hedged text ("looks fine", "I guess so", "probably ok") is recorded as not approved and the command says to ask once more with yes/no. The interrupt classes and the queue come in layer 10: leave room, do not build them.

### Layer 02: Ideation: sealed rough idea, past winners, grill rounds

- **Branch:** `v3/02-ideation-seal`
- **Implements:** P1-11
- **Spec slice:** `docs/v3/spec.md` lines 475-478, 209-215, 568, 35-70
- **Start from:** skills/ideation-lab/scripts/ideation.py (BUILDER, start(), log(), check()); skills/ideation-lab/SKILL.md; skills/ideation-lab/templates/track-brief.md, scorecard.md, lock.md; skills/team-forge/templates/agents/researcher.md and skills/ideation-lab/references/; tests/test_ideation.py; evals/flows/ideation-max and ideation-pro (fixture.sh, graders/, prompt.md)
- **Decided by the orchestrator, so the layer needs no question:** Anchoring rule as a check: `ideation.py log` refuses the first generator entry unless `ideas/builder.md` exists (a `seal` subcommand writes it with a timestamp into the run log, or records that the builder has no idea yet: an explicit empty seal is allowed, silence is not). `ideation.py check` fails when the seal entry is not earlier than the first generator entry. Add a deterministic grader to both ideation flows for this (read an existing grader file for the format). Update the flow fixtures only as far as the new rule needs. Do not run the flows: they are model-backed.

### Layer 04: Rename mvp to prototype, built on the event model

- **Branch:** `v3/04-prototype`
- **Implements:** P0-7
- **Spec slice:** `docs/v3/spec.md` lines 453-463, 95-106, 107-130, 160-177
- **Start from:** skills/product-studio/scripts/studio.py (PRESETS, new_project(), load(), set_value(), recompile(), render_pin(), card()); skills/product-studio/references/mvp-state.md, event-state.md, setup.md; every SKILL.md and reference that names the state (`grep -rn "mvp" skills README.md docs/dry-run.md evals tests`); skills/ideation-lab/templates/track-brief.md, lock.md and scripts/ideation.py (check()); skills/review-loop/templates/agents/lens-demo-impact.md (the model for the new lens) and module.json; skills/graduate/SKILL.md (verdicts); README.md state table; tests/test_studio.py, tests/test_ideation.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** Built first, out of the spec's order (P0-7 sits in order 1), so that every later layer writes `prototype` once. The state id is `prototype` everywhere the bundle writes; `mvp` is accepted by `init --state`, `set state=` and a loaded project file, and is rewritten to `prototype` on the next save. The `prototype` preset starts as a copy of the `event` preset with these differences: the rubric is "the validation question and its kill metric", the done bar asks for the validation evidence, the lens list is `validation-impact, correctness, security, taste` (new read-only lens agent `lens-validation-impact`: does the change serve the validation question), `timebox_days: 14`, no CI, `revisit_when: "the validation question is answered"`. Later layers add trunk mode, the checkpoint and the rest of the prototype column: do not build those here. `mvp-state.md` becomes `prototype-state.md`, rewritten from `event-state.md` with the differences this slice lists; a difference whose machinery does not exist yet is one sentence that names what will hold it. Ideation: in the prototype state the track brief asks for the validation question, the testers and the kill metric in place of "the user and the first 10 customers", and `ideation.py check --lock` fails a lock without a validation question and a kill metric. `graduate` exits a prototype with one of Continue (start production), Redirect, Cut or Stop, citing the validation evidence; what production keeps is validated intent (behaviours, decisions, taste board, user evidence), not code. Keep the phrase "an MVP" in skill descriptions and trigger cases: people still say it, and it routes to the prototype state. Tests: a version 2 project file with `mvp` loads as `prototype`; the prototype profile requires no CI.

### Layer 05: Glossary and the wait-what command

- **Branch:** `v3/05-glossary`
- **Implements:** P1-16
- **Spec slice:** `docs/v3/spec.md` lines 497-499, 247, 35-70
- **Start from:** skills/product-studio/scripts/studio.py; .claude-plugin/plugin.json; scripts/validate_bundle.py (check_manifests); skills/product-studio/SKILL.md; tests/test_studio.py, tests/test_bundle.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py term "<term>" "<definition>"` creates `GLOSSARY.md` at the project root on the first resolved term (never before), keeps it sorted, and replaces a definition only with `--supersede`. `studio.py term --list` prints the terms. The command is a plugin command file `commands/wait-what.md` at the bundle root (Claude Code loads `commands/` from a plugin root by default); on other hosts the same text is reachable from the product-studio SKILL.md reference map. Its body: re-pitch the last message in Simplified Technical English, only GLOSSARY.md terms, one more sentence of context, then log the event with `studio.py signal wait-what --concept <tag>` if that subcommand exists (layer 28 adds it; write the line so that it is skipped when absent). Teach validate_bundle.py that `commands/*.md` exist and need a `description` frontmatter line.

### Layer 06: Taste recipes and the kit page

- **Branch:** `v3/06-taste-recipes`
- **Implements:** P2-13
- **Spec slice:** `docs/v3/spec.md` lines 536-538, 35-70
- **Start from:** skills/ideation-lab/templates/taste-board.md; skills/ideation-lab/scripts/ideation.py (check()); skills/ideation-lab/references/design-tools.md; skills/review-loop/templates/agents/lens-taste.md; tests/test_ideation.py
- **Decided by the orchestrator, so the layer needs no question:** Keep the yes/no statements the taste lens already reads. Add a references table: `source | what we take | tokens (colour, type, radius, motion) | verified on`. `ideation.py check --lock` fails a reference row with no "what we take" or no date; a row whose tokens could not be read from the source says `not verified`. The design-polish agent brief gains one first-hour task: a `/kit` page (web) or a SwiftUI preview that renders exactly those tokens.

### Layer 07: Attribution from the leverage map

- **Branch:** `v3/07-attribution`
- **Implements:** P2-14
- **Spec slice:** `docs/v3/spec.md` lines 539-541, 107-130, 35-70
- **Start from:** skills/ideation-lab/templates/leverage-map.md; skills/ideation-lab/scripts/ideation.py (LOCK_FILES, check(), table()); skills/graduate/references/audit-round.md, skills/graduate/SKILL.md; skills/product-studio/scripts/studio.py (set_value: state change); tests/test_ideation.py, tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Leverage map rows gain a licence class (`permissive | attribution | NC | research-only`), source and "what was changed". `ideation.py attribution` writes `docs/ATTRIBUTION.md` from the locked leverage map (idempotent; a row without a class fails). `studio.py licences` reads `docs/ATTRIBUTION.md` and exits non-zero in the `production` state when a row is `NC` or `research-only` (prototype: prints a flag, exit 0; event: silent). The graduate audit round runs it.

## Order 1: P0

Gate before the next order: the event replay, the production replay and the six spine classifier fixtures pass (`python3 evals/run.py replay event`, `replay production`, `tests/test_merge_policy.py`), with the isolation test (spec §7.10). Then one report to the builder: "P0 ready to test".

### Layer 08: Event trunk mode

- **Branch:** `v3/08-trunk-mode`
- **Implements:** P0-1
- **Spec slice:** `docs/v3/spec.md` lines 418-423, 107-130, 168-174, 314-320, 566, 35-70, 549-560
- **Start from:** skills/review-loop/templates/scripts/land.py (main(), promote(), summary(), local_verify()); merge_policy.py (POLICIES, decide()); skills/product-studio/scripts/studio.py (MERGE_POLICIES, _preset, PRESETS, set_value, check_shape, recompile); skills/review-loop/templates/hooks/guard_git.py (branch_first) and guard_merge.py; skills/review-loop/templates/module.json (permissions); skills/product-studio/references/event-state.md; skills/review-loop/references/merge-policy.md; README.md state table; tests/test_land.py (how a fake gh and a scratch repository are built), tests/test_merge_policy.py; evals/run.py (policy())
- **Decided by the orchestrator, so the layer needs no question:** Profile gains `integration.mode` (`trunk|pr`) and `review.timing` (`checkpoint|per_pr`); event and prototype default to `trunk` + `trunk_gate` + `checkpoint` (prototype: a daily checkpoint, and promotion at each checkpoint so testers install from the default branch); production keeps `pr` + `per_pr`. A project file written by v2 must still load (defaults filled in recompile). `land.py commit -m "<msg>" -- <paths>`: only in trunk mode, only on the integration branch, runs the free gate (format, secrets, build_cmd, test_cmd), refuses when any path is sensitive (and, from layer 9 on, spine) and says to open a pull request for it; commits exactly the pathspec. `land.py checkpoint`: finds the last `checkpoint-N` tag, prints the range for one batch review by the event lenses, records findings as fix slices (a file under `.product-studio/`), tags `checkpoint-N+1`, promotes, prints the report with at most 3 questions. The guard that forbids commits on a protected branch must let `land.py commit` through and nothing else. The default branch still moves only through promote. Event replay: a deterministic test (no model) that lands 20 leaf slices in a scratch repository with a fake gh and asserts 0 pull requests, 1 batch review per checkpoint, at most 3 questions per report, promotion at each checkpoint. Make it runnable as `python3 evals/run.py replay event`. Lens lists by state: event `demo-impact, correctness, security` with taste on UI at the checkpoint; prototype `validation-impact, correctness, security` with taste on UI; production all six. Profile gains `gates.smoke_cmd`: the demo-path smoke test (event) or the hero-flow smoke test (prototype); `land.py commit` runs it after the free gate and `checkpoint` runs it before promoting; when it is empty the report says once that no smoke test is set. Overnight runs: one paragraph in event-state.md and prototype-state.md: research, ideation follow-ups and leaf lanes may run unattended, nothing waits in a session, the builder wakes to one report. The replay also runs once with the prototype profile.

### Layer 09: Spine and leaf

- **Branch:** `v3/09-spine-leaf`
- **Implements:** P0-2
- **Spec slice:** `docs/v3/spec.md` lines 424-428, 107-130, 35-70, 72
- **Start from:** skills/review-loop/templates/scripts/merge_policy.py (decide()); land.py (act(), stack(), EXIT); skills/product-studio/scripts/studio.py (PRESETS production, SENSITIVE_PATHS); skills/team-forge/templates/docs/TEAM.md, skills/team-forge/templates/scripts/team_check.py (team.json); skills/review-loop/references/merge-policy.md; skills/product-studio/references/production-state.md; README.md; tests/test_merge_policy.py (one row per rule)
- **Decided by the orchestrator, so the layer needs no question:** Profile gains `merge.spine_paths` (defaults: schema, migration, cache-key and auth-model globs; TEAM.md and team.json may add). `decide()` returns `class: spine|leaf` computed from the file list (layer 12 adds the behaviour-based rule and the taste class; write the classifier as its own pure function so that layer can extend it). Leaf with lens findings or a failed lens: new decision `fix` (verifier, then fixer; exit code 13), never `stack`; when `facts.fix_rounds` reaches `review.fixer_rounds` it becomes `hold` with a reason that says to park it as a `Q-` or a fix slice (layer 11 wires parking). Leaf with a structural doubt (policy not from base, gates changed, incomplete file list, wrong base, sensitive path) still stacks: those are the safety floor. Spine always stacks, and the stack output carries one finding per message (a list, one entry per finding). Production default changes from `ask` to `stack_on_doubt` with spine; `ask` stays a valid policy. Never weaken the floor reasons. By state: profile `review.leaf_doubt` is `next_slice` in event and prototype (the finding is written as a fix slice for the next slice; no verifier, no fixer loop, nothing stacks) and `verifier_fixer` in production (the `fix` decision above). A spine change in event and prototype is a pull request the builder rules on at the checkpoint (it is listed in the checkpoint report); in production it is stacked with one finding per message.

### Layer 10: Human loop: touchpoints, interrupt classes, report

- **Branch:** `v3/10-human-loop`
- **Implements:** P0-3 (rest)
- **Spec slice:** `docs/v3/spec.md` lines 429-431, 207-216, 217-225, 230-240, 241-248, 107-130, 78-89, 569, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (the `ask` and `rule` subcommands from layer 1); skills/review-loop/templates/scripts/land.py (summary()); skills/product-studio/SKILL.md (reference map); new skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py ask --interrupt <class>` accepts exactly the four classes (`irreversible`, `money`, `security`, `critical-path`); an ask with no class is appended to `.product-studio/questions.jsonl` (the queue) and the command says it waits for the next report. `land.py summary` becomes the report: `PASS / ISSUES / BLOCKED`, quoted proof, at most 3 queued questions (plus one per spine finding in production), each as decision, recommendation and reason, proof, what happens on each answer; then the six §3.4 numbers computed from the stores that exist (rulings, queue, verdicts; the run trace arrives in layer 14); a number with no data prints `n/a`. Keep the report under 250 words plus the questions. Human-load test: 30 slices through the scripts give at most 3 interrupts, all with a class; a repeated question is refused; the auto-land rate is printed. human-loop.md is one page: the five touchpoints, the classes, push right, the brief. `/wait-what` and async re-entry are other layers. Also fix layer 1: the approval parser is three-way (`yes`, `no`, `hedged`). A plain "no", "reject" or "stop" is a ruling (not approved, never asked again); only a hedged answer is asked once more. Reuse `_norm` inside `parse_approval`. Report rhythm by state in human-loop.md: each checkpoint (event), daily (prototype), each batch plus release approvals (production). The page states CV-9 in one line: the builder leaves the waiting path, never the decision path.

### Layer 11: Parking: open questions that block only their branch

- **Branch:** `v3/11-parking`
- **Implements:** P0-4
- **Spec slice:** `docs/v3/spec.md` lines 432-435, 321-324, 78-89, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (decide(), the `A-` assumption path); skills/team-forge/templates/hooks/task_admission.py; skills/review-loop/templates/scripts/land.py (summary(), the `fix` to `hold` path from layer 7); skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_hooks_team.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py park "<q>" --settle "<act>" --blocks <lane|slice>` appends a `Q-NNN` entry to `docs/agent/OPEN_QUESTIONS.md` (dated, with commit); `--settle` is required. `studio.py park --close Q-NNN --answer "<text>"` closes it and stores the ruling. `task_admission.py` refuses a task whose lane or slice is blocked by an open `Q-`, with a message that names the settling act. The report lists every open `Q-` with its settling act. An `A-` never blocks.

### Layer 12: Behaviour-based spine, taste class, replays

- **Branch:** `v3/12-behavior-spine`
- **Implements:** P0-5
- **Spec slice:** `docs/v3/spec.md` lines 132-159, 436-442, 107-130, 567, 571-577
- **Start from:** skills/review-loop/templates/scripts/merge_policy.py (the classifier from layer 7); land.py (gather(), changed_files(): where facts come from; `commit` from layer 6); skills/team-forge/templates/docs/BEHAVIORS.md (BH- ids); skills/review-loop/references/merge-policy.md; skills/review-loop/templates/agents/lens-taste.md; tests/test_merge_policy.py; tests/ replay from layer 6; evals/run.py
- **Decided by the orchestrator, so the layer needs no question:** The classifier is pure: `classify(files, diff_text, merge_rules) -> spine|taste|leaf` with the reasons. `land.py` computes `diff_text` itself with git (base...head, or the staged pathspec for `commit`); no fact an agent can set changes the class. Spine when the diff touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`), or a hunk adds, edits, deletes or skips a test tagged with a `BH-` id (tag in a comment above the test or in its name; also catch a file deletion and a skip marker added to a tagged test), or a path in `merge.spine_paths` (now only the irreversible classes). Taste when no spine rule fires and a `ui_paths` file changed: a taste-lens pass lands and the result carries `report: before/after`; a fail, or an added UI file (a new screen), goes to the builder in the report (stack). Leaf otherwise. Tests: the six fixtures of §7.6 as a table. Production replay (deterministic, `python3 evals/run.py replay production`): a leaf change lands without the builder; a spine change stacks with one finding per message and carries a `mutation` status field (`no_drill` until layer 17 computes it); a spine change with status `unpinned` asks. In event and prototype only a spine change (intent files, `BH-` tests, the irreversible classes) or a sensitive path needs a pull request: `land.py commit` refuses exactly those and lands the rest. In production every slice is a pull request.

### Layer 13: Isolation floor: sandbox, secret deny rules, dependency spine

- **Branch:** `v3/13-isolation`
- **Implements:** P0-6
- **Spec slice:** `docs/v3/spec.md` lines 443-452, 78-89, 168-174, 107-130, 585-588, 35-70
- **Start from:** skills/review-loop/templates/module.json (the `settings` fragments; `when` conditions) and skills/product-studio/scripts/scaffold.py (applies(), merge_settings(), install()); skills/review-loop/templates/hooks/guard_secrets.py, _common.py; skills/product-studio/scripts/studio.py (PRESETS, SENSITIVE_PATHS, set_value); skills/review-loop/templates/scripts/merge_policy.py (the classifier from layer 12); skills/product-studio/references/house-rules.md, host-capabilities.md, production-state.md, prototype-state.md, event-state.md; docs/research/evidence/R1c-hooks-permissions.md; tests/test_hooks_guards.py, tests/test_modules.py, tests/test_scaffold.py
- **Decided by the orchestrator, so the layer needs no question:** Host facts, read from the Claude Code docs on 2026-11-30 (sandboxing, permissions): the settings keys are `sandbox.enabled`, `sandbox.failIfUnavailable` and `sandbox.network.allowedDomains` (an array; `*.` wildcard allowed). A `Read(...)` deny rule also blocks Edit and Write on the path; rules use gitignore patterns; `~/` is the home directory. Deny rules do not stop a Bash subprocess from reading a file: only the sandbox or a hook does. The sandbox needs nothing extra on macOS and `bubblewrap` plus `socat` on Linux (the binary name `bwrap` is inferred, not documented: say so in a comment). Build: (1) in every state the scaffold adds `permissions.deny` rules `Read(**/.env)`, `Read(**/.env.*)`, `Read(~/.ssh/**)`, `Read(~/Library/Keychains/**)`, `Read(**/*.p12)`, `Read(**/*.mobileprovision)`, `Read(**/AuthKey_*.p8)`, `Read(**/.local/keys*)` and the matching `Edit(...)` rules; `.env.example` stays readable. (2) `guard_secrets.py` denies a Bash command that reads or writes one of those patterns (the same list, one source), since a deny rule alone misses subprocesses. (3) Profile gains `isolation.sandbox`: `recommended` (event), `on_real_user_data` (prototype), `required` (production), `isolation.real_user_data` (false; the builder sets it with `studio.py set`), and `isolation.allowed_domains` (default: github.com, api.github.com, developer.apple.com, appstoreconnect.apple.com, plus the registries of the manifests `discover` finds). When the sandbox applies, the scaffold writes the three settings keys; in production it first probes for the sandbox (macOS: `/usr/bin/sandbox-exec`; Linux: `bwrap` and `socat`) and stops with exit 2 when the probe fails. The probe is one function a test can replace. A new domain is added only by the builder: `set isolation.allowed_domains=` by an agent session is not blocked by code, so document it as an `irreversible`-class ask and park no Q for it. (4) Keys reach scripts as environment variables: one paragraph in house-rules.md, no code. (5) In production the dependency manifests already in `SENSITIVE_PATHS` are also spine. Tests (spec test 10): a Read of `.env`, `AuthKey_X.p8` and `~/.ssh/id_ed25519` is denied by the generated rules and by the hook; a Write of a key pattern is denied; the generated settings hold the allowlist and no bare `*`; the production scaffold stops when the probe fails. A real out-of-allowlist request cannot be exercised without the sandbox: assert the settings and say so in the test docstring.

### Layer 14: Run trace: runs.jsonl

- **Branch:** `v3/14-traces`
- **Implements:** §4.12
- **Spec slice:** `docs/v3/spec.md` lines 407-411, 35-70, 230-240
- **Start from:** skills/review-loop/templates/scripts/land.py (act(), `commit`, `checkpoint`: every place a decision is printed); skills/product-studio/scripts/studio.py (FRICTION and RULINGS show the jsonl pattern; card()); skills/review-loop/templates/scripts/verdict.py; skills/review-loop/SKILL.md, skills/team-forge/templates/agents/lead.md; tests/test_land.py, tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** One line per run in `.product-studio/runs.jsonl`: `time`, `task`, `slice`, `models` (role to model id), `tokens`, `duration_s`, `verdicts`, `outcome` (`landed | stacked | parked | failed`), `class`, `rework_rounds`, `commit`. `land.py` appends the line itself for every `auto`, `approved`, `commit` and `checkpoint` decision with what it knows (outcome, class, verdicts, commit); `studio.py run "<task>" --slice <id> --model role=id --tokens n --duration s --outcome <o>` lets the lead add what only the session knows. A field nobody knows is absent, never guessed. `studio.py runs [--last n]` prints them. The file is the session log outside any context window: after a compaction the lead rebuilds state from it and from disk, and one sentence in the lead brief says so. The file is gitignored by the scaffold. The six human-load numbers of the report read it from now on.

## Order 2: context budget

Gate before the next order: the budget passes on the P0 layer (`python3 scripts/validate_bundle.py --budget`).

### Layer 15: Context budget with ceilings

- **Branch:** `v3/15-context-budget`
- **Implements:** §8.3
- **Spec slice:** `docs/v3/spec.md` lines 623-634, 635-638, 176, 35-70
- **Start from:** scripts/validate_bundle.py (check_skill(), MAX_LINES, main()); skills/product-studio/scripts/studio.py (render_pin(), card()); hooks/hooks.json; skills/*/templates/agents/*.md and skills/ideation-lab/agents/*.md (briefs); tests/test_bundle.py; evals/run.py (units()); the replays from layers 6 and 10
- **Decided by the orchestrator, so the layer needs no question:** Tokens are approximated as characters / 4, rounded up; say so in the validator output and in evals/README.md. `validate_bundle.py --budget` prints a table and fails over a ceiling: (1) all skill descriptions + the rendered pinned block + the session card; (2) per skill, SKILL.md plus the references its first step names; (3) SKILL.md over 500 lines fails, over 200 prints a warning; (4) every agent template body at most 400 words; (5) the replay reports at most 250 words plus 3 questions (assert in the replay tests). `--budget` runs inside the default validator run. Loading split: production-only machinery lives in `references/production-*.md` and in modules or module entries with a `when` condition on the profile; the validator fails when `event-state.md`, `prototype-state.md` or a file they name points at a `production-*` reference, and measures ceiling (2) per state. Measure before changing anything. If the always-loaded sum is over 1,500 tokens, shorten the pinned block first (it holds navigation pointers only), then the descriptions, keeping every trigger phrase and every boundary sentence against the sibling skills; if it cannot fit without losing a trigger phrase, stop, record the measured numbers and park a `Q-` that proposes the `D-` to raise the ceiling.

## Order 3: P1, testable in one evening

Gate before the next order: their tests pass; the replays still pass; the budget still passes.

### Layer 16: Verifier agent between finding and fixer

- **Branch:** `v3/16-verifier`
- **Implements:** P1-5
- **Spec slice:** `docs/v3/spec.md` lines 466, 107-130, 78-89, 35-70
- **Start from:** skills/review-loop/templates/agents/fixer.md and lens-*.md (format); skills/review-loop/templates/scripts/verdict.py; merge_policy.py (the `fix` decision); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (_ROLES_MAX, _ROLES_PRO, PRESETS review); skills/review-loop/SKILL.md, references/lenses.md; tests/test_merge_policy.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** New read-only agent template `verifier.md` (no Edit, Write or Agent tool; role tier mid, effort medium). Profile gains `review.verifier`: `off` (event, prototype), `medium` (production). The agent file installs only when it is not `off` (a `when` condition in module.json): a test asserts the prototype scaffold installs no verifier. `verdict.py` records a verifier result per finding (`confirmed | refuted`) bound to the commit; `merge_policy.py` counts only confirmed findings toward `fix` on a leaf change, and on a spine change the verifier result is attached as advice and filters nothing.

### Layer 17: Revert-and-rerun for spine ranges

- **Branch:** `v3/17-mutation-check`
- **Implements:** P1-6
- **Spec slice:** `docs/v3/spec.md` lines 467, 107-130, 35-70, 567
- **Start from:** skills/review-loop/templates/scripts/ (new mutation_check.py beside land.py; land.py local_verify() shows how a commit is tested in a temporary worktree); merge_policy.py (the `mutation` field from layer 10); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (PRESETS); skills/review-loop/references/merge-policy.md; tests/test_land.py (scratch repository helpers)
- **Decided by the orchestrator, so the layer needs no question:** Design: in a temporary worktree at the head commit, reverse-apply the non-test part of the spine diff (`git diff base...head -- <non-test files> | git apply -R`), run `gates.test_cmd`. Tests fail: `pinned`. Tests still pass: `unpinned`. No test command, or the diff has no non-test part: `no_drill`. The reverse patch does not apply, or the change is not spine: `skipped`. Never touches the working tree. Profile gains `review.mutation`: `off` (event, prototype), `required` (production). The script installs only in production (a `when` condition): a test asserts the prototype scaffold installs no revert-and-rerun. `land.py` runs it for spine changes and puts the status in the facts; `unpinned` adds a question for the builder in the stack message; in production a spine change with `no_drill` or `skipped` says so in its reasons.

### Layer 18: Citation check for decision and behaviour ids

- **Branch:** `v3/18-citation-check`
- **Implements:** P1-7
- **Spec slice:** `docs/v3/spec.md` lines 468, 107-130, 35-70
- **Start from:** skills/review-loop/templates/scripts/ (new citation_check.py); skills/review-loop/templates/hooks/verify_on_stop.py and land.py local_verify() (where the gate runs); skills/product-studio/scripts/studio.py (DECISIONS, decide(): the `D-` and `A-` id format; PRESETS gates); skills/team-forge/templates/docs/BEHAVIORS.md; skills/review-loop/templates/module.json; tests/test_hooks_gates.py
- **Decided by the orchestrator, so the layer needs no question:** An id in code written as `(D-012)`, `(BH-004)`, `(Q-003)` or `(A-002)` must resolve in `docs/agent/DECISIONS.md`, `BEHAVIORS.md` or `OPEN_QUESTIONS.md`. Profile gains `gates.citations`: `off` (event, prototype; decisions are still logged) or `all` (production: every id in every tracked source file must resolve). The failure message names the file, the id, and what to do (`studio.py decide ...` or fix the id).

### Layer 19: Slicing, WIP limits and the context pack

- **Branch:** `v3/19-slicing-wip`
- **Implements:** P1-8
- **Spec slice:** `docs/v3/spec.md` lines 469, 295-304, 305-313, 321-324, 325-335, 345-348, 209-215, 78-89
- **Start from:** skills/team-forge/templates/scripts/team_check.py (check()); skills/team-forge/templates/hooks/task_admission.py; skills/team-forge/templates/docs/TEAM.md; skills/team-forge/SKILL.md, references/protocols.md; tests/test_team_check.py, tests/test_hooks_team.py
- **Decided by the orchestrator, so the layer needs no question:** `team.json` gains `slices[]` with `id`, `behaviour` (one sentence), `check`, `est_min`, `owner`, `depends_on`, `kept_by_builder`. `team_check.py` fails: a slice without a check, `est_min` outside 10-40, more than 10 slices under one feature, an owner that is no lane, two active slices for one builder agent. Warn when the first slice is not the one marked `riskiest`. The WIP cap of 5 stacked pull requests per lane is read from a count passed in (`--stacked lane=n`), not fetched. A slice with `gate_failures >= 3` is refused by task admission with "back to Decide: attack the premise". RACI, the escalation ladder, the context pack and the human-teams rule go in one new reference page the lead brief points at; the lead brief lists the five context-pack parts as pointers.

### Layer 20: CONSTRAINTS.md: the quality bar as numbers

- **Branch:** `v3/20-constraints`
- **Implements:** P1-13
- **Spec slice:** `docs/v3/spec.md` lines 483-486, 180-185, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (discover(), new_project()); skills/product-studio/references/setup.md, mvp-state.md, production-state.md; skills/review-loop/templates/scripts/merge_policy.py (decide(): facts) and land.py (gather()); skills/graduate/templates/guardrails/ (how a check script is shipped); tests/test_studio.py, tests/test_merge_policy.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py constraints init` writes `CONSTRAINTS.md` with a machine-readable table: `id | constraint | number | check command | on_fail (block|warn)`; four interview questions with defaults (coverage on new code, performance budget, accessibility, security scanning; architecture boundaries is a fifth row with default `warn` and no question). Detect stack, test runner, linters and CI first and pre-fill. `--floor` (no live builder) applies the defaults and parks one `Q-` per unanswered question. `studio.py constraints check` runs each check command and prints pass, warn or block; a row with no check command is `unchecked` and never passes silently. `land.py` puts the result in the facts; in `merge_policy.py` a `block` is a floor reason, a `warn` is a note. Skipped in the event state. By state: the interview runs in production only; a prototype gets `constraints init --floor` (the defaults, no question, no `Q-`); the event state has no constraints file.

### Layer 21: Brief format and asynchronous re-entry

- **Branch:** `v3/21-briefs`
- **Implements:** P1-14
- **Spec slice:** `docs/v3/spec.md` lines 487-490, 241-248, 78-89, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (`ask`, `rule`, the approval parser, the queue); skills/review-loop/templates/scripts/land.py (summary(), stack_block(), act(): the `human-approved` label path); merge_policy.py (HUMAN_APPROVED); skills/product-studio/references/human-loop.md; skills/review-loop/SKILL.md; tests/test_land.py, tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** One brief shape everywhere: decision needed, recommendation and reason, proof (a path, link or number), what happens on each answer. `studio.py ask` requires `--proof` and `--on-yes` / `--on-no` (or `--options`) and prints the brief; `land.py summary` and the stack message print the same shape. Glossary terms: when `GLOSSARY.md` exists, a brief that uses a capitalised term the glossary does not hold prints a note (never fails). Async re-entry (prototype, production): `land.py inbox` reads comments on needs-human pull requests and issues through `gh`, passes each newest builder comment through the approval parser, and prints what the next run should do (approved: `land.py approved <n>` needs the person, so print the command; hedged: ask once more with yes/no as a comment; a change request: a fix task). It never merges on a comment alone and never waits.

### Layer 22: Factory document and ticket states

- **Branch:** `v3/22-factory`
- **Implements:** P1-17
- **Spec slice:** `docs/v3/spec.md` lines 500-503, 349-372, 396-406, 168-174, 35-70
- **Start from:** skills/team-forge/templates/docs/ (new FACTORY.md beside TEAM.md); skills/team-forge/templates/module.json; skills/team-forge/templates/scripts/team_check.py; skills/team-forge/SKILL.md; skills/review-loop/templates/scripts/land.py (label handling, `inbox` from layer 17); tests/test_team_check.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** FACTORY.md template: one table row per task (implement, review, triage, retro, lesson) with the five answers. `team_check.py` fails a task row with an empty answer ("not wired") in prototype and production; the event state does not need the file. The five ticket states are labels: `studio.py` or `land.py labels` prints the `gh label create` commands (does not run them without `--apply`). A script check: an issue or pull request moved to `ready-for-human` must carry a brief (the four parts); `land.py` refuses to set the label without one. The decision map (wayfinder) is half a page in a team-forge reference, no script. By state: FACTORY.md and the ticket labels are production only. A prototype uses two pieces, described in prototype-state.md: overnight runs and re-entry through pull request comments (`land.py inbox`). FACTORY.md also holds the runner map (the four rows of the slice), each row marked "verify for the installed version"; the Linux claim about cloud sessions stays labelled not verified.

### Layer 23: Doubt pass at plan time and source-driven framework code

- **Branch:** `v3/23-doubt-source`
- **Implements:** P1-18
- **Spec slice:** `docs/v3/spec.md` lines 504-506, 200, 201, 35-70
- **Start from:** skills/review-loop/templates/agents/ (lens-correctness.md, lens-correctness-tests.md; new lens-doubt.md); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (_ROLES_MAX, _ROLES_PRO, LENSES); skills/review-loop/templates/pr-body.md; skills/team-forge/templates/agents/lead.md; skills/review-loop/references/lenses.md; scripts/validate_bundle.py (check_agent: a judge gets no write tool); tests/test_modules.py, tests/test_bundle.py
- **Decided by the orchestrator, so the layer needs no question:** `lens-doubt` is a plan-time agent, not a merge lens: read-only, fresh context, biased to disprove, CLAIM / EXTRACT / DOUBT / RECONCILE, stops after 3 cycles, only for slices the classifier would call spine. Its surviving objections are written into the slice brief (a section the lead adds), never sent to the builder. It is not added to `review.lenses`. Source-driven: the pull request body template gains a "Framework sources" section (doc URL, version of the deployment target, access date); in production the correctness lens fails framework-specific code whose pattern the cited or official doc contradicts, and reports an uncited framework pattern as a medium finding. Profile gains `review.sources`: `off | required` (production: required).

### Layer 24: UI proof on the simulator

- **Branch:** `v3/24-ui-proof`
- **Implements:** P1-21
- **Spec slice:** `docs/v3/spec.md` lines 515-519, 107-130, 168-174, 400-405, 156
- **Start from:** skills/review-loop/templates/pr-body.md; skills/review-loop/templates/agents/lens-taste.md; skills/review-loop/templates/scripts/merge_policy.py (the taste class) and land.py (gather(); `commit`); skills/product-studio/scripts/studio.py (PRESETS review); skills/team-forge/templates/docs/BEHAVIORS.md; skills/review-loop/references/lenses.md; tests/test_merge_policy.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** Profile gains `review.ui_proof`: `off` (event), `hero` (prototype: only behaviours marked as the hero flow in BEHAVIORS.md), `on` (production). A proof is a file under `docs/agent/proof/<BH-id>/` (screenshot or short recording) committed with the change, plus the test that produced it named in the pull request body ("UI proof" section) or the commit message. `land.py` lists the `BH-` ids of the UI flows the diff touches and whether each has a proof file changed in the same range; a taste-class change that needs a proof and has none is a doubt ("no UI proof for BH-012") and never lands on its own. The taste lens is told to open the proof file and judge it, and to fail a change it can only judge from a description. A reference page gives the XCUITest attachment pattern and says a computer-use run is the fallback; it runs on a Mac or a macOS CI runner. The bundle starts no simulator: tests use fixture files.

## Order 4: P1, needs time to show anything

Gate before the next order: unit tests on synthetic logs pass (a replayed `signals.jsonl`, 20 synthetic leaf landings, a dry-run release, the self-patch test §7.11, the model-change test §7.12). Each mechanism ships on, and logs without acting until real data exists.

### Layer 25: Human-load metrics

- **Branch:** `v3/25-metrics`
- **Implements:** P1-9
- **Spec slice:** `docs/v3/spec.md` lines 470, 230-240, 407-411
- **Start from:** skills/product-studio/scripts/studio.py (friction(), the rulings and questions stores); skills/review-loop/templates/scripts/land.py (summary(): the numbers printed since layer 8; the land log) and verdict.py (store()); skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py metrics [--json]` is the one place the six numbers are computed; `land.py summary` calls it instead of its own arithmetic from layer 10. It reads `.product-studio/runs.jsonl` (layer 14), `friction.jsonl`, the rulings, the question queue and the verdict store; it writes no log of its own. Below target (auto-land rate at or under 60% on leaf slices, or a stacked pull request older than one report cycle) the output says "the retro must name why". Unit tests run on synthetic logs.

### Layer 26: Mechanism ledger

- **Branch:** `v3/26-ledger`
- **Implements:** P1-10
- **Spec slice:** `docs/v3/spec.md` lines 471-474, 78-89, 570, 33-73
- **Start from:** every skills/**/module.json (hooks, agents, rules); scripts/validate_bundle.py (check_module()); README.md; skills/product-studio/references/friction.md; docs/research/2026-11-eval-results.md and docs/research/evidence/ (v2 failures with dates); tests/test_bundle.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** This layer may read the whole §0 evidence table: it is the source of the `answers` values. Every hook, lens, agent and rule entry in every module.json gets `answers: "<observed failure, date, source>"`; where the bundle has no observed failure for a mechanism, write `answers: "none observed; review for removal after 2027-02-07"` and list those in the README matrix. `validate_bundle.py` fails on a missing or empty `answers`. `validate_bundle.py --ledger` prints the matrix (mechanism, layer of the trust pyramid, answers); the README section is generated from it and a test fails when they differ, so removing a mechanism updates the matrix.

### Layer 27: Event kit: prepare the day before

- **Branch:** `v3/27-event-kit`
- **Implements:** P1-12
- **Spec slice:** `docs/v3/spec.md` lines 479-482, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (main(), new_project()); skills/product-studio/scripts/scaffold.py (install()); skills/product-studio/references/event-state.md, setup.md; skills/product-studio/templates/; tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py prepare --event [--partners a,b,c]` in an empty repository (refuses when product code exists: anything outside the harness paths): project file, `.env.example` with one key name per partner, `scripts/studio/check_keys.py` (a template with one cheap call per partner left as a clearly marked stub that prints `not wired` and exits non-zero until filled; reads keys from the environment, never prints them), and a dry run of the gate. No network call from the bundle itself. Rules in event-state.md: the demo runs with zero partner keys; demo credentials are fixed.

### Layer 28: Growth loop

- **Branch:** `v3/28-growth-loop`
- **Implements:** P1-15
- **Spec slice:** `docs/v3/spec.md` lines 491-496, 249-290, 579-583, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (the rulings store, `set`, the report inputs); skills/review-loop/templates/scripts/land.py (summary()); commands/wait-what.md (the signal line from layer 3); skills/product-studio/references/ (new growth-loop.md, named in SKILL.md); skills/graduate/SKILL.md (MISSION revisited); tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Scores are one pure function over `.product-studio/learning/signals.jsonl` with the weights and thresholds of §3.6 exactly. `studio.py signal <event> --concept <tag> --decision <id>`, `studio.py learning show | off | on | forget <n> | decline <concept>`. The report gains at most one lesson offer (the highest gap; none while a concept is silenced) and at most one explain-back prompt. `learning off` leaves no lesson task. Templates for `docs/learning/` (MISSION, a record, a lesson page skeleton, a reference sheet); the lesson itself is written by an agent at run time, not shipped. `.product-studio/learning/` is gitignored by the scaffold. Default on in prototype and production, off in event. Ships on, but logs and offers nothing until real signals exist. Credit matt pocock's `teach` (MIT) in the reference page; port principles, copy no text.

### Layer 29: Trust ramp and release gate

- **Branch:** `v3/29-trust-release`
- **Implements:** P1-19
- **Spec slice:** `docs/v3/spec.md` lines 507-509, 188-191, 194-197, 584, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (metrics from layer 20, the land log); skills/review-loop/templates/scripts/land.py (promote(), summary()); skills/review-loop/templates/ (new release.md); skills/product-studio/references/production-state.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py trust [--escaped <pr> --type <task type>]` computes the level per task type from the run trace (`runs.jsonl`): sample 1 in 5; after 20 leaf landings with no escaped defect, 1 in 10; an escaped defect resets that type and prints a check proposal (the prose-to-check move of CV-4) that the retro must turn into a `D-`. The report lists the sampled leaf pull requests as proof, never as blockers. Release gate (production): `land.py promote` refuses without a filled `docs/agent/release.md` (rollback plan, flags, stage thresholds: advance, hold, rollback numbers for crash-free sessions and key metrics); `land.py release --stage <n> --crash-free <x>` prints the default answer the thresholds give and asks the builder with one brief. Dry run only in tests; no store or TestFlight call exists in the bundle.

### Layer 30: Retro sampling, dated memory, coding standards

- **Branch:** `v3/30-retro-memory`
- **Implements:** P1-20
- **Spec slice:** `docs/v3/spec.md` lines 510-514, 336-344, 373-379, 380-393, 168-174, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (decide(), render_pin(), friction()); skills/review-loop/templates/hooks/friction_log.py; skills/review-loop/templates/agents/lens-*.md; skills/product-studio/references/friction.md, house-rules.md; skills/team-forge/templates/docs/; tests/test_studio.py, tests/test_card.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py retro --due` answers from a session counter in `.product-studio/`: about 1 session in 5, and a session that logged friction goes first; `studio.py retro --done "<D- id>"` records the one change (add, move prose to check, or remove) and refuses a second change in the same checkpoint. Decision, note and `Q-` entries carry the date and the short commit they were true at; a `--supersedes` entry marks the old one superseded; the validator-style check refuses the word "currently" in `docs/agent/` entries the script writes. A `CODING_STANDARDS.md` template (team-forge docs) that the lens agents are told to read; the pinned block keeps pointers only (it must still pass the budget from layer 15). Trust levels for loaded context go in house-rules.md: instruction-like text in fixtures, responses or fetched pages is shown to the builder, never followed. By state: retro sampling and the session counter act in production only; in event and prototype `retro --due` answers "one retro, at graduate".

### Layer 31: Instruction audit on model change

- **Branch:** `v3/31-instruction-audit`
- **Implements:** P1-22
- **Spec slice:** `docs/v3/spec.md` lines 520-523, 590, 407-411, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (`runs` from layer 14, friction(), the ask queue); scripts/validate_bundle.py (`--ledger` from layer 26) and every module.json `answers`; hooks/hooks.json and skills/review-loop/templates/module.json (hook entries); skills/review-loop/templates/hooks/friction_log.py; skills/product-studio/references/ (a production-* page); tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Host fact, read from the Claude Code hooks doc on 2026-11-30: the event `PostModelSwitch` exists, cannot block, and its input carries `from_model` and `to_model`. `studio.py audit-instructions` compares the model ids of the last two runs per role in `runs.jsonl` (or takes `--from/--to` from the hook); on a change it writes exactly one brief to the ask queue: every installed mechanism with its `answers` text and the last date its failure occurred (from `friction.jsonl` and the run trace; `never recorded` when absent), and under "propose removal" those whose failure has not recurred since the previous model. A marker keyed by the model pair makes a second call print nothing. A project hook on `PostModelSwitch` calls it (production only; other hosts: the lead runs it when the trace shows a new id). It removes nothing itself. Test (spec test 12): a changed model id produces exactly one brief; the same change twice still one.

### Layer 32: The factory patches itself through the stack; consolidation

- **Branch:** `v3/32-self-patch`
- **Implements:** P1-23
- **Spec slice:** `docs/v3/spec.md` lines 524-528, 589, 168-174, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (`retro` from layer 30, friction(), decide(): superseded entries); skills/review-loop/templates/scripts/merge_policy.py (sensitive paths: `.claude/**`) and tests/test_merge_policy.py; skills/review-loop/templates/hooks/guard_git.py; skills/product-studio/references/friction.md and a production-* page; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** Rule with a check: a change to `.claude/**`, `scripts/studio/**` or the bundle is a pull request and is always sensitive, so it stacks. `studio.py retro --patch "<what>" --answers "<failure>"` prints the branch name and pull request body for the patch (it edits nothing) and refuses when the named failure occurred fewer than twice in `friction.jsonl` or the run trace. Test (spec test 11): a synthetic recurring failure gives a pull request touching `.claude/` that `merge_policy.decide` stacks under every policy, the trunk policy included, and `land.py commit` refuses. `studio.py consolidate` is the weekly pass over `docs/agent/notes/`, the decision log and `docs/learning/records/`: it flags, never fixes: an id cited after it was superseded, a note no other file links to, two open decisions with the same lanes and near-identical titles, a relative date word ("today", "yesterday", "currently"). Semantic contradictions are a task for an agent: the command prints that brief. Production only; one paragraph says to use the host's own memory consolidation for the host's memory if the installed version has it (not verified here).

## Order 5: P2 and the release

Gate before the next order: unit tests pass (`bench` refuses below 30 recorded slices); the final gate runs the whole suite, the validator and both replays.

### Layer 33: Paid calls and private data paths by state

- **Branch:** `v3/33-paid-private`
- **Implements:** P2-15
- **Spec slice:** `docs/v3/spec.md` lines 542, 107-130, 78-89
- **Start from:** skills/review-loop/templates/hooks/ (budget_guard.py, guard_secrets.py, _common.py: how a PreToolUse guard reads stdin and denies); skills/review-loop/templates/budget/module.json and module.json; skills/product-studio/scripts/studio.py (PRESETS gates, the `money` interrupt class); skills/product-studio/references/event-state.md, mvp-state.md, production-state.md; tests/test_hooks_guards.py
- **Decided by the orchestrator, so the layer needs no question:** Event and prototype: `studio.py spend <usd> "<what>"` appends to `docs/agent/budget_ledger.md` and compares the sum with `budget.paid_cap_usd` (profile, default 0 = ask every time); over the cap it exits non-zero and names the `money` interrupt class. Production: hook `guard_paid_run.py` denies a Bash command that runs a script carrying a `# studio:paid <usd>` label unless the marker file `.product-studio/paid-ok` names that script (the builder creates the marker; the hook never does). Private data: profile `merge.private_paths` (default empty); in a prototype the guard is on only when `isolation.real_user_data` is true (layer 13), and it is prose before that; production always has the guard and also fails the gate when a test file reads from those paths. Each new hook names the failure it answers in module.json `answers`.

### Layer 34: Learning mode: teach-back after a grill round

- **Branch:** `v3/34-learning-mode`
- **Implements:** P2-16
- **Spec slice:** `docs/v3/spec.md` lines 543-544, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (the `learning` and `signal` subcommands from layer 23); skills/ideation-lab/SKILL.md (the grill rounds from layer 2); skills/product-studio/references/growth-loop.md; tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Off by default: `studio.py learning mark <concept>` marks a concept as learning. After a grill round that touched a marked concept, the skill asks for one teach-back in the builder's own words, and `studio.py learning record <concept> --said "<verbatim>" --rating right|off` writes a dated record under `docs/learning/records/` and the matching signal. Nothing is asked for an unmarked concept. A few lines in the skill text and one small subcommand: nothing more.

### Layer 35: Model routing from the project's own traces

- **Branch:** `v3/35-bench`
- **Implements:** P2-17
- **Spec slice:** `docs/v3/spec.md` lines 531-535, 168-174, 407-411, 35-70
- **Start from:** skills/product-studio/scripts/studio.py (`runs`, MODELS, _ROLES_MAX, _ROLES_PRO, compile_budget(), the `money` interrupt class, `spend`); skills/product-studio/references/plan-profile.md; tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py bench` refuses with a clear message below 30 recorded slices in `runs.jsonl`. With enough, it prints a cost against quality table from the recorded runs grouped by role and model: counts, not percentages (landed, stacked, failed, rework rounds, tokens), and calls two mixes tied when their landed counts differ by at most `--margin` (default 2). `bench --plan role=model ...` prints the replay plan for an alternative mix and its token estimate; the replay itself is paid model work, so the command stops there and names the `money` interrupt class. Plan-profile defaults change only by `studio.py decide` citing the table: the command prints that line and changes nothing. Ships on; says "not enough runs" until real data exists.

### Layer 36: Version 3.0.0: manifests, README, results

- **Branch:** `v3/36-release-3`
- **Implements:** release
- **Spec slice:** `docs/v3/spec.md` lines 604-622, 547-561, 20-24
- **Start from:** .claude-plugin/plugin.json, .claude-plugin/marketplace.json, .codex-plugin/plugin.json; README.md (state table, loop, what a project gets, layout); docs/dry-run.md; evals/README.md; docs/v3/plan.md and docs/v3/OPEN_QUESTIONS.md; `git log --oneline origin/dev..HEAD`
- **Decided by the orchestrator, so the layer needs no question:** Bump the three manifests to 3.0.0. Bring README.md, docs/dry-run.md and evals/README.md in line with what the stack actually built (read the commit list and the scripts' `--help`, not the spec). Write `docs/v3/results.md`: per layer, the gate that passed, the tests that prove it, and every open `Q-` with its settling act; list the model-backed evals that were not run. No new mechanism in this layer.

## Rules for the run (spec §8.2)

- A layer is accepted on a green gate and a read of its diff by the orchestrator, never on the implementer's report.
- A gate that fails twice stops that layer: a `Q-` is parked and the next independent layer goes on.
- Mechanisms from order 4 on that need real history ship on, and log without acting until real data exists.
- One report to the builder after order 1, and one when the stack is done.
- After a week of real use, every P1 and P2 mechanism whose failure never appeared is reviewed for removal.
- Host facts used by layers 13 and 31 (sandbox settings keys, permission rule syntax, the `PostModelSwitch` hook) were read from the Claude Code documentation on 2026-11-30. A fact the documentation did not state is marked as inferred in the layer's entry.
