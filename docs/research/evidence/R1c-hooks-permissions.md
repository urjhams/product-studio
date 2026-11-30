<!-- Evidence file for docs/research/2026-11-skillset-research.md. Produced on 2026-11-29 by a research subagent (Claude Sonnet) reading the sources it cites; quotes are verbatim, line numbers refer to the docs as fetched that day. Kept as collected: check a claim against its source before relying on it. -->

## R1c Hooks and permissions (mechanics)
Sources: local Claude Code docs, accessed 2026-11-29 (installed CC 2.1.332). Cite form: <page>.md line N.

### Findings

#### 1. Hook events (hooks.md lines 17-66 table; exit-2 table lines 1030-1073)
| # | Event | Fires / blocks? | Evidence | Source |
|---|---|---|---|---|
| 1 | SessionStart | session begins/resumes; no block | "SessionStart | No | Shows stderr to user only" | hooks.md:1048 area (table 1030-1073) |
| 2 | Setup | `--init-only`, or `--init`/`--maintenance` with -p; no | "Setup | No | Exit code and stderr are ignored" | hooks.md:~1055 |
| 3 | UserPromptSubmit | prompt submitted, before Claude; YES | "Blocks the prompt" | hooks.md:~1038 |
| 4 | UserPromptExpansion | typed command expands; YES | "Blocks the expansion" | hooks.md |
| 5 | PreSkillShellCommand | before a skill's injected shell command; YES | "Blocks the command, and the skill loads without its output" | hooks.md |
| 6 | PreToolUse | before tool executes; YES | "Blocks the tool call" | hooks.md:1034 |
| 7 | PermissionRequest | tool call needs permission decision; NO via exit 2 | "Not read as a decision. Deny through the decision object instead" | hooks.md |
| 8 | PermissionDenied | auto mode denied a call; no (retry:true only) | "Exit code and stderr are ignored because the denial already occurred" | hooks.md |
| 9 | PostToolUse | after success; no | "Shows stderr to Claude; the tool already ran" | hooks.md |
| 10 | PostToolUseFailure | after failure; no | "Shows stderr to Claude; the tool already failed" | hooks.md |
| 11 | PostToolBatch | after parallel batch; YES | "Stops the agentic loop before the next model call" | hooks.md |
| 12 | Notification, MessageDisplay | no | "Exit code and stderr are ignored"; "The original text is displayed" | hooks.md |
| 13 | SubagentStart | subagent spawned; no | "Shows stderr to user only" | hooks.md |
| 14 | SubagentStop | subagent finishes; YES | "Prevents the subagent from stopping" | hooks.md |
| 15 | TaskCreated | TaskCreate; YES | "Rolls back the task creation" | hooks.md |
| 16 | TaskCompleted | task marked complete; YES | "Prevents the task from being marked as completed" | hooks.md |
| 17 | Stop | Claude finishes responding; YES | "Prevents Claude from stopping, continues the conversation" | hooks.md |
| 18 | StopFailure | turn ends on API error; no | "Output and exit code are ignored, except terminalSequence" | hooks.md |
| 19 | TeammateIdle | agent-team teammate about to idle; YES | "Prevents the teammate from going idle, so it continues working" | hooks.md |
| 20 | InstructionsLoaded, ConfigChange | CLAUDE.md/rules loaded; settings file changed. ConfigChange YES (not policy_settings) | "Blocks the configuration change from taking effect (except policy_settings)" | hooks.md |
| 21 | CwdChanged, DirectoryAdded, FileChanged | no | "Shows stderr to user only" | hooks.md |
| 22 | WorktreeCreate / WorktreeRemove | any non-zero exit fails creation / removal | "Any non-zero exit code causes worktree creation to fail" | hooks.md |
| 23 | PreCompact (YES) / PostCompact (no) | | "Blocks compaction" | hooks.md |
| 24 | PreModelSwitch (YES) / PostModelSwitch (no) | | "Blocks the model switch and shows stderr to the user" | hooks.md |
| 25 | Elicitation / ElicitationResult | MCP input request; YES | "Declines the request, and no dialog appears" | hooks.md |
| 26 | SessionEnd | session terminates; no | "Shows stderr to user only" | hooks.md |
Total: 34 events in the table at hooks.md:17-66 (all names above). Cadence: "per session: SessionStart and SessionEnd; per turn: UserPromptSubmit, Stop, and StopFailure; on every tool call: PreToolUse and PostToolUse" (hooks.md:21-25).

#### 2. Handler types and event support
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Exactly five types: command, http, mcp_tool, prompt, agent | "There are five types" ; Common field `type`: "\"command\", \"http\", \"mcp_tool\", \"prompt\", or \"agent\"" | hooks.md:403-423 |
| 2 | command fields: command (req), args, async, asyncRewake, shell (bash/powershell), onFailure | "`args` | no | Argument list. When present, `command` is resolved as an executable and spawned directly ... no shell involved" | hooks.md:451-460 |
| 3 | http fields: url (req), headers, allowedEnvVars, onFailure | "Only variables listed in `allowedEnvVars` are resolved" | hooks.md:505-511 |
| 4 | mcp_tool fields: server (req), tool (req), input (supports ${path} substitution), onFailure (needs v2.1.328+) | "`input` | no | Arguments passed to the tool. String values support `${path}` substitution from the hook's JSON input" | hooks.md:545-551, 942 |
| 5 | prompt/agent fields: prompt (req, `$ARGUMENTS`), model | "Use `$ARGUMENTS` as a placeholder for the hook input JSON" | hooks.md:603-607 |
| 6 | Common fields: type, if, timeout, statusMessage, once. Defaults: 600 s command/http/mcp_tool; 30 prompt; 60 agent | "Defaults: 600 for command, http, and mcp_tool; 30 for prompt; 60 for agent" | hooks.md:421-429 |
| 7 | All five types: PermissionDenied, PostToolBatch, PostToolUse, PostToolUseFailure, PreToolUse, Stop, SubagentStop, TaskCompleted, TaskCreated, TeammateIdle, UserPromptExpansion, UserPromptSubmit | "Events that support all five hook types (command, http, mcp_tool, prompt, and agent)" | hooks.md:4082-4096 |
| 8 | PermissionRequest: no agent. Setup: command only. SessionStart: command + mcp_tool only. All other events (ConfigChange, Notification, SessionEnd, SubagentStart, WorktreeCreate, ...) command/http/mcp_tool but not prompt/agent | "Setup supports only command hooks. SessionStart supports only command and mcp_tool hooks" | hooks.md:4098-4122 |
| 9 | SessionStart mcp_tool hooks are skipped at launch (MCP not up) | "Claude Code skips their mcp_tool hooks without calling the tool" | hooks.md:~590 (section 'Events that fire before MCP servers are available') |
| 10 | Agent hooks are experimental; return {ok:true/false, reason} | "Agent hooks are experimental. Behavior and configuration may change in future releases." | hooks.md:4218-4222 |

#### 3. Exit codes and JSON output
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Exit 0 = success, JSON applied; exit 2 = blocking error (stderr is reason); other = non-blocking, action proceeds | "Blocking error: your hook exits 2. On events that can block, Claude Code stops the action." / "Non-blocking error: your hook exits with any other code" | hooks.md:807-813 |
| 2 | Exit 1 does NOT block | "Exit code 1 without valid JSON output is a non-blocking error ... If your hook is meant to enforce a policy, use `exit 2`." | hooks.md:902-904 |
| 3 | PreToolUse top-level decision/reason: DEPRECATED but still mapped (not ignored) | "PreToolUse previously used top-level `decision` and `reason` fields, but these are deprecated for this event. Use `hookSpecificOutput.permissionDecision` and `hookSpecificOutput.permissionDecisionReason` instead. The deprecated values \"approve\" and \"block\" map to \"allow\" and \"deny\" respectively." | hooks.md:2118 |
| 4 | Recommended PreToolUse block: exit 2 + stderr, or JSON permissionDecision "deny" on exit 0 | "A hook that blocks by exiting 2 routes the same way as \"deny\": Claude sees the stderr message as the denial reason." ; JSON example with `"permissionDecision": "deny"` | hooks.md:2098, 2102-2113 |
| 5 | permissionDecision values allow/deny/ask/defer; precedence deny > defer > ask > allow among multiple hooks | "When multiple PreToolUse hooks return different decisions, precedence is deny > defer > ask > allow." | hooks.md:2096 |
| 6 | defer only works in -p mode, single tool call | "\"defer\" ... requires non-interactive mode with the -p flag"; interactive: "it logs a warning and ignores the hook result" | hooks.md:2090, 2186-2190 |
| 7 | Hook allow does NOT beat deny/ask rules | "Deny and ask rules are still evaluated regardless of what the hook returns" | hooks.md:2090; permissions.md:659 |
| 8 | Exit 2 hook beats allow rules | "A hook that exits with code 2 stops the tool call before permission rules are evaluated, so the block applies even when an allow rule would otherwise let the call proceed." | permissions.md:~679 |
| 9 | Universal JSON fields: continue (default true), stopReason, suppressOutput (no effect), systemMessage, terminalSequence | "continue | true | If false, Claude stops processing entirely after the hook runs. It doesn't block a PreToolUse tool call, so ... also return permissionDecision: deny" | hooks.md:1106-1112 |
| 10 | Top-level decision pattern ("block" is the only value) for UserPromptSubmit, UserPromptExpansion, PostToolUse, PostToolUseFailure, PostToolBatch, Stop, SubagentStop, ConfigChange, PreCompact; TeammateIdle/TaskCompleted/TaskCreated take exit 2 or decision:block | "The only value for `decision` is \"block\". To allow the action to proceed, omit `decision`" | hooks.md:1212-1218, 1237 |
| 11 | updatedInput under hookSpecificOutput replaces the ENTIRE input; additionalContext goes next to tool result | "Replaces the entire input object, so include unchanged fields alongside modified ones." | hooks.md:2092 |
| 12 | additionalContext capped at 10,000 chars; stdout must be only one JSON object | "A hook's additionalContext, systemMessage, and initialUserMessage strings, and its plain stdout, are capped at 10,000 characters" | hooks.md:1098 |
| 13 | JSON with exit 2: still blocks | "Even a permissionDecision of \"allow\" doesn't let the action through." | hooks.md:856 |
| 14 | Timeout on PreToolUse does NOT block | "a timed-out command, http, or mcp_tool hook doesn't block the tool call, except for hooks whose failure blocks the action" | hooks.md:908 |
| 15 | PostToolUse: decision "block" only adds reason; updatedToolOutput replaces output; exit 2 shows stderr to Claude | "`updatedToolOutput` only changes what Claude sees. The tool has already run" | hooks.md:2404-2436 |

#### 4. Hook config fields
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | matcher: "*", "" or omitted = all; only letters/digits/_/-/space/,/| = exact list; any other char = unanchored JS regex | "Contains any other character | JavaScript regular expression, unanchored" | hooks.md:280-284 |
| 2 | Matcher ignored on events without matcher support | "If you add a `matcher` field to an event without matcher support, it is silently ignored." | hooks.md:341 |
| 3 | Hook MATCHER for MCP needs `.*`; bare server name matches nothing | "The `.*` is required: a matcher like `mcp__memory` or `mcp__brave-search` ... is compared as an exact string and matches no tool." | hooks.md:355 |
| 4 | Plugin-bundled MCP tools use scoped name | "mcp__plugin_<plugin-name>_<server-name>__<tool>" ... "A matcher written against the bare server key never fires" | hooks.md:~372-374 |
| 5 | `if`: one permission rule; only evaluated on PreToolUse, PostToolUse, PostToolUseFailure, PermissionRequest, PermissionDenied, PreSkillShellCommand; elsewhere hook does NOT run | "On other events, a hook with `if` set doesn't run" ; "no && , ||, or list syntax" | hooks.md:425, 431 |
| 6 | `if` is best-effort, not enforcement | "Because the `if` filter is best-effort, use the permission system rather than a hook to enforce a hard allow or deny." | hooks.md:445 |
| 7 | timeout in seconds; statusMessage = spinner text | "statusMessage | no | Custom spinner message displayed while the hook runs" | hooks.md:427-428 |
| 8 | once: ONLY in skill frontmatter | "Only honored for hooks declared in skill frontmatter; ignored in settings files and agent frontmatter" | hooks.md:429 |
| 9 | async: command hooks only; cannot block; timeout not enforced | "Async hooks can't block or control Claude's behavior: response fields like decision, permissionDecision, and continue have no effect"; "This field is only available on type: \"command\" hooks." | hooks.md:4263, 4267 |
| 10 | asyncRewake: background, wakes Claude on exit 2 | "runs in the background and wakes Claude on exit code 2. The hook's stderr, or stdout if stderr is empty, is shown to Claude as a system reminder" | hooks.md:456 |
| 11 | onFailure "continue"|"block", needs v2.1.295+; "block" makes any failure (can't start, exit not 0/2, timeout, invalid JSON) act like exit 2; no effect on Stop/SubagentStop/TaskCompleted/TeammateIdle or async | "set \"onFailure\": \"block\" on a command, http, or mcp_tool hook. Requires Claude Code v2.1.295 or later." | hooks.md:942, 982-984, 995-998 |
| 12 | Exec form (args) avoids shell quoting | "Set `args` whenever the hook references a path placeholder" | hooks.md:~462 |

#### 5. Stop / SubagentStop
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Block via exit 2 (stderr = reason) or JSON {"decision":"block","reason":"..."} | "`decision` | \"block\" prevents Claude from stopping. Omit to allow Claude to stop" ; "reason | Required when decision is block" | hooks.md:3008-3012, 3016 |
| 2 | Non-error feedback alternative | "hookSpecificOutput.additionalContext ... The conversation continues so Claude can act on it" | hooks.md:3013, 3024-3033 |
| 3 | stop_hook_active semantics | "The `stop_hook_active` field is `true` when Claude Code is already continuing as a result of a stop hook. Check this value or process the transcript to avoid blocking on a condition that will never resolve." | hooks.md:2943 |
| 4 | Built-in loop cap | "after stop hooks have continued the turn eight times in a row, Claude Code overrides the next block and ends the turn. The count ... resets each time Claude calls a tool. To raise the cap, set CLAUDE_CODE_STOP_HOOK_BLOCK_CAP" | hooks.md:2945 |
| 5 | continue:false on Stop ends turn, overriding exit 2 | "on events such as Stop and SubagentStop, the field takes precedence over exit code 2, so Claude or the subagent ends its turn" | hooks.md:850 |
| 6 | SubagentStop input has stop_hook_active, agent_id, agent_type, agent_transcript_path, last_assistant_message; block keeps subagent running with reason as next instruction | "Returning decision: block with a reason keeps the subagent running and delivers reason to the subagent as its next instruction." | hooks.md:2787-2813 |
| 7 | Missing-script guard: exit 2 with blank stdout and stderr "No such file"/"can't open" on Stop/SubagentStop/TaskCompleted/TeammateIdle is non-blocking | "Claude Code assumes a missing script, so exit 2 is a non-blocking error" | hooks.md:822 |
| 8 | Subagent-frontmatter Stop hooks become SubagentStop | "Claude Code converts a `Stop` hook here to `SubagentStop`" | hooks.md:685 |

#### 6. Hook input fields (exact names)
| # | Event | Fields | Evidence | Source |
|---|---|---|---|---|
| 1 | Common | session_id, prompt_id, transcript_path, cwd, scratchpad_dir, permission_mode, effort ({level}), hook_event_name; plus agent_id, agent_type in subagents/--agent | table of common fields | hooks.md:755-777 |
| 2 | PreToolUse | tool_name, tool_input, tool_use_id; MCP tools add mcp_server {name, source} (v2.1.274+) | "PreToolUse hooks receive `tool_name`, `tool_input`, and `tool_use_id`" | hooks.md:1884-1886 |
| 3 | PostToolUse | tool_name, tool_input, tool_response, tool_use_id, duration_ms (optional) | JSON example | hooks.md:2377-2400 |
| 4 | Stop | stop_hook_active, last_assistant_message, background_tasks[], session_crons[] | "Stop hooks receive stop_hook_active, last_assistant_message, background_tasks, and session_crons" | hooks.md:2943 |
| 5 | SubagentStop | as above plus agent_id, agent_type, agent_transcript_path | hooks.md:2789 |
| 6 | TaskCreated | task_id, task_subject, optional task_description, teammate_name, team_name (deprecated), agent_id (v2.1.290+) | hooks.md:2826, 2840-2849 |
| 7 | TaskCompleted | task_id, task_subject, optional task_description, teammate_name, team_name (deprecated), agent_id | hooks.md:2881, 2896-2905 |
| 8 | TeammateIdle | teammate_name, team_name (deprecated), agent_id (in-process teammates, v2.1.290+) | hooks.md:3069-3089 |
| 9 | SessionStart | source (startup/resume/clear/compact/fork), optional model, agent_type, session_title; on resume/fork also seconds_since_last_response, context_tokens, prompt_cache_likely_expired, estimated_cache_write_usd | hooks.md:1311-1334 |
| 10 | UserPromptSubmit | prompt; optional session_title | "UserPromptSubmit hooks receive the `prompt` field containing the submitted text" | hooks.md:1550-1552 |
Note: permission_mode "Not all events receive this field" (hooks.md:761); TaskCreated example has no permission_mode.

#### 7. Environment variables
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | CLAUDE_PROJECT_DIR, CLAUDE_PLUGIN_ROOT, CLAUDE_PLUGIN_DATA exported to command hooks (both forms) | "both export them as the environment variables CLAUDE_PROJECT_DIR, CLAUDE_PLUGIN_ROOT, and CLAUDE_PLUGIN_DATA on the spawned process" | hooks.md:493 |
| 2 | CLAUDE_PROJECT_DIR = project root where session STARTED; does NOT follow worktrees | "`${CLAUDE_PROJECT_DIR}` stays put: it still points at the project root where the session started ... `cwd` follows Claude: the cwd field ... is the worktree root after Claude enters a worktree" | hooks.md:622-623; worktrees.md:50-53 |
| 3 | Desktop-app worktree session: config read from main checkout, CLAUDE_PROJECT_DIR points there | "Claude Code reads project configuration such as settings, hooks, skills, agents ... from the main checkout's root ... `${CLAUDE_PROJECT_DIR}` points at it" | worktrees.md:277 |
| 4 | CLAUDE_PLUGIN_ROOT changes per version; CLAUDE_PLUGIN_DATA survives updates (~/.claude/plugins/data/<id>/) | "Each version has its own cache directory, so the path changes when the plugin updates. Don't write state there" | plugins/components.md:~610-611 |
| 5 | CLAUDE_ENV_FILE: only SessionStart, Setup, CwdChanged, FileChanged; append export lines | "CLAUDE_ENV_FILE is available for SessionStart, Setup, CwdChanged, and FileChanged hooks. Other hook events don't have access to this variable" | hooks.md:1445 |
| 6 | Others: CLAUDE_CODE_REMOTE ("true" in web only), CLAUDE_CODE_BRIDGE_SESSION_ID, CLAUDE_EFFORT, CLAUDE_PLUGIN_OPTION_<KEY>; no CLAUDE_MODEL | "There is no `$CLAUDE_MODEL` environment variable." | hooks.md:417, 497, 763, 779 |
| 7 | Hooks inherit parent env | "A hook process inherits the parent environment, apart from the OTEL_* exporter variables" | hooks.md:781 |

#### 8. Where hooks live; snapshot behaviour
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Locations: ~/.claude/settings.json, .claude/settings.json, .claude/settings.local.json, managed policy, plugin hooks/hooks.json, skill frontmatter, subagent frontmatter | table | hooks.md:238-248 |
| 2 | Settings/managed/plugin hooks also run inside subagents | "Hooks from settings files, managed policy settings, and plugins also run inside subagents." | hooks.md:252 |
| 3 | Entries merge across levels; same handler deduped | "Hook entries merge across settings levels rather than replacing each other" ; "If you define the same handler in more than one settings file, it runs once." | hooks.md:267, 411 |
| 4 | Plugin hooks live in hooks/hooks.json (also manifest `hooks` key); registered at plugin load, fire from then on | "Claude Code registers them when a session loads the plugin, and they fire on their events from then on." | plugins/components.md:322-356 |
| 5 | PLUGIN AGENTS CANNOT carry hooks | "Ignored fields: permissionMode, hooks, mcpServers, and initialPrompt. An agent file can't add hooks or MCP servers on its own, so add those as plugin hooks and MCP servers instead" | plugins/components.md:314 |
| 6 | Non-plugin subagent frontmatter hooks: run only while subagent is active; project-level ones need workspace-trust; user-level and --agents ones do not | "Hooks from user-level subagents in ~/.claude/agents/ and from definitions you pass with --agents run without this step." | sub-agents.md:785, 798 |
| 7 | Skill frontmatter hooks register on invocation, last for rest of session; per-source limit 1,024 hooks / 16,384 matcher chars (v2.1.304+); plugin-only lock keeps plugin skills' hooks | "these don't run before you or Claude invoke the skill" ; "A skill keeps its frontmatter hooks under that lock only if it's a plugin skill, a bundled skill, or a skill in the managed settings directory" | hooks.md:686, 713-720 |
| 8 | Settings (incl. hooks) are live-reloaded mid-session, NOT snapshotted | "Claude Code watches your settings files and reloads them when they change, so it applies most edits to the running session without a restart, including edits to permissions, hooks" | settings.md:178; hooks-guide.md:832 |
| 9 | Fallback if watcher misses | "If they haven't appeared after a few seconds, the file watcher may have missed the change: restart your session to force a reload." | hooks-guide.md:1007 |
| 10 | Workspace trust applies to hooks in project settings; managed lock | "allowManagedHooksOnly ... Your user, project, local, and plugin hooks are blocked" | hooks.md:254-256 |
| 11 | Disable: disableAllHooks; no per-hook disable | "There is no way to disable an individual hook while keeping it in the configuration." | hooks.md:739 |

#### 9. Permission rules
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Syntax: `Tool` or `Tool(specifier)` | "Permission rules follow the format `Tool` or `Tool(specifier)`." | permissions.md:93 |
| 2 | Evaluation order deny > ask > allow, first match wins, specificity irrelevant | "Rules are evaluated in order: deny, then ask, then allow. The first match in that order determines the outcome, and rule specificity doesn't change the order." | permissions.md:56 |
| 3 | Deny at any scope wins | "If a tool is denied at any level, no other level can allow it." ; "a user-level deny blocks a project-level allow" | permissions.md:~795-799 |
| 4 | `Bash(git push:*)` and `Bash(git push *)` are equivalent; `:*` only valid at END; space before * matters | "The `:*` suffix is an equivalent way to write a trailing wildcard, so `Bash(ls:*)` matches the same commands as `Bash(ls *)`." ; "The :* form is only recognized at the end of a pattern." | permissions.md:~200-204 |
| 5 | Wildcard placement warning | "Put the * after the subcommand ... Claude Code warns at startup about an allow rule with a * before the subcommand, such as Bash(git * main)" | permissions.md:~169 |
| 6 | Bash deny has holes (alternate spellings) | "A push written another way, such as `git -C . push`, isn't matched; see what a Bash rule doesn't match" | permissions.md:~186 (section 269) |
| 7 | Bare tool-name deny REMOVES the tool from Claude's context; scoped deny leaves tool, blocks matches | "A bare tool name like `Bash` removes the tool from Claude's context entirely, so Claude never sees it. ... A scoped rule like `Bash(rm *)` leaves the tool available and blocks matching calls" | permissions.md:60 |
| 8 | WebSearch: no specifier; bare entry only | "WebSearch permission rules take no specifier. A bare `WebSearch` entry in `allow` or `deny` is the only form." | tools-reference.md:804 |
| 9 | WebSearch backend fixed; MCP is the documented alternative | "The search backend is not configurable. To search with a different provider, add an MCP server that exposes a search tool." | tools-reference.md:806 |
| 10 | WebFetch(domain:...) rules; bare WebFetch deny removes tool; WebFetch(domain:*) deny keeps tool and refuses each fetch | "WebFetch | ... In deny: Claude Code removes the WebFetch tool, so Claude can't fetch at all." | permissions.md:552-580 |
| 11 | MCP rules: `mcp__server` = all tools; `mcp__server__*` = same; `mcp__server__tool` = one | "`mcp__puppeteer` matches any tool provided by the `puppeteer` server" | permissions.md:597-599 |
| 12 | Deny/ask accept tool-name globs (`mcp__*`); allow globs need literal `mcp__<server>__` prefix | "Allow rules accept tool-name globs only after a literal mcp__<server>__ prefix" | permissions.md:212-228 |
| 13 | MCP rules with parentheses are skipped in settings files | "When Claude Code loads a settings file, it skips any `mcp__` rule that has parentheses." | permissions.md:~131 |
| 14 | Plugin-bundled MCP tool names in rules | "mcp__plugin_my-plugin_database-tools__*" | permissions.md:~609 |
| 15 | Project deny/ask apply immediately; project allow + additionalDirectories wait for trust | "deny and ask rules aren't affected, since they only restrict." | permissions.md:807; settings.md:309 |
| 16 | defaultMode values: default, acceptEdits, plan, auto, dontAsk, bypassPermissions; auto/bypassPermissions ignored from project/local settings | "values auto and bypassPermissions don't take effect from project or local settings; set them in user or managed settings" | permissions.md:72-85; settings.md:287 |
| 17 | additionalDirectories: file access only, not config; project-level ones wait for trust | "Directories listed in permissions.additionalDirectories in a settings file grant file access only and don't load any of the configuration below." | permissions.md:695, 737 |
| 18 | Goal answer: project settings.json CAN deny built-in WebSearch (and WebFetch) | `{"permissions":{"deny":["WebSearch"]}}` follows from rows 2, 7, 8 above; effect "removes the tool from Claude's context" | permissions.md:56-60; tools-reference.md:804 |

### Not verified / contradicted
- Task assumed hook "snapshot at session start": not supported. Docs say the opposite for settings-file hooks: "applies most edits to the running session without a restart, including edits to permissions, hooks" (settings.md:178). No doc text says plugin hook files or skill/agent frontmatter are re-read mid-session; skill frontmatter hooks register on invocation (hooks.md:686). Plugin hooks: registered "when a session loads the plugin" (components.md:356) - whether a plugin hooks.json edit is live is not stated.
- `once` is NOT generally available (skill frontmatter only; ignored in settings and agent frontmatter, hooks.md:429).
- `async` is command-type only (hooks.md:4267), `asyncRewake` listed only under command fields.
- `defer` is not usable in interactive sessions (ignored with warning).
- `if` on events other than the six listed makes the hook not run at all (hooks.md:425). Do not put `if` on Stop/SessionStart hooks.
- A hook matcher `mcp__server` (no .*) matches nothing, whereas a permission rule `mcp__server` matches the whole server. Different grammars.
- CLAUDE_PROJECT_DIR in a worktree-isolated SUBAGENT (`isolation: worktree`): not documented; only the in-session worktree case (worktrees.md:50-53) and desktop-app case (worktrees.md:277) are. Treat as unverified; read hook input `cwd` instead.
- Whether the built-in WebSearch denial is also honoured inside subagents / the `web-fetch` subagent: not stated for WebSearch (hooks.md:2781 notes web-fetch subagent SubagentStop is managed-only). Unverified.
- Exact PermissionRequest decision JSON, PreToolUse "allow" interplay with plan mode: only skimmed (hooks.md:2282; permissions.md:683).
- Line numbers marked "~" are approximate (derived from slice offsets); others from rg -n.

### Implications
- Block Bash in a PreToolUse command hook with exit 2 + stderr (simplest, always honoured), or exit 0 + hookSpecificOutput.permissionDecision "deny" + reason. Do not emit top-level {"decision":"block"} for PreToolUse (deprecated, still mapped). Never use exit 1 (non-blocking). Add "onFailure": "block" so a missing script/timeout/crash also blocks, and prefer exec form (command + args with ${CLAUDE_PLUGIN_ROOT}/${CLAUDE_PROJECT_DIR}).
- Hooks are not hard security: `if` is best-effort and Bash deny rules miss alternate spellings. Pair a hook with a deny rule, and note deny > hook allow.
- A plugin can ship hooks only via hooks/hooks.json (or manifest key). Plugin agent frontmatter hooks are ignored. A portable skill bundle (outside a plugin) can only carry hooks in SKILL.md frontmatter (active after invocation, session-long, `once` available) or by documenting settings.json snippets the user must merge.
- For Stop/SubagentStop gates check stop_hook_active (or use additionalContext) and remember the built-in 8-continuation cap (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP); onFailure does nothing on these events, so a broken gate script silently stops gating.
- Use cwd from hook input (not CLAUDE_PROJECT_DIR) to find the worktree Claude is working in; CLAUDE_PROJECT_DIR stays at session start root. Use CLAUDE_PLUGIN_DATA, not CLAUDE_PLUGIN_ROOT, for state.
- To force an MCP search server: put "WebSearch" (and optionally "WebFetch") in permissions.deny of project .claude/settings.json (takes effect without trust prompt and applies to live sessions), and allow `mcp__<server>__*` (plugin server form: mcp__plugin_<plugin>_<server>__*). Add a PreToolUse hook as backup if needed.
- TaskCreated/TaskCompleted/TeammateIdle are the quality-gate events for agent teams; exit 2 or {"decision":"block","reason"} works on all three; they don't support matchers.
- Hook event/field surface is fast-moving (onFailure v2.1.295, mcp_tool onFailure v2.1.328, agent_id on task events v2.1.290); a bundle should state a minimum Claude Code version (installed 2.1.332 covers all of the above).
