# Host capabilities

On a host that is not Claude Code, name the skill: "Use ideation-lab to find an idea for this hackathon."

The Markdown in this bundle is portable. The mechanisms that enforce it are not. This file says what each rule costs on each host, so a rule that nothing checks is never described as if it blocks.

- **enforced**: a bundled or generated Python script exits non-zero. Works wherever `python3` runs.
- **ci-enforced**: a Claude Code hook, a permission rule or a CI workflow fails. Needs that mechanism.
- **advisory**: prose. The agent may follow it. Nothing checks.

Verified against Claude Code 2.1.332. Hooks, agent teams, dynamic workflows and plugin packaging are Claude Code only.

| Rule or mechanism | Claude Code | Codex, OpenCode, other hosts |
|---|---|---|
| The project file is written by one script, with valid values only | enforced | enforced |
| The state compiles to a profile; the plan to a budget | enforced | enforced |
| Decisions are appended once and superseded, never edited | enforced by `studio.py decide` | enforced |
| Agent definitions in this bundle carry `model` and `effort`, no `temperature` | enforced by `scripts/validate_bundle.py` | enforced |
| The merge decision (every condition of the policy) | enforced by `merge_policy.py`; the policy, the test command and the scripts that decide are read from the base branch | enforced, if the agent runs `land.py` |
| Only a review lens records a verdict; nothing writes the verdict store | ci-enforced: `guard_merge` hook | advisory |
| The integration branch is promoted to the default branch only with a person's approval: the promotion pull request (`pr` mode), or `land.py promote` to the last checkpoint tag behind an ask rule (trunk mode) | enforced by `merge_policy.py` and `land.py`; the ask rule is ci-enforced | enforced, if the agent runs `land.py` |
| The first lines of a session: state, phase, what is due | ci-enforced: the plugin's session hook | advisory: the agent runs `studio.py show` |
| A generator's brief holds no other list; the critic adds no idea; a lock has no empty field | enforced by `ideation.py` | enforced |
| `land.py` is the only way to merge | ci-enforced against the direct routes: `guard_merge` hook and deny rules | advisory |
| A person's approval is a prompt the agent cannot skip | ci-enforced: an ask rule on `land.py approved`, which prompts in auto mode too | advisory |
| No work on a shared branch, no destructive git | ci-enforced against the direct routes: `guard_git` hook | advisory |
| After a model change, one brief lists each mechanism, its last failure and the ones to propose for removal (`studio.py audit-instructions`; production) | ci-enforced: the `PostModelSwitch` hook runs it | advisory: the lead runs it when the run trace shows a new model id |
| No secret written to a tracked file | ci-enforced: `guard_secrets` hook | advisory |
| No agent reads or writes a secret file | ci-enforced: `Read(...)` and `Edit(...)` deny rules, and `guard_secrets` on Bash; a command that hides the path gets past the hook | advisory |
| The Bash sandbox and its network allowlist | ci-enforced by the host's sandbox; macOS has it built in, Linux needs bubblewrap and socat | advisory: nothing confines a command |
| Tests pass before a turn ends | ci-enforced: `verify_on_stop` hook | advisory |
| Format after an edit | ci-enforced: `format` hook | advisory |
| The project's search tool is used when it is present | ci-enforced: `guard_search` hook | advisory |
| A task cites a behavior, a demo step or a contract, and an owned path | ci-enforced: `task_admission` hook (agent teams) | advisory |
| A lane's tests pass before its task is done | ci-enforced: `task_done` hook (agent teams) | advisory |
| A teammate commits and writes a handoff note before going idle | ci-enforced: `teammate_idle` hook (agent teams) | advisory |
| No two lanes own the same files | enforced by `team_check.py` | enforced |
| Blocks are logged for the friction report | ci-enforced: `friction_log` hook | advisory |
| The budget guard | advisory; ci-enforced with the status line module | advisory |
| Idea generators run in contexts that never saw each other | advisory; supported by separate subagent contexts | advisory, weaker without fresh-context subagents |
| The pinned block is read every session | read by the host at session start | read by Codex and OpenCode from `AGENTS.md` |
| Model tier and effort chosen per spawn | advisory | advisory |
| Never install without asking | advisory | advisory |
| Lint, hazard bans and the debt ratchet (production state) | ci-enforced when CI runs `scripts/check.sh`; Swift only so far | the same |

## What changes on a host without hooks

The scripts still decide and still refuse, from the base branch's copy. A session that rewrites the scripts on the base branch itself, or runs `gh pr merge` by hand, is stopped only by the merge guard hook, which exists on Claude Code only. Nothing stops a commit on the default branch or a secret in a file either. On such a host, say so once at setup, run `land.py` by hand for every merge, and move what matters into CI.

## What changes without fresh-context subagents

Ideation's blind generators and the review lenses depend on a context that has not seen the other work. Without one, run them one after the other, say in the artifact that independence was not guaranteed, and treat a review as a self-review: it does not count as a lens verdict.

## What is enforced, and where

Every rule in this bundle is labelled `enforced` (a script exits non-zero), `ci-enforced` (a Claude Code hook or a workflow fails) or `advisory` (prose). Hooks, agent teams, dynamic workflows and plugin packaging exist only in Claude Code. On Codex, OpenCode and other hosts the scripts still run and the rest is advisory.
