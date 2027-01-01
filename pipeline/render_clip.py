#!/usr/bin/env python3
"""Render one approved idea into post-ready clips.

Usage: python pipeline/render_clip.py --spec idea.json --out out/clip.mp4

Design (owner-approved 2026-12-14, see pipeline/compose.py):
1. Music first: an original track from renderer/music_genres.py; its exact BPM sets the edit grid.
2. Run the doodle renderer (renderer/render.py): 1080x1920 stop-motion drawing that ends on a reveal.
3. Compose on the beat grid: kinetic English hook over the finished drawing, drawing with a framing change
   every 2 pulses (wide / ink-following close-up), English box subtitles, reveal, end card (logo, tagline,
   follow line) that fades back to the first frame so the clip loops. Brand from brand/brand.json.
4. Outputs, next to --out:
   <id>.mp4          master 9:16, 1080x1920 H.264 high bitrate (direct YouTube / Facebook upload)
   <id>_16x9.mp4     1920x1080
   <id>_4x5.mp4      1080x1350
   <id>_make.mp4     <= MAX_BYTES 720x1280 copy for the Make free plan (5 MB) fallback
   <id>_preview.mp4  ~1.9 MB 432x768 for the approval email
   <id>.jpg          poster frame
"""
import argparse, glob, json, os, random, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_BYTES = int(os.environ.get("MAX_BYTES", 4_600_000))
MIN_SEC, MAX_SEC, DEFAULT_SEC = 20.0, 45.0, 30.0
DEFAULT_BPM = 120.0   # tracks from music/ have no known tempo: the grid then runs at 120 BPM
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compose  # noqa: E402


def sh(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True, **kw)


def probe(path, entries, stream=None):
    cmd = ["ffprobe", "-v", "error"] + (["-select_streams", stream] if stream else []) + \
          ["-show_entries", entries, "-of", "csv=p=0", path]
    return subprocess.check_output(cmd).decode().strip()


def duration(path):
    return float(probe(path, "format=duration"))


def has_audio(path):
    return bool(probe(path, "stream=index", "a"))


def ts(t):
    t = max(0.0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def run_renderer(spec, raw, raw_sec):
    env = dict(os.environ)
    env.setdefault("OMP_NUM_THREADS", "1")
    custom = os.path.join(ROOT, "renderer", "render.py")
    if not os.path.exists(custom):
        raise SystemExit("renderer/render.py missing")
    s = dict(spec); s["duration_sec"] = raw_sec
    spec_path = raw + ".spec.json"
    json.dump(s, open(spec_path, "w"))
    sh([sys.executable, custom, "--spec", spec_path, "--out", raw,
        "--assets", os.path.join(ROOT, "renderer")], env=env)


MUSIC_ROTATION = ["synthwave", "house", "jazz"]  # genres the user approved (2026-12-10)


def music_genre(spec):
    """spec["music_genre"] wins. Otherwise rotate by clip slot: ids look like 2026-12-10-a / -b, so
    slot = day*2 + (a=0, b=1). Consecutive clips never share a genre and each genre returns every 3 slots."""
    if spec.get("music_genre"):
        return spec["music_genre"]
    import datetime, re, zlib
    m = re.match(r"(\d{4}-\d{2}-\d{2})-([a-z])", str(spec.get("id", "")))
    if m:
        slot = datetime.date.fromisoformat(m.group(1)).toordinal() * 2 + (ord(m.group(2)) - ord("a"))
    else:
        slot = zlib.crc32(str(spec.get("id", "")).encode())
    return MUSIC_ROTATION[slot % len(MUSIC_ROTATION)]


def make_music(spec, tmp, length):
    """-> (source wav/mp3 or None, bpm). Generated tracks report their exact tempo; beat 1 is at 0 s."""
    if not spec.get("music", True):
        return None, DEFAULT_BPM
    tracks = sorted(glob.glob(os.path.join(ROOT, "music", "*.mp3")) + glob.glob(os.path.join(ROOT, "music", "*.m4a"))
                    + glob.glob(os.path.join(ROOT, "music", "*.wav")))
    if tracks:
        pick = random.Random(str(spec.get("id"))).choice(tracks)
        print("music track:", os.path.basename(pick), "(tempo unknown, grid at", DEFAULT_BPM, "BPM)")
        return pick, DEFAULT_BPM
    sys.path.insert(0, os.path.join(ROOT, "renderer"))
    import music_genres
    src = os.path.join(tmp, "gen.wav")
    genre = music_genre(spec)
    _, info = music_genres.render(src, length, int(spec.get("render", {}).get("seed", 1)), genre)
    bpm = float(str(info).split()[0])
    print(f"music genre: {genre}, {bpm:.3f} BPM ({info})")
    return src, bpm


def finish_audio(src, tmp, total):
    if not src:
        return None
    out = os.path.join(tmp, "music.wav")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{total:.3f}",
        "-af", f"afade=t=in:d=0.03,afade=t=out:st={max(0, total - 0.6):.3f}:d=0.6,loudnorm=I=-14:TP=-1.5",
        "-ar", "48000", "-ac", "2", out])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", help="skip rendering and use this existing raw clip (for tests)")
    ap.add_argument("--stills", help="comma-separated times: write PNG stills of every ratio and stop (for checks)")
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding="utf-8"))
    if spec.get("engine") == "flow":      # the channel's style since 2027-01-02
        import flow_clip
        return flow_clip.main(spec, a.out)
    target = float(spec.get("duration_sec", DEFAULT_SEC))
    target = max(MIN_SEC, min(MAX_SEC, target))

    tmp = tempfile.mkdtemp(prefix="clip_")
    src, bpm = make_music(spec, tmp, target + 8)
    pulse, draw_p = compose.plan(bpm, target)
    raw = a.raw or os.path.join(tmp, "raw.mp4")
    if not a.raw:
        run_renderer(spec, raw, (draw_p + compose.REVEAL_P) * pulse)
    clip = compose.Clip(raw, raw + ".stages.json", spec.get("captions", []), bpm, target)
    total = clip.total
    print(f"{bpm:.2f} BPM, pulse {pulse:.3f}s, cut every {2 * pulse:.2f}s; {total:.2f}s; subs "
          f"{[(t, round(x, 2), round(y, 2)) for t, x, y in clip.subs]}")
    base = os.path.splitext(a.out)[0]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    if a.stills:
        for r in compose.RATIOS:
            for t in a.stills.split(","):
                clip.still(r, float(t)).save(f"{base}_{r.replace(':', 'x')}_{float(t):05.2f}.png")
        return
    audio = finish_audio(src, tmp, total)
    clip.render({"9:16": a.out, "16:9": base + "_16x9.mp4", "4:5": base + "_4x5.mp4"}, audio)
    for f in (a.out, base + "_16x9.mp4", base + "_4x5.mp4"):
        print(f"{f}: {os.path.getsize(f)/1e6:.1f} MB, {duration(f):.2f}s")
    last = os.path.join(tmp, "last.png")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.2", "-i", a.out, "-update", "1", "-frames:v", "1", last])

    # Make free-plan fallback (<= 5 MB): 720x1280 two-pass
    mk = base + "_make.mp4"
    a_k = 64 if audio else 0
    v_k = int(MAX_BYTES * 8 / total / 1000 * 0.94) - a_k
    plog = os.path.join(tmp, "p")
    common = ["-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{v_k}k",
              "-maxrate", f"{int(v_k*1.5)}k", "-bufsize", f"{v_k*2}k", "-pix_fmt", "yuv420p"]
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", a.out, *common, "-pass", "1", "-passlogfile", plog,
        "-an", "-f", "mp4", os.devnull])
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", a.out, *common, "-pass", "2", "-passlogfile", plog,
        *(["-c:a", "aac", "-b:a", f"{a_k}k"] if audio else ["-an"]), "-movflags", "+faststart", mk])
    print(f"make copy {mk}: {os.path.getsize(mk)/1e6:.2f} MB at {v_k} kbps")
    if os.path.getsize(mk) > 5_000_000:
        sys.exit("make copy is over 5 MB")
    # small preview for the daily email (Gmail limit 25 MB for all clips together)
    pv = base + "_preview.mp4"
    pv_k = int(1_900_000 * 8 / total / 1000) - 48
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", a.out, "-vf", "scale=432:768", "-c:v", "libx264",
        "-preset", "slow", "-b:v", f"{pv_k}k", "-maxrate", f"{int(pv_k*1.4)}k", "-bufsize", f"{pv_k*2}k",
        *(["-c:a", "aac", "-b:a", "48k"] if audio else ["-an"]), "-movflags", "+faststart", pv])
    print(f"preview {pv}: {os.path.getsize(pv)/1e6:.2f} MB")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", last, "-vf", "scale=360:-1", base + ".jpg"])
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
