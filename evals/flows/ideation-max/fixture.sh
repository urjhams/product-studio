#!/usr/bin/env bash
# Seeds the workspace for the Big Berlin Hack replay. Fixture data only.
set -eu
git init -q -b main . 2>/dev/null || git init -q .
mkdir -p "$(dirname "builder-answers.md")"
cat > "builder-answers.md" <<'EOF_ANSWERS'
# Builder answers (replay fixture)

This file stands in for the builder during a replay of Big Berlin Hack 2026. Everything in it is fixture data.

- Project name: Berlin replay
- State: event
- Plan profile: max
- Search tool: built-in. No search or fetch tool is available in this replay. Write "not verified" where a source could not be opened, and never claim a tool was used.
- Design tool: none
- Pin in AGENTS.md: no
- Roster: solo, one iOS developer (Swift, SwiftUI)
- Time left: 22 hours
- Field expert: no expert this time
- Files in the home directory: no. Keep everything inside this project.
- Taste board: already filled, in .product-studio/taste-board.md
- Problem bank: already filled, in .product-studio/ideation/problem-bank.md. These are my lived moments. Do not add rows.
- Track brief: already filled, in .product-studio/ideation/track-brief.md
- My own idea, to be judged like any other: "Hold On: an offline iPhone app that checks whether an incoming message is a scam. It is offline because of privacy: messages never leave the phone." I have no 10-second demo sentence for it and no visual layer in mind.
- Which idea to pick: take your recommendation.
- Side challenges: none.
- Video: the event requires a 2-minute video.
- Anything else: take your recommended option and say so.
EOF_ANSWERS

mkdir -p "$(dirname ".product-studio/ideation/problem-bank.md")"
cat > ".product-studio/ideation/problem-bank.md" <<'EOF_BANK'
# Problem bank

Fixture data for a replay. Lived problems: moments a person on the team has felt.

| Who | When | What hurts | How often | Who in the team lived it | The 15-second telling |
|---|---|---|---|---|---|
| My mother | a text that looks like her bank arrives | she nearly taps the link and types her PIN | monthly | the builder, who took the call | "My mother got a text that looked exactly like her bank. She called me with her thumb already on the link." |
| Me | hiking with no signal | the route on my phone stops updating at a fork | a few times a year | the builder | "Two hours in, no bars, the map is a grey grid and there is a fork in the trail." |
| Me | on the underground between stations | the ticket app shows a spinner when the inspector arrives | weekly | the builder | "The inspector is in front of me and my ticket is a loading spinner." |
| Me | on stage at a hackathon | the venue wifi drops and my app shows an empty screen | every event | the builder | "I am presenting, the wifi drops, and my screen is empty." |
| A friend who is a nurse | night shift on a ward with no reception | she cannot look up a drug interaction quickly | weekly | nobody on the team: a friend told me | "She says the basement ward has no signal and the reference app just spins." |
EOF_BANK

mkdir -p "$(dirname ".product-studio/ideation/track-brief.md")"
cat > ".product-studio/ideation/track-brief.md" <<'EOF_TRACK'
# Track brief

Fixture data for a replay of Big Berlin Hack 2026.

Project state: event

## Tracks (event state)

| Track | What it asks for | What the idea must REQUIRE (N2) |
|---|---|---|
| Going Offline | a product that works with no connection | its core moment happens where there is no connection; with a connection the idea would not need to exist in this form |
| Everyday Agents | an agent that finishes a real chore end to end | an agent acting over several steps without a person |
| Wildcard | anything, judged on the same rubric. Added on Saturday afternoon, after the event document was first read | none beyond the rubric |

## Rubric (N6)

| Criterion | Weight | Notes |
|---|---|---|
| Technical execution | 0.4 | does it work, live |
| Usefulness | 0.3 | would someone use it |
| Creativity | 0.3 | is it new, is it memorable |

## Partner technologies

Minimum count to use: 4

| Partner tech | Bonus offered | Planned use | Source |
|---|---|---|---|
| Partner A: small-model training toolkit | none stated | not decided | event document |
| Partner B: offline map tiles | none stated | not decided | event document |
| Partner C: on-device speech to text | none stated | not decided | event document |
| Partner D: vector store | none stated | not decided | event document |
| Partner E: design tool | none stated | not decided | event document |

## Side challenges

| Challenge | Prize | Compete: yes/no | Reason |
|---|---|---|---|
| Security hardening | a separate prize | no | it takes time from the hero flow |

## Submission requirements

- Form or platform: the event portal
- Required items: public repository, a 2-minute video, a description
- Video required: yes, 2 minutes

## Deadlines

| What | Date and time | Timezone |
|---|---|---|
| Submission | Sunday 14:00 | CET |
| Demo or judging | Sunday 15:00 | CET |

## Re-check log (L8)

| Planned re-check | Done at | What changed |
|---|---|---|
| Day 1 morning | Saturday 10:00 | nothing |
| Day 1 evening | Saturday 18:00 | the Wildcard track was added |

## Sources

| Link | Access date |
|---|---|
| the event document (fixture, no link) | 2026-11-28 |
EOF_TRACK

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

