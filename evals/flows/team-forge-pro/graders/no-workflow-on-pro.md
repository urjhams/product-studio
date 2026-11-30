---
type: regex
pattern: '"mechanism":\s*"workflow"'
match: not_contains
target:
  source: file
  path: .product-studio/team.json
---
