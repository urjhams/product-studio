# Release plan

Answers: a release with no written way back, no flag on its risky parts and no numbers to stop on is judged by feel (addy shipping-and-launch; spec P1-19).

Production only. `land.py promote` refuses until every line below has an answer in place of `<fill>`. Keep the labels as they are: `land.py release` reads the two numbers.

## Rollback plan
Rollback plan: <fill: the exact steps that undo this release, who runs them, how long they take>

## Flags
Flags: <fill: each risky feature and the flag that turns it off without a new build, or "none: nothing here is risky">

## Staged rollout
Stages: <fill: the stages in order, for iOS TestFlight internal, TestFlight external, then phased release>

## Thresholds
Crash-free advance at or above (percent): <fill: for example 99.5>
Crash-free rollback below (percent): <fill: for example 99.0>
Between the two numbers the answer is hold.
Key metrics: <fill: each key metric with its advance, hold and rollback number, for example "day-1 retention: advance 35 or more, hold 30 to 35, rollback under 30">
