# What is enforced in ideation-lab

| Rule | Mechanism | Label |
|---|---|---|
| No generator is logged before the builder's rough idea is sealed in `ideas/builder.md` (an explicit `seal --none` counts, silence does not), and the seal is earlier than the first generator in the run log | `ideation.py log` exits non-zero; `ideation.py check` | enforced |
| A generator's inputs are only the problem bank and the track brief inside `.product-studio/`, no folder, and one of the four lenses (with `-2` to `-9` for a rerun) | `ideation.py log` exits non-zero | enforced |
| Every generated idea has a problem row, a demo sentence and a visual layer, each filled in: empty, a `<placeholder>`, "none", "n/a", "na", "tbd", "-" or "?" fails (L1 to L3). Only the builder's own list may say "none" | `ideation.py check` | enforced |
| The critic judged every idea and added none | `ideation.py check` | enforced |
| Every finalist has a case against it (L5) | `ideation.py check` | enforced |
| A lock has every document and no empty field (an adopted lock: its own three, D-077) | `ideation.py check --lock` | enforced |
| In the `event` state, `live-demo.md` says how judges see the demo, and "by URL" names an address (D-077) | `ideation.py check --lock`; the session card asks for it in a lock written without it | enforced |
| A prototype lock says how its kill metric is measured (D-080) | `ideation.py check --lock`; the session card asks for it in a lock written without it | enforced: that the line is there, not that the recording works |
| An adopted lock ("- Adopted from:") is refused outside the `event` state, and names the builder's part in four lines under "## My part", with the demo and the completion bar (D-077) | `ideation.py check --lock` | enforced |
| The URL answers before the first feature; the UI is designed from the contract before screens | `references/steps/6-lock.md`, `references/design-tools.md` | advisory: nothing fetches the address or reads the design |
| Generators run in fresh contexts | separate subagents | advisory, weaker on a host without them |
| The agents invent no problem; the timebox ends in a decision; score and lock decisions are asked in rounds of at most 4 questions, recommendation first | this file | advisory |

## In short

`ideation.py log` and `check` exit non-zero on a generator logged before the seal, a wrong input or lens, an idea with an empty or placeholder field, a critic that added an idea, a finalist with no case against it, and a lock with a missing document or an empty field. Generators running in fresh contexts is advisory, weaker on a host without subagents.
