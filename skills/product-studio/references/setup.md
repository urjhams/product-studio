# Setup

How a project is set up once: discover the tools, ask the one-time questions, write the project file, offer the pin.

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

A server that is configured but fails to connect is recorded as failing. It is not offered as a choice, and it is never reported as used. Never claim a tool was used unless a call to it succeeded.

## 2. The one message of questions

Ask once, numbered, each with your guess. Skip a question the user already answered.

```text
1. State: 1) event (a deadline with judges)  2) prototype (a quick proof of concept for real users; "an MVP" means this)   Guess: <...>
2. Plan profile: 1) max  2) pro   Guess: pro unless you tell me otherwise
3. Search tool for this project: 1) built-in search (default)  2) <server found>  3) another one (name it)
4. Design tool: 1) <tool found>  2) <tool found>  3) none
```

**State.** The state is set before any brainstorming, because it decides how much rigor everything after it carries.

**Search tool.** The choice applies to the whole project and is written to the project file. List every search server you actually found connected (Tavily, Exa, Brave and similar are examples, not a fixed list).

If the user names a search server that is not connected, or asks how the choice is enforced, read `references/setup-more.md`, Search tool.

**Design tool.** Offer only tools that work in this session. A tool that needs an install or an account is named as an option to set up later, never installed.

## 3. After the answers

Read `references/setup-write.md` after the builder answers: it writes and records the project file, offers the pin and routes, and holds the design skills, the constraints, the event's day before and changing an answer later.

## Growth loop

In a prototype or production project, follow `references/growth-loop.md`: add the learning mission as one optional question to the setup message and write `docs/learning/MISSION.md`. An event skips it.

