#!/usr/bin/env python3
"""Build the Continuous Improvement data for the office page (learning/dashboard.json).

Usage:
  python pipeline/learning_dashboard.py \
      [--state /mnt/project-files/doodle-auto/pipeline/state.json] \
      [--ideas /mnt/project-files/doodle-auto/pipeline/ideas] \
      [--out learning/dashboard.json]

Every number here is COMPUTED from files, never typed in by hand:
  - agents / knowledge / experiments / improvements: learning/*.jsonl and learning/agents.json
  - spec checklist score: each posted clip's idea JSON checked against the "Clip format" rules in
    ops/daily_task.md (SPEC_CHECKS below; each check is pass/fail, score = passed / checks)
  - performance: stats/latest.json (YouTube views/likes/comments) joined to state.json by publish time
Missing inputs give empty lists or null, never invented values. Standard library only.
"""
import argparse, datetime as dt, glob, json, os, re, statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BKK = dt.timezone(dt.timedelta(hours=7))
L = lambda *p: os.path.join(ROOT, "learning", *p)
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def jsonl(path):
    out = []
    if os.path.exists(path):
        for n, line in enumerate(open(path, encoding="utf-8"), 1):
            line = line.strip()
            if line and not line.startswith("//"):
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as e:
                    print(f"skip {os.path.basename(path)}:{n}: {e}")
    return out


def load(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def ts(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def words(t):
    return len(str(t).split())


# ---- spec checklist (mirrors "Clip format" in ops/daily_task.md; keep the two in step) ----
def _caps(s):
    return [c for c in s.get("captions", []) if c.get("text")]


SPEC_CHECKS = [
    ("duration 25-35 s", lambda s: 25 <= float(s.get("duration_sec", 0) or 0) <= 35),
    ("hook <= 6 words", lambda s: bool(_caps(s)) and _caps(s)[0].get("style") == "hook" and words(_caps(s)[0]["text"]) <= 6),
    ("2-4 step captions, 2-6 words", lambda s: 2 <= len([c for c in _caps(s)[1:-2] if c.get("style") != "hook"]) <= 4
        and all(2 <= words(c["text"]) <= 6 for c in _caps(s)[1:-2] if c.get("style") != "hook")),
    ("reveal line <= 6 words", lambda s: len(_caps(s)) >= 3 and _caps(s)[-2].get("style") == "hook" and words(_caps(s)[-2]["text"]) <= 6),
    ("CTA asks for a comment", lambda s: bool(_caps(s)) and ("?" in _caps(s)[-1]["text"] or re.search(r"below|comment", _caps(s)[-1]["text"], re.I) is not None)
        and not re.search(r"\bfollow\b", _caps(s)[-1]["text"], re.I)),
    ("no emoji in captions", lambda s: not any(EMOJI.search(c["text"]) for c in _caps(s))),
    ("stop-motion style", lambda s: (s.get("render") or {}).get("style") == "stopmotion"),
    ("title <= 60 chars", lambda s: 0 < len(str(s.get("youtube_title", s.get("title", "")))) <= 60),
    ("3-8 hashtags", lambda s: 3 <= len(s.get("hashtags", [])) <= 8),
]


FLOW_CHECKS = ("title <= 60 chars", "3-8 hashtags")   # moving graphics have no captions, hook or drawing style


def spec_score(spec):
    res = []
    for name, fn in SPEC_CHECKS:
        if spec.get("engine") == "flow" and name not in FLOW_CHECKS:
            continue
        try:
            ok = bool(fn(spec))
        except Exception:
            ok = False
        res.append((name, ok))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="/mnt/project-files/doodle-auto/pipeline/state.json")
    ap.add_argument("--ideas", default="/mnt/project-files/doodle-auto/pipeline/ideas")
    ap.add_argument("--stats", default=os.path.join(ROOT, "stats", "latest.json"))
    ap.add_argument("--out", default=L("dashboard.json"))
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(BKK).date()

    roster = load(L("agents.json"), {"agents": []})["agents"]
    kb = jsonl(L("knowledge.jsonl"))
    exps = jsonl(L("experiments.jsonl"))
    imps = jsonl(L("improvements.jsonl"))
    state = load(a.state, {}) or {}
    stats = load(a.stats, {}) or {}

    # ---- agents ----
    agents = []
    for ag in roster:
        mine = [k for k in kb if k.get("agent") == ag["id"]]
        last = max((k.get("date", "") for k in mine), default=None)
        days = (today - dt.date.fromisoformat(last)).days if last else None
        cur = sorted(mine, key=lambda k: k.get("date", ""))[-1]["topic"] if mine else None
        agents.append({
            "id": ag["id"], "name": ag["name"], "th": ag.get("th", ""),
            "covers": ag.get("covers", ""),
            "status": "learning_today" if days is not None and days <= 1 else ("never" if days is None else "idle"),
            "days_since": days, "last_learned": last,
            "current_topic": ag.get("focus") or cur,
            "kb_entries": len(mine),
            "kb_validated": sum(1 for k in mine if k.get("credibility") in ("high", "medium")),
            "experiments_open": sum(1 for e in exps if e.get("agent") == ag["id"] and e.get("status") in ("proposed", "running")),
            "experiments_done": sum(1 for e in exps if e.get("agent") == ag["id"] and e.get("status") in ("confirmed", "rejected", "inconclusive")),
            "improvements_implemented": sum(1 for i in imps if i.get("agent") == ag["id"] and i.get("status") == "implemented"),
        })

    # ---- performance per posted clip (YouTube only; Facebook gives no view counts) ----
    ideas = state.get("ideas", {})
    posted = {k: v for k, v in ideas.items() if v.get("status") == "posted" and v.get("posted_at")}
    clips = []
    for v in stats.get("youtube", []):
        sn, st = v.get("snippet", {}), v.get("statistics", {})
        pub = ts(sn.get("publishedAt"))
        if not pub:
            continue
        iid = min(posted, key=lambda k: abs((ts(posted[k]["posted_at"]) - pub).total_seconds()), default=None)
        if iid and abs((ts(posted[iid]["posted_at"]) - pub).total_seconds()) > 1800:
            iid = None
        views, likes, cm = (int(st.get(x, 0) or 0) for x in ("viewCount", "likeCount", "commentCount"))
        clips.append({"idea_id": iid, "title": sn.get("title", "").replace(" #shorts", ""),
                      "type": ideas.get(iid, {}).get("illusion_type"), "posted": pub.astimezone(BKK).date().isoformat(),
                      "views": views, "likes": likes, "comments": cm, "_pub": pub})
    # latest.json has no timestamp; channel-stats.json is written from the same collect-stats run
    snap_t = ts((load(os.path.join(ROOT, "stats", "channel-stats.json"), {}) or {}).get("updated_at")) or now
    for c in clips:
        age_h = max((snap_t - c.pop("_pub")).total_seconds() / 3600, 0.1)
        c["age_h"] = round(age_h, 1)
        c["views_per_h"] = round(c["views"] / age_h, 1)
        c["like_rate_pct"] = round(100 * c["likes"] / c["views"], 2) if c["views"] else None
        c["comment_rate_pct"] = round(100 * c["comments"] / c["views"], 2) if c["views"] else None

    # ---- spec checklist score per posted clip ----
    quality = []
    for iid, v in sorted(posted.items(), key=lambda kv: kv[1]["posted_at"]):
        spec = load(os.path.join(a.ideas, f"{iid}.json"))
        if not spec:
            continue
        res = spec_score(spec)
        quality.append({"idea_id": iid, "posted": ts(v["posted_at"]).astimezone(BKK).date().isoformat(),
                        "score": sum(ok for _, ok in res), "of": len(res), "failed": [n for n, ok in res if not ok]})

    def by_day(rows, key):
        days = {}
        for r in rows:
            if r.get(key) is not None:
                days.setdefault(r["posted"], []).append(r[key])
        return [{"date": d, "value": round(statistics.mean(v), 2), "n": len(v)} for d, v in sorted(days.items())]

    weekly = sorted(glob.glob(L("reports", "weekly-*.md")))
    daily = sorted(glob.glob(L("reports", "daily-*.md")))

    def first_lines(path, n=6):
        if not path:
            return []
        lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip().startswith(("-", "*"))]
        return [l.lstrip("-* ").strip() for l in lines[:n]]

    out = {
        "updated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agents": agents,
        "knowledge": {"total": len(kb),
                      "validated": sum(1 for k in kb if k.get("credibility") in ("high", "medium")),
                      "recent": [{k2: k.get(k2) for k2 in ("date", "agent", "topic", "credibility", "status", "source_url")}
                                 for k in sorted(kb, key=lambda k: k.get("date", ""), reverse=True)[:6]]},
        "experiments": [{k2: e.get(k2) for k2 in ("id", "agent", "title", "status", "metric", "result")}
                        for e in exps if e.get("status") in ("proposed", "running")],
        "experiments_closed": sum(1 for e in exps if e.get("status") in ("confirmed", "rejected", "inconclusive")),
        "improvements_pending": [{k2: i.get(k2) for k2 in ("id", "agent", "title", "risk", "pr")}
                                 for i in imps if i.get("status") in ("proposed", "pending_approval")],
        "improvements_implemented": [{k2: i.get(k2) for k2 in ("id", "agent", "title", "date", "pr")}
                                     for i in imps if i.get("status") == "implemented"],
        "quality": {"method": "Spec checklist: each posted clip's idea JSON vs the Clip format rules (" + str(len(SPEC_CHECKS)) + " pass/fail checks)",
                    "clips": quality, "trend": [{"date": d["date"], "value": d["value"], "n": d["n"]} for d in by_day([{"posted": q["posted"], "pct": round(100 * q["score"] / q["of"], 1)} for q in quality], "pct")]},
        "performance": {"method": "YouTube only, stats/latest.json; views/hour = views / hours since posting (older clips are naturally lower). Shorts views count every start and replay since 31 Mar 2025.",
                        "clips": clips, "vph_trend": by_day(clips, "views_per_h"), "like_rate_trend": by_day(clips, "like_rate_pct")},
        "reports": {"latest_daily": os.path.relpath(daily[-1], ROOT) if daily else None,
                    "latest_weekly": os.path.relpath(weekly[-1], ROOT) if weekly else None,
                    "weekly_summary": first_lines(weekly[-1] if weekly else None)},
        "limits": load(L("agents.json"), {}).get("limits", []),
    }
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {a.out}: {len(agents)} agents, {len(kb)} KB entries, {len(quality)} scored clips, {len(clips)} YouTube clips")


if __name__ == "__main__":
    main()
