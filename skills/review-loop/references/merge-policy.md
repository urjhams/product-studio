# Merge policy

What the merge decision checks, how to tune it, and how it sits next to Claude Code's permissions and auto mode.

## Two scripts

- `scripts/studio/merge_policy.py` decides. It is a pure function of facts and the profile, with one test per rule, and it never talks to GitHub.
- `scripts/studio/land.py` gathers the facts, asks the policy, and acts: merge, stack, hold or wait.

Replay a decision from files: `python3 scripts/studio/merge_policy.py facts.json profile.json`. See a live one without changing anything: `scripts/studio/land.py status <pr>`.

## Where the policy is read from

A decision on a pull request reads `.product-studio/project.json` from the base branch, not from the checkout: `git show origin/<base>:.product-studio/project.json`, after the base was fetched. An agent that edits the file in its own branch changes nothing about its own pull request. The test command, the lenses, the sensitive paths and the policy all come from there.

- The base branch has no project file: the checkout's copy is used, and that is a doubt.
- The checkout's project file differs from the base branch: that is a doubt too, because it is one of the gate files below.
- `land.py summary` and `promote` merge nothing and read the checkout's copy.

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
| A lens failed, or a finding is open | no verdict is a fail; no finding of medium severity or higher | none |
| Size | additions plus deletions are at most 400 | `profile.merge.max_diff_lines=600` |
| Sensitive paths | none touched (list below) | `profile.merge.sensitive_paths=["vault/**"]` adds to the list; nothing removes from it |
| Confidence | at least two lenses passed with high confidence | `profile.merge.min_high_confidence` |
| Taste | on a UI pull request (`profile.merge.ui_paths`), the taste lens is required | `profile.merge.ui_paths` |
| Base | the base is the integration branch | `profile.merge.integration_branch`, `profile.merge.auto_to_default` |
| Gate files | `scripts/studio`, `.claude/hooks/studio`, `.claude/settings.json` and `.product-studio/project.json` in this checkout match the base branch | none |
| Policy source | the base branch has a project file to read the policy from | none |
| File list | every changed file is known (see below) | none |

`auto_on_approve` skips size, paths, confidence and base. It still checks the lenses, the findings, and the four rows that guard the decision itself: no lens required, gate files, policy source and file list. The two gated policies check everything.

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

`trunk_gate` decides a pull request exactly as `stack_on_doubt` does. In trunk mode only a sensitive change opens one, so it is stacked for a person.

"A person approved" means `land.py approved <pr>` run after the person said so in the conversation, or the label `human-approved` on the stacked commit.

The label is bound to a commit. When `land.py` stacks a pull request it records the head commit in `<git dir>/studio/stacked/<pr>.json`, next to the verdicts. The label counts only when that record equals the current head. A label on any other commit, or on a pull request that was never stacked here, is a hold: the pull request changed after it was stacked, so a person must look again, then run `scripts/studio/land.py approved <pr>`. A stale label never leads to a new stack, so the record is not refreshed behind the person's back. `land.py approved` is bound to the head by `--match-head-commit`.

## Trunk mode

`event` and `prototype` set `profile.integration.mode` to `trunk` and `profile.review.timing` to `checkpoint`. A project file without these fields (written by version 2) is read as `pr` by `land.py` until `studio.py` compiles it again.

- `land.py commit -m "<message>" -- <paths>` works only in trunk mode and only on the integration branch. It refuses a sensitive path and says to open a pull request. Otherwise it runs the free gate (the formatter on each file, the secret patterns of `guard_secrets`, `build_cmd`, `test_cmd`, then `smoke_cmd`), commits exactly the pathspec, and pushes. A failed push undoes the commit and keeps the changes.
- `land.py checkpoint` reviews the range since the last `checkpoint-N` tag (the default branch before the first). Until every required lens has a verdict on the head commit, it prints the range and the lenses, and exits 12. Then it records each finding as a fix slice in `.product-studio/fix-slices.jsonl`, runs `smoke_cmd`, tags `checkpoint-N+1`, and prints the report: at most 3 questions, the rest left to `land.py summary`. It never moves the default branch. The first question is "Promote checkpoint-N to <default>?", recommended when the smoke test passed and no finding is high or critical, and otherwise not, naming the finding. A failing smoke test leaves the commit untagged.
- In trunk mode `land.py promote` is the person's act: it fast-forwards the default branch to the last checkpoint tag, never back and never by force. It is an ask rule, so its prompt is the approval, as with `land.py approved`. The default branch moves only with the builder in every state.
- The git guard blocks `git commit` on a shared branch in every mode. `land.py commit` is not a git command, so it passes, and the block names it.

## Sensitive paths

The default list covers: auth, payments and purchases, migrations and data models, CI configuration, secrets and keys, dependency manifests and lock files, infrastructure, entitlements and privacy manifests, and this loop's own files (`.claude/**`, `scripts/studio/**`, `.product-studio/project.json`, `AGENTS.md`, `CLAUDE.md`, `.mcp.json`). Print it with `studio.py show profile.merge.sensitive_paths`.

A change to a sensitive path is not forbidden. It is stacked, so a person looks at it. That is how "never edit a hook to get a merge through" is held: the edit cannot land by itself.

## Verdicts

- A verdict is stored outside the working tree, under the repository's git directory, keyed by commit: `<git dir>/studio/verdicts/<sha>/<lens>.json`. A new commit has none.
- A pass cannot carry a finding of medium severity or higher. `verdict.py` refuses it.
- Only a lens agent records a verdict. The `guard_merge` hook reads which agent is calling and blocks the rest, and it blocks any direct write to the store. Label: ci-enforced in Claude Code. On other hosts this is advisory, and a self-review must not be recorded as a lens verdict.
- Fixer rounds are counted per pull request in the same store. `verdict.py round --pr <n>` exits 1 when they are used up.

## Permissions and auto mode

| Command | Rule the install adds | Why |
|---|---|---|
| `scripts/studio/land.py auto <pr>` | allow, only when the policy is `auto_on_approve`, `auto_on_gates`, `stack_on_doubt` or `trunk_gate` | the script decides, so the session never has to ask |
| `scripts/studio/land.py approved <pr>` | ask | its prompt is the person's approval, and an ask rule prompts in auto mode too |
| `scripts/studio/land.py status`, `summary` | allow | they merge nothing |
| `scripts/studio/land.py promote` | allow in pr mode; ask in trunk mode | in pr mode it only opens a pull request; in trunk mode it moves the default branch, so its prompt is the approval |
| `scripts/studio/land.py commit:*`, `land.py checkpoint` | allow, only in trunk mode | a slice lands after the free gate; a checkpoint reviews, tags and asks, and never moves the default branch |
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

The scripts and hooks run from the checkout, which an agent can edit. `land.py` compares them with the base branch, but a tampered copy would not notice. Where that matters, run the same scripts in CI from the base branch and make that check required.

The hooks close the direct routes: `gh pr merge` in any spelling, writes through `gh api`, a push that moves a shared branch, and forged verdicts. They cannot close every route. An agent with a shell can run a program that talks to GitHub itself. Where that matters, protect the shared branches on GitHub (require a pull request and a required check), so the server refuses what the hook cannot see.

The hooks do not read:

- a command built by the shell: a subcommand, a refspec, a remote or a program name that comes from a variable or a command substitution (`gh pr $M 5`, `git push origin HEAD:$B`)
- an alias: `gh alias set p pr` then `gh p merge 5`, or `git -c alias.x='!...' x`, or `env -S '...'`
- plumbing that pushes without `git push`, such as `git send-pack`
- a path to the verdict store written in another case or with doubled slashes
- a script or a program that talks to GitHub itself

These are routes an agent has to build on purpose. The hooks stop the direct ones, the block is logged, and protection on GitHub is what stops the rest.

## Changing the policy

The change is a pull request the builder approves, because the policy is read from the base branch. `python3 scripts/studio/studio.py set profile.merge_policy=<policy>`, then run the scaffold again so the allow rule follows, and record the reason with `studio.py decide`. A state change sets the policy that state defaults to.
