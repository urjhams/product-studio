# Skill set research, November 2026

Research behind Product Studio v2. Each claim names its source. The verbatim quotes behind a claim are in `docs/research/evidence/`, one file per question.

- Verified against Claude Code **2.1.332** (`claude --version`). Docs fetched 2026-11-29.
- Every web source was accessed on 2026-11-29.
- A tag such as `[R1a-4 #3]` means row 3 of section R1a-4 in the matching evidence file. `CC:` is a page under `https://code.claude.com/docs/en/`.
- A fact here is true for the version above. Re-verify before relying on it later: several of these features are previews.

## 0. Method and tool discovery

**Method.** 75 pages of the Claude Code docs were fetched as markdown and read locally. Public GitHub repositories were read with `gh api`, without cloning. Web research used the built-in WebSearch and WebFetch. Nine research subagents (Sonnet, low to medium effort, one at high) extracted claims with verbatim quotes into the evidence files. The facts v2 depends on most were then re-read by hand in the doc text: plugin skill naming, the `CLAUDE.md` and `AGENTS.md` loading rules, what a `/ship` watch blocks, what auto mode blocks by default, and the order in which permission rules and the classifier are evaluated.

**Tools found on this machine**

| Tool | State |
|---|---|
| Claude Code | 2.1.332 |
| `gh` | 2.101.0, no extensions installed, `gh skill` present (preview) |
| git, python3, node | 2.54.0, 3.12.12, 25.7.0 |
| Xcode | 27.2 (`xcodebuild`, `xcrun`), `swiftlint` present, `swiftformat` missing |
| Stacking tools | none: `gh-stack`, `git-spice`, `gt`, `stax` all missing |
| MCP servers connected | XcodeBuildMCP, Mobbin, sosumi (Apple docs), Aikido, Claude Docs |
| MCP servers not usable | Tavily (not added), Figma (not added), pen.dev (configured, fails: app binary missing) |
| Design tools in the session | Claude design canvas (Artifacts), Mobbin for references |

**One-time answers (asked once, 2026-11-29)**

- Research: built-in WebSearch and fetch now. Tavily will be added later, so the generated configuration must enforce whichever provider is recorded.
- Design: Claude design canvas, with Mobbin as the reference source.
- Plan profile: `max`.

## R1. Claude Code mechanics

### R1.1 Plugin layout and packaging

| Fact | Source |
|---|---|
| Only `plugin.json` (and `marketplace.json`) go inside `.claude-plugin/`. Components saved there do not load. | CC: plugins/create, plugins/publish `[R1a-1 #2, #3]` |
| Default component locations at the plugin root: `skills/`, `agents/`, `commands/`, `hooks/hooks.json`, `.mcp.json`, `monitors/monitors.json`, `workflows/`, `bin/`. | CC: plugins/manifest-reference `[R1a-1 #4]` |
| `name` is the only required manifest key. An `agents` key takes `.md` file paths and replaces the default `agents/` scan; a `skills` key adds directories. | `[R1a-1 #8, #11, #16]` |
| A `CLAUDE.md` at the plugin root is not loaded. Always-on text must come from a skill or a hook. | `[R1a-1 #13]` |
| One repository can be both marketplace and plugin: `marketplace.json` beside `plugin.json`, one entry with `source: "./"` and the same name. | CC: plugins/publish `[R1a-2 #5, #6]` |
| Official validation exists: `claude plugin validate <path> [--strict]`, exit 0 pass, 1 fail, 2 error. | CC: plugins/cli-reference `[R1a-2 #11]` |
| `claude --plugin-dir <dir>` loads a plugin for one session, in place, and overrides an installed plugin of the same name. | CC: plugins/create, plugins/loading `[R1a-8 #1, #13]` |
| Marketplace plugins are copied into a cache. Files outside the plugin directory are not copied, so nothing may reach outside the plugin root. | CC: plugins/loading `[R1a-8 #7]` |
| A pinned `version` keeps users on the cached copy until the string changes. | `[R1a-8 #10]` |
| Plugin skills and agents are named `<plugin>:<name>`, for example `/product-studio:ideation-lab`. | CC: plugins/create, skills `[R1a-4 #19]`, re-read by hand |
| A folder in `~/.claude/skills/` that contains `.claude-plugin/plugin.json` loads as a plugin (`<name>@skills-dir`) in every session, in place. A symlinked checkout is therefore live on whatever branch is checked out. | CC: plugins/create, plugins/loading `[R1a-8 #2]` |
| `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}` resolve in hook commands and in plugin skill bodies. `${CLAUDE_SKILL_DIR}` resolves in any skill body. None of them exist in the environment of Bash commands Claude runs. | CC: plugins/manifest-reference, skills `[R1a-3]` |
| A plugin cannot ship default permissions. | not documented `[R1a-7, not verified]` |

### R1.2 Skill frontmatter

| Fact | Source |
|---|---|
| All fields are optional and unknown fields are ignored without an error. | CC: skills `[R1a-4 #1]` |
| `description` plus `when_to_use` is truncated at 1,536 characters in the listing; put the use case first. | `[R1a-4 #3]` |
| The listing budget is 1% of the context window. On overflow, descriptions of the least-used skills are dropped first. | `[R1a-4 #17]` |
| Keep `SKILL.md` under 500 lines. | `[R1a-4 #16]` |
| Documented fields include `name`, `description`, `when_to_use`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `model`, `effort`, `context: fork`, `agent`, `hooks`, `paths`, `arguments`, `argument-hint`. | `[R1a-4 #5-#8]` |
| Command injection has two forms: inline `` !`cmd` `` and a fenced `!` block. A failing command aborts the whole skill. | `[R1a-4 #12, #13]` |
| claude.ai and API uploads accept only six fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`). Any other field is a hard error there. | `[R1a-4 #20]` |

### R1.3 Subagent frontmatter

| Fact | Source |
|---|---|
| Fields: `name`, `description`, `tools`, `disallowedTools`, `model`, `effort`, `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `isolation`, `color`, `initialPrompt`. | CC: sub-agents `[R1a-5 #2]` |
| There is **no `temperature` field**, and an unknown field is ignored silently. | `[R1a-5, not verified section]` |
| `model` takes `sonnet`, `opus`, `haiku`, `fable`, a full model ID, or `inherit`. `effort` takes `low`, `medium`, `high`, `xhigh`, `max`. | `[R1a-5 #4, #5]` |
| Plugin agents ignore `permissionMode`, `hooks`, `mcpServers` and `initialPrompt`. | CC: plugins/components `[R1a-5 #13]` |
| Precedence: managed, `--agents`, `.claude/agents`, `~/.claude/agents`, plugin (lowest). | `[R1a-5 #15]` |
| A subagent can spawn subagents, three layers deep by default. A judge or reviewer should leave `Agent` out of its tools. | `[R1a-5 #18]` |
| A new agent file is normally found in the running session; the documented fallback is a restart. | CC: sub-agents line 140, read by hand |

### R1.4 Dynamic workflows and ultracode

| Fact | Source |
|---|---|
| A workflow is a script that runs many subagents in the background. It starts when you ask for one in your own words, type the keyword `ultracode`, or run a saved workflow. | CC: workflows `[R1b-1 #1, #2, #6]` |
| Ultracode is a setting, not an effort level. `/effort ultracode` leaves effort unchanged; `claude --effort ultracode` also sets `xhigh`. | CC: model-config `[R1b-1 #7, #8]` |
| The keyword works only in a prompt a person typed, never under `-p`, a scheduled task or a webhook. | `[R1b-1 #12]` |
| Limits per run: 16 concurrent agents by default, 1,000 agents in total. The size guideline (`small` under 5, `medium` under 10, `large` under 50) is advice, default `medium`, `small` on Pro. | `[R1b-1 #15-#19]` |
| Before the first run there is a confirmation prompt. In auto mode it appears once; with ultracode on it is skipped. | `[R1b-1 #24]` |
| Available on all paid plans. On Pro it is off until enabled in `/config`. | `[R1b-1 #27, #28]` |
| A run can use meaningfully more tokens than a conversation, and counts against plan limits. | `[R1b-1 #32]` |
| A plugin can ship workflows in `workflows/`. | `[R1b-1 #36]` |

### R1.5 Agent teams

| Fact | Source |
|---|---|
| Experimental, off by default. Enabled with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` in the environment or the settings `env` block. | CC: agent-teams `[R1b-2 #1, #2]` |
| While enabled, any subagent Claude names launches as a teammate. Observed in this session. | `[R1b-2 #3]` |
| `teammateMode`: `in-process` (default), `auto`, `tmux`, `iterm2`. | CC: settings-reference `[R1b-2 #5]` |
| A subagent definition can be reused as a teammate role. `tools` and `model` apply. `skills` does not apply. `effort` and `disallowedTools` apply in-process only. | `[R1b-2 #8-#14]` |
| Frontmatter `isolation` does not isolate a named teammate: it runs in the main working directory. Partition files instead. | `[R1b-2 #15, #16]` |
| Limits: one team per session, no nested teams, no teammates under `-p`, the lead is fixed, permissions come from the lead, no resume of in-process teammates. | `[R1b-2 #24-#32]` |
| `TaskCreated`, `TaskCompleted` and `TeammateIdle` block with exit code 2; stderr goes back to the model. | CC: hooks `[R1b-2 #20-#22]` |
| Cost: about 7x the tokens of a single session when teammates plan. Recommended size 3 to 5. | CC: costs, agent-teams `[R1b-2 #38, #39]` |

### R1.6 Which mechanism when

The docs give three questions: who holds the plan, do the workers need to talk, do they touch the same files `[R1b-3 #10]`.

| Use | When | Source |
|---|---|---|
| Subagents | Focused work where only the result matters. | CC: agent-teams `[R1b-3 #13, #14]` |
| Agent team | Workers must share findings and challenge each other. Interactive sessions only. | `[R1b-3 #9, #14]` |
| Dynamic workflow | A job outgrows a handful of subagents, the same step runs over many items, or findings need cross-checking. | CC: agents, workflows `[R1b-3 #6, #18]` |
| Separate sessions in worktrees | Long-lived independent lanes that edit files. | CC: agents `[R1b-3 #11, #12]` |

Sequential, gated work is better in one session or with subagents `[R1b-2 #43]`.

### R1.7 Hooks

| Fact | Source |
|---|---|
| 34 events. The ones v2 uses: `SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`, `SubagentStop`, `TaskCreated`, `TaskCompleted`, `TeammateIdle`. | CC: hooks `[R1c-1]` |
| Five handler types: `command`, `http`, `mcp_tool`, `prompt`, `agent`. | `[R1c-2 #1]` |
| Exit 0 is success, exit 2 blocks, any other code does not block. A policy hook must exit 2. | `[R1c-3 #1, #2]` |
| For `PreToolUse`, top-level `{"decision":"block"}` is deprecated (still mapped). Use exit 2 with stderr, or `hookSpecificOutput.permissionDecision: "deny"`. | `[R1c-3 #3, #4]` |
| `onFailure: "block"` makes a crash, timeout or missing script block too (2.1.295 and later). It has no effect on `Stop`, `SubagentStop`, `TaskCompleted`, `TeammateIdle`. | `[R1c-4 #11]` |
| `Stop` hooks receive `stop_hook_active`. Claude Code also ends the turn after eight blocked stops in a row. | `[R1c-5 #3, #4]` |
| `async` and `asyncRewake` exist on command hooks only. An async hook cannot block. | `[R1c-4 #9, #10]` |
| `${CLAUDE_PROJECT_DIR}` stays at the root where the session started. Inside a worktree, read `cwd` from the hook input. | CC: hooks, worktrees `[R1c-7 #2]` |
| Settings hooks reload in a running session. Hooks from settings and plugins also run inside subagents. | `[R1c-8 #2, #8]` |
| A `Bash` deny rule misses alternate spellings such as `git -C . push`. Pair a deny rule with a hook. | CC: permissions `[R1c-9 #6]` |

### R1.8 Permissions and auto mode

| Fact | Source |
|---|---|
| Rules are evaluated deny, then ask, then allow. A deny at any scope wins. | CC: permissions `[R1c-9 #2, #3]` |
| A bare `WebSearch` in `deny` removes the tool. The search backend is fixed; the documented alternative is an MCP search server. | CC: tools-reference `[R1c-9 #8, #9]` |
| `mcp__<server>` in a permission rule covers every tool of that server. In a hook matcher the same string matches nothing. | `[R1c-9 #11]`, `[R1c-4 #3]` |
| Auto mode blocks by default: force push, `git reset --hard`, and **merging a pull request no human has approved**. | CC: permission-modes, read by hand |
| An action that matches an allow rule resolves before the classifier sees it. Narrow allow rules stay in effect in auto mode. | CC: permission-modes, read by hand |
| The classifier does not read `autoMode` settings from project files. | CC: auto-mode-config line 72, read by hand |

**Consequence.** An unattended merge needs one narrow allow rule for one command. v2 makes that command a policy script, and denies every other way to merge.

### R1.9 Always-on context

| Fact | Source |
|---|---|
| `CLAUDE.md` is read at the start of every session and costs context on every request. Target under 200 lines. | CC: memory, features-overview, read by hand |
| `CLAUDE.md` is context, not enforced configuration. A rule that must hold belongs in a hook. | CC: memory lines 82 and 598 |
| A skill body loads only when the skill is used, then stays in context for the session. | CC: skills line 396 |
| Since 2.1.277 Claude Code reads `AGENTS.md` when no `CLAUDE.md` exists. A `CLAUDE.md` holding `@AGENTS.md` is still valid and is never read twice. | CC: memory lines 353-447 |
| A `SessionStart` hook that prints `AGENTS.md` adds a second copy and should be removed. | CC: memory line 439 |
| Codex reads `AGENTS.md` (32 KiB cap). OpenCode reads `AGENTS.md` and falls back to `CLAUDE.md`. | `[R1d #14, #22]` |

**Consequence.** Forcing a whole skill open in every session is not something `CLAUDE.md` can do, and it would spend tokens on every request. The better practice is a short pinned block in `AGENTS.md` for the facts every session needs, with the depth left in skills and the hard rules in hooks and permission rules.

### R1.10 Other hosts

| Fact | Source |
|---|---|
| Agent Skills spec: `name` and `description` required; `name` must match the directory; description at most 1,024 characters; paths relative to the skill root. | agentskills.io/specification `[R1d #1-#6]` |
| OpenCode treats a directory with `SKILL.md` as one skill and does not look inside it for more. Skills must be flat siblings. | opencode.ai/docs/skills `[R1d #18]` |
| OpenCode reads `~/.claude/skills` and `~/.agents/skills`. Codex reads `~/.agents/skills` and `.agents/skills`, and follows symlinks. | `[R1d #7, #8, #17]` |
| Hooks and subagents exist in Codex and OpenCode in their own formats. None of the Claude Code formats port. | `[R1d #15, #16, #23]` |

### R1.11 Budget signals

No hook receives cost, tokens or remaining quota `[R1b-6, not verified section]`. The only machine-readable signal is the status line input, which carries `rate_limits.five_hour.used_percentage` for subscribers `[R1b-6 #5, #6]`. A budget guard is therefore advisory, unless a status line script writes that number to a file and a `PreToolUse` hook on `Agent` reads it.

## R2. Review options

| Option | Available to me | Runs unattended | Merges |
|---|---|---|---|
| Managed Claude Code Review, `REVIEW.md`, `@claude review` | No: Team or Enterprise | yes | no |
| PR Steward (organisation agent), Claude Approvals | No: Team or Enterprise | yes | Approvals can approve |
| Local `/code-review` (`--comment`, `--fix`) | Yes | no, typed | no |
| `/code-review ultra` | Yes: 3 free runs, then credits | started by a person | no |
| `/ship`, `/steward` | Yes, typed by a person only, in an open terminal, up to 7 days | partly | never |
| `anthropics/claude-code-action@v1` with `CLAUDE_CODE_OAUTH_TOKEN` | Yes, needs the Claude GitHub App and a secret | yes | no, cannot approve |
| Cloud auto-fix (`/autofix-pr`) | Yes, needs the Claude GitHub App on the repository | yes | not documented |
| Routines with a GitHub trigger | Yes (preview), `pull_request` events, not comments | yes | not documented |

Source: `[R2.8]` and the sections it summarises. Action gotchas: `id-token: write` is required with the default app auth; fork and bot pull requests are skipped by default and the step still succeeds, so the workflow must not be a merge gate; commits made with the default `GITHUB_TOKEN` do not trigger CI `[R2.3 #7, #17, #18]`.

**Decision.** Default: the bundle's own review lenses, run as local subagents on the pull request head. No account, app or secret is needed, and the plan profile controls how many run. Fallbacks, each opt-in: the GitHub Action for an online lane, cloud auto-fix or a local `gh pr view --comments` loop to pick up my comments. `/ship` and `/steward` stay tools I type myself: a skill cannot start them.

## R3. Stacking and merging

| Fact | Source |
|---|---|
| Native stacked pull requests are generally available since 2026-10-06 (preview 2026-07-30). | github.blog changelog `[R3 #1, #2]` |
| `github/gh-stack` (MIT, v0.3.0) is the extension; its agent skill installs with `gh skill install github/gh-stack`. Neither is installed here. | `[R3 #10-#13]` |
| `gh pr merge` cannot merge a native stack; `gh stack merge` does. | `[R3 #14]` |
| Merge queue is for organisation repositories only. | `[R3 #18]` |
| With plain chained branches, deleting a merged head branch retargets the next pull request to the merged base. Deleting it before the merge closes that pull request. | docs.github.com `[R3 #24, #25]` |
| `gh pr merge --auto` needs the repository setting `Allow auto-merge` and a required check. This repository has the setting off and no protection. | `[R3 #27]`, `gh api` |
| Rulesets and branch protection are free on public repositories. Private ones need Pro. | `[R3 #30, #31]` |
| Alternatives: git-spice (GPL-3.0, Homebrew), stax (MIT), Graphite (account, paid for organisations). | `[R3 #21-#23]` |

**Decision.** Default when the extension is present: native stacks through `gh stack`. Fallback that needs no install, and the default until I approve one: chained branches, each pull request based on the one below, landed bottom-up. With merge commits the next layer needs no rebase; after a squash it needs `git rebase --onto` (general git behaviour, not from a quoted source).

## R4. Prior art

All nine named plugins exist in `anthropics/claude-plugins-official` (Apache-2.0): pr-review-toolkit, feature-dev, hookify, code-review, plugin-dev, skill-creator, commit-commands, security-guidance, frontend-design. `claude-security` is proprietary. `anthropics/claude-code` no longer holds them `[R4 #1, #2, #68-#70]`.

Ideas reused, no files copied:

- Parallel finders, then a filter that is code, not prose (code-review, claude-security) `[R4 ideas A]`.
- One canonical severity and one confidence field, with a mapping per lens. The official plugins mix three scales `[R4 implications]`.
- A gate fails closed and says so. hookify exits 0 on its own errors `[R4 implications]`.
- Trigger evals: about 10 prompts that should trigger and 10 near misses that should not, written the way a person types (skill-creator) `[R4 #57, #58]`. `claude plugin eval` can grade triggering with a `tool_used: Skill` grader `[R1a-6 #6, #7]`.
- Descriptions carry what and when, use case first. Claude under-triggers, so the wording should lean forward `[R4 #78-#80]`.

## R5. Ideation, demos and visual leverage

### What judges reward

| Finding | Source |
|---|---|
| Rubrics differ per event. The common core is technical execution, creativity, usefulness. Many add design, demo clarity, and track or sponsor fit. | MLH, Devpost, TreeHacks, HackMIT, Cal Hacks, NASA Space Apps `[R5a-1 #1-#15]` |
| MLH discourages pitches and presentations, does not score pitch or idea quality, and says a team only hurts itself by not showing a demo. | MLH standard rules `[R5a-1 #2, #3]` |
| MLH: a video 'should be a demo of their hack, not a presentation'; about 4 minutes per project. | MLH organiser guide `[R5a-1 #5]` |
| Sponsor tracks weight 'works as intended' and use of the sponsor technology explicitly. | Cal Hacks 12.0, WebMCP challenge `[R5a-1 #9, #13]` |
| No study shows the first 10 to 30 seconds decide a score. It is organiser advice. | `[R5a-2, not verified]` |

### Structured creativity

| Finding | Source |
|---|---|
| People who generate alone, then evaluate together, produce more and better ideas and judge them better. Building on others' ideas was counterproductive. | Girotra, Terwiesch, Ulrich 2010, doi:10.1287/mnsc.1090.1144 `[R5a-4 #7]` |
| Groups that brainstorm together produce fewer and worse ideas than the same people working alone. | Mullen, Johnson, Salas 1991, doi:10.1207/s15324834basp1201_1 `[R5a-4 #2]` |
| Exchanging ideas reduced the number of idea domains explored, not the count. | Kohn, Smith 2011, doi:10.1002/acp.1699 `[R5a-4 #6]` |
| People select ideas no better than chance. | Rietzschel, Nijstad, Stroebe 2006, doi:10.1016/j.jesp.2005.04.005 `[R5a-4 #3]` |
| Far-field analogies raise novelty; examples also risk fixation. | Chan et al. 2011, doi:10.1115/1.4004396; Dahl, Moreau 2002 `[R5a-4 #11, #12]` |
| One or two constraints help; many hurt. | Medeiros et al. 2014, doi:10.1037/a0036210 (abstract excerpt only) `[R5a-4 #13]` |
| Idea pools from one language model are less diverse than human pools; chain-of-thought prompting closes much of the gap. | Meincke, Mollick, Terwiesch 2024, arXiv:2402.01727 `[R5a-5 #1]` |
| Language models fixate on their own earlier output. Personas plus chain-of-thought gave the highest diversity. | Deng, Brucks, Toubia 2026, arXiv:2602.20408 (preprint) `[R5a-5 #6]` |
| More agents give diminishing returns, and dense communication speeds up premature convergence. | Chen et al. 2026, arXiv:2604.18005 (preprint) `[R5a-5 #8]` |
| Unproven: SCAMPER, reverse brainstorming, deferment of judgment as rules in themselves. | `[R5a-4, not verified]` |

**What this means for the design.** Blind generators in fresh contexts, each with a different lens, one far-field domain and one or two constraints. Few ideas per call. A small number of generators. A separate critic with explicit gates, because selection is the weak step. Diversity is counted in domains, not ideas. The evidence is partial and partly preprints: the design is supported, not proven.

### Library bank and design tools

The verified tables are in `evidence/R5b-library-bank-design-tools.md` and are carried into the ideation skill's library bank. Points that change a choice:

- SceneKit is deprecated; 3D goes to RealityKit `[R5b evidence #1]`.
- The built-in SwiftUI motion APIs cost nothing to set up and work offline, with OS floors: `PhaseAnimator` iOS 17, zoom transition and `MeshGradient` iOS 18, `Chart3D` iOS 26.
- MapKit offline tiles for third-party apps could not be verified. Treat MapKit as needing a network.
- Mapbox GL JS needs a token and an account. MapLibre (BSD-3-Clause) is the open choice.
- GSAP and Remotion have custom licences. Motion (MIT) is the default for web animation.
- On-device models (MLX Swift, WhisperKit, now `argmax-oss-swift`) work offline only after a first download.
- Design tools an agent can drive with no account: XcodeBuildMCP screenshots, Playwright MCP, Chrome DevTools MCP. Figma, Mobbin, v0, Canva and Stitch need accounts; Mobbin needs a paid plan.

## R6. Evidence from Hold On

Source: the public repository `urjhams/Hold-On` (114 commits, 11 pull requests, `STATE.md`, `docs/DEMO_RUNBOOK.md`), read on 2026-11-29. Times are local. Event: Big Berlin Hack, 28 to 29 November 2026, solo, about 25 hours from first commit to the Sunday 14:00 deadline. Track: Going Offline. Judging: technical execution 40%, usefulness 30%, creativity 30%. At least 4 partner technologies and a 2-minute video were required.

| When | What happened | Kind |
|---|---|---|
| Sat 12:53 | First commit. | start |
| Sat 13:25-13:55 | A helper wrote state updates into an ignored folder; the state file was rewritten in full. | rework |
| Sat 13:17-13:24 | Smoke training run; its gate failed three checks; the second smoke run was skipped by decision. | decision |
| Sat 14:02-14:42 | On-device classification, then the background trigger works on the phone. The gate closed on a screenshot from me. | needed me |
| Sat 14:17-15:45 | Two cloud baselines and reports. | evaluation |
| Sat 15:01 | README skeleton written at the event. | re-invented structure |
| Sat 15:08 | Review by two adversarial lenses: 16 findings, all fixed, no human involved. | worked |
| Sat 16:12 | Trained model in the app; demo scenarios 1 to 4 pass on the phone. | milestone |
| Sat 16:22-16:25 | iOS passes 'No Name' for unknown senders; three fix commits. | platform surprise |
| Sat 16:49 | A three times larger challenger model trained and replayed; decision to keep the small one. | evaluation |
| Sat 17:02-18:30 | Data version 2: generation, cleanup, training, replay. Judged by a rule fixed in advance: keep version 1. | evaluation, result discarded |
| Sat 18:55 | The build spec is revised again mid-event (version 9.2). | decision churn |
| Sat 19:05 | First demo runbook. | demo starts at hour 6 |
| Sat 19:24 | First design commit. | design starts at hour 6.5 |
| Sat 19:52-23:30 | Design pull request 2 open for 3 h 38 min before merge. | waiting on me |
| Sat 20:05 | First real end-to-end run of the main scenario fails: iOS renames the stranger after one message. | platform surprise |
| Sat 20:45-23:31 | No commits for 2 h 46 min. The plan had the core gate waiting for me to run it on the phone after a break. | waiting on me |
| Sat 23:30 | Freeze moved to 01:30. It had been 22:00, then 23:00. | decision churn |
| Sat 23:41 | Core gate passes, 3 h 36 min after it first failed. | milestone |
| Sat 23:56-00:15 | New scope right after the gate: group chats. | scope growth |
| Sun 00:27-01:34 | Design round 2 as option canvases: four onboarding options, four home options. | options instead of a decision |
| Sun 01:46-09:38 | Design pull request 3 open for 7 h 52 min, overnight. | waiting on me |
| Sun 09:34 | A new feature, 4.5 hours before the deadline. | scope growth |
| Sun 10:13-11:59 | Seven security pull requests for a side challenge in 1 h 46 min. Six merged within seconds of opening. | side challenge |
| Sun 14:00 | Deadline. | end |

What the repository shows, against the lessons in the build prompt:

- **Value was a non-event.** Every demo scenario ends in a notification or in nothing at all (`docs/DEMO_RUNBOOK.md`). No screen shows the value in ten seconds.
- **Design and demo started at hour 6.** The first six hours went to data, training and evaluation.
- **Evaluation took more than its share.** Two baselines, a challenger model and a second data version, with the last two discarded.
- **Waiting on me:** two pull requests stayed open for 11 h 30 min in total (3 h 38 min and 7 h 52 min), and one device test left a 2 h 46 min gap.
- **The freeze moved twice and scope grew after each gate.**
- **Six pull requests merged within seconds of opening.** A pull request nobody reviews is ceremony. In v2 a policy script decides what may merge without me, and stacks the rest.
- **What worked:** rules fixed before the result was known turned two results into decisions without debate. A two-lens agent review found 16 real problems with no human in the loop.

Not visible in the repository, reported by me: the overnight size sweeps, the side challenge being dropped later, and a wildcard track added after the event PDF was read.

## Decisions this research forces

| # | Decision | Because |
|---|---|---|
| 1 | Skills are flat siblings under `skills/`; nothing nests. | OpenCode ignores a skill inside a skill (R1.10). |
| 2 | A skill reaches shared files through its sibling `../product-studio/`, never above `skills/`. | Marketplace installs copy only the plugin; per-skill installs keep siblings side by side (R1.1, R1.10). |
| 3 | The plugin is named `product-studio`, so every phase is `/product-studio:<skill>`. | Plugin skills take the plugin name as prefix (R1.1). |
| 4 | Always-on is a pinned block in `AGENTS.md`, offered once on first use. No runtime toggle. | `CLAUDE.md` is context and costs tokens on every request; rules that must hold go in hooks (R1.9). |
| 5 | One script is the only way to merge. It is the one allow rule; `gh pr merge` is denied and hook-blocked. | Auto mode blocks unapproved merges, and allow rules resolve first (R1.8). |
| 6 | Review default is local lens subagents. | Managed review, PR Steward and Approvals need Team or Enterprise (R2). |
| 7 | Stacks default to chained branches until an extension install is approved. | `gh-stack` is not installed; installs need my OK (R3). |
| 8 | The research provider is enforced by a deny rule on `WebSearch`. | A bare deny removes the tool (R1.8). |
| 9 | Every agent definition carries an explicit `model` and `effort`. No `temperature` anywhere. | No such field exists and unknown fields are silent (R1.3). |
| 10 | The budget guard is advisory by default, enforced only with the optional status line module. | No hook can read usage (R1.11). |
| 11 | Ideation uses blind generators with different lenses and a separate critic with fixed gates. | R5. |
| 12 | Trigger tests run through `claude plugin eval`. | It grades skill triggering directly (R4). |

## Capability matrix

| Feature | Available to me | How verified |
|---|---|---|
| Plugin and marketplace packaging, `claude plugin validate` | yes | docs; run in the packaging layer |
| `claude plugin eval` | yes, may be gated as early access | docs; run in the evals layer |
| Skills, plugin agents, project agents | yes | docs; used |
| Subagents with `model`, `effort`, `isolation: worktree` | yes | docs; used in this session |
| Dynamic workflows, ultracode | yes, on by default on Max | docs; the Workflow tool is present |
| Agent teams | yes, experimental flag | docs; named subagents ran as teammates here |
| Hooks, including the task and teammate events | yes | docs |
| Auto mode | yes | docs |
| Reading usage from a hook | no | docs: status line input only |
| Managed Code Review, `REVIEW.md` | no, Team or Enterprise | docs: feature-availability |
| PR Steward (organisation), Claude Approvals | no, Team or Enterprise | docs |
| `/code-review` local | yes | docs; skill list |
| `/code-review ultra` | plan-gated: 3 free runs, then credits | docs |
| `/ship`, `/steward` | yes, typed by me only | docs; skill list |
| `claude-code-action@v1` | yes, after installing the Claude GitHub App and a secret | docs; not installed |
| Cloud auto-fix, routines | yes, need the Claude GitHub App | docs; not set up |
| GitHub native stacked pull requests | yes, generally available | changelog; extension not installed |
| Merge queue | no, organisation repositories only | GitHub docs |
| `gh pr merge --auto` | not now: repository setting off, no required check | `gh api` |
| Rulesets, branch protection | yes on public repositories, none set | GitHub docs; `gh api` |
| Tavily MCP | not connected, planned | `claude mcp list` |
| Figma MCP | not connected | `claude mcp list` |
| pen.dev MCP | configured, failing | `claude mcp list` |
| Mobbin, XcodeBuildMCP, sosumi | yes | `claude mcp list` |
| Claude design canvas (Artifacts) | yes | tool present in the session |
