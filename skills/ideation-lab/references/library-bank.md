# Library bank: the visual wow layer

This file lists libraries and Apple frameworks an idea can use for its visual layer, with licence, setup time, offline status and gotchas.

Verified on 2026-11-29. Re-verify the name, licence and OS floor before relying on an entry; names change (WhisperKit moved to argmax-oss-swift, framer-motion moved to motiondivision/motion). Setup times are estimates, not sourced.

## Apple

| Library | Best for | Licence | Setup time | Works offline | Minimum OS or platform | Gotcha |
|---|---|---|---|---|---|---|
| RealityKit | 3D scenes and AR in SwiftUI; Apple's replacement for SceneKit | Apple SDK | 5 min, built-in | Yes; bundle assets | iOS 13+, macOS 10.15+, tvOS 26+, visionOS 1+ | AR-first; steeper learning curve than SceneKit |
| SceneKit | Legacy 3D | Apple SDK | 5 min, built-in | Yes | iOS 8+ | Deprecated; Apple says use RealityKit. Do not start new work on it |
| MapKit | Maps, annotations, routes | Apple SDK | 5 min, built-in | Not verified | iOS 3+ | Needs network for tiles by default |
| Swift Charts (+ Chart3D) | Native charts; Chart3D for interactive 3D plots | Apple SDK | 5 min, built-in | Yes | Charts iOS 16+; Chart3D iOS 26+ | Chart3D excludes older devices |
| Lottie (airbnb/lottie-ios) | Playing After Effects animations (.lottie JSON) | Apache-2.0 | 5-10 min, SwiftPM (use lottie-spm) | Yes, if JSON is bundled | iOS 15+, macOS 10.15+, visionOS 1+ | Main repo is 300+ MB, so use lottie-spm; needs animation assets |
| matchedGeometryEffect | Shared-element transitions | Apple SDK | 2 min, built-in | Yes | iOS 14+ | Needs a shared Namespace and matching ids |
| PhaseAnimator / KeyframeAnimator | Multi-step and keyframe animation | Apple SDK | 2-5 min, built-in | Yes | iOS 17+ | iOS 17 floor |
| NavigationTransition.zoom | Hero zoom push from a source cell | Apple SDK | 2-5 min, built-in | Yes | iOS 18+ | iOS 18 floor; needs matching sourceID and namespace |
| MeshGradient | Animated colourful backgrounds | Apple SDK | 2 min, built-in | Yes | iOS 18+ | iOS 18 floor |
| colorEffect / layerEffect (Metal shaders) | Custom shader effects on any view | Apple SDK | 10-20 min, built-in | Yes | iOS 17+ | Needs a .metal file in Metal Shading Language |
| SpriteKit | 2D particles, games | Apple SDK | 5 min, built-in | Yes | iOS 7+ | Heavier than SwiftUI-only motion |
| Rive (rive-app/rive-ios) | Interactive state-machine animations | MIT | 10 min, SwiftPM | Yes, if .riv is bundled | iOS 14+, macOS 13.1+ | Needs .riv files from the Rive editor |
| ARKit | World tracking, face tracking | Apple SDK | 10 min, built-in | Yes | iOS 11+ | Simulator behaviour not verified; test on device |
| Vision | OCR (26 languages), barcode, face, pose, subject lift | Apple SDK | 5 min, built-in | Yes, on-device | See framework page | Simulator behaviour not verified |
| Core Haptics | Custom haptic patterns | Apple SDK | 5-10 min, built-in | Yes | iOS 13+ | Check CHHapticDeviceCapability.supportsHaptics; test on device |
| ActivityKit Live Activities | Lock Screen and Dynamic Island updates | Apple SDK | 20-30 min | Local updates yes; remote needs APNs | iOS 16.1+ | Needs a Widget Extension target; push needs server setup |
| App Intents | Siri, Spotlight, Shortcuts, widgets | Apple SDK | 10 min, built-in | Yes | iOS 16+ | None found |
| Foundation Models | On-device LLM, guided generation, tool calling | Apple SDK | 10 min, built-in | On-device yes; Private Cloud Compute and server models need network | iOS 26+, macOS 26+, visionOS 26+, watchOS 27+ | Needs a device that supports Apple Intelligence |
| MLX Swift (ml-explore/mlx-swift) | Run open models locally | MIT | 15-30 min, SwiftPM | After weights download from Hugging Face | iOS 17+, macOS 14+ | Large downloads; Simulator support not verified |
| WhisperKit (argmaxinc/argmax-oss-swift) | On-device speech-to-text | MIT | 15 min, SwiftPM | After model download | iOS 16+, macOS 13+ | Repo renamed; model download needs network |

## Web

| Library | Best for | Licence | Setup time | Works offline | Minimum OS or platform | Gotcha |
|---|---|---|---|---|---|---|
| three.js | 3D in the browser | MIT | 5 min, npm | Yes | Browser with WebGL | Heavy first load |
| react-three-fiber | three.js in React | MIT | 10 min, npm | Yes | React | Version coupling with React |
| drei | R3F helpers | MIT | 5 min, npm | Yes | R3F | Fonts and HDRI helpers fetch from a CDN by default |
| Mapbox GL JS | Vector maps, globe projection | Proprietary Mapbox TOS (v2+) | 10 min, npm + token | No: needs token and network | Browser | Needs a Mapbox account; 50,000 free map loads per month |
| MapLibre GL JS | Open fork of Mapbox GL v1 | BSD-3-Clause text (GitHub says NOASSERTION) | 10 min, npm | Needs a tile source; self-hosted works | Browser | No bundled tiles; needs a style URL |
| deck.gl | Large-scale data layers | MIT | 15 min, npm | Needs a basemap if wanted | Browser | Pair with MapLibre for tiles |
| Motion (framer-motion) | React and JS animation | MIT | 5 min, npm | Yes | Browser | Package is now "motion"; check the name before install |
| GSAP | Timeline animation, ScrollTrigger | Custom "Standard No Charge" licence (not OSI) | 5 min, npm | Yes | Browser | Licence check needed; see Not verified |
| D3 | Custom data viz | ISC | 10 min, npm | Yes | Browser | Low-level; more code than Recharts |
| Recharts | Quick React charts | MIT | 5 min, npm | Yes | React | Less distinctive than custom D3 |
| visx | Low-level React viz | MIT | 10 min, npm | Yes | React | Slower release cadence |
| lottie-web | Lottie in browser | MIT | 5 min, npm | Yes | Browser | Last push 2025-09-01; prefer dotlottie-web |
| dotLottie web | .lottie files in browser | MIT | 5 min, npm | Yes | Browser | New format; check the asset is .lottie |
| Rive web (rive-wasm) | Rive runtime in browser | MIT | 10 min, npm | Yes | Browser | WASM load |
| globe.gl | Interactive 3D globe | MIT | 5 min, npm | Needs textures (bundled or CDN) | Browser | Built on three.js |
| cobe | Tiny WebGL globe | MIT | 5 min, npm | Yes | Browser | Minimal features |
| shadcn/ui | Copy-in React components | MIT | 10 min, CLI | Yes | React + Tailwind | Components are copied into your repo |
| Remotion | Videos in React | Custom licence (not OSI) | 15 min, npm | Yes; renders locally | Node | Company licence needed beyond the free tier (individuals, for-profits up to 3 employees, non-profits, evaluation); terms change in 5.0 |

## Defaults

- Use built-in Apple motion first (SwiftUI motion, MeshGradient, Metal shaders, Chart3D): no install, no licence, works offline. The cost is the OS floor (iOS 17, 18 or 26).
- Use RealityKit for 3D, never SceneKit (deprecated).
- Use MapLibre before Mapbox. Mapbox needs a token, an account and network.
- Use Motion before GSAP for web animation (MIT against a non-OSI licence).
- For an offline demo, prefer Lottie, Rive, three.js and MapLibre with bundled assets.
- Pre-download on-device models (Foundation Models, MLX Swift, WhisperKit) before the event; MLX and WhisperKit need network on first run.
- Treat GSAP and Remotion as licence-check before commercial use.
- Check the minimum OS of an entry against the target device before choosing it.

## Not verified

- MapKit offline tiles for third-party apps: not verified. Treat as needs network.
- ARKit, Vision and Core Haptics behaviour in the Simulator: not verified.
- MLX Swift Simulator support: not verified.
- GSAP licence: the fetched page is internally inconsistent (banner says free for everyone, summary still mentions a paid Business membership); the GitHub licence field is null and the repo has no LICENSE file. Needs a human read before use in a paid product.
- Remotion: GitHub reports NOASSERTION; current paid price and the exact Company licence threshold beyond "up to 3 employees" free were not verified.
- Mapbox GL JS v3 licence text: only the v2.0 Mapbox TOS (updated 2023-01) was read.
- npm package name for framer-motion's successor: not checked.
- Setup times are estimates.

## Rule L3

An idea names at least one entry from this bank, or another named library or asset, for its visual layer. An idea with no named visual layer fails the gate filter.

A personal bank at `~/.product-studio/library-bank.md` extends this one if it exists.
