# Factory

How the delivery loop runs without waiting for a person. A run is one execution on a disposable runner. It ends; it never waits. The builder's later change to the ticket tracker or the git host starts a new run. Start slow: one automated trigger at a time, throttled, opened further only as the brakes earn trust.

A task with an empty answer is not wired. `python3 scripts/studio/team_check.py` fails it.

## Tasks

| Task | Trigger | Reads and writes | Triggers next | Builder re-enters | Stops two runs doing the same work |
|---|---|---|---|---|---|
| implement | an issue labelled `ready-for-agent` | reads the issue, BEHAVIORS.md and CONTRACTS.md; writes a branch and a pull request | review | a comment on the pull request, read by `land.py inbox` | one branch per slice id; a lane runs one slice at a time |
| review | a new pull request or head commit | reads the diff and the intent files; writes lens verdicts | triage of each finding | a comment on the pull request | one verdict file per head commit |
| triage | a new issue, or a finding to sort | reads the issue; writes one state label | implement, or a brief for the builder | a comment on the issue | the label is the lock: one state at a time |
| retro | a clock: the end of each checkpoint | reads the run trace and the checkpoint report; writes retro notes | lesson | the retro issue | one retro per checkpoint tag |
| lesson | a retro note the builder accepted | reads the retro note; writes one rule or memory entry in a pull request | review | a comment on that pull request | one lesson per retro note id |

## Ticket states

Five labels. `python3 scripts/studio/land.py labels` prints the commands to create them; `--apply` runs them.

| Label | Meaning |
|---|---|
| `needs-triage` | new, nobody has sorted it |
| `needs-info` | the agent asked the reporter a question |
| `ready-for-agent` | specified well enough for a run to take it |
| `ready-for-human` | waiting on the builder. It always carries a brief: the decision, the recommendation and reason, the proof, and what each answer does. `land.py ready-for-human <n>` refuses to set it without one |
| `wontfix` | closed on purpose, with the reason written |

Big unclear work is planned first as a decision map. See `references/decision-map.md` in team-forge.

## Where runs execute

Verify every row for the installed version before relying on it.

| Work | Runner | Why |
|---|---|---|
| research, docs, ideation, planning, review lenses on a diff | a cloud session (Claude Code on the web) or a scheduled task. Verify for the installed version. | no local toolchain needed; keeps running with the laptop closed |
| anything that needs `xcodebuild`, the simulator or signing | the builder's Mac (local or a self-hosted runner), or a macOS CI runner (Xcode Cloud or GitHub macOS runners). Verify for the installed version. | iOS builds need macOS. Cloud sessions run Linux as far as this spec knows: not verified, check before relying on it |
| UI proof of an Apple app (a web app's runs on any machine with a browser) | the Mac or macOS CI, with the simulator. Verify for the installed version. | same reason |
| large fan-out (audits, migrations, cross-checked research) | a dynamic workflow on `max`, or with approval on `pro`. Verify for the installed version. | about 15 times the tokens of a chat: only where the work is parallel |
