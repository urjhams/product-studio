<!-- Evidence file for docs/research/2026-11-skillset-research.md. Produced on 2026-11-29 by a research subagent (Claude Sonnet) reading the sources it cites; quotes are verbatim, line numbers refer to the docs as fetched that day. Kept as collected: check a claim against its source before relying on it. -->

## R5b Library bank (visual wow layer) and agent-drivable design tools
Access date for every source: 2026-11-29. GitHub licence/pushed data from `gh api repos/OWNER/REPO` on that date. Apple data from developer.apple.com via the sosumi MCP. Setup-time minutes are my estimates (labelled "est."), not sourced.

# Part 1. Library bank

### Findings: Apple / iOS
| Library | Best for | Licence | Setup time (est.) | Offline? | Platform / min OS | Gotcha |
|---|---|---|---|---|---|---|
| RealityKit | 3D scenes and AR in SwiftUI; the Apple-recommended replacement for SceneKit | Apple SDK (proprietary, ships with Xcode) | 5 min, built-in | Yes, on-device rendering. Assets must be bundled | iOS 13+, macOS 10.15+, tvOS 26+, visionOS 1+ | Doc calls it "AR-first". Learning curve is steeper than SceneKit's scene API |
| SceneKit | Legacy 3D | Apple SDK | 5 min, built-in | Yes | iOS 8+ | Doc page is flagged `deprecated: true`. Apple says use RealityKit instead. Do not start new work on it |
| MapKit | Maps, annotations, routes | Apple SDK | 5 min, built-in (SwiftUI Map) | Not verified (see below) | iOS 3+ | Network needed for tiles by default. Offline support not documented in MapKit docs |
| Swift Charts (+ Chart3D) | Native charts. Chart3D gives interactive 3D surface/point plots | Apple SDK | 5 min, built-in | Yes (data is local) | Charts iOS 16+. Chart3D iOS 26+ | Chart3D is new (26+), so it excludes older devices |
| Lottie (airbnb/lottie-ios) | Playing After Effects animations (JSON .lottie) | Apache-2.0, pushed 2026-11-24, 26.9k stars | 5-10 min, SwiftPM (use lottie-spm) | Yes if the JSON is bundled | iOS 15+, macOS 10.15+, visionOS 1+ | Main repo is "300+ MB", so use the lottie-spm package. You still need animation assets from LottieFiles or a designer |
| SwiftUI motion: matchedGeometryEffect | Shared-element transitions | Apple SDK | 2 min, built-in | Yes | iOS 14+ | Needs a shared Namespace and matching ids |
| PhaseAnimator / KeyframeAnimator | Multi-step and keyframe animation | Apple SDK | 2-5 min, built-in | Yes | iOS 17+ | iOS 17 floor |
| NavigationTransition.zoom | Hero zoom push from a source cell | Apple SDK | 2-5 min, built-in | Yes | iOS 18+ | iOS 18 floor. Needs a matching sourceID and namespace |
| MeshGradient | Animated colourful backgrounds | Apple SDK | 2 min, built-in | Yes | iOS 18+ | iOS 18 floor |
| colorEffect / layerEffect (Metal shaders) | Custom shader effects on any view | Apple SDK | 10-20 min, built-in (needs a .metal file) | Yes | iOS 17+ | Requires writing Metal Shading Language |
| SpriteKit | 2D particles, games | Apple SDK | 5 min, built-in | Yes | iOS 7+ | Heavier than SwiftUI-only motion |
| Rive (rive-app/rive-ios) | Interactive state-machine animations | MIT, pushed 2026-11-28 | 10 min, SwiftPM | Yes if .riv is bundled | iOS 14+, macOS 13.1+ | Needs .riv files made in the Rive editor |
| ARKit | World tracking, face tracking | Apple SDK | 10 min, built-in | Yes | iOS 11+ | Not verified for Simulator (not documented in the pages I read). Test on device |
| Vision | OCR (26 languages), barcode, face, pose, subject lift | Apple SDK | 5 min, built-in | Yes, on-device | See framework page | Simulator behaviour not verified |
| Core Haptics | Custom haptic patterns | Apple SDK | 5-10 min, built-in | Yes | iOS 13+ | Check `CHHapticDeviceCapability.supportsHaptics` first. Simulator cannot play haptics (not verified from docs, so test on device) |
| ActivityKit Live Activities | Lock Screen and Dynamic Island live updates | Apple SDK | 20-30 min (widget extension target needed), built-in | Local updates yes. Remote updates need push (APNs) | iOS 16.1+ | Needs a Widget Extension target. Push updates need server and APNs setup |
| App Intents | Siri, Spotlight, Shortcuts, widgets | Apple SDK | 10 min, built-in | Yes | iOS 16+ | none found |
| Foundation Models | On-device LLM, guided generation (@Generable), tool calling | Apple SDK | 10 min, built-in | On-device model yes. Private Cloud Compute and server models need network | iOS 26+, macOS 26+, visionOS 26+, watchOS 27+ | "people need a device that supports Apple Intelligence" |
| MLX Swift (ml-explore/mlx-swift) | Run open models locally | MIT, pushed 2026-11-18 | 15-30 min, SwiftPM | Weights download from Hugging Face first, then offline | iOS 17+, macOS 14+ | Large model downloads. Simulator support not verified |
| WhisperKit (now argmaxinc/argmax-oss-swift) | On-device speech-to-text | MIT, pushed 2026-10-27 | 15 min, SwiftPM | Offline after the model download | iOS 16+, macOS 13+ | Repo renamed to argmax-oss-swift. Model download needs network (Hugging Face model repo) |

### Findings: Web
| Library | Best for | Licence | Setup time (est.) | Offline? | Platform | Gotcha |
|---|---|---|---|---|---|---|
| three.js | 3D in the browser | MIT, pushed 2026-11-29 | 5 min, npm | Yes (bundled assets) | Any browser with WebGL | Heavy for first load |
| react-three-fiber | three.js in React | MIT, pushed 2026-10-21 | 10 min, npm | Yes | React | Version coupling with React |
| drei | R3F helpers | MIT, pushed 2026-11-17 | 5 min, npm | Yes | R3F | Fonts/HDRI helpers fetch from CDN by default |
| Mapbox GL JS | Vector maps, globe projection | Proprietary Mapbox TOS (v2+) | 10 min, npm + token | No: needs token and network | Browser | Needs a Mapbox account. Billing by map loads (50,000 free per month) |
| MapLibre GL JS | Open fork of Mapbox GL v1 | BSD-3-Clause text (GitHub says NOASSERTION) | 10 min, npm | Needs a tile source (self-hosted works) | Browser | No bundled tiles. Need a style URL |
| deck.gl | Large-scale data layers | MIT, pushed 2026-11-29 | 15 min, npm | Needs a basemap if you want one | Browser | Pair with MapLibre for tiles |
| Motion (framer-motion) | React/JS animation | MIT, repo motiondivision/motion | 5 min, npm | Yes | Browser | Package is now called "motion" (repo moved). Name check before install |
| GSAP | Timeline animation, ScrollTrigger | Custom "Standard No Charge" licence (not OSI) | 5 min, npm | Yes | Browser | See licence notes below |
| D3 | Custom data viz | ISC | 10 min, npm | Yes | Browser | Low-level. Needs more code than Recharts |
| Recharts | Quick React charts | MIT | 5 min, npm | Yes | React | Less distinctive than custom D3 |
| visx | Low-level React viz | MIT, pushed 2026-06-22 | 10 min, npm | Yes | React | Slower release cadence |
| lottie-web | Lottie in browser | MIT | 5 min, npm | Yes | Browser | Last push 2025-09-01. Prefer dotlottie-web |
| dotLottie web | .lottie files in browser | MIT, pushed 2026-11-29 | 5 min, npm | Yes | Browser | New format. Check the asset is .lottie |
| Rive web (rive-wasm) | Rive runtime in browser | MIT | 10 min, npm | Yes | Browser | WASM load |
| globe.gl | Interactive 3D globe | MIT | 5 min, npm | Needs textures (bundled or CDN) | Browser | Built on three.js |
| cobe | Tiny WebGL globe | MIT | 5 min, npm | Yes | Browser | Minimal features |
| shadcn/ui | Copy-in React components | MIT | 10 min, CLI | Yes | React + Tailwind | Components are copied into your repo, not a dependency |
| Remotion | Videos in React | Custom licence (not OSI) | 15 min, npm | Yes (render local) | Node | Company licence needed above size threshold |

#### Evidence for the decision-relevant rows
| # | Claim | Evidence (verbatim) | Source |
|---|---|---|---|
| 1 | SceneKit is deprecated | "SceneKit is deprecated, use RealityKit instead." (page front-matter `deprecated: true`) | https://developer.apple.com/documentation/scenekit (2026-11-29) |
| 2 | RealityKit scope | "RealityKit is an AR-first 3D framework that leverages ARKit" | https://developer.apple.com/documentation/realitykit |
| 3 | Chart3D needs iOS 26 | "Available on: iOS 26.0+, iPadOS 26.0+, Mac Catalyst 26.0+, macOS 26.0+, visionOS 26.0+" | https://developer.apple.com/documentation/charts/chart3d |
| 4 | Chart3D marks | "use the 3D-only SurfacePlot or the 3D initializers of PointMark, RuleMark, and RectangleMark" | same |
| 5 | zoom transition floor | "A navigation transition that zooms the appearing view from a given source view." Available iOS 18.0+ | https://developer.apple.com/documentation/swiftui/navigationtransition/zoom(sourceid:in:) |
| 6 | MeshGradient floor | "A two-dimensional gradient defined by a 2D grid of positioned colors." iOS 18.0+ | https://developer.apple.com/documentation/swiftui/meshgradient |
| 7 | PhaseAnimator/KeyframeAnimator floor | iOS 17.0+ on both pages | https://developer.apple.com/documentation/swiftui/phaseanimator , .../keyframeanimator |
| 8 | Shader modifiers | colorEffect: "applies shader to self as a filter effect on the color of each pixel." iOS 17.0+ | https://developer.apple.com/documentation/swiftui/view/coloreffect(_:isenabled:) |
| 9 | Foundation Models availability | "To use Apple Foundation Models, people need a device that supports Apple Intelligence." | https://developer.apple.com/documentation/foundationmodels |
| 10 | Foundation Models needs network for non-device tiers | "When you need more reasoning capabilities and context size, use Private Cloud Compute or any server model provider." | same |
| 11 | ActivityKit floor | "iOS 16.1+" and "Share live updates from your app as Live Activities that appear in the Dynamic Island" | https://developer.apple.com/documentation/activitykit |
| 12 | Lottie package and platforms | `platforms: [.iOS("15.0"), .macOS("10.15"), .tvOS("13.0"), .visionOS("1.0")]`; "we recommend using the lottie-spm repo instead" because the main repo is "300+ MB" | https://raw.githubusercontent.com/airbnb/lottie-ios/master/Package.swift and README |
| 13 | Rive iOS floor | `platforms: [.iOS("14.0"), .visionOS("1.0"), .tvOS("16.0"), .macOS("13.1")...` | https://raw.githubusercontent.com/rive-app/rive-ios/main/Package.swift |
| 14 | MLX Swift floor | `.macOS("14.0"), .iOS(.v17)` | https://raw.githubusercontent.com/ml-explore/mlx-swift/main/Package.swift |
| 15 | WhisperKit floor and rename | `name: "argmax-oss-swift"`, `.iOS(.v16), .macOS(.v13)`; "WhisperKit for speech-to-text with OpenAI Whisper" | https://raw.githubusercontent.com/argmaxinc/argmax-oss-swift/main/Package.swift and README |
| 16 | Mapbox GL JS licence | "licensed under the Mapbox TOS for use only with the relevant Mapbox product(s)... allows developers with a current active Mapbox account" | https://raw.githubusercontent.com/mapbox/mapbox-gl-js/main/LICENSE.txt |
| 17 | Mapbox token | "To use any of Mapbox's tools, APIs, or SDKs, you'll need a Mapbox access token." Public tokens "start with pk" | https://docs.mapbox.com/help/dive-deeper/access-tokens/ |
| 18 | Mapbox web free tier | "Mapbox GL JS (Map Loads)... Up to 50,000 Free; 50,001 – 100,000 \$5.00" per 1,000 | https://www.mapbox.com/pricing |
| 19 | Mapbox v1.13 was BSD | "Version v1.13 of mapbox-gl-js and earlier are licensed under a BSD-3-Clause license" | Mapbox LICENSE.txt (above) |
| 20 | MapLibre licence | "Copyright (c) 2023, MapLibre contributors... Redistribution and use in source and binary forms" (BSD-3-Clause text) | https://raw.githubusercontent.com/maplibre/maplibre-gl-js/main/LICENSE.txt |
| 21 | GSAP licence | "Standard \"No Charge\" GSAP License"; page banner "GSAP is now free for everyone, thanks to Webflow's support!" | https://gsap.com/standard-license/ |
| 22 | GSAP restriction | "Prohibited Uses" means use "in tools that allow users to build visual animations without code that encourages, induces, or materially assists in creating a solution that competes with Webflow" | same |
| 23 | Remotion free tier | "You are eligible to use Remotion for free if you are: an individual; a for-profit organization with up to 3 employees; a non-profit...; evaluating" | https://raw.githubusercontent.com/remotion-dev/remotion/main/LICENSE.md |
| 24 | Remotion company licence | "You are required to obtain a Company License to use Remotion if you are not within the group of entities eligible for a Free License." | same |
| 25 | Remotion 5.0 change pending | "In Remotion 5.0, the license will slightly change." | same |
| 26 | MIT or similar by GitHub API | three.js MIT; r3f MIT; drei MIT; deck.gl MIT; motion MIT; D3 ISC; Recharts MIT; visx MIT; lottie-web MIT (pushed 2025-09-01); dotlottie-web MIT; rive-wasm MIT; globe.gl MIT; cobe MIT; shadcn/ui MIT | `gh api repos/<owner>/<repo>` on 2026-11-29 |

### Not verified / contradicted
- MapKit offline: the MapKit framework page and a doc search returned only "Download offline maps on iPhone" (the Maps app, support.apple.com), not a MapKit API. I could not verify that MapKit offers offline tiles to third-party apps. Treat as "needs network" until proven.
- ARKit / Vision / Core Haptics Simulator behaviour: pages read did not state it. Not verified.
- GSAP licence is internally inconsistent on the fetched page. The banner says "free for everyone", while the "Plain English Summary" still says "as long as end users are not charged a fee of any kind... please sign up for a 'Business' Club GSAP membership". The GitHub licence field is null (not OSI). Needs a human read before relying on it for a paid product.
- GSAP repo (greensock/GSAP) has no LICENSE file in its root listing (README, package.json, src, dist ...). The licence lives on gsap.com only.
- Remotion: GitHub reports NOASSERTION. Terms are custom, not OSI. The LICENSE.md I fetched states "Copyright © 2026" and mentions a 5.0 change; I did not verify the current paid-tier price or the exact employee threshold for the Company licence beyond "up to 3 employees" free.
- Mapbox GL JS v3 current licence: the repo file I read is "v2.0 ... [Updated 2023-01]" Mapbox TOS text. I did not separately confirm a v3 text.
- Setup-time minutes are estimates, not sourced.
- MLX Swift Simulator support: not verified (no statement in README grep).
- The task listed "Remotion" and "motion (framer-motion)" repo names: framer-motion moved to motiondivision/motion on GitHub (confirmed by API). npm package name not checked.
- Mobbin repo check (`Mobbin/mobbin-mcp`) returned 404, so Mobbin MCP is closed-source or lives elsewhere. Not verified.

### Implications
- Default to built-in Apple frameworks for the wow layer (SwiftUI motion, MeshGradient, Metal shaders, Chart3D): zero install, zero licence, works offline. The cost is OS floors (iOS 17/18/26).
- Treat SceneKit as "do not use". Steer 3D to RealityKit; verified deprecated.
- For a bundle that must run offline at a hackathon: bank Lottie (Apache-2.0), Rive (MIT), three.js (MIT), MapLibre (BSD) plus bundled assets. Avoid Mapbox (token, account, network) unless the user brings a token.
- Flag GSAP and Remotion as "licence-check before commercial use"; not OSI. Prefer Motion (MIT) for web animation by default.
- On-device AI (Foundation Models, MLX, WhisperKit) works offline only after model download; WhisperKit and MLX need network at first run. Plan a pre-download step.
- Use a minimum-OS field in the library bank. Several best options need iOS 18 or 26.
- WhisperKit repo was renamed to argmax-oss-swift; a bank should store the live URL and re-verify names.

---

# Part 2. Design tools an agent in a terminal can drive

### Findings
| Tool | How an agent drives it | Auth / install | Output | Good at | Limits |
|---|---|---|---|---|---|
| Claude Artifacts (HTML pages published from a session) | Built-in `Artifact` tool in this harness (publish an .html file) | Needs a claude.ai account session. No extra install | Hosted HTML page | Fast visual prototypes and shareable pages | Static HTML unless capabilities are granted. Design guidance skill must be read first |
| Figma MCP (official) | Remote MCP at https://mcp.figma.com/mcp. `claude mcp add --transport http figma https://mcp.figma.com/mcp` | Needs a Figma account (OAuth) and MCP registration. Desktop app not required for remote | Design context and code, variables, screenshots, and (beta) canvas writes | Design-to-code from selections, design systems, Code Connect | Only listed clients can connect. Writing to canvas is beta and "will eventually become a usage-based paid feature" |
| Mobbin MCP | Remote MCP. Tools exposed in this session: search_screens, search_flows, search_sections, save_content, collections | Mobbin account on a paid plan | Annotated real-app screens and flows | Real-product UX references | "Available on Pro & Team plans". Not free |
| pen.dev (formerly Pencil) MCP | Local MCP from the pen.dev desktop app or IDE extension. Tools: get_style, read_skill, get_app_state, execute, comments, save | Install the desktop app or IDE extension, enable MCP in Settings. Free plan exists | .pen design files (a text format in the repo) | Designing in the repo, code-sync | Requires the app running. In this session the configured "pencil" MCP failed to connect (see below) |
| Google Stitch | Hosted MCP at https://stitch.googleapis.com/mcp with an API key header (per search summaries) | Google account and a Stitch API key | UI screens and code | Prompt-to-UI exploration | Not verified from an official page (see below) |
| v0 | Official v0 MCP via `npx mcp-remote` (OAuth), or the v0 Platform API / SDK | v0 account. Node for npx | Generated React/Next.js apps and deployments | React/Tailwind/shadcn UI | Web-only. API access plan terms not verified |
| Canva MCP | Hosted remote MCP at https://mcp.canva.com/mcp (OAuth) | Canva account. AI actions use Canva AI allowance | Canva designs, exports | Marketing assets, slides, social | Details come from search summaries, not Canva's own page (Cloudflare blocked the fetch) |
| Image generation via API (Gemini) | HTTP API call or SDK from a script | Google AI API key | Images (SynthID watermarked) | Hero art, textures, concept images | Costs and quotas. Model names change fast |
| Screenshot-and-critique loop: XcodeBuildMCP | MCP tools `screenshot`, `snapshot_ui`, `build_run_sim`, tap, swipe | npm/brew install of XcodeBuildMCP plus Xcode. Already connected here | PNG screenshots and UI hierarchy of the iOS Simulator | Closing the loop on native iOS UI | Simulator only (no real device haptics). Needs a buildable project |
| Playwright MCP | `claude mcp add playwright npx @playwright/mcp@latest` | Node, npx. No account | Accessibility snapshots and screenshots (browser_take_screenshot) | Web UI checks and interaction | Snapshots are text first. Screenshots are an extra tool |
| Chrome DevTools MCP | npx chrome-devtools-mcp, with CLI and skills | Node and Chrome | Screenshots, performance traces, console | Web perf and visual debugging | Needs Chrome |
| SF Symbols | Apple desktop app (manual). Agent can reference symbol names in code | Free download from Apple. No account for the app | Symbol names and exported SVG templates | Native iOS iconography | No MCP or CLI found. App is manual |
| Icon Composer | Apple desktop app (manual), works with Xcode | Free download | Layered .icon files, flattened marketing export | Liquid Glass app icons | No agent API found. Manual |

#### Evidence
| # | Claim | Evidence (verbatim) | Source |
|---|---|---|---|
| 1 | Figma remote endpoint and Claude Code command | "The remote server connects directly to Figma at https://mcp.figma.com/mcp. You don't need the Figma desktop app. You sign in with your Figma account the first time you connect." / "claude mcp add --transport http figma https://mcp.figma.com/mcp" | https://developers.figma.com/docs/figma-mcp-server/remote-server-installation/ |
| 2 | Figma client allowlist | "Only clients listed in the Figma MCP catalog, such as VS Code, Cursor, and Claude Code, can connect to the Figma MCP server." | same |
| 3 | Figma write beta | "Writing to the canvas is currently in beta and free to use during the beta period. It will eventually become a usage-based paid feature." | https://developers.figma.com/docs/figma-mcp-server/write-to-canvas/ |
| 4 | Figma tool example | "get_design_context: Gets design context and code for a layer or selection" | https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts/ |
| 5 | Mobbin plan | "Available on Pro & Team plans" and "access to over 600,000 real product screens" | https://mobbin.com/mcp |
| 6 | Mobbin pricing mention | "Get full access to apps & sites, unlimited collections, MCP, and more." Pro "€10 per month billed yearly" | https://mobbin.com/pricing |
| 7 | pen.dev rename | "pencil.dev is now pen.dev" | https://pen.dev/ (fetched via pencil.dev) |
| 8 | pen.dev MCP | "Connect an external MCP client to a running pen.dev desktop or IDE host"; tools "get_style, read_skill, get_app_state, execute, comments, save" | https://docs.pencil.dev/getting-started/ai-integration |
| 9 | pen.dev free plan | "Every plan includes pen.dev's full local-first editor, MCP access, sharing, and review." Free: "Unlimited MCP tool calls while designing; 25 Image and SVG generations / month" | https://pen.dev/pricing |
| 10 | v0 MCP auth | "The v0 MCP server authenticates with OAuth—you don't need a v0 API key. You'll need Node.js installed so your IDE can run npx mcp-remote." | https://v0.app/docs/api/platform/adapters/mcp-server |
| 11 | v0 MCP capabilities | "Create, import, and manage v0 chats... Preview and deploy apps to Vercel" | same |
| 12 | Gemini image models | "Nano Banana 2.1 ... (`gemini-nano-banana-2.1`)"; "Nano Banana Pro: The Gemini 3 Pro Image model (`gemini-3-pro-image`)"; "All generated images include a SynthID watermark." | https://ai.google.dev/gemini-api/docs/image-generation |
| 13 | Playwright MCP screenshot tool | "browser_take_screenshot - Take a screenshot of the current page." Licence Apache-2.0, pushed 2026-11-27 | https://raw.githubusercontent.com/microsoft/playwright-mcp/main/README.md ; gh api |
| 14 | Playwright MCP setup | "amp mcp add playwright -- npx @playwright/mcp@latest" (same npx pattern for Claude Code) | same |
| 15 | Chrome DevTools MCP | "Chrome DevTools for agents (chrome-devtools-mcp) lets your coding agent (such as Antigravity, Claude, Cursor or Copilot) control an..." browser; includes take_screenshot. Apache-2.0, pushed 2026-11-29 | https://raw.githubusercontent.com/ChromeDevTools/chrome-devtools-mcp/main/README.md |
| 16 | XcodeBuildMCP | MIT, pushed 2026-11-29 (repo getsentry/XcodeBuildMCP). Session tools list screenshot, snapshot_ui, tap, swipe, build_run_sim | gh api ; session tool list |
| 17 | Icon Composer | "Icon Composer lets you create layered icons out of Liquid Glass from a single design for iPhone, iPad, Mac, and Apple Watch." and "provides the option to export a flattened version of your icon" | https://developer.apple.com/icon-composer/ |
| 18 | SF Symbols | "SF Symbols provides thousands of consistent, highly configurable symbols that integrate seamlessly with the San Francisco system font" | https://developer.apple.com/design/human-interface-guidelines/sf-symbols |
| 19 | Canva MCP | Search summary: "The official Canva server is a hosted remote endpoint at https://mcp.canva.com/mcp" and "No API key is needed because it uses OAuth" | WebSearch summary (secondary) |
| 20 | Stitch MCP | Search summary: "The server is hosted at https://stitch.googleapis.com/mcp... X-Goog-Api-Key header" | WebSearch summary (secondary) |

### Not verified / contradicted
- Pencil: the task says pencil.dev. The site now says "pencil.dev is now pen.dev". Also, the "pencil" MCP configured in this session failed to connect: "ENOENT: no such file or directory, posix_spawn '/Applications/Pen.app/Contents/Resources/app.asar.unpacked/out/mcp-server-darwin-arm64'". The installed path no longer matches the app name or layout. The MCP name inside the server is still "pencil" per docs.
- Google Stitch: official docs (stitch.withgoogle.com/docs/mcp/setup) render only via JavaScript; I could not read them. Endpoint and API-key header come from third-party search summaries. Mark as unverified.
- Canva MCP: canva.com help pages were blocked (Cloudflare challenge). The endpoint and "free on every Canva plan" claims come from third-party summaries. Canva's own Dev MCP page documents a different, local server for building Canva apps. The unified-SDK banner says "The Canva Apps SDK, Connect APIs, and MCP are now unified in the Canva Developers SDK."
- v0: API plan requirement ("Premium") is from third-party posts only. Not verified.
- Figma: the seat/plan requirement (Dev/Full seat) and the rate-limit numbers were not retrievable (the page redirected). Not verified.
- Mobbin MCP install command and endpoint: not found on the pages fetched. The tool surface in this session shows it is connected, but the install path is unverified.
- Claude Artifacts: evidence is the harness's own Artifact tool, not a public doc. No external source was fetched.
- SF Symbols and Icon Composer: no MCP or CLI found; "manual only" is an absence claim, not proven.
- Gemini image quota and price: not checked. Gemini key requirement is standard but I did not quote a page line for it.

### Implications
- A portable bundle can rely on three agent-drivable paths with no account: XcodeBuildMCP (iOS), Playwright MCP, Chrome DevTools MCP. They power the screenshot-and-critique loop.
- Figma, Mobbin, v0, Canva, Stitch each need an account; Mobbin needs a paid plan; Figma canvas writes are beta and will become paid. Make each optional and detect availability.
- Pen.dev local MCP depends on a running desktop app; the failing connection here shows the bundle must fail gracefully when it is absent.
- Image generation (Gemini) needs an API key and has watermarking; treat it as optional asset generation, never a build dependency.
- SF Symbols and Icon Composer are manual Apple apps; the agent can reference symbol names but cannot drive the apps.
- Record each tool's live URL and re-check names at run time; pencil.dev to pen.dev and WhisperKit to argmax-oss-swift both changed.
