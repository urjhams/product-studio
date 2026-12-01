# Expert forge

How to create a field expert for one project, how to brief it, and what its verdict is worth.

## What it is

A field expert is an agent definition written for this project. It carries the working life of one profession: what the person does all day, what they measure, what they have learned to distrust. That gives the agent criteria to judge with. "Act as an expert" gives it only a tone.

The persona decides what gets looked up and what gets doubted. It is not a source. Persona conditioning has partial evidence behind it and can also amplify fixation (see `divergence.md`), which is why the expert judges finalists and never sits in a generator's context.

## Choosing the field

Ask once, with a guess, at the start of ideation or whenever the builder asks for an expert.

| Take the field of | When |
|---|---|
| the person who has the problem | the default: the row of the problem bank the idea serves |
| the person who judges | the track is run by a domain sponsor, or the judges are practitioners |
| the person who can forbid it | a regulated field: health, finance, law, safety, children |

One expert is the default. A second one costs a second research pass: create it only when the idea crosses two fields and the builder asks.

## The persona, in five lines

Show these to the builder before creating the agent. Each line is one line of plain text.

| Line | Good | Not good enough |
|---|---|---|
| Role | Triage nurse in an emergency department | Healthcare expert. Any real person's name |
| Daily work | sorts arriving patients by urgency, hands over to doctors, documents under time pressure | works in healthcare |
| Measures | time to first assessment, missed deteriorations | quality |
| Distrusts | tools that put a screen between nurse and patient, anything that needs typing with gloves on | bad UX |
| Questions (two to five) | What do triage nurses use today? What must be true before software may touch triage? | Is this a good idea? |

The role is a job, never a named person. A persona named after a real person puts words in that person's mouth.

## Creating it

```sh
python3 scripts/ideation.py expert \
  --field "emergency medicine" \
  --role "Triage nurse in an emergency department" \
  --years 12 \
  --daily "sorts arriving patients by urgency, hands over to doctors, documents under time pressure" \
  --measures "time to first assessment, missed deteriorations" \
  --distrusts "tools that put a screen between nurse and patient" \
  --question "What do triage nurses use today?" \
  --question "What must be true before software may touch triage?" \
  --source "clinical guidelines and regulator pages" \
  --source "peer-reviewed studies of triage tools"
```

The script writes `.claude/agents/expert-<slug>.md` from `templates/expert-agent.md`. The model and the effort come from the `domain-expert` role of the plan profile, and the tools are read-only plus the project's search tools. It refuses text that would break the agent file, and it does not replace an existing expert without `--force`.

Claude Code notices a new agent file within a few seconds, so the expert can run in the same session. On a host without agent files, give the file's body to a fresh context as its brief.

## Briefing it

The brief holds the finalists (ID, the idea in one line, its demo sentence), and the paths of the track brief and the problem bank. Log the run first:

```sh
python3 scripts/ideation.py log expert-<slug> --inputs <paths> --output .product-studio/ideation/expert-notes.md --model <model> --effort <effort>
```

Save its answer as `expert-notes.md`, as written.

## Using the verdict

| The expert says | Where it goes |
|---|---|
| `drop` | It does not remove a finalist. It becomes a candidate for the case against in the scorecard, and one question for the builder. The four gates belong to the critic. |
| `reshape`, with suggestions | the completer's brief for that finalist |
| what already exists | the leverage map (borrow it) or the case against (it is already solved) |
| the first question a judge from the field would ask | a talk line in `live-demo.md` that answers it before it is asked |

## Limits

- A title is not evidence. Every claim carries a source with its access date, or the label "practitioner heuristic, unverified".
- The expert is never quoted as a person. In a pitch or a README, cite the sources it found, never "a nurse told us".
- In a regulated field the verdict is research, not advice. Record what a real professional must confirm: `python3 scripts/studio/studio.py decide "<what was assumed about the field>" --assumption --revisit "a practising <role> has reviewed the flow"`.
- One run per set of finalists. Run it again only with new data.

## After ideation

The file stays in `.claude/agents/`. `team-forge` can give it research questions, and `graduate` can ask it what the field needs before a real launch. Delete it when the project changes field.

## When, how, use and limit

A field expert is an agent with the working life of one profession: what it does all day, what it measures, what it has learned to distrust. It is created for this project, for the field the idea lives in.

- **When.** At step 0, ask once: "Which field is this for?" with your guess from the track brief and the problem bank, and "no expert" as a choice. Also whenever the builder asks for one.
- **How.** Draft the persona in five lines and show it to the builder: a job title (never a real person's name), years in the field, the daily work, what they measure, what they distrust, and two to five questions the field would ask. Then run `python3 scripts/ideation.py expert --field "<field>" --role "<job title>" --daily "<...>" --measures "<...>" --distrusts "<...>" --question "<...>" --question "<...>"`. It writes `.claude/agents/expert-<slug>.md` with the model and effort of the `domain-expert` role and the project's search tools. Claude Code picks the file up within a few seconds.
- **Use.** After the filter, give it the finalists. It researches the field and returns, per idea: build, reshape or drop, the strongest objection from inside the field, what already exists, and the first question a judge from that field would ask. Save it as `expert-notes.md`. It goes to the completer and the scorecard, never to a generator: one voice in every generator's context narrows the lists.
- **Limit.** A title is not evidence. Every claim carries a source and its access date, or the label "practitioner heuristic, unverified". The expert adds no idea.

## The field expert in short

A field expert is an agent with the working life of one profession, created for this project's field. At step 0, ask once: "Which field is this for?" with your guess and "no expert" as a choice, and again whenever the builder asks. After the filter it researches the field and judges the finalists; its notes go to the completer and the scorecard, never to a generator, and it adds no idea. Every claim carries a source and an access date.
