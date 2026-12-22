# Design tools an agent can drive

This file lists the design tools an agent can use from a terminal session, what each needs, and how to choose one.

Source: the evidence file R5b Part 2, checked 2026-11-29. Re-check names and plans at run time (pencil.dev is now pen.dev).

| Tool | How an agent drives it | Needs account or install | Good at | Limits |
|---|---|---|---|---|
| Claude Artifacts | Built-in Artifact tool publishes an .html file | claude.ai session; no install | Fast visual prototypes, shareable pages | Static HTML unless capabilities are granted |
| Figma MCP (official) | Remote MCP at https://mcp.figma.com/mcp; `claude mcp add --transport http figma https://mcp.figma.com/mcp` | Figma account (OAuth) | Design to code, design systems, Code Connect | Canvas writes are beta and will become usage-based paid |
| Mobbin MCP | Remote MCP; tools search_screens, search_flows, search_sections, save_content, collections | Mobbin paid plan (Pro or Team) | Real-app UX references | Not free; install path not verified |
| pen.dev (formerly Pencil) MCP | Local MCP from the desktop app or IDE extension | Desktop app or extension, MCP enabled; free plan exists | Designing in the repo (.pen files) | App must be running; in the research session its MCP failed to connect |
| Google Stitch | Hosted MCP with an API key header (third-party summaries) | Google account, Stitch API key | Prompt-to-UI exploration | Not verified from an official page |
| v0 | Official MCP via `npx mcp-remote` (OAuth), or the Platform API | v0 account; Node | React, Tailwind, shadcn UI | Web only; API plan terms not verified |
| Canva MCP | Hosted remote MCP at https://mcp.canva.com/mcp (OAuth) | Canva account | Marketing assets, slides, social | Details from third-party summaries |
| Gemini image API | HTTP call or SDK from a script | Google AI API key | Hero art, textures, concept images | Cost and quotas; images carry a SynthID watermark; model names change |
| XcodeBuildMCP | Tools screenshot, snapshot_ui, build_run_sim, tap, swipe | Install plus Xcode | Screenshot loop on native iOS UI | Simulator only; needs a buildable project |
| Playwright MCP | `claude mcp add playwright npx @playwright/mcp@latest` | Node; no account | Web UI checks, browser_take_screenshot | Snapshots are text first; screenshots are an extra tool |
| Chrome DevTools MCP | `npx chrome-devtools-mcp` | Node and Chrome | Screenshots, traces, console | Needs Chrome |
| SF Symbols | Apple desktop app, manual; the agent references symbol names in code | Free download, no account | Native iOS iconography | No MCP or CLI found |
| Icon Composer | Apple desktop app, manual | Free download | Layered Liquid Glass app icons | No agent interface found |

## Design skills

A design skill is loaded like any other skill, and it changes how design work is done, not which tool draws it.

| Skill | Use | Rule |
|---|---|---|
| `design-taste-frontend` (tasteskill, from https://skills.sh/Leonxlnx/taste-skill, named by the builder) | landing pages, websites and web UI: building, redesigning, polishing, reviewing | If the session lists it, load it before any design step, and whenever a general `design` skill is about to be used. It is not bundled here: never install it without asking |
| a general `design` skill | brand, tokens, logos, banners and similar | never alone when `design-taste-frontend` is available: load that one too |

How to tell: read the skills this session lists. A skill that is not listed is not used and not reported as used. On native app UI, the web-specific parts of `design-taste-frontend` do not apply: take what carries over, and the taste board stays the bar.

## Which one to use

- A project with `.product-studio/reference/` and `.product-studio/taste-board.md` has its look decided: explore no design directions, build to the reference. Both are the builder's; read them, never edit them.
- Use the tool recorded in the project file: `python3 scripts/studio/studio.py show capabilities.design.tool`.
- A tool that needs an install or an account is offered, never installed or signed up for without asking.
- A tool that is absent or fails to connect must not stop the run. Fall back to the screenshot loop.
- The taste lens needs the screenshot-and-critique loop: take simulator screenshots (XcodeBuildMCP) or browser screenshots (Playwright MCP or Chrome DevTools MCP), critique them against the taste board, then change the code.
- These three need no account and power that loop.
- SF Symbols and Icon Composer have no agent interface. They are manual; the agent can name symbols but cannot drive the apps.
- A reference's tokens come from its own source: a website's CSS, a design file, a running app. When a tool cannot read them, the row says `not verified`.
- Image generation is optional asset work, never a build dependency.

## Not verified

- pen.dev: the MCP configured in the research session failed to connect (the app path no longer matched). The MCP name inside the server is still "pencil" per its docs.
- Google Stitch: official docs render only with JavaScript; endpoint and header come from third-party summaries.
- Canva MCP: help pages were blocked; endpoint and plan claims come from third-party summaries.
- v0: the Premium API requirement is from third-party posts only.
- Figma: seat and plan requirements and rate limits were not retrievable.
- Mobbin MCP: install command and endpoint not found.
- Claude Artifacts: the evidence is the harness's own tool, not a public document.
- SF Symbols and Icon Composer: "manual only" is an absence claim, not proven.
- Gemini image quota and price were not checked.

## Designing against a contract

When the builder's part is a UI that renders what someone else's service sends, the contract comes before the screens (seen in a project: Buildathon Berlin, 2026-12-17, where four screens were drawn first and redrawn as a catalog once the contract was read, D-077).

1. Read the contract at the boundary first: the payloads the UI renders and the actions it sends.
2. Draw a component catalog from it: one component per payload, one state per value the UI branches on (`route: A | B | none` is three states), and the contract's field names next to each state.
3. A field the design needs and the contract lacks is a gap. Write it as a short issue for the contract owner, then cut it from the design or mark it pending. Never draw a value the service cannot send.
4. Draw the demo flow last, as the catalog's components with fixture data, and only the states the demo path uses.
5. Build against fixtures that match the contract, so the UI never waits for the service; switching to the real one is one setting.
