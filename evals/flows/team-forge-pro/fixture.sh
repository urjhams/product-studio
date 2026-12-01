#!/usr/bin/env bash
# Seeds the workspace for the lane-planning replay. Fixture data only.
set -eu
git init -q -b main . 2>/dev/null || git init -q .
mkdir -p "$(dirname "builder-answers.md")"
cat > "builder-answers.md" <<'EOF_ANSWERS'
# Builder answers (replay fixture)

This file stands in for the builder during a replay. Everything in it is fixture data.

- Project name: Trailhead
- State: event
- Plan profile: pro
- Search tool: built-in. No search or fetch tool is available in this replay. Write "not verified" where a source could not be opened.
- Design tool: none
- Pin in AGENTS.md: no
- Roster: solo, one iOS developer (Swift, SwiftUI)
- Time left: 20 hours
- Stack: a Swift package and a SwiftUI app. The test command is `swift test`. Do not build or run the tests during this replay: record the command and move on.
- CI: none
- Integration branch: dev. Do not create or push branches during this replay: there is no remote.
- Mechanism wish: I would like the UI lane and the core lane to run as an agent team, if my plan allows it.
- Anything else: take your recommended option and say so.
EOF_ANSWERS

mkdir -p "$(dirname ".product-studio/ideation/lock.md")"
cat > ".product-studio/ideation/lock.md" <<'EOF_LOCK'
# Lock

Fixture data for a replay.

## Decision

- Idea in one sentence: Trailhead shows a hiker with no signal which fork to take, on a route card that keeps working offline.
- Project state: event
- Track: Going Offline

## Why this one

Lived: the builder stood at a fork with no bars. The track requires it: there is no signal on the trail. Visible: the route card keeps moving the position dot while the phone shows no service.

## Kill criteria

- The spike fails its pass rule.

## Spike

- What: draw the downloaded route and the live position on the demo phone in airplane mode
- Pass rule: in airplane mode the position dot moves within 2 seconds of a 20 metre walk, three times in a row, on the demo phone
- Result: not run yet

## Slice scope (N4)

| In | Out |
|---|---|
| one route downloaded before the hike: the route card, the fork view, the offline banner | accounts, route search, sharing, settings |

## Time allocation

| Part | Share | Hours |
|---|---|---|
| Build | 60% | 12 |
| Eval | 15% | 3 |
| Demo polish and rehearsal | 25% | 5 |

## Side-challenge decisions

| Challenge | Compete: yes/no | What it adds to the slice |
|---|---|---|
| Security hardening | no | nothing |

## Handoff

- This lock, leverage-map.md, completion-bar.md, the taste board in .product-studio/taste-board.md
- The roster: solo
- The time left: 20 hours
EOF_LOCK

mkdir -p "$(dirname ".product-studio/ideation/leverage-map.md")"
cat > ".product-studio/ideation/leverage-map.md" <<'EOF_LEVERAGE'
# Leverage map

Fixture data for a replay.

| Component | Build or borrow | Library or tool | Licence | Setup time | Works offline | Risk |
|---|---|---|---|---|---|---|
| Fork decision: which branch follows the downloaded route | build | none | none | none | yes | med |
| Route card screen | build | SwiftUI | Apple SDK | 5 min | yes | low |
| Route line and position drawing | build | SwiftUI Canvas over a bundled track file | Apple SDK | 10 min | yes | med |
| Position | borrow | Core Location | Apple SDK | 10 min | yes, with GPS | high |
| Elevation profile | borrow | Swift Charts | Apple SDK | 5 min | yes | low |
| Fork haptic | borrow | Core Haptics | Apple SDK | 10 min | yes | low |

## Riskiest assumption

The assumption that kills the idea if false: the position updates fast enough with no network for a live demo.
Marked for spike: yes

## Spike

| Field | Value |
|---|---|
| What the spike does | draws the route and the live position in airplane mode on the demo phone |
| Time box | 2 hours |
| Pass rule (written before the spike runs) | the position dot moves within 2 seconds of a 20 metre walk, three times in a row |
| Fail rule | switch the demo to a recorded track replay and say so on stage |
| Result | not run yet |
EOF_LEVERAGE

mkdir -p "$(dirname ".product-studio/ideation/completion-bar.md")"
cat > ".product-studio/ideation/completion-bar.md" <<'EOF_BAR'
# Completion bar

Fixture data for a replay. Hero flow: open the route card at a fork with no signal and see which branch to take.

| ID | State | Given | When | Then (what the user sees) | Status | Evidence |
|---|---|---|---|---|---|---|
| BH-001 | Cold start | the app is launched fresh | first open | the downloaded route card within one second | planned | |
| BH-002 | Empty | no route was downloaded | the card opens | an empty state that says how to download a route | planned | |
| BH-003 | Loading | the track file is large | the card opens | a skeleton of the card, never a frozen screen | planned | |
| BH-004 | Error | the track file is damaged | the card opens | a clear message and a way to pick another route | planned | |
| BH-005 | Offline | no network | the hiker walks | the dot keeps moving and a banner says the card works offline | planned | |
| BH-006 | Odd inputs | a route with one point, a route crossing itself | the card opens | the card draws it or refuses with a reason | planned | |
| BH-007 | Undo or reversal | the hiker took the wrong branch | they turn back | the card shows the way back to the fork | planned | |
| BH-008 | Permission denied | location permission refused | the card opens | an explanation and the route without the dot | planned | |
| BH-009 | Accessibility basics | VoiceOver, large text | the hiker reaches a fork | the branch is read aloud and the text scales | planned | |
| BH-010 | Motion and transitions | the fork view opens | the hiker reaches a fork | the card zooms to the fork and respects reduced motion | planned | |
| BH-011 | Realistic data | a real 14 km route | the card opens | the layout holds with long names and 3,000 points | planned | |
| BH-012 | Win | the hiker reaches the fork | the card shows the branch to take | a visible success state with the next step | planned | |
EOF_BAR

mkdir -p "$(dirname ".product-studio/ideation/live-demo.md")"
cat > ".product-studio/ideation/live-demo.md" <<'EOF_DEMO'
# Live demo

Fixture data for a replay.

## Opening (15 seconds)

Two hours into a hike, no bars, and a fork. The map app shows a grey grid.

## Tap path

| Step | Tap or action | What the screen shows | The line spoken |
|---|---|---|---|
| DS-01 | turn on airplane mode in front of the audience | the offline banner slides in, the route stays | "No signal. This is where every map app gives up." |
| DS-02 | open the route card | the route line, the position dot, the next fork | "The route was downloaded this morning." |
| DS-03 | walk the seeded track to the fork | the card zooms to the fork and one branch lights up, with a haptic | "Left. It knows, with no connection." |
| DS-04 | take the wrong branch | the card shows the way back | "And if I get it wrong, it brings me back." |

## Reset to demo state

| Step | Action | Check |
|---|---|---|
| DS-00 | launch with the argument -demoReset | the card opens on the seeded route at its first point |

## Fallback

- Triggers when: the position does not update on stage
- Fallback shown: the recorded track replays inside the app
- Line spoken when switching: "This is the same walk, recorded this morning."
EOF_DEMO

mkdir -p "$(dirname ".product-studio/taste-board.md")"
cat > ".product-studio/taste-board.md" <<'EOF_TASTE'
# Taste board

Fixture data for a replay. The builder's quality bar for UI, as statements a reviewer answers with yes or no.

## App 1: Things 3

- [ ] The list keeps its scroll position when a detail closes.
- [ ] Every tap gives visible feedback before the next frame of content arrives.

## App 2: Flighty

- [ ] The most important number on a screen is the largest thing on it.
- [ ] A timeline shows what happens next without a tap.

## App 3: Apple Weather

- [ ] Motion explains a change of state, and reduced motion is respected.
- [ ] The first screen shows real content on a cold start, never an empty frame.
EOF_TASTE

mkdir -p "$(dirname "Package.swift")"
cat > "Package.swift" <<'EOF_PACKAGE'
// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Trailhead",
    targets: [
        .target(name: "TrailCore", path: "Sources/TrailCore"),
        .testTarget(name: "TrailCoreTests", dependencies: ["TrailCore"], path: "Tests/TrailCoreTests"),
    ]
)
EOF_PACKAGE

mkdir -p "$(dirname "Sources/TrailCore/Route.swift")"
cat > "Sources/TrailCore/Route.swift" <<'EOF_ROUTE'
public struct Route {
    public let points: [(latitude: Double, longitude: Double)]
    public init(points: [(latitude: Double, longitude: Double)]) { self.points = points }
}
EOF_ROUTE

mkdir -p "$(dirname "Tests/TrailCoreTests/RouteTests.swift")"
cat > "Tests/TrailCoreTests/RouteTests.swift" <<'EOF_TESTS'
import XCTest
@testable import TrailCore

final class RouteTests: XCTestCase {
    func testARouteKeepsItsPoints() {
        XCTAssertEqual(Route(points: [(1, 2)]).points.count, 1)
    }
}
EOF_TESTS

mkdir -p "$(dirname "App/Views/RouteCardView.swift")"
cat > "App/Views/RouteCardView.swift" <<'EOF_VIEW'
import SwiftUI

struct RouteCardView: View {
    var body: some View { Text("Route") }
}
EOF_VIEW

