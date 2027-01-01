#!/usr/bin/env python3
"""No repeated pictures (user rule, 2026-12-20: "รูปห้ามซ้ำ").

Every clip's finished drawing is fingerprinted and compared with every drawing already posted
(ledger/posted-art.json). A clip whose drawing matches a posted one is refused: render.yml fails before it
spends ~8 minutes rendering, and publish.yml refuses to post it.

Fingerprint: renderer/render.py with ART_ONLY=1 draws only the finished line art (+ shading) in a few seconds,
white on black, so the INK COLOUR, camera, desk, captions and music are ignored: the same pattern in another
colour counts as a repeat. The art is blurred and shrunk to 30x43 (the pattern's layout, not the hand tremor of
single lines) and compared by correlation: 1.0 = the same picture.

Usage:
  python pipeline/image_guard.py check  --spec idea.json      # exit 1 if it repeats a posted drawing
  python pipeline/image_guard.py add    --spec idea.json      # record a posted clip in the ledger
  python pipeline/image_guard.py scan                         # list near pairs inside the ledger
Options: --ledger (default ledger/posted-art.json), --threshold (default THRESHOLD).
"""
import argparse, datetime, json, os, subprocess, sys, tempfile

import numpy as np
from PIL import Image
import base64
from PIL import ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "ledger", "posted-art.json")
# Correlation at or above which two drawings count as the same picture. Calibrated on the 35 clips of
# 2026-12-04..20: re-uses of a pattern (also with another ink colour or one more/fewer fan line) score
# 0.987-1.000; the closest different drawings (two bulges with a slightly bigger bump) 0.84-0.88.
THRESHOLD = float(os.environ.get("IMAGE_GUARD_THRESHOLD", 0.95))
WARN = 0.85      # printed as "close" so the idea writer can pick something further away
FP_SIZE = (30, 43)


def art(spec):
    """Finished line art of a spec as a float array (PH x PW, 0..1)."""
    if spec.get("engine") == "flow":      # moving graphics: three moments of the loop, without colour
        sys.path.insert(0, os.path.join(ROOT, "renderer"))
        import flow
        return flow.art(spec.get("render", {}))
    tmp = tempfile.mkdtemp(prefix="art_")
    sp = os.path.join(tmp, "spec.json"); out = os.path.join(tmp, "art")
    s = dict(spec); s.setdefault("duration_sec", 30)
    json.dump(s, open(sp, "w"))
    env = dict(os.environ, ART_ONLY="1", OMP_NUM_THREADS="1")
    subprocess.run([sys.executable, os.path.join(ROOT, "renderer", "render.py"), "--spec", sp, "--out", out,
                    "--assets", os.path.join(ROOT, "renderer")], check=True, env=env, stdout=subprocess.DEVNULL)
    return np.asarray(Image.open(out + ".art.png").convert("L"), np.float32) / 255


def fingerprint(a):
    """Layout of the drawing: blur, shrink to FP_SIZE, 0..255 bytes as base64."""
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))
    return base64.b64encode(np.asarray(im.resize(FP_SIZE, Image.BILINEAR), np.uint8).tobytes()).decode()


def similarity(f1, f2):
    """Correlation of two fingerprints, -1..1 (1 = same picture)."""
    v = [np.frombuffer(base64.b64decode(f), np.uint8).astype(np.float64) for f in (f1, f2)]
    v = [(x - x.mean()) / (x.std() + 1e-9) for x in v]
    return float(v[0] @ v[1] / len(v[0]))


def load(path):
    return json.load(open(path)) if os.path.exists(path) else []


def save(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = sorted(rows, key=lambda r: (r.get("posted_at") or "", r["id"]))
    with open(path, "w") as fh:
        fh.write("[\n" + ",\n".join(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows) + "\n]\n")


def spec_id(spec, path):
    return str(spec.get("id") or os.path.splitext(os.path.basename(path))[0])


def nearest(fp, rows, own_id):
    best = None
    for r in rows:
        if r["id"] == own_id:
            continue
        c = similarity(fp, r["fp"])
        if best is None or c > best[0]:
            best = (c, r)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "add", "scan"])
    ap.add_argument("--spec")
    ap.add_argument("--id", help="clip id (default: spec id or file name)")
    ap.add_argument("--posted-at", default=None)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    a = ap.parse_args()
    rows = load(a.ledger)

    if a.cmd == "scan":
        pairs = sorted(((similarity(x["fp"], y["fp"]), x["id"], y["id"])
                        for i, x in enumerate(rows) for y in rows[i + 1:]), reverse=True)
        for c, x, y in pairs:
            if c >= WARN:
                print(f"{c:.3f} {'SAME ' if c >= a.threshold else 'close'}  {x}  {y}")
        return

    spec = json.load(open(a.spec, encoding="utf-8"))
    cid = a.id or spec_id(spec, a.spec)
    fp = fingerprint(art(spec))
    best = nearest(fp, rows, cid)
    near = (f"{best[1]['id']} ({best[1].get('illusion_type')}) at {best[0]:.3f}") if best else "none"

    if a.cmd == "check":
        if best and best[0] >= a.threshold:
            c, r = best
            print(f"::error::REPEATED PICTURE: {cid} is the same drawing as posted clip {r['id']} "
                  f"({r.get('illusion_type')}, posted {r.get('posted_at')}), similarity {c:.3f} >= {a.threshold}. "
                  f"Change the pattern (other illusion type, seed or geometry; for stringfan leave `variant` out so "
                  f"the seed picks a new motif). Another ink colour alone is still the same picture.")
            sys.exit(1)
        tag = "close to" if best and best[0] >= WARN else "nearest"
        print(f"unique picture: {cid}, {tag} posted {near} (blocked at {a.threshold})")
        return

    # add
    r = spec.get("render", {})
    row = {"id": cid, "fp": fp, "illusion_type": r.get("scene") or r.get("illusion_type") or spec.get("illusion_type"),
           "seed": r.get("seed", spec.get("seed")),
           "posted_at": a.posted_at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    rows = [x for x in rows if x["id"] != cid] + [row]
    save(a.ledger, rows)
    print(f"ledger: added {cid} ({row['illusion_type']}), nearest other {near}")


if __name__ == "__main__":
    main()
