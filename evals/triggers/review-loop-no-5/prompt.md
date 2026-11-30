---
description: review-loop should not trigger, expected no skill
tags: [trigger, review-loop, should-not-trigger]
max_turns: 6
timeout_seconds: 240
allowed_tools: [Skill, Read, Glob, Grep]
---

Review this function for bugs: func mean(_ xs: [Double]) -> Double { xs.reduce(0, +) / Double(xs.count) }
