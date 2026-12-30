# Completion bar

This file lists every state of the hero flow, because depth beats breadth (L7): completion means every state, not more features.
<!-- Filled at lock by the builder with the session. Status and evidence are updated during build and eval. -->
<!-- Bar 3.13.0: BH-013, BH-014 and BH-015 are asked. A bar without this line was locked before, and keeps its rows. -->
<!-- Behavior ids BH-### are copied into docs/agent/BEHAVIORS.md. -->

A state that does not apply is written as "not applicable" in its row, and its ID and reason go in the Not applicable table below. `check --lock` fails a reason that is blank.

Status values: planned, built, verified. Evidence is a screenshot path or a test name.

| ID | State | Given | When | Then (what the user sees) | Status | Evidence |
|---|---|---|---|---|---|---|
| BH-001 | Cold start | <app freshly launched> | <first open> | <screen and timing> | planned | |
| BH-002 | Empty | <no data> | <hero flow screen opens> | <empty state with a next action> | planned | |
| BH-003 | Loading | <slow response> | <user starts the flow> | <loading feedback, no frozen screen> | planned | |
| BH-004 | Error | <request fails> | <user acts> | <clear message and a retry> | planned | |
| BH-005 | Offline | <no network> | <user acts> | <what still works, what says it needs a connection> | planned | |
| BH-006 | Odd inputs | <empty, very long, special characters, emoji> | <user submits> | <accepted or refused with a reason> | planned | |
| BH-007 | Undo or reversal | <an action done> | <user reverses it> | <state restored> | planned | |
| BH-008 | Permission denied | <permission refused> | <feature needs it> | <explanation and a path forward> | planned | |
| BH-009 | Accessibility basics | <screen reader, large text, contrast> | <user navigates the flow> | <labels read, text scales, contrast holds> | planned | |
| BH-010 | Motion and transitions | <screen change> | <user moves through the flow> | <transitions keep continuity, reduced motion respected> | planned | |
| BH-011 | Realistic data | <real-size, real-looking data> | <hero flow runs> | <layout holds with long names and many rows> | planned | |
| BH-012 | Win | <the user finishes the hero flow> | <the result arrives> | <a visible success state with the next step> | planned | |
| BH-013 | Comes back | <the user made something> | <the app is closed, killed or updated, then opened again> | <what they made is still there> | planned | |
| BH-014 | Twice or interrupted | <an action is running> | <it is pressed twice, the app goes to the background, or the connection drops> | <it happened once, and nothing is half done> | planned | |
| BH-015 | Someone else's data | <two accounts, each with its own data> | <one asks for the other's item by its id> | <refused, and nothing about the item is shown> | planned | |

In the prototype and production states, BH-001's Then is: value visible within N seconds of first launch (N from lock.md), no account, no key, sample data labelled. `check --lock` fails a Then without them.

BH-015 is only for a product with accounts: with none, list it below with that reason.

## Not applicable

| ID | Reason |
|---|---|
| <BH-###> | <why this state does not exist in this product> |

## Exit rule

The hero flow is complete when no row is "planned" and every applicable row is "verified" with evidence.
