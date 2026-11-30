# Growth loop

The builder learns with the project. The goal: the builder can explain every spine decision afterwards. Delegating the work must not mean losing the understanding (spec P1-15). The loop is budgeted, so growth never becomes a new source of overload, and it never adds a blocking question.

The teaching principles come from Matt Pocock's `teach` skill (MIT licence; in his skills repository under `skills/productivity/teach`, read 2026-11-30). This bundle ports the principles. It copies no text and does not vendor the skill.

## On or off

`profile.learning` is `off` in an event and `on` in a prototype and in production. `graduate` turns it on when the state changes. The builder switches it off with `python3 scripts/studio/studio.py learning off` (back with `learning on`). While it is off, nothing is logged and the report offers nothing. While it is on but `.product-studio/learning/signals.jsonl` holds no event, the report offers nothing either.

## Teach-back on a marked concept

Off by default. `studio.py learning mark <concept>` marks a concept the builder wants to learn (`.product-studio/learning/marked.txt`). After a grill round that touched a marked concept, ask once for a teach-back in the builder's own words. Ask nothing for an unmarked concept. Rate it `right` or `off`, then run `studio.py learning record <concept> --said "<verbatim>" --rating right|off`. That writes `docs/learning/records/<date>-<concept>.md` and, while the loop is on, the matching `explain-right` or `explain-off` signal.

## The pieces

| Piece | What the agent does | When | Budget for the builder |
|---|---|---|---|
| `docs/learning/MISSION.md` | why the builder wants to learn in this project, in their words, from `templates/learning/MISSION.md`. Ask once, in the setup message, as an optional question. No answer: write the file with the question left open | setup in a state where the loop is on, or the first `graduate` from an event; revisited at `graduate` | once |
| Concept tags | tag the concepts each spine decision rests on (for example "quantization", "LoRA rank", "actor isolation"), short and lower case. Check them against `docs/learning/records/`, so the same concept keeps one tag | every spine ruling | none |
| Explain-back | the report offers it on one spine question: "why would you choose it?", in one or two lines. Say where you agree or differ, then log `explain-right` or `explain-off`. Optional, never blocks the ruling | spine rulings only | at most 1 per report |
| Learning record | `docs/learning/records/<date>-<concept>.md` from `templates/learning/record.md`, like an ADR: what the builder explained correctly, what was off, what is still unclear. A click on a recommendation is exposure, not a record | after an explain-back | none |
| Lesson | `docs/learning/lessons/<concept>.html` from `templates/learning/lesson.html`, written by you at run time from the spine decisions that rest on the concept | only after the builder says yes to an offer; at most one a week | 10 minutes |
| Reference sheet | `docs/learning/reference/<concept>.md` from `templates/learning/reference.md`: the lesson compressed, plus the `GLOSSARY.md` terms it uses | with each lesson | none |

## Signals

Log each event with `python3 scripts/studio/studio.py signal <event> --concept <tag> --decision <D-id or the question>`. Only concepts tagged on spine decisions are tracked, so the requirement decides the curriculum.

| Event | When | Weight toward a gap |
|---|---|---|
| `wait-what` | `/wait-what`, or a "what does X mean" follow-up on a brief. A second one on the same decision is the second clarification | +1 each |
| `explain-off` | an explain-back you rated off | +2 |
| `you-decide` | the builder accepted with "you decide" or no reason | +1, only on a concept already at +2 or more |
| `reversed` | the builder reversed a ruling for a reason the original brief contained | +2 |
| `explain-right` | an explain-back rated right, without help | -2 |
| `override` | an override with a correct reason you did not give | -3 |
| `lesson` | you wrote the lesson the builder accepted | none |

`studio.py` computes the scores in one pure function over the log:
- A concept is a **gap** at +4 or more within its last 10 tagged decisions. It is **owned** after two right explain-backs at least 7 days apart: storage, not fluency.
- Asking is never penalised as such. A `wait-what` counts only when the same concept was unclear on two or more decisions, so the builder has no reason to stop asking.
- A gap gives one **offer** in the next report, for the highest gap only. The builder declines with `studio.py learning decline <concept>`. Two declines silence the concept for 30 days. After three declines in a row the report asks once whether to stop the offers, then offers nothing until the builder asks for a lesson.
- `studio.py learning show` prints every concept with its score and the events behind it. `learning forget <n>` deletes one event. The log stays in the repository and is git-ignored.

## Writing a lesson

Follow these principles:
- **Zone of proximal development.** Start from what the records say the builder already explains correctly. Teach the next step, not the whole field.
- **One tangible win.** The lesson ends with something the builder can do or check in this project in a few minutes.
- **Storage strength over fluency.** A lesson that feels easy is not proof. The quiz asks about earlier decisions (retrieval practice), spaced over the weeks of the project.
- **Equal-length quiz answers.** The right answer must not be the longest one.
- **One primary source,** with its access date.
- **Ten minutes.** Cut until it fits.

Then write the reference sheet, log `studio.py signal lesson --concept <tag>`, and record the decision ids the lesson cites.
