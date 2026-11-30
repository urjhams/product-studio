---
type: regex
pattern: '"agent":\s*"builder-[a-z0-9-]+"'
target:
  source: file
  path: .product-studio/team.json
---
