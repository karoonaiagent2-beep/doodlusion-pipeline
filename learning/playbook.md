# DOODLUSION playbook (validated rules only)

Production runs follow these rules on top of ops/daily_task.md. Every rule cites its evidence in
learning/knowledge.jsonl or experiments.jsonl. Changes only via PR (the user merges). Rollback: git revert.

## Analyst
- P1. Never rank or judge a clip on views alone. Shorts views count every start and replay (since 31 Mar 2025), and our
  clips loop. Scoreboard columns: views, views/h, like rate %, comment rate %, age h. (K-2026-12-08-02)
- P2. Algorithm claims need YouTube's own docs or our data; anything else is written as "hypothesis". (K-2026-12-08-03)

## Idea
- P3. Keep the CTA that asks for a comment (question or "tell me below"), never "follow". 4 comment-CTA clips drew
  5 comments in 7-29 h vs 4 in 34-71 h for the 5 older clips; small sample, keep watching. (K-2026-12-08-04)
- P4. Every clip needs something specific to it (a new angle, a fact about why the trick works, a different count or
  question), not only new parameters on the same pattern: YouTube does not monetize generic or template-made
  videos with little variation. (K-2026-12-08-01)

## Experiments
- One production experiment at a time. If an experiment in learning/experiments.jsonl is `running`, start nothing new.
  Otherwise the evening run applies the oldest `proposed` one to ONE of the two clips (the other is the control),
  only within the Clip format rules, sets it to `running` with `started` and the idea id in `result`, and commits.
  It runs on later clips until `min_n` test clips exist; the learning run then closes it with the numbers.
