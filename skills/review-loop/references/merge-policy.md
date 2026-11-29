# Merge policy

What the merge decision checks, how to tune it, and how it sits next to Claude Code's permissions and auto mode.

## Two scripts

- `scripts/studio/merge_policy.py` decides. It is a pure function of facts and the profile, with one test per rule, and it never talks to GitHub.
- `scripts/studio/land.py` gathers the facts, asks the policy, and acts: merge, stack, hold or wait.

Replay a decision from files: `python3 scripts/studio/merge_policy.py facts.json profile.json`. See a live one without changing anything: `scripts/studio/land.py status <pr>`.

## The floor and the doubts

A reason is one of two kinds.

| Kind | Reasons | Who can waive it |
|---|---|---|
| Floor | the pull request is a draft; a check is failing; there is no CI and the tests did not pass on this exact commit | nobody |
| Doubt | everything in the table below | a person |

| Doubt | Rule | Tune with `studio.py set` |
|---|---|---|
| A lens is missing | every required lens has a verdict on the head commit | `profile.review.lenses` |
| A lens failed, or a finding is open | no verdict is a fail; no finding of medium severity or higher | none |
| Size | additions plus deletions are at most 400 | `profile.merge.max_diff_lines=600` |
| Sensitive paths | none touched (list below) | `profile.merge.sensitive_paths=["vault/**"]` adds to the list; nothing removes from it |
| Confidence | at least two lenses passed with high confidence | `profile.merge.min_high_confidence` |
| Taste | on a UI pull request (`profile.merge.ui_paths`), the taste lens is required | `profile.merge.ui_paths` |
| Base | the base is the integration branch | `profile.merge.integration_branch`, `profile.merge.auto_to_default` |
| Gate files | `scripts/studio`, `.claude/hooks/studio` and `.claude/settings.json` in this checkout match the base branch | none |

`auto_on_approve` checks the lenses and the findings only. It skips size, paths, confidence and base. The two gated policies check everything.

## Outcomes

| Situation | `never` | `ask` | `auto_on_approve` | `auto_on_gates` | `stack_on_doubt` |
|---|---|---|---|---|---|
| Checks still running | hold | wait | wait | wait | wait |
| A floor reason | hold | hold | hold | hold | stack (a draft is held) |
| A person approved, no floor reason | hold | merge | merge | merge | merge |
| Labelled `needs-human`, not approved | hold | hold | hold | hold | hold |
| No doubt | hold | hold | merge | merge | merge |
| A doubt | hold | hold | hold | hold | stack |

"A person approved" means the label `human-approved` on the pull request, or `land.py approved <pr>` run after the person said so in the conversation.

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
| `scripts/studio/land.py auto <pr>` | allow, only when the policy is `auto_on_approve`, `auto_on_gates` or `stack_on_doubt` | the script decides, so the session never has to ask |
| `scripts/studio/land.py approved <pr>` | none, on purpose | its permission prompt is the person's approval |
| `scripts/studio/land.py status`, `summary`, `promote` | allow | they merge nothing |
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

## Changing the policy

`python3 scripts/studio/studio.py set profile.merge_policy=<policy>`, then run the scaffold again so the allow rule follows, and record the reason with `studio.py decide`. A state change sets the policy that state defaults to.
