#!/usr/bin/env python3
"""Render one approved idea into a post-ready clip.

Usage: python pipeline/render_clip.py --spec idea.json --out out/clip.mp4

Steps
1. Run the doodle renderer (renderer/render.py if the renderer thread has
   provided one, else the v8 marker-tube renderer with parameters from the spec).
2. Pad to the target length (60-90 s) by holding the finished drawing with a
   slow push-in, so the reveal lands.
3. Burn in English captions from the spec.
4. Re-encode with two-pass so the file is <= MAX_BYTES (Make free plan: 5 MB).
"""
import argparse, json, os, subprocess, sys, shutil, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_BYTES = int(os.environ.get("MAX_BYTES", 4_600_000))
FONT = os.environ.get("CAPTION_FONT", "DejaVu Sans")


def sh(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True, **kw)


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", path]).decode().strip()
    return float(out)


def has_audio(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a",
                                   "-show_entries", "stream=index", "-of", "csv=p=0", path]).decode().strip()
    return bool(out)


def ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(captions, path, w=720, h=1280):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},46,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,4,1,2,50,50,150,1
Style: Hook,{FONT},56,&H0000E6FF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,5,1,8,50,50,110,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for c in captions:
        style = "Hook" if c.get("style") == "hook" else "Cap"
        text = c["text"].replace("\n", "\\N")
        lines.append(f"Dialogue: 0,{ts(c['start'])},{ts(c['end'])},{style},,0,0,0,,{{\\fad(200,200)}}{text}")
    open(path, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")


def snap_captions(captions, raw, total):
    """Align captions to the renderer's stage times (<raw>.stages.json) when present.
    Order convention: [hook, step..., reveal-hook, follow]."""
    cands = [raw + ".stages.json", os.path.splitext(raw)[0] + ".stages.json"]
    sp = next((c for c in cands if os.path.exists(c)), None)
    if not sp or len(captions) < 3:
        return captions
    st = json.load(open(sp)).get("stages", [])
    draw = [x for x in st if x["name"] != "reveal"]
    reveal = next((x["start"] for x in st if x["name"] == "reveal"), total - 12)
    caps = [dict(c) for c in captions]
    hook, steps, end = caps[0], caps[1:-2], caps[-2:]
    hook.update(start=0, end=min(3.5, draw[1]["start"] if len(draw) > 1 else 3.5))
    bounds = [x["start"] for x in draw] + [reveal]
    if steps:
        slots = []
        if len(steps) <= len(draw):
            for i in range(len(steps)):
                slots.append((bounds[i], bounds[i + 1]))
        else:  # more steps than stages: split drawing time evenly
            a, b = bounds[0], reveal
            w = (b - a) / len(steps)
            slots = [(a + i * w, a + (i + 1) * w) for i in range(len(steps))]
        for c, (a, b) in zip(steps, slots):
            a = max(a, hook["end"] + 0.3)
            c.update(start=round(a + 0.4, 2), end=round(min(b - 0.2, a + 6.5), 2))
    rv, fol = end
    rv.update(start=round(reveal + 0.5, 2), end=round(max(reveal + 3, total - 6), 2))
    fol.update(start=round(total - 5.5, 2), end=round(total, 2))
    print("captions snapped to stages:", [(round(x["start"], 1), x["name"]) for x in st])
    return [hook] + steps + end


def run_renderer(spec, raw):
    env = dict(os.environ)
    env.setdefault("DOODLE_ASSETS", os.path.join(ROOT, "renderer"))
    custom = os.path.join(ROOT, "renderer", "render.py")
    env.setdefault("OMP_NUM_THREADS", "1")
    if os.path.exists(custom):
        spec_path = raw + ".spec.json"
        json.dump(spec, open(spec_path, "w"))
        sh([sys.executable, custom, "--spec", spec_path, "--out", raw], env=env)
        return
    raise SystemExit("renderer/render.py missing")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", help="skip rendering and use this existing raw clip (for tests)")
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding="utf-8"))
    target = float(spec.get("duration_sec", 65))
    target = max(60.0, min(90.0, target))  # FB Reels max is 90 s

    tmp = tempfile.mkdtemp(prefix="clip_")
    raw = a.raw or os.path.join(tmp, "raw.mp4")
    if not a.raw:
        run_renderer(spec, raw)
    d = duration(raw)
    hold = max(0.0, target - d)
    print(f"raw {d:.1f}s, target {target:.0f}s, hold {hold:.1f}s")

    ass = os.path.join(tmp, "cap.ass")
    write_ass(snap_captions(spec.get("captions", []), raw, d + hold), ass)
    # hold last frame, slow push-in during the hold, then burn captions
    vf = (f"tpad=stop_mode=clone:stop_duration={hold:.2f},"
          f"zoompan=z='if(lte(it,{d:.2f}),1,1+0.08*min(1,(it-{d:.2f})/{max(hold,0.1):.2f}))'"
          f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=720x1280:fps=30,"
          f"subtitles='{ass}'")
    total = d + hold
    music = os.path.join(ROOT, "renderer", "music.py")
    src_audio = raw if has_audio(raw) else None
    import glob, random
    tracks = sorted(glob.glob(os.path.join(ROOT, "music", "*.mp3")) + glob.glob(os.path.join(ROOT, "music", "*.m4a"))
                    + glob.glob(os.path.join(ROOT, "music", "*.wav")))
    if src_audio is None and tracks and spec.get("music", True):
        # real jazz track (YouTube Audio Library, kept in the repo): trim, fade, loudness -18 LUFS
        pick = random.Random(str(spec.get("id"))).choice(tracks)
        print("music track:", os.path.basename(pick))
        src_audio = os.path.join(tmp, "music.wav")
        tot = d + hold
        sh(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", pick, "-t", f"{tot:.2f}",
            "-af", f"afade=t=in:d=1.5,afade=t=out:st={max(0, tot-3):.2f}:d=3,loudnorm=I=-18:TP=-2",
            "-ar", "44100", "-ac", "2", src_audio])
    if src_audio is None and os.path.exists(music) and spec.get("music", True):
        src_audio = os.path.join(tmp, "music.wav")
        sh([sys.executable, music, src_audio, f"{d + hold:.2f}", str(int(spec.get("render", {}).get("seed", 1)))])
    audio = src_audio is not None
    a_kbps = 64 if audio else 0
    v_kbps = int(MAX_BYTES * 8 / total / 1000 * 0.94) - a_kbps
    print(f"two-pass video bitrate {v_kbps} kbps")
    common = ["-vf", vf, "-c:v", "libx264", "-preset", "slow", "-b:v", f"{v_kbps}k",
              "-maxrate", f"{int(v_kbps*1.5)}k", "-bufsize", f"{v_kbps*2}k", "-pix_fmt", "yuv420p", "-r", "30"]
    plog = os.path.join(tmp, "p")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, *common, "-pass", "1", "-passlogfile", plog,
        "-an", "-f", "mp4", os.devnull])
    ain = ["-i", src_audio] if audio else []
    aud = (["-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", f"{a_kbps}k", "-af", "apad"]
           if audio else ["-an"])
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, *ain, *common, "-pass", "2", "-passlogfile", plog,
        *aud, "-t", f"{total:.2f}", "-movflags", "+faststart", a.out])
    size = os.path.getsize(a.out)
    print(f"final {a.out}: {size/1e6:.2f} MB, {duration(a.out):.1f}s")
    if size > 5_000_000:
        sys.exit("clip is over 5 MB, Make free plan would reject it")
    # small preview for the daily email (Gmail limit 25 MB for all clips together)
    pv = os.path.splitext(a.out)[0] + "_preview.mp4"
    dur = duration(a.out)
    pv_kbps = int(1_900_000 * 8 / dur / 1000) - 48
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", a.out, "-vf", "scale=432:768", "-c:v", "libx264",
        "-preset", "slow", "-b:v", f"{pv_kbps}k", "-maxrate", f"{int(pv_kbps*1.4)}k", "-bufsize", f"{pv_kbps*2}k",
        "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart", pv])
    print(f"preview {pv}: {os.path.getsize(pv)/1e6:.2f} MB")
    # poster frame for the preview email
    sh(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-1", "-i", a.out, "-frames:v", "1",
        "-vf", "scale=360:-1", os.path.splitext(a.out)[0] + ".jpg"])
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
