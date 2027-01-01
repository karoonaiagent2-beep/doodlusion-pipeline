# DOODLUSION pipeline

Daily 3D-illusion doodle clips, fully in the cloud (no computer needs to be on).

**Since 2027-01-02 the channel posts moving graphics** (`"engine": "flow"`): vertical 60 fps seamless loops without text, scenes in
`renderer/flow.py`, ambient music in `renderer/ambient.py`, orchestration in `pipeline/flow_clip.py`. See the top of
`ops/daily_task.md`. The steps below describe the older stop-motion drawing clips where they mention hooks, captions or sizes.

1. A Claude scheduled task writes 2 ideas a day and emails them for approval (2 posts a day: 11:40, 13:40).
2. `render-clip` (GitHub Actions) renders the idea in the approved design (2026-12-14, `pipeline/compose.py`):
   stop-motion doodle, kinetic English hook over the finished drawing, cuts on the music's beat grid
   (wide / ink-following close-up), English box subtitles, end card (logo, "Doodle Your Mind.") that fades back to the
   first frame so it loops. Original synthesized music. Brand from `brand/brand.json`. Exported in 9:16, 16:9 and 4:5.
   Stored as a private GitHub release: master `<id>.mp4` (9:16), `<id>_16x9.mp4`, `<id>_4x5.mp4`,
   `<id>_make.mp4` (<= 5 MB), `<id>_preview.mp4`.
   After posting, `publish-clip` deletes the master, 16:9 and 4:5 files; `cleanup-posted-clips` (daily 03:20 Bangkok)
   deletes the remaining videos 3 days after posting. The release, its notes (post ids), `<id>.json` and `<id>.jpg` stay.
3. Claude emails the preview with the clip attached (reply `POST`).
4. `publish-clip` uploads the 1080p master directly to YouTube and Facebook Reels when their API secrets are
   set; otherwise it sends the 5 MB copy to the Make webhook (YouTube DOODLUSION + Facebook Reels doodlusion).

Secrets (Settings -> Secrets and variables -> Actions):
- `MAKE_WEBHOOK_URL`, `MAKE_WEBHOOK_KEY`: Make route (used only when no direct secrets are set).

### Direct upload (full quality, no 5 MB cap)
- YouTube: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`. Google Cloud project with "YouTube Data API v3"
  enabled, OAuth client type "Desktop app", consent screen published "In production" (in "Testing" the refresh
  token dies after 7 days), refresh token for the DOODLUSION channel with scope
  `https://www.googleapis.com/auth/youtube.upload`. Note: Google locks videos uploaded by an UNAUDITED API
  project to private. Until the free YouTube API audit is approved, set the repo variable `YT_PRIVACY=private`
  and switch videos to public by hand, or leave the YouTube secrets unset (then both platforms use Make).
- Facebook Page Reels: `FB_PAGE_ID`, `FB_PAGE_TOKEN` (long-lived Page access token with `pages_manage_posts`,
  `pages_read_engagement`, `pages_show_list`; an app in development mode works for pages you admin).
- With only one platform's secrets set, the other platform is skipped (not sent to Make, so nothing posts twice).

### Channel stats (office page)
`collect-stats` runs `pipeline/channel_stats.py` and commits `stats/channel-stats.json` (+ `stats/channel-history.json`
for the 24 h subscriber gain). Subscribers and total views come from the `channel` key of the Make stats webhook
(module "YouTube > Make an API call" GET `/v3/channels` part=statistics mine=true, see
`make/doodlusion-stats.blueprint.json`), else from secret `YT_API_KEY` (public channels.list), else the YT_* OAuth
secrets. Watch hours (28 days) need the YouTube Analytics API, which Make's YouTube connection cannot reach (its
scopes are youtube + youtube.upload only): they stay null until the YT_* refresh token is created with the extra
scope `https://www.googleapis.com/auth/yt-analytics.readonly`.
Ops notes: `ops/daily_task.md`.
