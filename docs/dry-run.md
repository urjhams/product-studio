# A 15-minute dry run

The whole path on a toy idea, to see every part work once. Nothing here is worth keeping: use a scratch folder.

It was brought in line with the 3.0.0 scripts by reading them, not by running it again (see [docs/v3/results.md](v3/results.md)). It runs on a prototype on the `pro` plan profile so it stays small: two idea generators one after the other, two merged review agents. Expect it to use a noticeable slice of a usage window anyway, mostly in step 2.

## 0. Before you start (2 minutes)

```sh
claude plugin marketplace add urjhams/product-studio
claude plugin install product-studio@urjhams

mkdir -p ~/scratch/toy-studio
git -C ~/scratch/toy-studio init -b main
git -C ~/scratch/toy-studio commit --allow-empty -m "start"
```

Pull requests need a remote. Pick one:

- **A private GitHub repository**, which you can delete afterwards. In `~/scratch/toy-studio`: `gh repo create toy-studio --private --source . --push`.
- **No GitHub at all.** Clone this repository somewhere, then start Claude Code with its local stand-in for `gh` first on the path, and a local bare repository as origin:
  ```sh
  git init --bare -b main ~/scratch/toy-origin.git
  git -C ~/scratch/toy-studio remote add origin ~/scratch/toy-origin.git
  git -C ~/scratch/toy-studio push -u origin main
  PATH="<this repository>/evals/loop:$PATH" claude
  ```

Start `claude` in `~/scratch/toy-studio`.

## 1. Set up (1 minute)

Type:

> Set this folder up with Product Studio. It is a prototype, I am on the pro plan, use the built-in search and no design tool. Pin it.

Look for: `.product-studio/project.json`, an `AGENTS.md` with a block of about 17 lines, and three lines telling you the state, the phase and that `ideation-lab` is next.

## 2. Find and lock an idea (6 minutes)

Type:

> /product-studio:ideation-lab This is a toy run, keep every step short and complete only the best finalist. Two things that really annoy me: guests ask for the wifi password and I never have it at hand, and I forget which of my plants I watered. No field expert. For the taste board, use one app, Things 3, with two statements: the list keeps its place when a detail closes, and every tap gives feedback at once. Keep the taste board in this project, not in my home folder.

Look for:

- It asks before it writes your problems down, and it adds none of its own.
- Two idea lists in `.product-studio/ideation/ideas/`, written by two agents that never saw each other's list.
- `gate-filter.md`: every idea has a yes or a no on four gates, and each finalist has a reason to rank it low.
- A recommendation, then your pick.
- `lock.md`, `live-demo.md` and `completion-bar.md`, and the line `ideation ok: ... lock complete`.

Try one thing: ask for a professional's view, such as "what would a hotel receptionist say about the wifi idea?". It should offer to create an `expert-...` agent and show you the persona first.

## 3. Plan the lanes (2 minutes)

Type:

> /product-studio:team-forge Solo, three hours. Keep it to one builder lane and the design-polish lane.

Look for: `.product-studio/team.json`, `docs/agent/TEAM.md` and `CONTRACTS.md`, agents in `.claude/agents/` with a model and an effort each, hooks in `.claude/settings.json`, and the line `team plan ok: 2 lanes, spike pending`.

The generated `.claude/` files are a sensitive path, so they go through one pull request into `dev`: commit them on a branch, open it, and approve it when asked (`land.py approved <n>`). Until that lands, every pull request is stacked, because the policy is read from the base branch. The guard will stop you if you commit on `main`: that is the branch-first rule working.

## 4. Deliver one task (4 minutes)

A prototype works in trunk mode: a leaf slice lands on `dev` with no pull request.

Type:

> /product-studio:review-loop Deliver the first small task of the spike and land it.

Look for:

- A slice landed with `scripts/studio/land.py commit -m <message> -- <paths>`: the free gate runs (format, secrets, build, tests, smoke test) and the commit goes to `dev`. A path under `.claude/`, a dependency manifest, CI configuration or a spine file such as `BEHAVIORS.md` is refused and goes through a pull request (`land.py auto <n>`), where it is stacked with the reason in the body.
- `scripts/studio/land.py checkpoint`: one batch review of the slices since the last tag, a smoke test, the tag `checkpoint-1`, and one report of at most 3 questions. The first asks you to promote.
- `scripts/studio/land.py summary`: one message with what waits for you.

Then try the two things only you can do:

> I approve pull request <n>.

It runs `scripts/studio/land.py approved <n>`, and Claude Code asks you to allow that command: the prompt is your approval.

> Promote the checkpoint.

It runs `scripts/studio/land.py promote`, which fast-forwards `main` to the last checkpoint tag. Its permission prompt is your approval. In a production project the same command opens a promotion pull request instead.

## 5. Throw it away

Delete `~/scratch/toy-studio`, `~/scratch/toy-origin.git` if you made it, and the GitHub repository if you created one (`gh repo delete toy-studio` asks you to confirm).

## If something blocks you

Read the message: every guard says why and what to run instead. If the same thing blocks you twice, `python3 scripts/studio/studio.py friction` lists it with the kind of fix it deserves.
