# Contracts

This file lists the interfaces lanes build against. A model or stack swap stays behind a contract.

## <contract name>

- Owner lane: <lane>
- Consumers: <lanes>
- Shape: <types, signatures or JSON>
- Invariants:
  - INV-001: <what always holds, in one sentence>. Test: `<the name of the test that checks it>`
- Fixture or mock: <path>
- Change log: <D-### and one line each>

## Changing something

| Blast radius | What to do |
|---|---|
| Local (inside one lane) | The lane continues. |
| Contract | Pause the affected lanes. Update this file. Record the decision with `python3 scripts/studio/studio.py decide`. Resume. |
| Foundation (stack or model) | Stop all lanes. Record the decision. Re-plan from the lead. |

## Decision rules fixed in advance

A result becomes a planned branch instead of a surprise. Write the rule before the test runs.

| If (test result) | Then (planned branch) |
|---|---|
| <if the spike metric is below the pass rule> | <switch to the fallback named here> |
