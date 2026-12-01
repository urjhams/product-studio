# Past winners

Why: a team that has not seen what won before guesses the judges' taste. Diaphana's pre-event research (past winners of the same organizer, the previous winner of a side challenge and its repository, verified event facts) is the model. This file is the brief for that research. It is one question per brief, so give it to one researcher.

Run it at step 0, after the track brief names the event, the chosen tracks and the side challenges with "compete: yes".

## The brief

Give a researcher subagent (the `researcher` role of `team-forge` when it is installed, otherwise a fresh context with the research tools) exactly this, with the blanks filled:

> Find the winners of earlier editions of <event> by <organizer>. For each edition you can verify: the winning project, its track, a one-line description, and a link. Then, for each side challenge we chose to compete in (<list>), find the previous winner of that challenge and read its repository: what it built, which partner technology it used and how, what its demo showed. Last, in five lines at most, name the pattern of what wins: what the winners share that the losers did not.
>
> Every claim carries a source and its access date. If you could not open a source, write "not verified" for that claim. Add nothing you cannot source. Do not suggest ideas.

## Where the answer goes

The answer fills the "Past winners" section of `track-brief.md`. Generators read the track brief, so the section stays short: what won and why, with links. The generators' brief says to cross it with the problem bank and never to copy a winner.

No past winners found, or the event is new: write "none found" with the date and the places searched. An empty section is not the same as that line.
