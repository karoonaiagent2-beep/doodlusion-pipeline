# Token efficiency rules (all DOODLUSION runs)

User directive "Token Efficiency, Context Optimization & System Stability Protocol V1.0" (2026-12-08).
Priority order: stability > correctness > content quality > workflow continuity > token cost > speed.
These rules change HOW a run reads and reports, never WHAT it does. If a rule would skip a real step, do the step.

## Reading (minimum necessary context)
1. Read state.json first. It is the checkpoint: it says what is publishing, approved, queued and done.
2. In `ops/daily_task.md` read only the header, "Language" and your own run section (Light runs / Evening run /
   Analyst duties) plus "Clip format" when you write ideas. Do not read other sections, old briefs or old stats.
3. Read `stats/latest.json` only in the Analyst run. Never read `stats/<date>.json` history unless a number is missing.
4. Do not open renderer/, workflows/ or pipeline/*.py unless something failed and you are debugging it.
5. Never list or read `/mnt/project-files/` broadly: open only the paths named in the docs.

## Light runs: nothing-to-do exit (11:40 and 13:40)
After steps 1-2 of "Light runs", if no clip is `publishing`, no new reply was found and `post_queue` is empty,
save state.json (`last_check`) and end. There is nothing else to do in that run.

## Research (Analyst and learning run)
- Keep the existing search budgets. If nothing new and useful turns up, write "No significant new findings".
  Do not pad a brief or report to look busy.

## Output
- Thread posts: only when the run's own rules say so (failure, user action needed). No status posts.
- Commit messages and notes: one line. Briefs and reports keep their word caps.
- Never reduce clip quality, caption quality or QA to save tokens.

## Baseline (2026-12-08, from the session usage records; Opus 5.5, 1M context, effort medium)
| Run | Sampled session date | Cost USD | Output tokens | Context at end |
|---|---|---|---|---|
| Publisher 08:40 | 2026-12-07 | 0.84 | 5,375 | 90.6k |
| Publisher 11:40 | 2026-12-08 | 0.61 | 2,192 | 82.5k |
| Analyst 18:15 | 2026-12-07 | 0.86 | 10,777 | 85.7k |
| Evening 19:40 | 2026-12-07 | 0.84 | 6,049 | 92.1k |
One sample per run type, not an average. Every scheduled task has an empty model field, so all of them
(including the ones named "Sonnet") run on the session default, Opus 5.5.
