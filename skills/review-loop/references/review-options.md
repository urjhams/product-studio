# Review options

Which ways of reviewing a pull request exist around Claude Code, what each needs, and which one this loop uses.

Checked on 2026-11-29 against Claude Code 2.1.332 and a personal GitHub account on a Max plan. Plans and previews change: check again before relying on a row.

| Option | Needs | Runs unattended | Can it merge |
|---|---|---|---|
| This loop's lenses, run as local subagents | nothing beyond the project install | yes, inside the session | no: `land.py` decides |
| Local `/code-review` (also `--comment`, `--fix`) | a person types it | no | no |
| `/code-review ultra` | a person starts it; a few free runs, then credits | no | no |
| `/ship`, `/steward` | a person types it, in an open terminal | partly, for up to 7 days | never |
| `anthropics/claude-code-action@v1` with `CLAUDE_CODE_OAUTH_TOKEN` | the Claude GitHub App on the repository and a repository secret | yes | no, and it cannot approve |
| Cloud auto-fix of a pull request | the Claude GitHub App on the repository | yes | not documented |
| Routines with a GitHub trigger | preview; pull request events, not comments | yes | not documented |
| Managed Claude Code Review, `REVIEW.md`, `@claude review` | a Team or Enterprise plan | yes | no |
| PR Steward as an organisation agent, Claude Approvals | a Team or Enterprise plan | yes | Approvals can approve |

## The default

The lenses in this bundle, run as local subagents on the pull request head. They need no account, no app and no secret, the plan profile decides how many run at once, and their verdicts are what the merge policy reads.

## Fallbacks, each one opt-in

Ask the builder before setting any of these up. Each needs an app, a secret or a setting on their account.

| Want | Use | Watch out |
|---|---|---|
| A review that runs when no session is open | the GitHub Action | It needs `id-token: write` with the default app auth, and `pull-requests: write` to comment. It skips pull requests from forks and from bots by default and still succeeds, so never make it a required check. Commits made with the default `GITHUB_TOKEN` do not trigger CI. |
| The builder's comments picked up without a session | cloud auto-fix on the pull request | After it pushes, the lenses must run again: its commits have no verdicts. |
| The builder's comments picked up in a session | `gh pr view <n> --comments`, then fix, push, review again | This is the default path. It needs nothing. |
| A deeper one-off review | the builder types `/code-review` | A skill cannot start it, and neither can `/ship` or `/steward`. |

An outside review never replaces a lens verdict. The merge policy reads only verdicts recorded by `verdict.py` on the exact head commit.

## A workflow as a required check

With CI in place, set `profile.gates.ci_required` and let the checks be the floor: the policy reads their state from the pull request. Rulesets and branch protection are free on public repositories. On a private personal repository they need a paid GitHub plan. `gh pr merge --auto` needs the repository setting "Allow auto-merge" and a required check: this loop does not use it, because `land.py` waits and decides itself.
