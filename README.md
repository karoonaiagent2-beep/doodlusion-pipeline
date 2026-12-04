# DOODLUSION pipeline

Daily 3D-illusion doodle clips, fully in the cloud (no computer needs to be on).

1. A Claude scheduled task writes 3 ideas and emails them for approval (reply `OK 2`).
2. `render-clip` (GitHub Actions) renders the approved idea: real-hand doodle, jazz, English captions,
   60-90 s, <= 5 MB, stored as a private GitHub release.
3. Claude emails the preview with the clip attached (reply `POST`).
4. `publish-clip` sends the clip to the Make webhook, which uploads it to YouTube (DOODLUSION) and
   Facebook Reels (doodlusion).

Secret needed: `MAKE_WEBHOOK_URL` (Settings -> Secrets and variables -> Actions).
Ops notes: `ops/daily_task.md`.
