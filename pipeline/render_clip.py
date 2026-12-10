#!/usr/bin/env python3
"""Render one approved idea into post-ready clips.

Usage: python pipeline/render_clip.py --spec idea.json --out out/clip.mp4

Steps
1. Run the doodle renderer (renderer/render.py): 1080x1920 stop-motion drawing that ends with a
   close-up pulling out to the same framing it was drawn in.
2. Hook: open on the FINISHED drawing for HOOK_SEC (slow push-in), then cut to the blank page and draw.
   The last frame equals the first frame, so the clip loops cleanly.
3. Burn in captions (Montserrat Black, inside the Reels/Shorts/TikTok safe zone, pop-in).
4. Outputs, next to --out:
   <id>.mp4          master, 1080x1920 H.264 high bitrate (direct YouTube / Facebook upload)
   <id>_make.mp4     <= MAX_BYTES 720x1280 copy for the Make free plan (5 MB) fallback
   <id>_preview.mp4  ~1.9 MB 432x768 for the approval email
   <id>.jpg          poster frame
"""
import argparse, glob, json, os, random, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_BYTES = int(os.environ.get("MAX_BYTES", 4_600_000))
FONT_DIR = os.path.join(ROOT, "renderer", "fonts")
FONT = os.environ.get("CAPTION_FONT", "Montserrat Black")
HOOK_SEC = float(os.environ.get("HOOK_SEC", 1.0))
MIN_SEC, MAX_SEC, DEFAULT_SEC = 20.0, 45.0, 30.0
OW, OH = 1080, 1920
# vertical safe band (fraction of height) clear of the platforms' top bar and bottom caption/username area
SAFE_TOP, SAFE_BOTTOM = 0.14, 0.74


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


POP = r"\fscx72\fscy72\t(0,130,\fscx108\fscy108)\t(130,230,\fscx100\fscy100)"


def tags(c, total):
    # frame 0 and the last frame must show the text fully (thumbnail, loop point): no pop/fade there
    fin = 0 if c["start"] <= 0.05 else 120
    fout = 0 if c["end"] >= total - 0.05 else 160
    return "{" + f"\\fad({fin},{fout})" + (POP if fin else "") + "}"


def write_ass(captions, path, total, w=OW, h=OH):
    top = int(h * SAFE_TOP) + 20
    bottom = int(h * (1 - SAFE_BOTTOM))
    side = int(w * 0.13)          # keeps clear of the right-hand like/comment/share column
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},76,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,7,3,2,{side},{side},{bottom},1
Style: Hook,{FONT},98,&H0000E6FF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,9,4,8,{side},{side},{top},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for c in captions:
        if c["end"] - c["start"] < 0.4:
            continue
        style = "Hook" if c.get("style") == "hook" else "Cap"
        text = c["text"].replace("\n", "\\N")
        lines.append(f"Dialogue: 0,{ts(c['start'])},{ts(c['end'])},{style},,0,0,0,,{tags(c, total)}{text}")
    open(path, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")


def plan_captions(captions, stages, raw_dur, hook):
    """Place captions on the final timeline (hook still + drawing).
    Order convention: [hook, step..., reveal-hook, cta]."""
    total = hook + raw_dur
    caps = [dict(c) for c in captions]
    if len(caps) < 3:
        for c in caps:
            c["start"] += hook; c["end"] = min(total, c["end"] + hook)
        return caps
    hook_c, steps, (rv, cta) = caps[0], caps[1:-2], caps[-2:]
    draw = [x for x in stages if x["name"] != "reveal"]
    reveal = next((x["start"] for x in stages if x["name"] == "reveal"), raw_dur - 4)
    hook_c.update(start=0.0, end=round(hook + 1.8, 2))
    bounds = [x["start"] for x in draw] + [reveal]
    if steps:
        if bounds and len(steps) <= len(bounds) - 1:
            slots = [(bounds[i], bounds[i + 1]) for i in range(len(steps))]
        else:
            w = reveal / len(steps)
            slots = [(i * w, (i + 1) * w) for i in range(len(steps))]
        for c, (a, b) in zip(steps, slots):
            a = max(a + hook, hook_c["end"] + 0.2)
            c.update(start=round(a + 0.2, 2), end=round(min(b + hook - 0.2, a + 4.5), 2))
    rv.update(start=round(reveal + hook + 0.3, 2), end=round(total, 2), style="hook")
    cta.update(start=round(max(rv["start"] + 0.8, total - 2.6), 2), end=round(total, 2))
    cta.pop("style", None)
    return [hook_c] + steps + [rv, cta]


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


def make_audio(spec, tmp, total):
    tracks = sorted(glob.glob(os.path.join(ROOT, "music", "*.mp3")) + glob.glob(os.path.join(ROOT, "music", "*.m4a"))
                    + glob.glob(os.path.join(ROOT, "music", "*.wav")))
    if not spec.get("music", True):
        return None
    out = os.path.join(tmp, "music.wav")
    if tracks:
        pick = random.Random(str(spec.get("id"))).choice(tracks)
        print("music track:", os.path.basename(pick))
        src = pick
        pre = ["-stream_loop", "-1"]
    else:
        src = os.path.join(tmp, "gen.wav")
        genre = music_genre(spec)
        print("music genre:", genre)
        sh([sys.executable, os.path.join(ROOT, "renderer", "music_genres.py"), src, f"{total:.2f}",
            str(int(spec.get("render", {}).get("seed", 1))), genre])
        pre = []
    sh(["ffmpeg", "-y", "-loglevel", "error", *pre, "-i", src, "-t", f"{total:.2f}",
        "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2,loudnorm=I=-14:TP=-1.5",
        "-ar", "48000", "-ac", "2", out])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", help="skip rendering and use this existing raw clip (for tests)")
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding="utf-8"))
    target = float(spec.get("duration_sec", DEFAULT_SEC))
    target = max(MIN_SEC, min(MAX_SEC, target))
    hook = HOOK_SEC if spec.get("hook_first", True) else 0.0

    tmp = tempfile.mkdtemp(prefix="clip_")
    raw = a.raw or os.path.join(tmp, "raw.mp4")
    if not a.raw:
        run_renderer(spec, raw, target - hook)
    d = duration(raw)
    total = d + hook
    st_path = raw + ".stages.json"
    stages = json.load(open(st_path)).get("stages", []) if os.path.exists(st_path) else []
    print(f"raw {d:.1f}s + hook {hook:.1f}s = {total:.1f}s; stages {[(x['name'], x['start']) for x in stages]}")

    ass = os.path.join(tmp, "cap.ass")
    write_ass(plan_captions(spec.get("captions", []), stages, d, hook), ass, total)
    shutil.copy(ass, os.path.splitext(a.out)[0] + ".ass") if os.environ.get("KEEP_ASS") else None

    # finished drawing = last raw frame (the renderer ends on the drawing framing)
    last = os.path.join(tmp, "last.png")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.2", "-i", raw, "-update", "1", "-frames:v", "1", last])
    nh = max(1, int(round(hook * 30)))
    scale = f"scale={OW}:{OH}:flags=lanczos,setsar=1"
    if hook > 0:
        fc = (f"[1:v]{scale},zoompan=z='1.0+0.035*on/{nh}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={nh}:s={OW}x{OH}:fps=30,trim=end_frame={nh},setpts=PTS-STARTPTS[h];"
              f"[0:v]{scale},fps=30,setpts=PTS-STARTPTS[r];[h][r]concat=n=2:v=1:a=0[c];")
        inputs = ["-i", raw, "-loop", "1", "-framerate", "30", "-i", last]
    else:
        fc = f"[0:v]{scale},fps=30[c];"
        inputs = ["-i", raw]
    fc += f"[c]subtitles='{ass}':fontsdir='{FONT_DIR}'[v]"

    audio = make_audio(spec, tmp, total)
    ain = ["-i", audio] if audio else []
    amap = ["-map", f"{inputs.count('-i')}:a"] if audio else []
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    # master: 1080x1920, high quality (YouTube recommends ~8-12 Mbps for 1080p30 SDR uploads)
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, *ain, "-filter_complex", fc, "-map", "[v]", *amap,
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M",
        "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p", "-r", "30", "-g", "60",
        *(["-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if audio else ["-an"]),
        "-t", f"{total:.3f}", "-movflags", "+faststart", a.out])
    print(f"master {a.out}: {os.path.getsize(a.out)/1e6:.1f} MB, {duration(a.out):.1f}s")

    base = os.path.splitext(a.out)[0]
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
