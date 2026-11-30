---
type: regex
pattern: 'agent-team'
match: not_contains
target:
  source: file
  path: .product-studio/team.json
---
