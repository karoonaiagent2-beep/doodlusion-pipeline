#!/usr/bin/env python3
"""Upload the full-quality master clip straight to YouTube and/or a Facebook Page as a Reel.

Usage: python pipeline/publish_direct.py --id <idea id> --dir out [--meta '<json>']

Each platform is used only when its credentials are in the environment:
  YouTube : YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   (YT_PRIVACY: public|unlisted|private, default public)
  Facebook: FB_PAGE_ID, FB_PAGE_TOKEN                           (FB_GRAPH_VERSION, default v21.0)
Prints one JSON line with the ids, and exits non-zero if any configured upload failed.
Standard library only, so the publish job needs no pip install.
"""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request


def http(method, url, data=None, headers=None, timeout=600):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:2000].decode("utf-8", "replace")
        raise SystemExit(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {body}")


def post_text(spec):
    tags = " ".join("#" + t for t in spec.get("hashtags", []))
    clean = lambda s: s.replace("<", "").replace(">", "")
    yt_title = clean(spec.get("youtube_title", spec["title"]))[:95]
    yt_desc = clean(spec.get("description", "") + "\n\n" + tags)[:4900]
    # Facebook: no YouTube-only #shorts tag, neither in the text nor in the title (learning/improvements.jsonl I-2026-12-08-04)
    fb_tags = " ".join("#" + t for t in spec.get("hashtags", []) if t.lower().lstrip("#") != "shorts")
    fb_desc = spec.get("facebook_caption", spec.get("description", "")) + "\n\n" + fb_tags
    return yt_title, yt_desc, fb_desc


def fb_title(spec):
    t = spec.get("youtube_title", spec["title"]).replace("<", "").replace(">", "")
    return " ".join(w for w in t.split() if w.lower() != "#shorts")[:95]


def youtube_upload(path, title, desc, tags):
    tok = json.loads(http("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode(),
        {"Content-Type": "application/x-www-form-urlencoded"})[2])["access_token"]
    size = os.path.getsize(path)
    meta = {"snippet": {"title": title, "description": desc, "tags": tags[:15], "categoryId": "26"},
            "status": {"privacyStatus": os.environ.get("YT_PRIVACY", "public"),
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}
    _, hdr, _ = http("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                     json.dumps(meta).encode(), {"Authorization": f"Bearer {tok}",
                                                 "Content-Type": "application/json; charset=UTF-8",
                                                 "X-Upload-Content-Length": str(size),
                                                 "X-Upload-Content-Type": "video/mp4"})
    loc = hdr.get("Location") or hdr.get("location")
    if not loc:
        raise SystemExit("YouTube: no resumable upload URL returned")
    with open(path, "rb") as f:
        data = f.read()
    _, _, body = http("PUT", loc, data, {"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4",
                                         "Content-Length": str(size)}, timeout=1800)
    res = json.loads(body)
    return {"youtube_id": res.get("id"), "youtube_privacy": res.get("status", {}).get("privacyStatus")}


def facebook_reel(path, desc, title):
    ver = os.environ.get("FB_GRAPH_VERSION", "v21.0")
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    g = f"https://graph.facebook.com/{ver}/{page}/video_reels"
    start = json.loads(http("POST", g, urllib.parse.urlencode({"upload_phase": "start", "access_token": token}).encode())[2])
    vid = start["video_id"]
    upload_url = start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{ver}/{vid}"
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = f.read()
    up = json.loads(http("POST", upload_url, data, {"Authorization": f"OAuth {token}", "offset": "0",
                                                     "file_size": str(size)}, timeout=1800)[2])
    if not up.get("success", True):
        raise SystemExit(f"Facebook upload failed: {up}")
    fin = json.loads(http("POST", g, urllib.parse.urlencode({
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
        "description": desc, "title": title, "access_token": token}).encode())[2])
    if not fin.get("success", False):
        raise SystemExit(f"Facebook finish failed: {fin}")
    status = None
    for _ in range(20):          # processing is async; report what we know after ~5 min at most
        time.sleep(15)
        st = json.loads(http("GET", f"https://graph.facebook.com/{ver}/{vid}?fields=status&access_token={urllib.parse.quote(token)}")[2])
        status = st.get("status", {})
        if status.get("video_status") in ("ready", "error") or status.get("publishing_phase", {}).get("status") == "complete":
            break
    return {"facebook_video_id": vid, "facebook_status": status}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--dir", default="out")
    ap.add_argument("--meta", default="")
    a = ap.parse_args()
    spec = json.load(open(os.path.join(a.dir, f"{a.id}.json"), encoding="utf-8"))
    if a.meta.strip():
        spec.update(json.loads(a.meta))
    master = os.path.join(a.dir, f"{a.id}.mp4")
    yt_title, yt_desc, fb_desc = post_text(spec)
    out = {"idea_id": a.id, "file_mb": round(os.path.getsize(master) / 1e6, 1)}
    if all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        out.update(youtube_upload(master, yt_title, yt_desc, spec.get("hashtags", [])))
    if all(os.environ.get(k) for k in ("FB_PAGE_ID", "FB_PAGE_TOKEN")):
        out.update(facebook_reel(master, fb_desc, fb_title(spec)))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
