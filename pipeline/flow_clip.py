"""Render one "flow" idea (spec.engine == "flow"): full-screen moving graphics, vertical, no text, seamless loop, ambient.
Called by pipeline/render_clip.py. Owner-approved 2027-01-01; scenes in renderer/flow.py, music in renderer/ambient.py.

Outputs next to --out: <id>.mp4 (1080x1920, 60 fps master), <id>_make.mp4 (<= 5 MB, 720x1280, 60 fps, what Make posts),
<id>_preview.mp4 (email) and <id>.jpg. No 16:9 / 4:5: the channel is vertical only.
"""
import os, shutil, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "renderer"))
MAKE_BYTES, PREVIEW_BYTES = 4_750_000, 1_900_000


def sh(cmd):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, check=True)


def main(spec, out):
    import ambient, flow
    from PIL import Image
    r = spec.get("render", {}); s = flow.Scene(r); W, H = 1080, 1920
    base = os.path.splitext(out)[0]; tmp = tempfile.mkdtemp(prefix="flow_")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    a, b = s.frame(270, 480, 0).astype(int), s.frame(270, 480, s.total).astype(int)
    if np.abs(a - b).max() > 1:
        raise SystemExit("flow: the last frame does not meet the first, the loop would jump")
    wav = os.path.join(tmp, "a.wav")
    print("ambient:", ambient.render(wav, int(r.get("music_seed", r.get("seed", 1))), flow.BEATS), flush=True)
    inter = os.path.join(tmp, "v.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(flow.FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", inter], stdin=subprocess.PIPE)
    for i in range(s.nf):
        p.stdin.write(s.frame(W, H, i / flow.FPS).tobytes())
        if i % 100 == 0: print(f"frame {i}/{s.nf}", flush=True)
    p.stdin.close()
    if p.wait(): raise SystemExit("intermediate encode failed")
    T = ["-t", f"{s.nf / flow.FPS:.4f}", "-movflags", "+faststart"]
    af = ["-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000"]
    sh(["ffmpeg", "-y", "-v", "error", "-i", inter, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-maxrate", "32M", "-bufsize", "64M", "-profile:v", "high", "-pix_fmt", "yuv420p", *af, "-c:a", "aac", "-b:a", "256k", *T, out])
    for name, size, wh, ak in (("_make", MAKE_BYTES, "720:1280", 96), ("_preview", PREVIEW_BYTES, "432:768", 48)):
        k = int(size * 8 / s.total / 1000 * .97) - ak; log = os.path.join(tmp, name); f = base + name + ".mp4"
        v = ["-vf", f"scale={wh}:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{k}k", "-maxrate", f"{int(k * 1.5)}k",
             "-bufsize", f"{k * 2}k", "-pix_fmt", "yuv420p", "-passlogfile", log]
        sh(["ffmpeg", "-y", "-v", "error", "-i", inter, *v, "-pass", "1", "-an", "-f", "mp4", os.devnull])
        sh(["ffmpeg", "-y", "-v", "error", "-i", inter, "-i", wav, "-map", "0:v", "-map", "1:a", *v, "-pass", "2", *af, "-c:a", "aac", "-b:a", f"{ak}k", *T, f])
        print(f"{f}: {os.path.getsize(f) / 1e6:.2f} MB at {k} kbps")
    if os.path.getsize(base + "_make.mp4") > 5_000_000:
        raise SystemExit("make copy is over 5 MB")
    Image.fromarray(s.frame(540, 960, 0)).save(base + ".jpg", quality=88)
    shutil.rmtree(tmp, ignore_errors=True)
