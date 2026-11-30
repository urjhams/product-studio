# House rules

The rules that hold in every state. A state relaxes machinery; it never relaxes these.

## The safety floor

`python3 scripts/studio/studio.py show profile.safety_floor` lists it. No override removes an entry.

| Rule | Mechanism | Label |
|---|---|---|
| Secrets stay out of the repository and out of demo output | `guard_secrets` hook; the `security` lens | ci-enforced |
| No install, download, extension or MCP server without asking | this rule, in every brief | advisory |
| No force push to a shared branch, no work on the default branch | `guard_git` hook | ci-enforced |
| Nothing merges with a failing check | `merge_policy.py`, a floor rule | enforced |
| `needs-human` is never merged automatically | `merge_policy.py`; `guard_merge` protects the label | enforced |
| Demo data is labelled as fake | the live demo script lists real versus mocked | advisory |

## Decisions

- Everything the agent decides goes into `docs/agent/DECISIONS.md` with `studio.py decide`. One entry, written once.
- Nothing is decided again without new data. When there is new data, the new entry supersedes the old one and names the lanes it touches: `decide "<new>" --why "<data>" --supersedes D-007 --lanes ui,model`.
- Every question to the builder carries your recommendation and its reason (facts are your job, decisions are theirs): `studio.py ask "<question>" --recommend "<what>" --why "<reason>"`. It exits 3 and prints the stored answer when the question was already ruled or is already queued. Never ask it again. Without `--interrupt <class>` the question is queued for the next report; see `human-loop.md`.
- Store the builder's answer word for word: `studio.py rule "<question>" "<answer>"`, in `.product-studio/rulings.jsonl`. Add `--decide --why "<reason>"` when it has lasting effect, so it is also a `D-`.
- An approval must be a plain yes ("yes", "approve", "go", "ship it", "lgtm"). Record it with `rule ... --approval`. A plain no ("no", "reject", "stop") is a ruling: not approved, never asked again. "Looks fine", "I guess" or "probably" is hedged: stored as not approved, and asked once more with yes or no.
- An assumption is an `A-###` entry with the signal that would revisit it: `decide "<assumption>" --assumption --revisit "<signal>"`.
- Rules fixed before a result is seen turn that result into a planned branch. Write the rule first, then run the test.

## Evidence

- Research cites its sources with access dates. A claim that could not be checked is written as not verified.
- A tool, an adapter or a check is reported as used or passed only when it ran and succeeded. "Could not run it" is a result.
- The agents never invent the problem. They ask for lived moments first, then expand and combine them.

## Scope

- Depth over breadth: completion means every state of the hero flow, not more features.
- Opinionated defaults. A user-facing option is added only when real users differ in a way the spec can name, recorded as a `D-###`. Otherwise it goes to the backlog. An option is not a way to avoid a decision.
- A task is admitted when it improves a step of the live demo. If it improves none, it goes to the backlog.
- Slides are not the pitch. The pitch is the builder talking while running the real product.

## Git

- Branch first. Work never happens on the default branch or the integration branch. In trunk mode (`profile.integration.mode`, the event and prototype default) a leaf slice lands on the integration branch through `scripts/studio/land.py commit`, after the free gate; nothing else commits there.
- A pull request targets the integration branch and lands only through `scripts/studio/land.py`. The default branch moves only when a person approves.
- After a long run, the builder finds a stack or a branch to check, not a changed default branch. In trunk mode the builder finds the last checkpoint's report, which asks whether to promote; the default branch moves only when the builder runs `land.py promote`.
- Finished work still reaches the default branch, on purpose and in one step: `scripts/studio/land.py promote` opens the pull request from the integration branch, and it lands when the builder approves. Before a submission or a release, the default branch has the final work.

## IDs

`D-###` decisions and `A-###` assumptions in the decision log. `BH-###` behaviors, one per state of the hero flow, from the completion bar. `DS-##` steps of the live demo.
