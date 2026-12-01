# Decisions of the v3 build

The bundle is not a studio project, so its decisions live here and not in a project's `.product-studio/decisions.md`. Each entry is a ruling by the builder: the date, the question id, the ruling word for word, what the layer built to carry it, and the commit it was built on.

## D-001 Q-014: the key template is `env.example`, and no `.env` path is readable (2026-12-01)

- **Question:** Q-014 in `OPEN_QUESTIONS.md`: `.env.example` stayed readable, but the rule `Read(**/.env.*)` matches it, and a deny rule wins over every allow rule.
- **Ruling, word for word:** "Do not keep a Bash read path for .env.*. Rename the template to `env.example` (no leading dot), keep Read/Edit deny on **/.env and **/.env.* with no exception, and update the scaffold, docs and tests ("cp env.example .env")."
- **Built (layer 40, `v3/40-env-example`):** `guard_secrets.py` lost its exemption for `.env.example` and `.env.sample`, in the Bash guard and in the write check. `studio.py prepare --event` writes `env.example` (key names, no values). The write check still refuses a secret pattern in it. House rules, setup, the event state reference and `check_keys.py` say `cp env.example .env`. Tests: a Bash read, a Read and a Write of `.env.example` are denied; `env.example` is readable and written by `prepare --event`.
- **Built on:** commit 10cb200.

## D-002 Q-015: the sandbox is on in every state, and the event allowlist comes from the track brief (2026-12-01)

- **Question:** Q-015 in `OPEN_QUESTIONS.md`: a guard on the command text cannot be complete, and only the sandbox holds, yet an event, or a prototype without real user data, ran with no sandbox.
- **Ruling, word for word:** "As you proposed: sandbox on in every state where it can start; event and prototype warn and continue when it cannot; production stops (failIfUnavailable). Also: `prepare --event` pre-fills the network allowlist from the partner domains in track-brief.md."
- **Built (layer 41, `v3/41-sandbox-every-state`):** `profile.isolation.sandbox` is `on` or `required`. `on` in event and prototype: the scaffold writes `sandbox.enabled: true`, the allowlist and `failIfUnavailable: false`, and when the probe says the sandbox cannot start it prints one warning that names what is missing and continues. `required` in production: `failIfUnavailable: true`, and the scaffold stops, as before. A project file that says `recommended` or `on_real_user_data` loads as `on`. `prepare --event` reads `.product-studio/ideation/track-brief.md`, takes the host of every URL in the partner technology rows, adds each new host to `isolation.allowed_domains` (no wildcard, no host the brief lacks) and prints each one; with no track brief it prints that the allowlist holds only the defaults. Tests: IsolationTests and PrepareEventTests in `tests/test_studio.py`, the sandbox tests in `tests/test_modules.py` and `tests/test_scaffold.py`.
- **A reading, not the ruling:** a prototype with `isolation.real_user_data` true is `required`, because spec P0-6 says so and the ruling does not withdraw it.
- **Built on:** commit f61a8cb.

## D-003 Q-004: five lenses in production, and every constraint number has a check (2026-12-01)

- **Question:** Q-004 in `OPEN_QUESTIONS.md`: the slice gave production "all six" lenses, but production compiles five, and demo impact and validation impact belong to the event and the prototype.
- **Ruling, word for word:** "As you proposed: keep five lenses in production; demo-impact and validation-impact stay event/prototype only. Condition: every number in CONSTRAINTS.md must map to a check in the gate; validate_bundle.py (or the project gate) fails when a constraint has no check, instead of adding a lens."
- **Built (layer 42, `v3/42-constraints-have-checks`):** The README table and `production-state.md` say production runs five lenses and that the other two are event and prototype only. A row of `CONSTRAINTS.md` that carries a number must carry a check command. `studio.py constraints check` exits 1 and prints "no check for <id>: add its check command or remove the number" for each such row. `land.py` passes the rows on as `facts["constraints"]["no_check"]` and `merge_policy.py` makes each one a floor reason. `constraints init` writes a number only with a check command: a default it cannot check for the stack is written as `not set`, and `--set` without a check command is refused. A row with no number and no check stays a note (`unchecked`). Tests: ConstraintsTests in `tests/test_studio.py`, the constraints cases in `tests/test_merge_policy.py` and `tests/test_land.py`.
- **Built on:** commit eca3834.
