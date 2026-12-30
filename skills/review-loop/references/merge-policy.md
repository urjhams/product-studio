# Merge policy

What the merge decision checks, how to tune it, and how it sits next to Claude Code's permissions and auto mode.

## Two scripts

- `scripts/studio/merge_policy.py` decides. It is a pure function of facts and the profile, with one test per rule, and it never talks to GitHub.
- `scripts/studio/land.py` gathers the facts, asks the policy, and acts: merge, stack, hold, wait or fix.

Replay a decision from files: `python3 scripts/studio/merge_policy.py facts.json profile.json`. See a live one without changing anything: `scripts/studio/land.py status <pr>`.

## Where the policy is read from

A decision on a pull request reads `.product-studio/project.json` from the base branch, not from the checkout: `git show origin/<base>:.product-studio/project.json`, after the base was fetched. An agent that edits the file in its own branch changes nothing about its own pull request. The test command, the lenses, the sensitive paths and the policy all come from there.

- The base branch has no project file: the checkout's copy is used, and that is a doubt.
- The checkout's project file differs from the base branch: that is a doubt too, because it is one of the gate files below. Under `auto_on_approve` it is a doubt unless every key that differs is routine state (D-029).
- `land.py summary`, and `promote` in pr mode, merge nothing. `summary` reads the checkout's copy. `promote` takes the mode and the release branch from the copy on `origin/<integration>`, and from the checkout only when origin has none: a release branch set only in the checkout changes nothing there.
- In trunk mode, `land.py commit`, `checkpoint` and `promote` read the copy on `origin/<integration>` and refuse when there is none (see "Trunk mode").

## The floor and the doubts

A reason is one of two kinds.

| Kind | Reasons | Who can waive it |
|---|---|---|
| Floor | the pull request is a draft; a check is failing; there is no CI and the tests did not pass on this exact commit | nobody |
| Doubt | everything in the table below | a person |

| Doubt | Rule | Tune with `studio.py set` |
|---|---|---|
| No lens required | the list of required lenses is not empty; an empty list reviews nothing | `profile.review.lenses` |
| A lens is missing | every required lens has a verdict on the head commit | `profile.review.lenses` |
| A lens failed, or a finding is open | no verdict is a fail; no finding of medium severity or higher | none; where the fixer answers it, `profile.review.fixer_rounds` sets how many rounds (2 by default, at most 3) |
| Size | additions plus deletions are at most 400 | `profile.merge.max_diff_lines=600` |
| Sensitive paths | none touched (list below) | `profile.merge.sensitive_paths=["vault/**"]` adds to the list; nothing removes from it |
| Spine | the change is not spine: no intent file, no `BH-` tagged test, no spine path (see "Spine, taste and leaf") | `profile.merge.spine_paths` and `spine_paths` in `.product-studio/team.json` add to the path list; nothing removes from it |
| Weakened checks (D-083) | the diff skips or deletes no test, adds no suppression comment (`swiftlint:disable`, `# noqa`, `@ts-ignore`), no stub and no empty catch. A line that only moved does not count, nor does an edit to a line that was silenced before, nor a catch with a comment that says why. `land.py commit` prints it as a note in trunk mode | none; the builder waives it |
| Confidence | at least two lenses passed with high confidence | `profile.merge.min_high_confidence` |
| Taste | on a UI pull request (`profile.merge.ui_paths`), the taste lens is required; a new UI file is a new screen, which the builder judges (under a delegate grant, see "The delegate grant") | `profile.merge.ui_paths` |
| Diff | `land.py` could read the diff of this commit with git | none |
| Base | the base is the integration branch; a base that is the release branch or the GitHub default branch is a doubt under every policy, `auto_on_approve` included | `profile.merge.integration_branch`, `profile.merge.release_branch`, `profile.merge.auto_to_default` (only the builder sets it) |
| Gate files | `scripts/studio`, `.claude/hooks/studio`, `.claude/settings.json` and `.product-studio/project.json` in this checkout match the base branch | none |
| Policy source | the base branch has a project file to read the policy from | none |
| File list | every changed file is known (see below) | none |

`auto_on_approve` skips size, the weakened-checks rule, the sensitive-path list (but `.claude/**`, `scripts/studio/**` and `.github/**` are still a doubt, and so is a change to `.product-studio/project.json` that changes any key but routine state, so the pull request is held), confidence and a stacked or unknown base. It still checks the lenses, the findings, the spine, a new screen, a base that is the default branch (CV-7: the default branch moves only with the builder), and the five rows that guard the decision itself: no lens required, gate files, policy source, file list and diff. The two gated policies check everything.

Routine state in the project file (D-029) is what `studio.py` writes in the normal flow, leaf by leaf: `phase.current` and `phase.next` (`phase`), `audit.due` and `audit.reason` (`audit --done`), `pin.offered` and `pin.accepted` (`pin`), `project.updated_at` (every save), and `capabilities.stacking`, `capabilities.discovered_at` and, under `capabilities.tools`, each flag in `clis`, `gh_extensions`, `project_mcp_servers`, `stacking` and `registries` (`discover --write`). The list is `STATE_KEYS` in `merge_policy.py`, with the shape each value must have (text, true or false, a list of text). Under `auto_on_approve` a change to the file lands without the builder only when every key that changed is one of these leaves and keeps its shape. Any other change holds: `isolation`, `safety_floor`, `guardrails`, `capabilities.research`, `capabilities.budget`, every `studio.py set` but `set stacking`, a key added later (also under `phase`, `audit`, `pin` or `capabilities.tools`), a value of another shape, and a state key removed. A `registries` list that names a host the base's list does not holds too, because `recompile` adds those hosts to `profile.isolation.allowed_domains`; and the 3.3.0 `recompile` adds only the known registry hosts of `DEPENDENCY_REGISTRIES` in `studio.py`, so a host written there by hand never reaches the allowlist; a 3.2.0 copy of `scripts/studio/studio.py` adds any host. The reason says so in plain words: it names the new hosts, says they feed the sandbox's allowed web domains and that the change waits for the builder. When the project's `studio.py` has `KNOWN_REGISTRIES` at the merge base and at the head, it adds that only the 15 known hosts reach them, and that a host outside those 15 needs a code change or a `set profile.isolation.allowed_domains` the builder lands; else it says the project's copy is older or unread, and that approving opens the sandbox to those hosts. Other held keys are named and said to wait (D-033). `land.py` reads the file at the merge base and at the head with `git show`. One function, `project_change` in `merge_policy.py`, judges the two for the decision and for the gate files row, so the two cannot drift, and a phase write lands also when `land.py auto` runs in the pull request's own checkout: there the gate files row compares the checkout's project file with `origin/<base>`, when it is the only gate file that differs. A file added, deleted, unread or not valid JSON at either side holds. Every other policy still treats any change to the file as a sensitive path.

### The file list

`gh pr view --json files` returns at most 100 files and only the new path of a rename. So `land.py` also asks git, once the head commit is available locally: it fetches the head branch quietly (a failure is ignored) and runs `git diff --name-only --no-renames origin/<base>...<head>`. The policy sees the union of both lists. If `changedFiles` is larger than the number of distinct paths known, the file list is incomplete and that is a doubt. A missing `changedFiles` counts as "all listed".

## Outcomes

| Situation | `never` | `ask` | `auto_on_approve` | `auto_on_gates` | `stack_on_doubt` |
|---|---|---|---|---|---|
| Checks still running | hold | wait | wait | wait | wait |
| A floor reason | hold | hold | hold | hold | stack (a draft is held) |
| A person approved, no floor reason | hold | merge | merge | merge | merge |
| Labelled `needs-human`, not approved | hold | hold | hold | hold | hold |
| No doubt | hold | hold | merge | merge | merge |
| A doubt | hold | hold | hold | hold | stack |
| Only a lens doubt, on a leaf, with `leaf_doubt` `fixer` | hold | hold | hold | hold | fix (hold once the fixer rounds are used up) |

`trunk_gate` decides a pull request exactly as `stack_on_doubt` does. In trunk mode only a sensitive or spine change opens one, so it is stacked for a person.

## Spine, taste and leaf

Every decision says the class of the change: `spine`, `taste` or `leaf`. `merge_policy.classify(files, diff_text, merge_rules)` computes it from the file list and the diff, and `land.py` computes the diff itself with git: `origin/<base>...<head>` for a pull request, the pathspec for `land.py commit`, each changed file whole so that every hunk shows the test around it. No label, title or fact an agent sets changes the class. The spine is what the product must achieve, not a folder. A change is **spine** when any of these holds:

1. **An intent file changed:** `docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`, `.product-studio/ideation/lock.md`. The lock carries the builder's waivers: the Licence exception and Distribution lines, which `studio.py licences` reads from `origin/<integration>` in production.
2. **A `BH-` tagged test changed:** added, edited, deleted (a deleted file included) or skipped. A test is tagged by a `BH-###` in a comment or attribute directly above it (`// BH-012`, `# BH-012`, `@Test("BH-012 ...")`) or in its name (`testBH012EmptyState`, `test_BH_012_empty_state`, `it("BH-012 ...")`). A changed line outside every test in a file that holds a tagged test counts too: setup, a helper or a skip for the whole file changes what the tagged tests check. An untagged test beside a tagged one is not spine. A tag that no recognised test owns (on a group, as in `describe('BH-012 ...')` or `@Suite("BH-012")`, or above a test the classifier cannot parse) makes any changed line in that file spine: the precision stops where it is unsure. A decorator that spans lines (`@pytest.mark.parametrize(...)`) and JUnit's `@ParameterizedTest` belong to the test below them. Tests are found by their first line in Swift (XCTest and Swift Testing), Python, Go, Rust, Kotlin, Java and JavaScript. Markdown files are not read for tests. Answers: an agent "fixes" a failure by editing the test that pins the behaviour.
   **The waiting list** (`docs/agent/waiting-tests.txt`, D-095) names the `BH-` tests of a phase whose code is not written yet, one id per line. A listed test still runs and must fail. Adding an id is spine. Taking one off is not, when that is all the list loses, no `BH-` test changes with it, and `land.py` proved it: the test exists on both sides, the loop passes without the id and fails on that test with the id put back. Where revert-and-rerun is required it must also say `pinned`. Everything else about the list or a file that reads it is spine. A grant clears none of it.
3. **A spine path changed:** the irreversible classes, the how that `git revert` cannot undo: schema and data migrations, persistence and cache formats, auth and permissions, payments, a public API, an app-store-visible permission prompt. The defaults are in `studio.py show profile.merge.spine_paths`; in `production` they include the dependency manifests and lock files, so a new package is spine, and so is `docs/ATTRIBUTION.md`, the table `studio.py licences` reads. Deletion of user data has no path of its own: the project adds its paths with `profile.merge.spine_paths`, and the team plan with `spine_paths` in `.product-studio/team.json`, read from the base branch like the policy.

When no spine rule fires and a file in `profile.merge.ui_paths` changed, the change is **taste**: the target is the same, the builder's taste is the bar. Every other change is a **leaf**.

- **Spine.** A spine change is a doubt under every policy, so it never lands without a person. In production it also carries the revert-and-rerun status (`profile.review.mutation`), and an `unpinned` one adds a question to the stack message: `../product-studio/references/production-build.md`. When it is stacked, `land.py` posts each finding on the commit as its own comment on the pull request, with the lens verdict as advice. The decision carries the same list in `messages`, one entry per finding. Stacking the same commit again posts nothing new. In trunk mode `land.py commit` refuses a spine path, and the checkpoint report names a stacked spine change for the builder's ruling.
- **Leaf.** `profile.review.leaf_doubt` says what a leaf doubt becomes. `next_slice` (event and prototype): leaf work lands through `land.py commit`, and the checkpoint writes each finding as a fix slice for the next slice. A leaf pull request in these states is decided as before. `fixer` (production): under `stack_on_doubt` or `trunk_gate`, a leaf whose only doubts are a failed lens or an open finding gets the decision `fix` (exit 13), never `stack`. When the rounds in `profile.review.fixer_rounds` (2 by default, at most 3) are used up, it is held, to be parked. Details: `../product-studio/references/production-build.md`.
- Every other doubt on a leaf stacks as before, a lens doubt beside it included: the policy source, the gate files, the file list, the base, a sensitive path, the size, the confidence, a lens that did not report.
- **What reaches the fixer (D-004).** In production a low finding never reaches the fixer: `land.py` appends it to `.product-studio/retro-log.jsonl` and `studio.py retro` shows it. A finding whose path the pull request did not change (no path counts as inside) is neither a fix nor a failed lens: `land.py` records it in `.product-studio/tickets.jsonl` and prints, never runs, its `gh issue create --label needs-triage` command. On a spine change none of this filters: every finding reaches the builder.
- **Taste.** The taste lens judges a taste change against the taste board. A pass lands it like a leaf, and the decision carries `report: before/after`: the lens's before and after screenshots are the proof shown in the next report, not a review. A taste fail, or a new UI file (a new screen), goes to the builder: it is stacked, never sent to the fixer (a live delegate grant changes both, below). A finding from another lens on a taste change goes to the fixer as on a leaf.

Answers: a leaf finding that reaches the person moves the review queue to them (the v2 eval stacked 9 of 9 pull requests).

"A person approved" means `land.py approved <pr>` run after the person said so in the conversation, or the label `human-approved` on the stacked commit.

The label is bound to a commit. When `land.py` stacks a pull request it records the head commit in `<git dir>/studio/stacked/<pr>.json`, next to the verdicts. The label counts only when that record equals the current head. A label on any other commit, or on a pull request that was never stacked here, is a hold: the pull request changed after it was stacked, so a person must look again, then run `scripts/studio/land.py approved <pr>`. A stale label never leads to a new stack, so the record is not refreshed behind the person's back. `land.py approved` is bound to the head by `--match-head-commit`.

## The delegate grant

`studio.py delegate on` (event and prototype only; you type a word in your own terminal to confirm) lets some doubts clear without a person until the grant ends; `studio.py preflight` then checks what only the builder can fix and prints the session's start lines, the run prompt and the `/goal` line. It is read only from the project file on the base branch, and only when the base is the integration branch; in trunk mode, from `origin/<integration>`. Every such read, and the grant again after the gate's commands ran, takes the commit origin holds (a forced fetch checked with `git ls-remote` of the push address), never a tracking ref as it stands. It clears per path and per reason, so anything else on the same file or another still holds. Findings, confidence, weakened checks, an unpinned change and size stay as they are, and so does a taste finding: it is never cleared; only the lock lines of a cleared dependency change do not count toward the size.

| Held today | Cleared by a live grant when |
|---|---|
| `package.json`, `package-lock.json` | only the dependency sections of `package.json` change; the lock (`lockfileVersion` 3) matches it, with an entry at the asked version for every direct dependency and an entry for every dependency of an entry; a changed spec is a plain version or range, never a URL, path, alias or tag; every added or changed package, with its `sha512` integrity, transitive ones too, comes from `registry.npmjs.org` and is on the grant's list, or is an exact version, at least 14 days old, with the registry's integrity, under MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, CC0-1.0 or Unlicense, with no install script; a direct dependency not on the list is pinned exact; no `npm-shrinkwrap.json` and no registry in `.npmrc`. A failed registry lookup holds. npm only: every other ecosystem stays held |
| `CONTRACTS.md`, `BEHAVIORS.md` | the correctness lens passed with high confidence on the commit, and the change adds a `D-` entry that the pull request body or a commit message cites |
| A new `BH-` test | every change to a tagged test in the diff is an addition |
| An edited, skipped or deleted `BH-` test | `lens-tests` passed on the commit and the change holds no code outside the tests. A skip or a deletion is still a weakened check |
| `*.schema.json` and schema paths, not migrations | `profile.isolation.real_user_data` is false |
| A new screen | `taste` passed with high confidence on the commit, and the base branch holds `.product-studio/taste-board.md` with at least one `- [ ]` statement and a reference design: `.product-studio/reference/README.md` naming a screen that has both `&lt;screen&gt;-phone.png` and `&lt;screen&gt;-desktop.png` there (`.jpg` and `.webp` too). Tracked, non-empty files only |

A taste finding under a live grant waits for no person. On a pull request whose other doubts are none, it goes to the fixer (exit 13) for `profile.review.fixer_rounds` rounds; with none left the pull request is held (exit 11), with no `needs-human`, and the finding is written to `.product-studio/fix-slices.jsonl`. In trunk mode `land.py land` asks no taste verdict per branch: the checkpoint's taste lens judges every screen since the last one, and the checkpoint does not promote while a screen new since the release branch is not cleared by the rule above.

**Tests that prove themselves (a live grant only, read each time, so `delegate off` or the end date gives the project's own settings back).** The `tests` lens counts beside the profile's. `land.py commit`, `land` and `auto` run `mutation_check.py`, origin's copy, for every change to product code: in a fresh worktree set up by `gates.setup_cmd` (else `npm ci` where there is a lockfile), the fast loop must pass, fail with the code files of the change reverted, and pass again at the end. Only `pinned` lands; `unpinned`, `no_drill` and `skipped` are a fix slice for the test agent, never a question (`commit` and `land` exit 11, `auto` holds with no `needs-human`). Not drilled: text, markup, data and style sheets, test files, comment and blank lines (a line that only looks like a comment inside a string that spans lines is code), and in a `ui_paths` file the quoted value of a `class` or `style` attribute and whole SwiftUI styling modifier lines with plain arguments. At a checkpoint the suite (`gates.test_cmd`) must pass twice in a row and `planted_bugs.py` must fail on every mutant of `docs/agent/mutants.json`, the release branch's mutants too while their line is there; anything else is a fix slice and nothing is promoted, and a commit whose suite once passed and once failed is not promoted again. `delegate on` refuses while origin lacks the two scripts. A revert that fails the loop is not enough for a new function, since a test that only checks it is there fails too: each function the change adds then keeps its code and gets a stub that throws (Python, JS and TS: the first statement, or the body of a lambda or expression arrow; Swift: the body), one run each. Stubbed are functions and methods, a Python lambda bound to a name, a JS or TS constructor (after `super()`) and, outside every function, the callbacks of a call whose answer gets a name (`exports.GET = withAuth(async ...)`), and in Swift `init`, `subscript`, computed properties, property observers and closure properties. A loop that still passes is `unpinned`, and the slice names the function. A shape with no stub (another language, a Swift `some` or result-builder return, a Swift closure with no parameter list, an object property with an expression body, a file that does not parse) keeps the revert's answer, is listed as `not_stub_checked` in `<git dir>/studio/mutation/<sha>.json` and is printed when the change lands. What this cannot see: one test that pins any changed line of the existing code pins the rest; a callback with no name; a function that runs when its module is imported; a test that runs a new function and asserts nothing about its answer; code in a test folder or in a file type that is not listed. A refactor that changes no behaviour is `unpinned`. All runs of one drill, three of the loop and one for each new function, share the 30 minutes of one gate command: a function not stubbed after 25 of them, or a loop that fails the second time in one worktree, makes it `no_drill`.

Never cleared, and held while a grant is live even when nothing else doubts the change: the gate (`scripts/studio/**`, `.claude/**`, `.product-studio/**`, `.github/**`), with the builder's taste board and `reference/` (agents read them; a change to either is held while a grant is live, and `preflight` fails a project with interface files and no filled board), `lock.md`, `CONSTRAINTS.md`, `team.json` (which is also held while a grant is live), agent instruction files, `.npmrc`, `.yarnrc*`, `npm-shrinkwrap.json`, `.gitattributes`, secrets, auth and payments, and any path the project or the team plan added to the sensitive or spine lists. A failing check still never merges. In `.product-studio/` two things are not held: what the loop writes itself (`fix-slices`, `runs`, `retro-log`, `tickets` and `questions`, each `.jsonl`), and a change to `ideation/completion-bar.md` that leaves every row as it was but for its Status (`planned`, `built`, `verified`) and Evidence cells. `land.py commit` has no commit to hold a verdict yet, so a row that needs a lens goes through a pull request or `land.py land`, which reads the verdicts of the branch's last commit.

What these checks do not stop: the gate runs the change's own code with the agent's rights, so a test can push or rewrite the clone's config by itself; a command matcher cannot see every way to run `delegate on`, and an agent can allocate a pseudo-terminal (`script`, `expect`) to type the word; `land` recognises stacked work by its commits and branch name, not after a rebase or a copy of its files. The controls for these are the repository's branch protection and the token.

## Trunk mode

`event` and `prototype` set `profile.integration.mode` to `trunk` and `profile.review.timing` to `checkpoint`. A project file without these fields (written by version 2) is read as `pr` by `land.py` until `studio.py` compiles it again.

- `land.py commit -m "<message>" -- <paths>` works only in trunk mode and only on the integration branch. It reads the project file (the mode, the paths, the gates and their commands) from `origin/<integration>`, never from the checkout; when that branch has none, it refuses: the first setup lands through a pull request. Every path is taken relative to the repository root, wherever the command runs. It refuses a sensitive path, a spine change (an intent file, a `BH-` tagged test, a spine path) and any gate file in the working tree that differs from `origin/<integration>`, and says to open a pull request. A taste or leaf change lands. Otherwise it runs the free gate (the formatter on each file, the secret patterns of `guard_secrets`, `build_cmd`, `test_cmd`, then `smoke_cmd`; a file the secrets check cannot read fails it), lists the changed files again and refuses again on that list, because the gate ran commands, then commits exactly the pathspec, judges that commit against origin's (so an unpushed local commit, or one the gate made, is refused) and pushes it. No git hook runs for the commit or the push. When a `package.json` or lock changed, `npm ci --ignore-scripts` runs first. A failed push undoes the commit and keeps the changes.
- `land.py land <branch>` lands a branch built in its own worktree, with no pull request. It merges the branch (`--no-ff`) into `origin/<integration>` in a temporary worktree, refuses what `commit` refuses, runs `gates.setup_cmd`, else `npm ci --ignore-scripts` when there is a `package-lock.json`, and the free gate there, builds the commit from the merge and the judged files (nothing else the gate staged or committed), judges that commit, pushes it with no hook, removes the worktree, and fast-forwards the main checkout when it is on the integration branch and clean. A conflict or a failed gate exits 11 with the reason. So does work a person holds: a commit of a stacked pull request, an open `needs-human` pull request of this branch or its commits (or `gh` unable to say), or a lens `fail` or high finding on the branch head. `commit`, `land` and `checkpoint` hold one lock, so they run one at a time, and each gate command is killed after 30 minutes.
- `land.py checkpoint` reads the project file from `origin/<integration>` too. It reviews the range since the last `checkpoint-N` tag it made itself (the default branch before the first); only a tag named exactly `checkpoint-` and a number without a leading zero counts. Until every required lens has a verdict on the head commit, it prints the range and the lenses, and exits 12. Then it records each finding as a fix slice in `.product-studio/fix-slices.jsonl`, runs `smoke_cmd`, tags `checkpoint-N+1`, and prints the report: at most 3 questions, the rest left to `land.py summary`. Without a delegate grant it never moves the default branch. The first question is "Promote checkpoint-N to <default>?", recommended when the smoke test passed and no finding is high or critical, and otherwise not, naming the finding. A failing smoke test leaves the commit untagged.
- With a live grant on `origin/<integration>`, `land.py checkpoint` promotes by itself instead of asking: the grant is the builder's approval. It does so only when `smoke_cmd` is set and passed, no finding on the head is high or critical, no gate file differs from `origin/<integration>` and the release gate passes; otherwise it says why and asks. It reviews from the release branch when that does not hold what the last checkpoint did, so a held finding is not passed over and work brought back after a restore is reviewed again, taste included, and a promotion a refused push stopped is tried again with nothing new landed. Every checkpoint, with or without a grant, also prints the old and new lines of `lock.md` when it differs from the version last read or from the one at the previous checkpoint; it holds nothing. After the promotion it runs `gates.live_cmd` (empty by default; the command waits for the deploy itself). When that fails, it commits the release branch's previous tree on the promoted commit, keeping what is never delegated and the decision log as they are, moves the release branch forward to it, then brings it into the integration branch (merged when that moved meanwhile) and runs the check again. `land.py auto` takes the same lock for its merge. After two failed checks in a row nothing more is promoted until the builder runs `studio.py delegate on`. A passing restore does not reset that count; a promotion that passes does.
- In trunk mode `land.py promote` is the person's act: it fast-forwards the release branch (below) to the last checkpoint tag, never back and never by force. It moves only to a tag the checkpoint recorded (`<git dir>/studio/checkpoints/<tag>.json`, beside the verdicts) at the same commit, and that origin holds at that commit. A tag made by hand is refused, with the advice to run the checkpoint. It is an ask rule, so its prompt is the approval, as with `land.py approved`. The release branch moves only with the builder in every state.
- **The release branch** is the one testers get and `promote` moves: `profile.merge.release_branch`. Empty, the default, means the GitHub default branch. Set it when the integration branch is the GitHub default: `studio.py set profile.merge.release_branch=main`; where these files say the default branch moves by `promote`, read that branch. It differs from the integration branch and must exist on origin: `checkpoint` and `promote` refuse a missing one and never create it. A pull request into it needs a person when the copy of the project file on its base, on the integration branch or in the checkout says so. Order: land the setting and the new `scripts/studio`, promote once, and only then change the GitHub default, because `land.py auto` runs the base branch's copy, and an older one does not know the setting.
- The git guard blocks `git commit` on a shared branch in every mode. `land.py commit` is not a git command, so it passes, and the block names it.

## Sensitive paths

The default list covers: auth, payments and purchases, migrations and data models, CI configuration, secrets and keys, dependency manifests and lock files, Xcode test plans (`*.xctestplan`, which can skip a `BH-` tagged test without touching its file), infrastructure, entitlements and privacy manifests, and this loop's own files (`.claude/**`, `scripts/studio/**`, `.product-studio/project.json`, `AGENTS.md`, `CLAUDE.md`, `.mcp.json`), and `.npmrc`, `.yarnrc*`, `npm-shrinkwrap.json` and `.gitattributes`. Print it with `studio.py show profile.merge.sensitive_paths`.

A change to a sensitive path is not forbidden. It is stacked, so a person looks at it. That is how "never edit a hook to get a merge through" is held: the edit cannot land by itself.

## Verdicts

- A verdict is stored outside the working tree, under the repository's git directory, keyed by commit: `<git dir>/studio/verdicts/<sha>/<lens>.json`. A new commit has none.
- A pass cannot carry a finding of medium severity or higher. `verdict.py` refuses it.
- Only a lens agent records a verdict. The `guard_merge` hook reads which agent is calling and blocks the rest, and it blocks any direct write to the store. Label: ci-enforced in Claude Code. On other hosts this is advisory, and a self-review must not be recorded as a lens verdict.
- Fixer rounds are counted per pull request in the same store. `verdict.py round --pr <n>` exits 1 when they are used up: 2 by default, at most 3 (`profile.review.fixer_rounds`). `--limit` only lowers that number.

## Permissions and auto mode

| Command | Rule the install adds | Why |
|---|---|---|
| `scripts/studio/land.py auto <pr>` | allow, only when the policy is `auto_on_approve`, `auto_on_gates`, `stack_on_doubt` or `trunk_gate` | the script decides, so the session never has to ask |
| `scripts/studio/land.py approved <pr>` | ask | its prompt is the person's approval, and an ask rule prompts in auto mode too |
| `scripts/studio/land.py status`, `summary` | allow | they merge nothing |
| `scripts/studio/land.py promote` | allow in pr mode; ask in trunk mode | in pr mode it only opens a pull request; in trunk mode it moves the default branch, so its prompt is the approval |
| `scripts/studio/land.py commit:*`, `land.py land:*`, `land.py checkpoint` | allow, only in trunk mode | a slice lands after the free gate; a checkpoint reviews, tags and asks; it moves the default branch only under a live delegate grant |
| `python3 scripts/studio/verdict.py ...` | allow | lenses record without a prompt; the hook decides who may |
| `gh pr merge` | deny, plus the `guard_merge` hook for every other spelling | one way to merge |

Both spellings are covered: `scripts/studio/land.py auto <pr>` and the same with `python3` in front. Prefer the first. Auto mode drops broad interpreter rules such as `Bash(python*)`, and whether a rule that starts with `python3` and names one script counts as broad was not verified.

Auto mode blocks "merging a pull request no human has approved" by default. Allow rules are resolved before the classifier, so the rule above is enough in the normal case. Auto mode reads its own rules only from user or managed settings, never from a project, so a project cannot widen it. If merges through `land.py auto` are still refused, the builder can add this to `~/.claude/settings.json` themselves:

```json
{
  "autoMode": {
    "allow": [
      "$defaults",
      "Running scripts/studio/land.py in a repository that has .product-studio/project.json. The script applies that project's merge policy and merges only what the policy allows."
    ]
  }
}
```

Print it for them. Do not write it.

What was observed, on Claude Code 2.1.332: in a headless session in auto mode, with a local stand-in for GitHub, `land.py auto` ran and merged with no denial. Not verified: the same against real GitHub in auto mode, and whether auto mode keeps the project's allow rule on every version. If it does not, the merge becomes a prompt or a denial, which is the safe direction.

## Limits

`land.py auto`, `approved` and `status` run the copy of `scripts/studio` on `origin/<base>` from a temporary folder, so an edit in the checkout never decides its own pull request (D-005); with no `land.py` on the base branch the answer is `hold`: the first setup lands by a person. A session that rewrites the scripts on the base branch itself, or runs `gh pr merge` by hand, is stopped only by the merge guard hook, which exists on Claude Code only. That hook also refuses the three commands while the checkout's `scripts/studio` differs from `origin/<integration>`, because an edited `land.py` may never hand over.

The hooks close the direct routes: `gh pr merge` in any spelling, writes through `gh api`, a push that moves a shared branch, and forged verdicts. They cannot close every route. An agent with a shell can run a program that talks to GitHub itself. Where that matters, protect the shared branches on GitHub (require a pull request and a required check), so the server refuses what the hook cannot see. `python3 scripts/studio/land.py protection` checks with read-only calls that admins may not bypass the rules on the integration and default branches ("Do not allow bypassing the above settings") and that the token gh uses cannot change them, judged by the token, not by the account's admin role; when not, it prints the steps for the builder (exit 1; 2 when it could not check, a setting the token cannot read included, with the page to look at). A fine-grained token that can read the setting has Administration Read-only or Read and write, and no read call can tell those two apart (D-035). `land.py auto` runs it once before it decides and only reports, on stderr. A safety floor block gives the same steps (D-033).

The hooks do not read:

- a command built by the shell: a subcommand, a refspec, a remote or a program name that comes from a variable or a command substitution (`gh pr $M 5`, `git push origin HEAD:$B`)
- an alias: `gh alias set p pr` then `gh p merge 5`, or `git -c alias.x='!...' x`, or `env -S '...'`
- plumbing that pushes without `git push`, such as `git send-pack`
- a path to the verdict store written in another case or with doubled slashes
- a script or a program that talks to GitHub itself

These are routes an agent has to build on purpose. The hooks stop the direct ones, the block is logged, and protection on GitHub is what stops the rest.

## Changing the policy

The change is a pull request the builder approves, because the policy is read from the base branch. `python3 scripts/studio/studio.py set profile.merge_policy=<policy>`, then run the scaffold again so the allow rule follows, and record the reason with `studio.py decide`. A state change sets the policy that state defaults to.
