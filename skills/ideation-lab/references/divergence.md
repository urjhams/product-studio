# Divergence: how the blind idea generators work

This file tells the ideation-lab skill how to run the idea generators and why they are built this way.

## Why generators are blind and separate from the critic

- Independent generation beat interactive brainstorming: Mullen, Johnson & Salas (1991), doi:10.1207/s15324834basp1201_1 (meta-analysis); Girotra, Terwiesch & Ulrich (2010), doi:10.1287/mnsc.1090.1144 (individuals first, then together; building on others' ideas was counterproductive).
- Seeing others' ideas narrows the field: Kohn & Smith (2011), doi:10.1002/acp.1699, found fewer idea domains, with no change in idea count. Jansson & Smith (1991), doi:10.1016/0142-694X(91)90003-F, found fixation on a shown example, with mixed replications.
- Language models fixate too: early outputs constrain later ones within one context (Deng, Brucks & Toubia 2026, arXiv:2602.20408). Dense agent communication speeds premature convergence (Chen et al. 2026, arXiv:2604.18005).
- Parallel samples from one model are less diverse than human groups; chain-of-thought prompting closes much of the gap (Meincke, Mollick & Terwiesch 2024, arXiv:2402.01727).
- Selection is the weak step: people picked no better than chance (Rietzschel, Nijstad & Stroebe 2006, doi:10.1016/j.jesp.2005.04.005). Splitting generation from selection does not fix this. The critic needs explicit criteria.
- The evidence is partial. Most of the language-model results are preprints on one task each. No study tests this exact design (blind generators plus a separate critic) against a single agent. Call the design "supported by partial evidence", never "proven".

## Run rules

| Rule | Detail |
|---|---|
| Fresh context | Each generator runs in a fresh context. |
| Blind | Never show a generator another generator's output. |
| One lens | Each generator gets one lens (below). |
| Conditioning | One far-field analogy domain and one or two constraints. Never more: several constraints at once hurt (Medeiros, Partlow & Mumford 2014, doi:10.1037/a0036210). |
| Think first | The generator writes a short reasoning step, then the list. |
| Batch | 5 to 7 one-line ideas per call. |
| Quantity first | No self-filtering and no critique while generating. |
| Demo sentence | Every idea ends with its 10-second demo sentence: what the judge sees in the first 10 seconds. |
| Problem source | The problem comes from the problem bank. A generator never invents one. |

## The four lenses

**user-pain.** Starts from an entry in the problem bank. Asks who feels this, when, and what they do today. Ideas fix one painful moment.

**tech-leverage.** Starts from the library bank (`library-bank.md`) and the partner or sponsor technology. Asks what this technology makes newly possible, then finds a problem from the problem bank that it fits.

**cross-domain.** Transplants a solution from an unrelated field onto a problem from the problem bank. The generator is given one far-field domain and names what carries over and what does not.

**visible-first.** Starts from a striking visible moment, then works back to a lived problem from the problem bank. If no real problem sits behind the moment, the idea is dropped.

On the `pro` plan profile, run two lenses: user-pain, then tech-leverage, one after the other. On `max`, run all four.

## The six techniques

| Technique | Instruction to a generator | Example | Evidence |
|---|---|---|---|
| Constraint flips | "Take the usual constraint and flip it: no screen, no network, one tap, 10 seconds." | Meal planner with no screen: voice only. | Partial. Constraints help up to a point, then hurt (Haught-Tromp 2017, doi:10.1037/aca0000061; Medeiros et al. 2014). Both abstracts were seen only as search excerpts. |
| Cross-domain transplant | "Solve this problem the way <far-field domain> does." | Queue anxiety solved like air-traffic slots. | Supported. Dahl & Moreau (2002), doi:10.1509/jmkr.39.1.47.18930; Chan et al. (2011), doi:10.1115/1.4004396: far-field, less-common examples raised novelty, with a fixation risk. Product-design samples. |
| Inversion | "Write the worst idea for this problem, then flip each flaw into a feature." | Worst: an alarm that gets louder when you are late. Flip: a calm nudge that learns your slow mornings. | Unproven. Only a small classroom study and practitioner blogs were found; no controlled comparison. |
| "How would this be visible?" | "Name the one moment a judge sees this work. Write it as a 10-second demo sentence." | Receipt scanner: the total appears as you point the camera. | Unproven as a creativity method. Judging guides stress a visible, working demo (Devpost 6-tips page; MLH standard rules), which is a reason to ask, not a measured effect. |
| Persona swap | "Answer as <persona> with a different job and habits." | Night-shift nurse instead of student. | Partial. Persona conditioning raised diversity in preprints (Deng et al. 2026; Ueda et al. 2025, arXiv:2507.08350; Doudkin et al. 2025, arXiv:2510.15568, a company white paper, weak). Human evidence is indirect (Hoever et al. 2012, doi:10.1037/a0029159, team perspective taking). Persona alone amplified fixation until paired with chain-of-thought (Deng et al.). |
| 10x the scope, then cut | "Imagine this for a million users, then keep the one slice a single person can demo." | City-wide transit helper cut to one stop's live board. | Unproven. No source in the evidence file. |

## Measuring the result

- Count distinct idea domains, not ideas. Fixation cuts domains and leaves volume unchanged (Kohn & Smith 2011).
- If two lists share most domains, the lenses were not different enough. Rerun one with a different far-field domain.
- Log the domain count per lens in `.product-studio/ideation/ideas/<lens>.md` so the user can see whether the generators differed.

## What is unproven

Do not present these as science.

- Inversion ("worst idea"): no controlled comparison found.
- SCAMPER-style prompt lists: expert study found they both help and anchor (Moreno et al. 2014, DESIGN 2014); other studies are small student samples.
- Persona swap for one ideator: no direct human study opened.
- Osborn's deferment of judgment: thin evidence; Diehl & Stroebe (1987), doi:10.1037/0022-3514.53.3.497, doubt evaluation apprehension as a cause of group loss.
- "How would this be visible?" and "10x the scope, then cut": no study.
- A separate language-model critic improving selection: no human-judged benchmark. Ueda et al. report feasibility gains from critic diversity only.
- Whether blind beats discussion for language models: mixed. Lu et al. (2024, arXiv:2405.06373) found multi-agent discussion helped on creativity tests, against Chen et al. above. Nijstad & Stroebe (2006), doi:10.1207/s15327957pspr1003_1, suggest others' ideas can help in a controlled second round. Treat a second round as an optional test.
