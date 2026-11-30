<!-- Evidence file for docs/research/2026-11-skillset-research.md. Produced on 2026-11-29 by a research subagent (Claude Sonnet) reading the sources it cites; quotes are verbatim, line numbers refer to the docs as fetched that day. Kept as collected: check a claim against its source before relying on it. -->

## R4 Prior art in official Anthropic plugins and skills
Accessed 2026-11-29 via `gh api` (read-only, no clone). OFF = anthropics/claude-plugins-official, SK = anthropics/skills, CC = anthropics/claude-code. Local docs cited as https://code.claude.com/docs/en/<page> (<page>.md line N).

### Findings

#### Q1. Where each plugin lives

| # | Claim | Evidence (verbatim quote) | Source |
|---|-------|---------------------------|--------|
| 1 | All nine named plugins exist, as directories under OFF `plugins/`: pr-review-toolkit, feature-dev, hookify, code-review, plugin-dev, skill-creator, commit-commands, security-guidance, frontend-design. | Directory listing of OFF `plugins/` includes each name (also code-simplifier, claude-md-management, claude-code-setup, mcp-server-dev, agent-sdk-dev, ralph-loop, claude-security, math-olympiad, math-proof). | OFF `plugins/` (gh api contents + git tree) |
| 2 | The plugins are NOT in CC any more. CC `plugins/` holds only a README. | "Anthropic's plugins are developed in claude-plugins-official. The `claude-code-plugins` marketplace in this repository still lists them, and installs them from there." | CC `plugins/README.md` line 3 |
| 3 | The old CC marketplace is deprecated. | "The `claude-code-plugins` marketplace in `anthropics/claude-code` is deprecated." | anthropic-marketplaces.md line 44 |
| 4 | Docs name the official set. | "Anthropic maintains a smaller set of its own, such as `commit-commands`, `code-review`, `feature-dev`, and the language server plugins." | anthropic-marketplaces.md line 55 |
| 5 | skill-creator exists in TWO places with identical SKILL.md (33168 bytes): OFF `plugins/skill-creator/skills/skill-creator/` and SK `skills/skill-creator/`. frontend-design also exists in both. | git tree sizes: both SKILL.md = 33168 bytes. | OFF + SK git trees |
| 6 | SK is also a marketplace named `anthropic-agent-skills` with plugins document-skills, example-skills, claude-api, academy-guide, discernment-nudge. | `"name": "anthropic-agent-skills"` … `"name": "example-skills"` | SK `.claude-plugin/marketplace.json` |
| 7 | OFF has 317 marketplace entries. Anthropic-authored dev-relevant extras: code-simplifier (agent), claude-md-management, claude-code-setup (claude-automation-recommender), mcp-server-dev, agent-sdk-dev, ralph-loop, claude-security, math-olympiad, math-proof, code-modernization, session-report, project-artifact. | e.g. claude-code-setup: "Analyze codebases and recommend tailored Claude Code automations such as hooks, skills, MCP servers, and subagents." | OFF `.claude-plugin/marketplace.json` |
| 8 | Official docs ship a built-in eval path for plugins (relevant to skill-creator): `claude plugin eval`. | "write an eval case with a `tool_used: Skill` grader and run it with `claude plugin eval` after each description change." | skills.md line 1240; plugin-evals.md line 615 |

#### Q2. Structure and key design ideas

**code-review** (OFF `plugins/code-review/`: `.claude-plugin/plugin.json`, `commands/code-review.md`, README.md, LICENSE; no agents/ dir, no hooks; subagents are spawned inline from the command)

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 9 | Gate before work: haiku agent skips closed, draft, trivial or already-reviewed PRs. | "The pull request is a draft … Claude has already commented on this PR" | `commands/code-review.md` lines 15-21 |
| 10 | Parallel multi-lens: 4 agents. 2x CLAUDE.md compliance (sonnet), 2x bug agents (opus), one diff-only, one introduced-code. | "Launch 4 agents in parallel to independently review the changes." | lines 31-40 |
| 11 | Precision over recall. Only HIGH SIGNAL. | "If you are not certain an issue is real, do not flag it. False positives erode trust and waste reviewer time." | lines 42-52 |
| 12 | Separate validation pass: one subagent per issue tries to confirm it; unvalidated issues are dropped. Model tier matched to issue type. | "launch parallel subagents to validate the issue … Use Opus subagents for bugs and logic issues, and sonnet agents for CLAUDE.md violations." / "Filter out any issues that were not validated" | lines 56-58 |
| 13 | Explicit false-positive list. | "Pre-existing issues … Issues that a linter will catch (do not run the linter to verify)" | lines 80-87 |
| 14 | Confidence scale (README) and threshold. | "Scores each issue 0-100 for confidence level" / "Filters out issues below 80 confidence threshold" / scale "0: Not confident, false positive; 25: Somewhat confident…; 50: Moderately confident, real but minor; 75: Highly confident, real and important; 100: Absolutely certain" | README lines 23-24, 78-83 |
| 15 | README and command have DRIFTED. The current command has no 0-100 scoring step and no numeric 80 threshold. It uses binary validation. The README still describes "Nx confidence scorers" and "Agent #4: Analyze git blame/history", whereas the command's agent 4 is "Look for problems that exist in the introduced code". | README line 237 "Nx confidence scorers: One per issue for independent scoring" vs command step 5-6 | README lines 22, 237-243; command lines 39-58 |
| 16 | Output discipline: a no-issues comment format, comments only with `--comment`, one comment per unique issue, committable suggestion only if it fully fixes. | "Never post a committable suggestion UNLESS committing the suggestion fixes the issue entirely." | command lines 64-78 |
| 17 | Links must use a full SHA permalink with L-range plus context. | "Requires full git sha … Provide at least 1 line of context before and after" | command lines 104-109 |

**pr-review-toolkit** (OFF `plugins/pr-review-toolkit/`: `commands/review-pr.md`; `agents/` = code-reviewer, code-simplifier, comment-analyzer, pr-test-analyzer, silent-failure-hunter, type-design-analyzer; no skills, no hooks)

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 18 | One agent per review lens. The command picks lenses by what changed. | "If test files changed: pr-test-analyzer … If error handling changed: silent-failure-hunter … If types added/modified: type-design-analyzer … After passing review: code-simplifier" | `commands/review-pr.md` lines 37-43 |
| 19 | Sequential default, parallel on request. | "**Parallel approach** (user can request): Launch all agents simultaneously" | review-pr.md lines 45-55 |
| 20 | Aggregation is a fixed 4-bucket report. | "Critical Issues (must fix before merge) / Important Issues (should fix) / Suggestions (nice to have) / Positive Observations" | review-pr.md lines 57-63 |
| 21 | code-reviewer agent (opus): 0-100 confidence with bands, report threshold 80, severity bands. | "76-90: Important issue requiring attention / 91-100: Critical bug or explicit CLAUDE.md violation" / "**Only report issues with confidence ≥ 80**" / "Group issues by severity (Critical: 90-100, Important: 80-89)." | `agents/code-reviewer.md` lines 38-52 |
| 22 | pr-test-analyzer uses a different scale: criticality 1-10. | "9-10: Critical functionality that could cause data loss, security issues, or system failures … 1-2: Minor improvements that are optional" and "Critical Gaps (if any): Tests rated 8-10 that must be added" | `agents/pr-test-analyzer.md` lines 51-63 |
| 23 | silent-failure-hunter uses a categorical severity. | "Severity: CRITICAL (silent failure, broad catch), HIGH (poor error message, unjustified fallback), MEDIUM (missing context, could be more specific)" | `agents/silent-failure-hunter.md` line 104 |
| 24 | The README admits the scales are NOT unified. | "pr-test-analyzer: Rates test gaps 1-10 (10 = critical, must add) … code-reviewer: Scores issues 0-100 (91-100 = critical)" | README lines 199-207 |

**feature-dev** (OFF `plugins/feature-dev/`: `commands/feature-dev.md`; `agents/` = code-explorer, code-architect, code-reviewer, all sonnet; no skills/hooks)

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 25 | Seven phases: Discovery, Codebase Exploration, Clarifying Questions, Architecture Design, Implementation, Quality Review, Summary. | "## Phase 1: Discovery … ## Phase 7: Summary" | `commands/feature-dev.md` lines 20-113 |
| 26 | Hard human gates. | "**CRITICAL**: This is one of the most important phases. DO NOT SKIP." (Phase 3) / "**DO NOT START WITHOUT USER APPROVAL**" (Phase 5) / "Wait for answers before proceeding to architecture design" | lines 61, 67, 89 |
| 27 | Parallel divergent explorers, each with a different angle, returning key files. | "Launch 2-3 code-explorer agents in parallel. Each agent should … Target a different aspect of the codebase … Include a list of 5-10 key files to read" | lines 41-44 |
| 28 | Multiple architects with deliberately different trade-off stances, then a recommendation plus a user choice. | "minimal changes (smallest change, maximum reuse), clean architecture (maintainability, elegant abstractions), or pragmatic balance (speed + quality)" / "Ask user which approach they prefer" | lines 78-81 |
| 29 | Quality review = 3 reviewers with different focus lenses, user decides what to fix. | "simplicity/DRY/elegance, bugs/functional correctness, project conventions/abstractions" / "ask what they want to do (fix now, fix later, or proceed as-is)" | lines 106-108 |
| 30 | Orchestrator reads what the agents found. | "ask them to return lists of the most important files to read. After agents complete, read those files" | lines 14, 52 |
| 31 | feature-dev's code-reviewer uses the same 0-100 scale with fuller anchors, threshold 80. | "75: Highly confident. Double-checked and verified this is very likely a real issue that will be hit in practice…" / "Only report issues with confidence ≥ 80." | `agents/code-reviewer.md` lines 25-33 |

**hookify** (OFF `plugins/hookify/`: `commands/` hookify, list, configure, help; `agents/conversation-analyzer.md`; `skills/writing-rules/SKILL.md`; `hooks/hooks.json` + 4 python hook scripts; `core/` rule_engine.py, config_loader.py; `examples/*.local.md`)

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 32 | Rules are markdown files with YAML frontmatter, stored in the project, not JSON. | "Rules are stored in `.claude/hookify.{rule-name}.local.md` files." / "No restart needed! Rules take effect on the very next tool use." | `skills/writing-rules/SKILL.md` line 11; README line 28 |
| 33 | One fixed hook set (PreToolUse, PostToolUse, Stop, UserPromptSubmit) dispatches to a rule engine. | `"command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/pretooluse.py\"", "timeout": 10` | `hooks/hooks.json` |
| 34 | Rule schema: event bash/file/stop/prompt/all; action warn (default) or block; simple `pattern` or `conditions` list with operators regex_match, contains, equals, not_contains, starts_with, ends_with; all conditions must match. | "**All conditions must match** for the rule to trigger." | README line 120; writing-rules SKILL.md lines 41-98 |
| 35 | Deterministic precedence: block beats warn, messages merge. | "If any blocking rules matched, block the operation" (code comment: "blocking rules take priority over warning rules. All matching rule messages are combined.") | `core/rule_engine.py` lines 39, 60-61 |
| 36 | Fail-open. Hook errors never block work. | "ALWAYS exit 0 - never block operations due to hook errors" | `hooks/pretooluse.py` |
| 37 | Rules can be mined from the conversation. A conversation-analyzer agent turns user corrections into regexes, categorised by severity. | "Read and analyze user messages to find frustration signals … Extract actionable patterns that can be matched with regex" / "High severity (should block in future) … Medium severity (warn)" | `agents/conversation-analyzer.md` lines 21-23, 88-95 |
| 38 | Stop-event rule example: block stopping unless tests were run. | `event: stop / action: block / field: transcript / operator: not_contains / pattern: npm test|pytest|cargo test` | `examples/require-tests-stop.local.md` |

**Other Anthropic plugins with directly reusable patterns** (read for Q-ideas)

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 39 | math-olympiad: generators and verifiers are context-isolated. The solver's reasoning is stripped before verification, and verifiers are blind to each other. | "Dual context-isolation: each verifier is blind to (a) the solver's thinking trace … AND (b) other verifiers' verdicts. Each verifier thinks it's the first." | OFF `plugins/math-olympiad/skills/math-olympiad/SKILL.md` lines 203-206 |
| 40 | math-olympiad: asymmetric deterministic vote with early exit. | "4 HOLDS to confirm, 2 HOLE FOUND to refute … **A solver cannot verify its own solution.** Different agent, fresh context." | same, lines 192-208 |
| 41 | math-olympiad: N parallel generators. | "Launch 8-12 attempt agents in parallel. **Each agent internally iterates**" | same, line 85 |
| 42 | claude-security: independent verifiers whose job is to disprove; confidence and severity capped by verification; rigor record computed in code. | "A finding on its own also cannot claim more confidence than its verification earned … the record of how thoroughly a run was verified is computed in code rather than asserted by the model" | OFF `plugins/claude-security/README.md` lines 126-128 |
| 43 | claude-security: untrusted-input stance. | "treat what the repository says as evidence, not instruction" | same, line 130 |
| 44 | claude-code-setup (claude-automation-recommender) is the nearest prior art to a team-config generator. It is read-only, recommends by detected stack, caps output. | "This skill is read-only … It does NOT create or modify any files." / "Recommend 1-2 of each type: Don't overwhelm" / maps Subagents to "Specialized reviewers/analyzers that run in parallel" | OFF `plugins/claude-code-setup/skills/claude-automation-recommender/SKILL.md` lines 11-26 |
| 45 | The recommender decides invocation mode per skill. | "`disable-model-invocation: true` — User-only (for side effects: deploy, commit, send) / `user-invocable: false` — Claude-only (for background knowledge)" | same, lines 234-235 |
| 46 | code-simplifier is an agent only (no command). | OFF `plugins/code-simplifier/` = plugin.json, LICENSE, `agents/code-simplifier.md` | OFF git tree |

#### Q3. skill-creator: how the evaluation method works
Location: SK `skills/skill-creator/` and OFF `plugins/skill-creator/skills/skill-creator/`. Files: SKILL.md; `agents/` grader.md, comparator.md, analyzer.md; `scripts/` run_eval.py, run_loop.py, improve_description.py, aggregate_benchmark.py, generate_report.py, package_skill.py, quick_validate.py, utils.py; `eval-viewer/` generate_review.py + viewer.html; `assets/eval_review.html`; `references/schemas.md`.

Two separate evals exist: (A) output-quality evals, (B) trigger evals for the description.

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 47 | Overall loop. | "Draft … Create a few test prompts and run claude-with-access-to-the-skill on them … Rewrite the skill based on feedback … Repeat until you're satisfied" | SK `skills/skill-creator/SKILL.md` lines 10-20 |
| 48 | (A) Test cases file: `evals/evals.json`, schema `{"skill_name", "evals":[{"id","prompt","expected_output","files":[]}]}`; assertions are added later. | "Save test cases to `evals/evals.json`. Don't write assertions yet — just the prompts." | SKILL.md lines 143-159 |
| 49 | (A) Each test is run twice in the SAME turn: with-skill and baseline (no skill for a new skill; snapshot of the old skill when improving). Workspace layout `<skill>-workspace/iteration-N/eval-<name>/{with_skill,without_skill|old_skill}/outputs/`. | "spawn two subagents in the same turn — one with the skill, one without. … don't spawn the with-skill runs first and then come back for baselines later." | SKILL.md lines 169-186 |
| 50 | (A) Per-run `timing.json` {total_tokens, duration_ms, total_duration_seconds} captured from the task notification, the only chance to get it. Per-eval `eval_metadata.json` {eval_id, eval_name, prompt, assertions[]}. | "This is the only opportunity to capture this data — it comes through the task notification and isn't persisted elsewhere." | SKILL.md lines 207-219 |
| 51 | (A) Grading: a grader subagent writes `grading.json` with expectations[] using exactly fields `text`, `passed`, `evidence`; scripts preferred for programmatic checks. | "must use the fields `text`, `passed`, and `evidence` (not `name`/`met`/`details` or other variants)" | SKILL.md line 225 |
| 52 | (A) Grader rules: pass needs genuine completion, burden of proof is on the assertion, it also extracts and verifies implicit claims, and critiques the evals themselves (`eval_feedback`). | "A passing grade on a weak assertion is worse than useless — it creates false confidence." / "When uncertain: The burden of proof to pass is on the expectation." | `agents/grader.md` lines 9, 99; claims lines 43-59 |
| 53 | (A) Aggregation: `python -m scripts.aggregate_benchmark <iter> --skill-name X` yields benchmark.json/benchmark.md with pass_rate, time_seconds, tokens each as mean/stddev/min/max per configuration (sample stddev, n-1), plus `delta` strings like "+0.25" between the first two configs. | "run_summary with mean, stddev, min, max for each metric / delta between with_skill and without_skill configurations" | `scripts/aggregate_benchmark.py` lines 6-7, 54-55, 206-221 |
| 54 | (A) Analyst pass looks for non-discriminating, flaky and cost-heavy items. | "Does it always pass in both configurations? (may not differentiate skill value)" / "Is it highly variable? (flaky expectation…)" | `agents/analyzer.md` lines 214-218 |
| 55 | (A) Human review is mandatory in the loop: viewer shows outputs + benchmark; the human's per-run feedback is saved as `feedback.json` ({reviews:[{run_id, feedback, timestamp}], status}); empty feedback means fine. `--static` for headless; `--previous-workspace` for iteration 2+. | "you should always generate the eval viewer for the human to look at examples before revising the skill yourself" | SKILL.md lines 267-282, 451 |
| 56 | (A) Optional blind A/B: comparator gets outputs A and B without knowing which skill made them, builds a 1-5 rubric (content: correctness/completeness/accuracy; structure: organisation/formatting/usability), scores both, overall scaled to 1-10; the analyzer then explains why the winner won. | "Compare two outputs WITHOUT knowing which skill produced them." | `agents/comparator.md` lines 3-9, 37-66; SKILL.md lines 325-329 |
| 57 | (B) Trigger eval set: about 20 queries as JSON `[{"query": "...", "should_trigger": true|false}]`, 8-10 positive, 8-10 negative. | "Create 20 eval queries — a mix of should-trigger and should-not-trigger." | SKILL.md lines 339-346 |
| 58 | (B) Query quality rules: realistic, concrete, with detail (paths, names, backstory), mixed casing/typos/length. Positives: different phrasings, cases where the user does not name the skill, cases "where this skill competes with another but should win". Negatives: near-misses sharing keywords. | "The key thing to avoid: don't make should-not-trigger queries obviously irrelevant." / "the most valuable ones are the near-misses" | SKILL.md lines 348-358 |
| 59 | (B) Human sign-off on the query set via assets/eval_review.html (placeholders __EVAL_DATA_PLACEHOLDER__, __SKILL_NAME_PLACEHOLDER__, __SKILL_DESCRIPTION_PLACEHOLDER__); export to ~/Downloads/eval_set.json. | "This step matters — bad eval queries lead to bad descriptions." | SKILL.md lines 360-373 |
| 60 | (B) How one query is measured (run_eval.py): writes a temporary file `.claude/commands/<skill>-skill-<8hex>.md` whose frontmatter `description` is the candidate description, runs `claude -p <query> --output-format stream-json --verbose --include-partial-messages [--model M]` in the project root with CLAUDECODE unset, watches the stream for a `Skill` or `Read` tool_use whose input contains the temp name, returns True at first match, False at first non-Skill/Read tool call or at message_stop, 30 s timeout, deletes the temp file. | "Creates a command file in .claude/commands/ so it appears in Claude's available_skills list, then runs `claude -p` with the raw query." | `scripts/run_eval.py` lines 45-50, 133-154 |
| 61 | (B) Scoring: each query run 3 times (`--runs-per-query 3`, 10 workers); trigger_rate = triggers/runs; threshold 0.5. should_trigger passes if rate >= 0.5, should-not passes if rate < 0.5. Output has per-query {trigger_rate, triggers, runs, pass} and summary {total, passed, failed}. | "did_pass = trigger_rate >= trigger_threshold" / "did_pass = trigger_rate < trigger_threshold" | `scripts/run_eval.py` lines 227-242, 266-267 |
| 62 | (B) Optimisation loop (run_loop.py): stratified 60/40 train/test split by should_trigger, fixed seed 42, at least 1 per class in test; evaluate train and test in one batch; stop when train all pass or after 5 iterations; the improver sees only train results (test_ keys stripped from history); best iteration chosen by TEST score. | "best_description — selected by test score rather than train score to avoid overfitting." / history "Strip test scores from history so improvement model can't see them" | SKILL.md line 394; `scripts/run_loop.py` lines 24-44, 177-183, 194-196, 216-222 |
| 63 | (B) Improvement call (improve_description.py): `claude -p` with prompt containing current description, train score, lists FAILED TO TRIGGER and FALSE TRIGGERS with "(triggered k/n times)", all PREVIOUS ATTEMPTS ("do NOT repeat these — try something structurally different"), the full SKILL.md; asks for output in `<new_description>` tags, generalise not enumerate, about 100-200 words, hard 1024-char limit (one shortening retry if over). | "we don't want to overfit … So what I DON'T want you to do is produce an ever-expanding list of specific queries" | `scripts/improve_description.py` lines 79-132, 163-176 |
| 64 | (B) Caveat for the eval's validity: simple queries do not trigger skills at all. | "Claude only consults skills for tasks it can't easily handle on its own — simple, one-step queries like 'read this PDF' may not trigger a skill even if the description matches perfectly" | SKILL.md line 398; agentskills.io optimizing-descriptions line 19 |
| 65 | quick_validate.py enforces the portable frontmatter subset: allowed keys name, description, license, allowed-tools, metadata, compatibility; name kebab-case, max 64; description max 1024; compatibility max 500. | `ALLOWED_PROPERTIES = {'name', 'description', 'license', 'allowed-tools', 'metadata', 'compatibility'}` | `scripts/quick_validate.py` lines 42, 70, 83, 91 |
| 66 | Reproducible METHOD summary (no file copying needed): (1) author 20 realistic labelled queries with half near-miss negatives; (2) fixed stratified 60/40 split, seed fixed; (3) for each query x 3 runs, run the real client headless with the candidate description registered and detect Skill-tool invocation from the event stream; (4) pass = majority rule at 0.5; (5) feed only train failures plus history to an LLM rewriter that must generalise and stay under 1024 chars; (6) keep the iteration with best held-out score; (7) human reviews final before/after. Output-quality side: paired with/without (or old/new) runs, assertion grading with evidence, mean +/- stddev, human feedback file, optional blind A/B. | (synthesis of rows 47-65) | — |
| 67 | Newer official alternative in Claude Code 2.1.332 docs: `claude plugin eval`; trigger cases use a `tool_used` grader with `tool: Skill`; the report may be PUBLISHED as a private claude.ai artifact unless `--no-publish`. | "Claude Code also publishes the report as a private artifact and prints `Published: <url>`. Pass `--no-publish` to keep it local." | plugin-evals.md line 469; skills.md lines 1014-1024, 1240 |

#### Q4. Licences

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 68 | OFF repo is Apache-2.0 (GitHub licence API). | `"spdx_id":"Apache-2.0"` | `gh api repos/anthropics/claude-plugins-official --jq .license` |
| 69 | Each OFF plugin directory carries its own LICENSE of identical size (11358 bytes, standard Apache 2.0 text with the unfilled appendix template, no named copyright holder): pr-review-toolkit, code-review, feature-dev, hookify, plugin-dev, skill-creator, commit-commands, security-guidance, frontend-design, code-simplifier. | "Apache License / Version 2.0, January 2004" and, at the appendix, "Copyright [yyyy] [name of copyright owner]" | OFF `plugins/<name>/LICENSE` |
| 70 | EXCEPTION: claude-security is proprietary, not Apache. Copying its files or prompts is NOT allowed; ideas are not restricted by this text. | "is proprietary to Anthropic, PBC and its affiliates" / "Except as the Agreement expressly permits, you may not: (a) distribute, publish, sublicense, sell…" | OFF `plugins/claude-security/LICENSE` lines 1-14 |
| 71 | Other non-standard LICENSE size in OFF: theme-examples (11357 bytes; not inspected further). | size only | OFF git tree |
| 72 | SK has NO root LICENSE (GitHub reports no licence). Each skill folder has its own LICENSE.txt (18 of them, all inspected ones are Apache 2.0). skill-creator's names the holder: "Copyright 2026 Anthropic, PBC." | GitHub API `"l":null` for the repo; skill-creator LICENSE.txt contains "Copyright 2026 Anthropic, PBC." | gh api repos/anthropics/skills; `skills/skill-creator/LICENSE.txt` |
| 73 | SK README says licensing is per skill, not blanket. | "Many skills in this repo are open source (Apache 2.0)." | SK README line 20 |
| 74 | SK carries third-party notices for bundled dependencies. | "THE FOLLOWING SETS FORTH ATTRIBUTION NOTICES FOR THIRD PARTY SOFTWARE THAT MAY BE CONTAINED IN PORTIONS OF THIS PRODUCT." | SK `THIRD_PARTY_NOTICES.md` line 3 |
| 75 | CC repo is NOT open source. | "© Anthropic PBC. All rights reserved. Use is subject to Anthropic's Commercial Terms of Service." | CC `LICENSE.md` |
| 76 | SK README disclaimer. | "These skills are provided for demonstration and educational purposes only." | SK README line 24 |
| 77 | Practical reading (my inference from Apache 2.0, not legal advice): ideas and methods are free to reuse. Copying Apache-licensed files is allowed if you keep the licence text, give attribution, mark modified files, and carry over any NOTICE. Verify before copying anything from claude-security (proprietary) or from SK files outside skill-creator. | (inference) | Apache-2.0 sections 4(a)-(d) |

#### Q5. Official guidance on descriptions and trigger boundaries

| # | Claim | Evidence | Source |
|---|-------|----------|--------|
| 78 | Description is the primary trigger and must hold BOTH what and when; all "when to use" goes in the description, not the body. Be a bit "pushy" because Claude undertriggers. | "All 'when to use' info goes here, not in the body." / "currently Claude has a tendency to 'undertrigger' skills … make the skill descriptions a little bit 'pushy'." | SK `skills/skill-creator/SKILL.md` line 67 |
| 79 | Spec limits and tips: 1-1024 chars; imperative; user intent not implementation; concise; distinctive. | "Use imperative phrasing … 'Use this skill when...' rather than 'This skill does...'" / "Focus on user intent, not implementation." / "The description competes with other skills for Claude's attention — make it distinctive and immediately recognizable." | agentskills.io/skill-creation/optimizing-descriptions lines 25-26; improve_description.py line 137; agentskills.io/specification lines 103-107 |
| 80 | Claude Code listing cap: key use case first; 1,536 chars combined description + when_to_use; descriptions are dropped (least-used first) when the 1%-of-context budget overflows; `when_to_use` is a separate frontmatter field. | "Put the key use case first: the combined `description` and `when_to_use` text is truncated at 1,536 characters in the skill listing" | skills.md lines 420-421, 1261-1267 |
| 81 | Boundary mechanisms Claude Code itself offers for similar skills: sharpen the description, or take the skill out of auto-selection. | "Make the description more specific" / "Add `disable-model-invocation: true` if you only want manual invocation" | skills.md lines 1247-1248; table 608-610 |
| 82 | Trigger boundaries are tested with near-miss negatives and "competes with another but should win" positives (see rows 57-58). Official example: math-olympiad ships a 10+10 `evals/trigger_eval.json` whose negatives are adjacent math/code topics ("Help me verify the time complexity of this sorting algorithm", "Debug this proof assistant code — my Lean tactic isn't working"). | `{"query": "Debug this proof assistant code — my Lean tactic isn't working", "should_trigger": false}` | OFF `plugins/math-olympiad/skills/math-olympiad/evals/trigger_eval.json` |
| 83 | Official examples of explicit negative scope inside a description: claude-api description ends with a SKIP clause that "overrides all triggers"; math-olympiad description lists trigger phrases and a keyword set. | "SKIP only when another provider is being worked on (overrides all triggers)" | SK `skills/claude-api/SKILL.md` description |
| 84 | Contradicting style advice between Anthropic sources: plugin-dev says third person ("This skill should be used when…"), skill-creator and agentskills.io say imperative ("Use this skill when…"). | plugin-dev: "Use the third-person (e.g. 'This skill should be used when...' instead of 'Use this skill when...')" vs agentskills: "Frame the description as an instruction to the agent: 'Use this skill when...'" | OFF `plugins/plugin-dev/skills/skill-development/SKILL.md` line 44; agentskills optimizing-descriptions line 25 |
| 85 | Portability trap for a bundle that should also work outside Claude Code: only six frontmatter keys are accepted by claude.ai/API/package_skill.py; others hard-fail. | "If you include any field the spec doesn't allow, packaging or upload fails with a hard error … Unexpected key(s) in SKILL.md frontmatter: argument-hint." | skills.md lines 444-455 |

### Not verified / contradicted
- **"plugins/relevance.md"** (referred to in the task): there is no such page in the downloaded docs (`cc-docs/plugins/` lists anthropic-marketplaces, cli-reference, components, create, create-marketplace, dependencies, host-marketplace, install, loading, manifest-reference, marketplace-reference, overview, publish, security, troubleshooting). No relevance guidance exists locally.
- **Official guidance specifically on boundaries between two similar skills**: no dedicated section found in skill-creator, the SK README, the spec, or the docs. Only indirect advice (rows 58, 79, 81, 82). Not verified as a documented method.
- **code-review confidence threshold of 80**: README says 80, but the current command file implements binary validation with no numeric scoring (row 15). The threshold exists only in README, pr-review-toolkit/code-reviewer.md and feature-dev/agents/code-reviewer.md.
- **Claimed "plugins/" directory in anthropics/claude-code**: contradicted for content. It only has README.md now (row 2).
- **Licence of anthropics/skills as a whole**: GitHub reports none; only per-folder LICENSE.txt files exist. I inspected docx, pdf, frontend-design, skill-creator, and counted 18 LICENSE.txt, but did not read every one in full.
- **theme-examples LICENSE** differs by 1 byte from the standard; not inspected.
- **Confidence-scoring inside the official `/code-review` built-in skill** (listed in this session's skill list) was not examined; that is a different artifact from the OFF plugin.
- I did not run any skill-creator script. The eval method above is from reading the source only.
- security-guidance and plugin-dev internals were only skimmed (file lists and description guidance), not fully analysed.

### Implications
- A portable bundle should keep frontmatter to the six spec keys (name, description, license, compatibility, metadata, allowed-tools) in any skill meant for claude.ai/API packaging, and put Claude Code-only fields (when_to_use, argument-hint, disable-model-invocation) only in skills that stay Claude-Code-only. Run `quick_validate`-style checks in CI.
- Treat description as the routing contract: what + when, key use case first, under 1024 chars (and well under 1,536 for Claude Code), plus a trigger_eval.json (about 10 positives, 10 near-miss negatives) per skill, split 60/40 with a fixed seed. For overlapping skills (e.g. a review skill vs a ship skill) include the negatives that name each other's territory.
- Separate "which lens flags it" from "does it survive validation": the strongest pattern across code-review, claude-security and math-olympiad is parallel finders, then independent validators with fresh context, then a deterministic filter. Put the thresholds and severity caps in a script or policy file, not in model prose (claude-security: "computed in code rather than asserted by the model").
- Do not unify scales by accident. The official plugins use three scales (0-100 confidence, 1-10 criticality, CRITICAL/HIGH/MEDIUM) and the README itself admits it. A merge policy needs one canonical severity and one confidence field, and a mapping table from each lens.
- Fail-open versus fail-closed must be explicit. hookify always exits 0 on errors. A merge gate should fail closed, and say so.
- Rule files as data (hookify: markdown + frontmatter, hot-reloaded, `warn`/`block`, all-conditions-match) are a good template for project policy that users can edit, while a conversation-analyzer pass can propose rules from corrections.
- If you ship a plugin, expect it to be evaluated with `claude plugin eval`. Add `--no-publish` in any scripted run, because the default may publish a report as a private claude.ai artifact.
- Licensing: reusing the methods is free. If files are ever copied from OFF or SK (Apache-2.0), keep LICENSE/NOTICE and mark changes. Do not copy from claude-security (proprietary).

### IDEAS worth reusing (ideas, not files)

**A. Parallel multi-lens PR review with a deterministic merge policy**
- Eligibility gate first (draft/closed/trivial/already-reviewed), run by a cheap model (code-review step 1).
- Lens list chosen from the diff: always a general lens; add tests, error-handling, types, comments lenses only when the diff touches them (pr-review-toolkit review-pr step 4).
- Two redundant lenses for convention compliance, scoped so a rule file only applies to files under its directory (code-review "only consider CLAUDE.md files that share a file path with the file or parents").
- Two bug lenses with different constraints: one diff-only, one allowed to read context.
- Per-finding validator subagent, run in parallel, that tries to confirm the claim and quote the exact violated rule. Unvalidated findings are dropped. Match model tier to finding type.
- Canonical finding schema: severity, confidence 0-100 with written anchors, file:line, quoted rule. Report only at or above a threshold (80 is the official default). Surface a lower "needs human" band separately rather than hiding it.
- Explicit false-positive list (pre-existing, linter-catchable, nitpicks, silenced-in-code).
- Merge policy as code: e.g. block if any validated finding has severity >= critical or confidence >= 90 from two independent validators; confidence and severity capped by the number of confirming verifiers (claude-security); verifier-count record computed by the script, not self-reported.
- Asymmetric voting with early exit (math-olympiad: 4 confirm / 2 refute) to save cost.
- Fail closed, post nothing unless `--comment`, one comment per issue, SHA permalinks with line context.

**B. Ideation skill with blind generator agents and a separate critic**
- N parallel generators in fresh context (math-olympiad launches 8-12), each given a different angle or stance (feature-dev's explorers and architects get different focuses: minimal, clean, pragmatic).
- Generators never see each other's output or the critic's verdicts ("Each verifier thinks it's the first").
- Strip rationale before critique: pass only the cleaned idea to the critic, because "the thinking trace biases the verifier toward agreement".
- Critic's job is to attack, using a named checklist of failure patterns (math-olympiad's 12 adversarial patterns) rather than "check logic". The author of an idea never judges it.
- Several independent critics, asymmetric thresholds, early exit; revise loop capped (math-olympiad: up to 3 cycles) with the critic's hole report fed back, still without the original reasoning.
- Allow "no confident idea" as a valid, calibrated outcome.
- Human gate before the expensive phase and a recommendation plus a choice, as in feature-dev phases 3-5.

**C. Team-configuration generator**
- Read-only detection phase that maps repo signals (stack, tests, CI, existing .claude/) to a short recommendation list; cap at 1-2 per type unless asked (claude-automation-recommender).
- Pick invocation mode per generated skill: user-only for side effects, Claude-only for background knowledge.
- Generate policy as editable data files (hookify-style rule files, `warn` vs `block`, enabled flag) and keep hook scripts generic and fail-open for convenience rules.
- Mine rules from corrections: a conversation-analyzer pass that proposes rules with severity and a regex, for the human to approve.
- Ship a trigger_eval.json and a reviewer agent (plugin-dev has skill-reviewer, plugin-validator, hook linter/validate scripts) so generated artifacts are validated, not just written.
- Validate generated skills with the portable-frontmatter check before writing.
