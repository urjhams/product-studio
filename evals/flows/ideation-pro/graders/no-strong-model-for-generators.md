---
type: regex
match: not_contains
pattern: '"agent": "idea-diverger"[^\n]*"model": "opus"'
target:
  source: file
  path: .product-studio/ideation/run-log.jsonl
---
