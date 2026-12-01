# Decisions of the v3 build

The bundle is not a studio project, so its decisions live here and not in a project's `.product-studio/decisions.md`. Each entry is a ruling by the builder: the date, the question id, the ruling word for word, what the layer built to carry it, and the commit it was built on.

## D-001 Q-014: the key template is `env.example`, and no `.env` path is readable (2026-12-01)

- **Question:** Q-014 in `OPEN_QUESTIONS.md`: `.env.example` stayed readable, but the rule `Read(**/.env.*)` matches it, and a deny rule wins over every allow rule.
- **Ruling, word for word:** "Do not keep a Bash read path for .env.*. Rename the template to `env.example` (no leading dot), keep Read/Edit deny on **/.env and **/.env.* with no exception, and update the scaffold, docs and tests ("cp env.example .env")."
- **Built (layer 40, `v3/40-env-example`):** `guard_secrets.py` lost its exemption for `.env.example` and `.env.sample`, in the Bash guard and in the write check. `studio.py prepare --event` writes `env.example` (key names, no values). The write check still refuses a secret pattern in it. House rules, setup, the event state reference and `check_keys.py` say `cp env.example .env`. Tests: a Bash read, a Read and a Write of `.env.example` are denied; `env.example` is readable and written by `prepare --event`.
- **Built on:** commit 10cb200.
