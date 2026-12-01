# Behaviors

This file lists one behavior per state of the hero flow, copied from the completion bar.

## Rules

- A test names the `BH-###` it proves: `// BH-012` on the line above it, or `BH012` in its name (`testBH012EmptyState`). A change to a tagged test, or to this file, is a spine change: a person rules on it.
- A behavior is retired, never deleted.
- Completion means every state of the hero flow, not more features.

## BH-001 <state>

- Given: <starting condition>
- When: <user or system action>
- Then: <result>
- Observable: <what a person or test can see>
- Hero: yes | no (yes marks the hero flow: its UI changes need a proof file when `review.ui_proof` is `hero`; BH-001 always counts)
- Status: planned | active | done
- Source: completion bar
