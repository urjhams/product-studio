# Setup

## 1. Discover before asking

Run these, one command per call, and keep the output for the questions below.

| Check | Command |
|---|---|
| Host version | `claude --version` |
| MCP servers and whether they connect | `claude mcp list` |
| GitHub CLI and its extensions | `gh --version`, `gh extension list` |
| Local toolchain, project MCP file | `python3 scripts/studio.py discover` (in this skill's directory) |
| Tools in this session | read your own tool list: search, fetch, browser, design, simulator |

On a host that is not Claude Code, skip the first two and read the tool list instead.

A server that fails to connect is recorded as failing, never offered and never reported as used. Never claim a tool was used unless a call to it succeeded.

## 2. The one message of questions

One batch, numbered (`human-loop.md`, Questions). Skip a question the user already answered.

```text
1. State: 1) event (a deadline with judges)  2) prototype (a proof of concept for real users, 14 days; "an MVP" means this)   Default: <...>
2. Plan profile (agents at once, and which model): 1) max (4 at once, faster, uses more usage)  2) pro (2 at once, slower, uses less)   Default: your last answer (`~/.product-studio/defaults.json`); none stored: no default, the builder picks
3. Search tool for this project: 1) built-in search (default, nothing to set up)  2) <each connected search server found: Tavily, Exa, Brave and similar are examples>  3) another one (name it)
4. Design tool: 1) <a tool that works in this session>  2) <another>  3) none (screens are written as prompts and judged from screenshots)
5. Pin Product Studio in this project's AGENTS.md? About 16 lines every session reads. 1) Pin it (recommended)  2) Not now
```

`studio.py set plan=pro|max` switches the plan when the builder changes account. A design tool that needs an install or an account is an option for later, never installed.

If the user names a search server that is not connected, or asks how the choice is enforced, read `references/setup-more.md`, Search tool.

## 3. After the answers

Read `references/setup-write.md` after the builder answers.

In a prototype or production project, follow `references/growth-loop.md` (one more, optional question). An event skips it.

