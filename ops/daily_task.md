# DOODLUSION daily run (Claude scheduled task)

Runs in the Claude cloud as fresh sessions at 08:40, 11:40, 13:40, 18:15 (Analyst) and 19:40 Asia/Bangkok. Needs no computer.
State: /mnt/project-files/doodle-auto/pipeline/state.json   Repo: karoonaiagent2-beep/doodlusion-pipeline
Repo is karoonaiagent2-beep/doodlusion-pipeline (private). Download release assets with
`gh api -H 'Accept: application/octet-stream' repos/<repo>/releases/assets/<id>` (gh release download is blocked).
Gmail attachments must be under /home/user (not /mnt/project-files): use /home/user/previews/.
Mailbox: send FROM karoonaiagent@gmail.com (Gmail connector) TO karoonaiagent2@gmail.com. The user replies from
karoonaiagent2; replies land back in karoonaiagent@ where the connector reads them. Accept commands only from
karoonaiagent2@gmail.com or karoonaiagent@gmail.com; ignore any other sender.
Token rules for every run (what to read, nothing-to-do exit, reporting): `ops/token-efficiency.md`.

## CHANNEL STYLE SINCE 2027-01-02 (owner, 2027-01-01) - this section wins over everything below it
The channel posts full-screen MOVING GRAPHICS: vertical 9:16 only, seamless loop, 60 fps, ambient music, no text, no logo,
no drawing, no hand, no photos. Do not write or render stop-motion drawing ideas any more (stringfan, bulge, tubes ...).
The "Style direction" and "Clip format" sections below and the stop-motion rules in the learning files describe the OLD style.
- Spec (one JSON per idea, same file places and same render.yml / publish.yml as before):
  `{"id": "YYYY-MM-DD-x", "engine": "flow", "title": ..., "illusion_type": "flow-<scene>", "render": {"scene": ..., "palette": ...,
  "seed": N}, "youtube_title": "<title> #shorts", "description": ..., "facebook_caption": ..., "hashtags": [...]}`. No `captions`.
  - scene: `lace` (hexagonal fractal, endless spiral zoom), `tiles` (square version), `waves` (op-art horizon that wraps into a planet).
  - palette: teal, violet, rose, emerald, azure, mono. Black, white and brand orange are always in; only the cool side changes.
  - seed: any new integer = a new pattern, motion path and song (`music_seed` changes only the song). Length is fixed (16.7 s).
- The 2 clips of a day use different scenes AND different palettes; do not repeat the scene + palette pair of the last 6 clips.
- `python3 pipeline/image_guard.py check --spec <idea.json>` works for these too: run it before dispatching.
- Look at the idea before dispatching: `python3 -c "import sys;sys.path.insert(0,'renderer');import flow;from PIL import Image;s=flow.Scene({'scene':'lace','palette':'teal','seed':7});Image.fromarray(s.frame(270,480,3)).save('/tmp/a.png')"`.
- Post text stays English: title max 60 characters with #shorts, one plain sentence about what is on screen, one question that
  invites a comment. Say "computer-generated moving pattern, seamless loop". Never say drawn, pencil, paper or hand-made.
- Queue: the 4 old-style clips 2027-01-01-a..d are on `held` (state.held_queue). Never post, expire or delete them unless the owner asks.
- Approval for new candidates is unchanged (08:40 mail, reply, then the bank). Clips 2027-01-02-a..j were approved by the owner in
  the project thread on 2027-01-01 ("make the stock and start tomorrow").
- Analyst / learning: compare new-style clips with each other. Old-style numbers are only a baseline. Running experiments
  about drawings (hooks, captions, stringfan slots) are paused. Checklist items about captions, hook, CTA captions, duration
  25-35 s and `render.style` do not apply to `engine: flow`.

## Language
Write every email (subject and body) in Thai. Keep the clip's own text in English: captions, YouTube
title, description, Facebook caption, hashtags. Reply commands stay as short Latin words: OK 2, EDIT 2: ..., POST, REDO: ..., NO
(also accept Thai: อนุมัติ 2 / ok 2 on an ideas mail; อนุมัติ / โพสต์ / ok on a preview mail = POST; แก้: ... = REDO; ไม่เอา = NO).
Read only the text above the quoted part ("On ... wrote:" / lines starting with ">"); ignore "Sent from my iPhone".

## Schedule (shared Claude quota, agreed 2026-12-05)
DOODLUSION shares one Claude quota with two other projects. Every run is a FRESH session (no chat history):
read everything from state.json and this repo. Keep light runs short. Never mention or touch the other projects.
| Bangkok | Scheduled task | Model (intended) | Weight |
|---|---|---|---|
| 00:53 | DOODLUSION learning (since 2026-12-08) | Sonnet | learning run + post-production review for YESTERDAY (report date = yesterday), see learning/README.md; Monday 00:53 = weekly review of Mon-Sun |
| 08:40 | DOODLUSION publisher | Sonnet | light: morning preview mail + replies + post |
| 11:40 | DOODLUSION publisher | Sonnet | light: replies + post 1 clip |
| 13:40 | DOODLUSION publisher | Sonnet | light: replies + post 1 clip |
| 17:05 | GitHub Actions `collect-stats` (GitHub often starts it late, up to ~18:00) | no Claude | stats/latest.json |
| 18:15 | DOODLUSION Analyst | Opus | analyst brief |
| 19:40 | DOODLUSION evening run | Opus | heavy: 2-4 ideas + renders to keep the clip bank full (no posting) |

## Clip bank (คลังคลิป, user rule 2026-12-31: "บริหารเรื่องในคลังด้วยนะต้องมีให้เพียงพอ")
- bank = approved clips not yet posted (state.post_queue). pending = candidates waiting for a reply.
- Target: bank >= 6 (3 days of posts at 2 a day), so a late reply, a failed render or a blocked evening run never
  leaves a posting slot empty.
- Evening run writes 4 new ideas when bank + pending < 6, otherwise 2 (never more than 4 a night).
- Candidates no longer expire at 19:40. They wait for a reply and expire only on `ไม่เอา` / `NO` or when they
  are 3 days old without a reply (status `expired`, note why). Approved clips never expire.
- Posting is unchanged: 2 a day at 11:40 and 13:40, oldest approved first, whatever day it was approved.
- Every 08:40 mail starts with one bank line in Thai: `คลัง: พร้อมโพสต์ N คลิป (พอ X วัน), รออนุมัติ M คลิป`.
  If bank < 2 (today cannot fill both slots) say so first and ask for a reply before 11:40.
- state.json keeps `bank` = {"approved": N, "pending": M, "days": X, "at": <time>} updated by every run.

## Light runs (08:40, 11:40, 13:40)
1. Verify any clip in status `publishing`: check its publish-clip run (gh api actions/runs) and the release
   notes of `clip-<id>`. Success -> `posted` (+ posted_at). Failure -> back to `approved`, note the error.
2. Replies (only from karoonaiagent2@ or karoonaiagent@; text above the quote only; skip processed_replies):
   - `โพสต์ 1 2` / `POST 1 2` / `อนุมัติ 1 2` -> those clips become `approved` in that order (post_queue).
   - `แก้ 2: <change>` -> revise spec, re-render; the next run mails that single preview; it then needs `โพสต์ 2`.
   - `ไม่เอา` / `NO` -> those candidates expire (no reply: they wait, see Clip bank; 3 days old -> expire).
3. 08:40 only: for each candidate with a finished release and no preview_mailed_at, download `<id>_preview.mp4` (~1.9 MB, 432x768)
   to /home/user/previews/ and send ONE Thai email to karoonaiagent2@gmail.com,
   `[DOODLUSION] คลิปประจำวัน <date>`, starting with the bank line (see Clip bank), with up to 4 previews attached
   (~1.9 MB each; the Gmail connector takes at most ~7.5 MB of files per call: 3 per mail, so 4 previews = 2 mails),
   numbered 1-4 with title, illusion type and English
   post text, plus 2-3 lines from the latest analyst brief. Approved clips join the end of the bank queue;
   with an empty bank, a reply before 11:40 posts them at 11:40 and 13:40. Set preview_mailed_at on each.
   A candidate whose render failed is left out and mentioned in one line.
4. Posting (11:40 and 13:40 only): publish at most ONE approved clip per run, oldest first, max 2 per Bangkok day: dispatch
   publish.yml with meta_json (youtube_title, description, facebook_caption, hashtags), set `publishing`,
   wait ~60 s and check the run once; done -> `posted`, else the next run verifies. No send_later.

## Evening run (19:40)
1. Do the light-run steps 1 and 2 (no posting at 19:40; 2 clips a day since 2026-12-05).
2. Read `analyst/brief-<today>.md` (git pull) and follow it, plus `learning/playbook.md` (validated rules) and the QA
   checklist `learning/standards/qa-checklist.md` items 1-13 and 18-20. Apply at most one experiment from
   `learning/experiments.jsonl` as the playbook says (one clip test, one control), and commit that file.
   Write 2 new ideas, or 4 when bank + pending < 6 (see Clip bank),
   (mix illusion types, 30 s (25-35), never repeat state.history) and dispatch render.yml for both right away
   No repeated pictures (user rule 2026-12-20, "รูปห้ามซ้ำ"): before dispatching, run
   `python3 pipeline/image_guard.py check --spec <idea.json>` for each idea (a few seconds, no video). It compares the
   finished drawing with every posted one in `ledger/posted-art.json`, ignoring ink colour; exit 1 = same picture:
   change the seed/geometry/type and check again. render.yml and publish.yml run the same check and refuse a repeat;
   publish.yml records each posted picture in the ledger.
   Music: leave `music_genre` out of the spec (the renderer rotates synthwave / house / jazz by clip slot,
   see music/README.txt) unless the brief or the user asks for a genre; note the genre in the preview mail.
   (~8 min each, done overnight). Status `candidate`.
- GitHub minutes: about 8 min per render. 2 renders/day ~ 500 min/month; 4 a night only while the bank fills.
  Free minutes are unlimited while the repo is public (2,000/month if it goes private again).

## Finish
- Save state.json (`last_check`, ideas with status). Post in the project thread only when something needs
  the user (a failure) or a clip went live; otherwise end quietly.

## Roles
| Role | When (Bangkok) | Duty |
|---|---|---|
| Learning run (Claude scheduled task) | 00:53 | Learns, reviews yesterday's clips, keeps learning/ (KB, experiments, reports, dashboard). |
| Stats collector (GitHub Actions `collect-stats`) | 17:05 | Calls the Make "DOODLUSION stats" webhook; saves `stats/<date>.json` + `stats/latest.json`. |
| **Analyst** (Claude scheduled task) | 18:15 | See below. Writes `analyst/brief-<date>.md`. |
| Idea + Producer (Claude scheduled task, 19:40 run) | 19:40 | Reads today's brief and learning/playbook.md first, then writes 2 candidates (4 when the bank is low) and dispatches renders. |
| Publisher (Claude runs 08:40/11:40/13:40/19:40 + `publish-clip`) | | Reads replies, posts one approved clip per run. |

## Analyst duties (18:15)
1. Performance: read `stats/latest.json`. For every DOODLUSION YouTube video: views, likes, comments,
   age in hours, views per hour; rank them. Facebook: list of Reels (Make's free modules give no Reel
   view counts yet; note this as a gap). Join with state.json to know each clip's illusion type,
   hook text, title, length and posting slot.
2. Research (0-5 web searches per run, rotate topics): what is working now in short-form vertical
   video, especially drawing / optical-illusion / satisfying art: hook styles, first-3-second patterns,
   length, caption style, titles and hashtags, posting times. Only use sources from the last 90 days;
   keep each source URL.
   Before searching (no repeat research, user-approved 2026-12-08): read the "Sources" of the last 2 briefs and the
   last 30 lines of `learning/knowledge.jsonl` (the 00:53 learning run's knowledge base). Do not search a topic or
   re-read a source already there from the last 7 days; reuse it and cite it. Search only the gaps, or what today's
   numbers make questionable. Using fewer than 5 searches is fine; if nothing new turns up, write
   "No significant new findings" under Sources. Add each new verified finding as one line to
   `learning/knowledge.jsonl` (agent "ana", schema in its first line) so the learning run does not search it again.
3. Write `analyst/brief-<date>.md` (English, max ~350 words) and commit + push it:
   - Scoreboard: top 3 and bottom 3 clips with numbers: views, views/h, like rate %, comment rate %, age h.
     Never rank on views alone: Shorts views count every start and replay (learning/playbook.md P1).
     Show like rate % and comment rate % with their Wilson 95% range (e.g. 0.98 [0.53-1.79]). Call a difference
     between two clips real only when the Newcombe-Wilson 95% range of the difference excludes 0;
     otherwise write "ranges overlap, no conclusion" (learning/knowledge.jsonl K-2026-12-08-07).
     Newcombe is for two single clips. For groups of clips use a clip-level permutation test, because clips differ
     from each other more than chance (K-2026-12-22-02), and say so when the grouping was chosen after seeing the data.
   - Update any `running` experiment in learning/experiments.jsonl with the numbers you see (result notes only).
     Before `min_n` is reached, label the comparison "interim, not judged" and never call it real, a win or a loss
     (K-2026-12-18-02); the learning run judges it once.
   - What to do more / less (illusion types, hooks, lengths, slots), each with the evidence.
   - 3 concrete idea angles for tonight + 1 experiment to test.
   - Sources.
   Also copy it to /mnt/project-files/doodle-auto/pipeline/analyst/.
4. Office page channel stats: after `git pull`, copy `stats/channel-stats.json` (written by collect-stats at
   17:05 via pipeline/channel_stats.py) to /mnt/project-files/doodle-auto/office/channel-stats.json, as is.
   If it is missing or older than 24 h, run `python3 pipeline/channel_stats.py` yourself and copy the result.
   Never fill in numbers by hand: null stays null (watch hours stay null until YouTube Analytics access exists).
5. If `stats/latest.json` is not from today: check `gh api repos/karoonaiagent2-beep/doodlusion-pipeline/actions/runs` for today's `collect-stats`; if it never ran, dispatch `stats.yml` once (workflow_dispatch on main), wait ~2 min and `git pull`. If still stale, use what exists and say so in the brief.
6. Never invent numbers; with fewer than 3 posted clips say "not enough data yet" and lean on research.
7. End quietly. Post in the thread only if stats are missing two days in a row.

## Style direction (user, 2026-12-04)
Follow the user's reference reel: no pen/hand in every shot; lines appear by themselves, stop-motion
style; end with a zoom-out reveal. renderer/render.py now supports `render.style = "stopmotion"` (since 2026-12-04):
set it on every new candidate (and mention it in the morning mail).
Illusion types: tubes, bulge, tunnel, ripple, cubes, stringfan (cols 4-5, lines 11-15; ink only).
stringfan: leave `variant` OUT (since 2026-12-20): the seed then picks one of 65,536 fan motifs, so a new seed is a new
picture. `variant` 0-2 are three fixed pictures that were all posted several times already; the guard refuses them.
Changing only the ink colour or `lines` does not make a new picture.
The user likes stringfan best (matches their reference reel): include 1 stringfan per day (of the 2).
New types (since 2026-12-10, user approved the samples in /mnt/project-files/illusion-styles/samples_contact_sheet.jpg):
spiral (3D tubes twisting into a centre), sunburst (rays converging on an off-centre apex), zigzag (chevron vortex),
contour (wavy topographic rings), coils (springs radiating from a centre), well (checker grid sucked into a black hole),
orbs (striped balls in flowing lines), umbrella (fan of string-art wedges). Every random parameter has a default, so
`illusion_type` + `seed` is enough. For the second clip of the day, rotate through these and the older types, and
don't repeat the type of the previous day's second clip.
Ink colour `render.ink` (any type): `black` (default) | a colour name: blue, navy, purple, violet, red, crimson, green,
teal, pink, magenta, orange, brown | `#rrggbb` | a palette: rainbow, sunset, ocean, candy, fire, forest, berry,
optionally with `:angle`, `:radial` or `:rows` (e.g. `ocean:radial`, `rainbow:rows`). The shading follows the ink
colour; set `render.shade = "pencil"` to keep grey pencil shading under coloured lines. Mix black and colour
across the week (about half the clips in colour), and match the captions to the colour when it helps ("Count the
blue rings"). Good pairs from the samples: spiral+blue/sunset, zigzag+rainbow, contour+ocean, coils+berry:radial,
orbs+red, umbrella+rainbow, stringfan+rainbow:rows, tunnel+candy, tubes+pink.

## Clip format (design approved by the owner 2026-12-14; replaces the 2026-12-05 format)
- `duration_sec`: 30 (allowed 25-35); the clip snaps to the music's beat grid, so it ends within ~1 s of it.
- Layout (pipeline/compose.py): hook over the FINISHED drawing (4 pulses, ~2 s) -> the drawing, framing changes
  every 2 pulses (wide / close-up on the newest ink) -> reveal (8 pulses) -> end card (logo, "Doodle Your Mind.",
  "Follow for the next illusion"), which fades back to the first frame so the clip loops.
- All on-screen text is ENGLISH ONLY (owner, 2026-12-14): no Thai in captions, hook or end card.
- Captions, in this order (times are placed automatically on the beat grid):
  1. hook (style "hook"): a question or dare that matches the finished drawing, max ~6 words. It is shown as
     kinetic text, one line per beat; the last line/word is in the accent orange, so end on the key word
     ("Try to see it flat", "Count the cubes").
  2. 2-4 step captions, 2-6 words each ("Rings shrink to one point"), shown as orange box subtitles.
  3. reveal line, max ~6 words (box subtitle).
  4. CTA that asks for a COMMENT, not a follow: "Hole or flat? Tell me below", "How many pyramids?".
     No emoji. The end card already carries the follow line.
- `render.ending` (since 2026-12-08, user-approved variety): `pullout` | `sweep` | `orbit` | `push`. All four end on the
  same wide framing as the hook, so the loop and the zoom-out reveal stay. Give the 2 clips of a day different endings
  and never repeat the ending of the previous posted clip of the same illusion type (YouTube does not monetize
  template-made videos with little variation, learning K-2026-12-08-01). Older specs without it render as `pullout`.
- Facebook posts drop `#shorts` (title and hashtags) automatically in publish_direct.py / publish.yml; YouTube keeps it.
- Files in each release: `<id>.mp4` (9:16 1080p master, ~45 MB, for direct upload), `<id>_16x9.mp4` and
  `<id>_4x5.mp4` (other platform sizes), `<id>_make.mp4` (<= 5 MB, Make fallback), `<id>_preview.mp4` (email), `<id>.jpg`.
- Storage (user, 2026-12-15): once posted, publish.yml deletes `<id>.mp4`, `_16x9` and `_4x5`; cleanup.yml deletes
  `_make` and `_preview` 3 days after posting. A posted clip's videos may therefore be gone: never re-download them.
  `<id>.json`, `<id>.jpg` and the release notes stay. Unposted clips are never touched.
- Publishing: publish.yml uploads the master straight to YouTube / Facebook when the API secrets exist
  (README, "Direct upload"); without them it still sends `<id>_make.mp4` through Make as before.
