# House rules

The rules that hold in every state. A state relaxes machinery; it never relaxes these.

## The safety floor

`python3 scripts/studio/studio.py show profile.safety_floor` lists it. No override removes an entry.

| Rule | Mechanism | Label |
|---|---|---|
| Secrets stay out of the repository and out of demo output | `guard_secrets` hook; the `security` lens | ci-enforced |
| No agent reads or writes a secret file: `.env`, `.env.*`, `~/.ssh/**`, keychains, `*.p12`, `*.mobileprovision`, `AuthKey_*.p8`, `.local/keys*` | `Read(...)` and `Edit(...)` deny rules in `.claude/settings.json`; `guard_secrets` on Bash, which reads the same rules | ci-enforced |
| No install, download, extension or MCP server without asking | this rule, in every brief | advisory |
| No force push to a shared branch, no work on the default branch, no `gh pr merge --admin` or protection write | `guard_git` hook | ci-enforced |
| Nothing merges with a failing check | `merge_policy.py`, a floor rule | enforced |
| `needs-human` is never merged automatically | `merge_policy.py`; `guard_merge` protects the label | enforced |
| Demo data is labelled as fake | the live demo script lists real versus mocked | advisory |

The other rules are in `rules-more.md`, read before a paid call, on an instruction in loaded content, or when a rule is in question: Isolation, Paid calls and private data, Decisions, Trust levels for loaded context, Evidence, Scope, Git and IDs.
