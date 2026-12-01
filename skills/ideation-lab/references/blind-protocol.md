# The blind protocol

1. Seal the builder's rough idea first (step 1, *Seal*). `ideation.py log` refuses a generator until the seal exists, and `check` fails when the seal is not earlier than the first generator.
2. Write every generator's brief before any generator runs. A brief has: one lens, one far-field domain (every generator gets one, each a different one), one or two constraints, and the paths of the problem bank, the track brief, `references/library-bank.md` and `references/divergence.md`. Nothing else.
3. Log each run before it starts: `python3 scripts/ideation.py log idea-diverger --lens <lens> --inputs <paths> --output .product-studio/ideation/ideas/<lens>.md --model <model> --effort <effort>`. Inside `.product-studio/` a generator may be handed only `ideation/problem-bank.md` and `ideation/track-brief.md`, and no folder anywhere. The script refuses anything else, and a lens that is not one of the four.
4. Run the generators, each in a fresh context. `max`: in parallel. `pro`: one after the other, with the briefs already written, so the first list cannot leak into the second brief.
5. Save each answer to `ideas/<lens>.md` exactly as returned. Do not fix, merge, reorder or deduplicate.
6. Only then log and run the critic, with every list in its inputs.

Lenses: `user-pain`, `tech-leverage`, `cross-domain`, `visible-first`. A rerun of a lens takes the lens name with `-2` (up to `-9`): its list is `ideas/user-pain-2.md` and its ideas are `user-pain-2-1`, `user-pain-2-2` and so on. On `pro`, run `user-pain` then `tech-leverage`. The techniques and the evidence behind this design are in `references/divergence.md`. On a host without fresh-context subagents, run each lens in its own session, and write in the run log that independence was not guaranteed.
