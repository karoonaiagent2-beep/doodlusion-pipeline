#!/usr/bin/env python3
"""Build stats/channel-stats.json for the office page from today's stats.

Usage: python pipeline/channel_stats.py [--stats stats/latest.json] [--out stats/channel-stats.json]

Sources, first that answers wins (all optional, standard library only):
  subscribers / total_views
    1. "channel" key in the Make stats response (YouTube channels.list part=statistics mine=true;
       the raw API body {"items":[...]}, the items list, or one item)
    2. YT_API_KEY secret: public channels.list for YT_CHANNEL_ID
    3. YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN: channels.list mine=true
  watch_hours_28d
    YouTube Analytics API reports (estimatedMinutesWatched, last 28 days) with the YT_* OAuth secrets;
    the refresh token needs the scope https://www.googleapis.com/auth/yt-analytics.readonly. Else null.
  subscribers_gained_24h
    today's subscriberCount minus yesterday's, from stats/channel-history.json (kept by this script).
Every number that is not available is written as null; the script never fails the job.
"""
import argparse, datetime as dt, json, os, sys, urllib.error, urllib.parse, urllib.request

CHANNEL_ID = os.environ.get("YT_CHANNEL_ID", "UC5-z199xgLx8vK6uZntLtcQ")   # DOODLUSION (uploads playlist UU5-...)
BKK = dt.timezone(dt.timedelta(hours=7))


def get_json(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def stats_from_channel(obj):
    if isinstance(obj, dict) and "items" in obj:
        obj = obj["items"]
    if isinstance(obj, dict) and "body" in obj:
        return stats_from_channel(obj["body"])
    if isinstance(obj, list):
        obj = obj[0] if obj else None
    if not isinstance(obj, dict):
        return None
    st = obj.get("statistics", obj)
    subs, views = as_int(st.get("subscriberCount")), as_int(st.get("viewCount"))
    if subs is None and views is None:
        return None
    return {"subscribers": subs, "total_views": views, "source": "make"}


def oauth_token():
    if not all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        return None
    body = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                   "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    return get_json("https://oauth2.googleapis.com/token", {"Content-Type": "application/x-www-form-urlencoded"}, body)["access_token"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", default="stats/latest.json")
    ap.add_argument("--out", default="stats/channel-stats.json")
    ap.add_argument("--history", default="stats/channel-history.json")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    today = now.astimezone(BKK).date()
    notes = []

    ch = None
    try:
        ch = stats_from_channel(json.load(open(a.stats)).get("channel"))
    except Exception as e:  # missing file or old format
        notes.append(f"make: {e}")
    if ch is None and os.environ.get("YT_API_KEY"):
        try:
            q = urllib.parse.urlencode({"part": "statistics", "id": CHANNEL_ID, "key": os.environ["YT_API_KEY"]})
            ch = stats_from_channel(get_json(f"https://www.googleapis.com/youtube/v3/channels?{q}"))
            if ch: ch["source"] = "api_key"
        except Exception as e:
            notes.append(f"api key: {e}")
    tok = None
    try:
        tok = oauth_token()
    except Exception as e:
        notes.append(f"oauth: {e}")
    if ch is None and tok:
        try:
            ch = stats_from_channel(get_json("https://www.googleapis.com/youtube/v3/channels?part=statistics&mine=true",
                                             {"Authorization": f"Bearer {tok}"}))
            if ch: ch["source"] = "oauth"
        except Exception as e:
            notes.append(f"oauth channels: {e}")

    watch = None
    if tok:
        try:
            q = urllib.parse.urlencode({"ids": "channel==MINE", "metrics": "estimatedMinutesWatched",
                                        "startDate": str(today - dt.timedelta(days=28)), "endDate": str(today - dt.timedelta(days=1))})
            rows = get_json(f"https://youtubeanalytics.googleapis.com/v2/reports?{q}", {"Authorization": f"Bearer {tok}"}).get("rows") or [[0]]
            watch = round(float(rows[0][0]) / 60, 1)
        except Exception as e:
            notes.append(f"analytics: {e}")
    else:
        notes.append("watch hours: no YouTube Analytics access (Make's YouTube connection has no analytics scope)")

    hist = {}
    if os.path.exists(a.history):
        hist = json.load(open(a.history))
    gained = None
    if ch and ch.get("subscribers") is not None:
        hist[str(today)] = {"subscribers": ch["subscribers"], "total_views": ch.get("total_views"), "at": now.isoformat()}
        prev = hist.get(str(today - dt.timedelta(days=1)), {}).get("subscribers")
        if prev is not None:
            gained = ch["subscribers"] - prev
        else:
            notes.append("no count from yesterday yet, gained_24h starts tomorrow")
    hist = dict(sorted(hist.items())[-120:])
    json.dump(hist, open(a.history, "w"), indent=1)

    out = {"updated_at": now.isoformat().replace("+00:00", "Z"),
           "subscribers": ch.get("subscribers") if ch else None,
           "subscribers_gained_24h": gained,
           "total_views": ch.get("total_views") if ch else None,
           "watch_hours_28d": watch,
           "source": ch.get("source") if ch else None,
           "notes": notes}
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(out))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never break the stats job
        print("channel_stats failed:", e, file=sys.stderr)
