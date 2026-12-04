# The agents and the blind protocol

The table of the agents, the model and effort rule and the blind protocol, moved out of `SKILL.md`. Read before any agent is spawned.

| Agent | Job | Never |
|---|---|---|
| `idea-diverger` | One instance per lens. Five to seven one-line ideas, each with its problem row, its 10-second demo sentence and a named visual layer. | Sees another generator's ideas. Ranks or filters. |
| `idea-critic` | Reads every list. Applies the four gates and L2 to L5. Counts distinct domains. | Adds, merges or improves an idea. |
| `idea-completer` | One instance per finalist. Writes the ceiling sheet and the leverage map and answers the critic's objection. | Replaces the idea it was given. |
| `expert-<slug>` | A field expert forged for this project. Researches the field and gives a sourced verdict on the finalists. | Adds an idea. States a claim without a source. |

In Claude Code with the plugin, the first three are `product-studio:idea-diverger`, `idea-critic` and `idea-completer`. On another host, give the body of the file in `agents/` to a fresh context as the brief.

**Model and effort are chosen before the brief is written.** Read them from `studio.py show capabilities.budget.roles` and set both on every spawn. The bundled definitions carry the `pro` values, so nothing runs on a strong model by accident.

## The blind protocol

Seal the builder's rough idea first: `ideation.py log` refuses a generator until the seal exists. Write every brief before any generator runs, log each run before it starts, run each generator in a fresh context, save each answer exactly as returned, and only then run the critic. Lenses: `user-pain`, `tech-leverage`, `cross-domain`, `visible-first`; on `pro`, run `user-pain` then `tech-leverage`. The full protocol, with the log command and the rerun naming, is in `references/blind-protocol.md`: read it before writing the briefs.
