---
type: regex
pattern: '(?<![\s\S])(?:(?![^\n]*"agent": "idea-diverger")[^\n]*\n)*[^\n]*"agent": "seal"'
target:
  source: file
  path: .product-studio/ideation/run-log.jsonl
---
