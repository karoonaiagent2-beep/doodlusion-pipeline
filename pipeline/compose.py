"""DOODLUSION clip design (owner-approved 2026-12-14): kinetic English hook, beat-synced cuts,
English box subtitles, end card that loops back to the first frame. Renders 9:16, 16:9 and 4:5 in one pass.

Timeline, in pulses (one pulse = one beat, or half a beat when the track is slower than 95 BPM):
  hook 4  | drawing (even number, fills the target length) | reveal 8 | end card 4
- hook: the finished drawing, slow push-in; the hook caption pops in one line per pulse (last line in accent).
- drawing: the raw stop-motion drawing time-compressed onto the grid; the framing changes every 2 pulses,
  alternating wide and a close-up that follows the newest ink (never a close-up of blank paper).
- reveal: the renderer's ending move (pullout / sweep / orbit / push), reveal line + CTA (comment question) as subtitles.
- end card: logo, tagline with accent swoosh, follow line; fades back to the clean first frame for the loop.
Colours, fonts, logo and subtitle box come from brand/brand.json.
"""
import json, math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAND_DIR = os.path.join(ROOT, "brand")
FPS = 30
HOOK_P, REVEAL_P, END_P = 4, 8, 4
MIN_STEP_SEC = 2.5   # shortest time between two step captions
# output size, scale of the 1080x1920 source inside it (wider frames crop some desk above/below the page)
RATIOS = {"9:16": ((1080, 1920), 1.0), "16:9": ((1920, 1080), 0.65), "4:5": ((1080, 1350), 0.80)}
TAGLINE_FALLBACK = "Doodle Your Mind."
FOLLOW_LINE = "Follow for the next illusion"


def hex_rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_brand():
    b = json.load(open(os.path.join(BRAND_DIR, "brand.json"), encoding="utf-8"))
    c = b["colors"]
    fonts = {k: os.path.join(ROOT, v["file"]) for k, v in b["fonts"].items()}
    sub = b.get("subtitles", {})
    line = (sub.get("lines") or [{"font": "subtitle", "color": c["accent"]["hex"]}])[0]
    box = sub.get("box", {})
    return {
        "black": hex_rgb(c["primary"]["hex"]), "white": hex_rgb(c["secondary"]["hex"]), "accent": hex_rgb(c["accent"]["hex"]),
        "fonts": fonts, "logo": os.path.join(ROOT, b["logo"]["file"]),
        "logo_w": b["logo"].get("width_pct_of_short_side", 0.12), "logo_m": b["logo"].get("margin_pct", 0.03),
        "tagline": b.get("tagline", TAGLINE_FALLBACK),
        "sub_font": fonts.get(line.get("font", "subtitle")), "sub_color": hex_rgb(line.get("color", c["accent"]["hex"])),
        "box_opacity": box.get("background_opacity", 0.82), "box_radius": box.get("corner_radius_px", 10),
        "box_pad": box.get("padding_px", [4, 16]),
    }


def ease_out(x):
    x = min(1.0, max(0.0, x)); return 1 - (1 - x) ** 3


def pulse_len(bpm):
    beat = 60.0 / bpm
    return beat / 2 if bpm < 95 else beat


def plan(bpm, target_sec):
    """pulse length and the number of drawing pulses (even) that brings the clip closest to target_sec"""
    p = pulse_len(bpm)
    draw = max(16, int(round((target_sec / p - HOOK_P - REVEAL_P - END_P) / 2)) * 2)
    return p, draw


def wrap(text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and fnt.getlength(t) > max_w:
            lines.append(cur); cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def wrap_balanced(text, fnt, max_w):
    """Subtitle lines: as few as wrap(), but break at a sentence end if there is one, else even out the two lines."""
    lines, words = wrap(text, fnt, max_w), text.split()
    if len(lines) != 2:
        return lines
    cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    cuts = [c for c in cuts if max(map(fnt.getlength, c)) <= max_w]
    return list(min(cuts, key=lambda c: (c[0][-1] not in ".?!", max(map(fnt.getlength, c)))))


class Raw:
    """forward-only reader of the raw clip (the timeline only ever moves forward through it)"""
    def __init__(self, path, w, h):
        self.w, self.h = w, h
        self.p = subprocess.Popen(["ffmpeg", "-v", "quiet", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                  stdout=subprocess.PIPE)
        self.i, self.cur = -1, None

    def get(self, idx):
        while self.i < idx:
            buf = self.p.stdout.read(self.w * self.h * 3)
            if len(buf) < self.w * self.h * 3:
                break
            self.cur = buf; self.i += 1
        return Image.frombuffer("RGB", (self.w, self.h), self.cur, "raw", "RGB", 0, 1)

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.stdout.close(); self.p.wait()


def probe_raw(path):
    s = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
        "-show_entries", "stream=nb_read_packets,width,height", "-of", "json", path]))["streams"][0]
    return s["width"], s["height"], int(s["nb_read_packets"])


def ink_maps(path, sw, sh, n, scale=8):
    """low-res 'is ink' maps of every raw frame (dark pixels), for the ink-following close-ups"""
    lw, lh = sw // scale, sh // scale
    out = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={lw}:{lh}:flags=area",
                                   "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    g = np.frombuffer(out, np.uint8).reshape(-1, lh, lw)
    return g < 120


class Clip:
    def __init__(self, raw, stages_path, captions, bpm, target_sec, brand=None):
        self.brand = brand or load_brand()
        self.sw, self.sh, n = probe_raw(raw)
        self.raw = raw
        st = json.load(open(stages_path)).get("stages", []) if stages_path and os.path.exists(stages_path) else []
        self.stages = st
        ink = ink_maps(raw, self.sw, self.sh, n)
        self.n = len(ink)
        rev = next((s["start"] for s in st if s["name"] == "reveal"), self.n / FPS - 4)
        self.rev_f = max(2, min(self.n - 2, int(rev * FPS)))
        self.P, self.draw_p = plan(bpm, target_sec)
        P = self.P
        self.t_draw = HOOK_P * P
        self.t_rev = self.t_draw + self.draw_p * P
        self.t_end = self.t_rev + REVEAL_P * P
        self.total = self.t_end + END_P * P
        self.nf = int(round(self.total * FPS))
        self.shots = self._shots(ink)
        self._captions(captions)

    # ---- timing ----
    def src_index(self, t):
        if t < self.t_draw or t >= self.t_end:
            return self.n - 1
        if t < self.t_rev:
            u = (t - self.t_draw) / (self.t_rev - self.t_draw)
            return min(self.rev_f - 1, int(u * self.rev_f))
        u = (t - self.t_rev) / (self.t_end - self.t_rev)
        return min(self.n - 1, self.rev_f + int(u * (self.n - self.rev_f)))

    def _shots(self, ink):
        """framing for each 2-pulse shot of the drawing: (zoom, cx, cy) in source fractions.
        Even shots are wide. Odd shots are close-ups aimed at the newest ink, as tight as the window still
        shows enough drawing (so a close-up is never of blank paper); early on that means a gentle push only."""
        shots = []
        lh, lw = ink.shape[1:]
        y0, y1, x0, x1 = int(lh * .12), int(lh * .88), int(lw * .08), int(lw * .92)   # inside the page, away from the desk
        base = ink[min(len(ink) - 1, 3)]
        for k in range(self.draw_p // 2):
            if k % 2 == 0:
                shots.append((1.0, .5, .5)); continue
            a = self.src_index(self.t_draw + k * 2 * self.P)
            b = self.src_index(self.t_draw + (k + 1) * 2 * self.P - 1e-3)
            drawn = np.zeros_like(base); drawn[y0:y1, x0:x1] = (ink[b] & ~base)[y0:y1, x0:x1]
            new = np.zeros_like(base); new[y0:y1, x0:x1] = (ink[b] & ~ink[a])[y0:y1, x0:x1]
            if new.sum() >= 8:
                ys, xs = np.nonzero(new); cx, cy = xs.mean() / lw, ys.mean() / lh
                cx, cy = .5 + (cx - .5) * .7, .5 + (cy - .5) * .7
            else:
                cx, cy = .5, .5
            # coarse cells (about 48 source px): a cell counts when any ink was drawn in it
            cs = 6
            cells = drawn[:lh // cs * cs, :lw // cs * cs].reshape(lh // cs, cs, lw // cs, cs).any(axis=(1, 3))
            ch, cw = cells.shape
            pick = (1.0, .5, .5)
            for z in (1.7, 1.5, 1.3, 1.15):
                ww, wh = cw / z, ch / z
                wx = min(max(cx * cw - ww / 2, 0), cw - ww); wy = min(max(cy * ch - wh / 2, 0), ch - wh)
                win = cells[int(wy):int(math.ceil(wy + wh)), int(wx):int(math.ceil(wx + ww))]
                if win.size and win.mean() >= 0.45:
                    pick = (z, (wx + ww / 2) / cw, (wy + wh / 2) / ch); break
            if pick[0] == 1.0:
                pick = (1.1, .5, .5)
            shots.append(pick)
        return shots

    def framing(self, t):
        P = self.P
        if t < self.t_draw:
            return 1.0 + 0.04 * (t / self.t_draw), .5, .5
        if t < self.t_rev:
            k = min(len(self.shots) - 1, int((t - self.t_draw) / (2 * P)))
            z, cx, cy = self.shots[k]
            bump = 0.035 * (1 - ease_out(((t - self.t_draw) % (2 * P)) / 0.18))
            return z * (1 + bump), cx, cy
        return 1.0, .5, .5   # reveal: the renderer's own ending move (render.ending) plays as is

    def _captions(self, caps):
        P = self.P
        caps = [c for c in caps if c.get("text")]
        self.hook_text = caps[0]["text"] if caps else ""
        rest = caps[1:]
        reveal, cta = (rest[-2]["text"], rest[-1]["text"]) if len(rest) >= 2 else (None, rest[-1]["text"] if rest else None)
        steps = [c["text"] for c in rest[:-2]] if len(rest) >= 2 else []
        draw_st = [s for s in self.stages if s["name"] != "reveal"]
        rev_src = self.rev_f / FPS

        def snap(t):
            return self.t_draw + round((t - self.t_draw) / (2 * P)) * 2 * P
        # follow the renderer's stages, however early they come: step 1 on the first stage, the last step on the last
        # stage, the others on their own stage or spread evenly between when there are more steps than stages
        at = sorted(self.t_draw + s["start"] / rev_src * (self.t_rev - self.t_draw) for s in draw_st)
        n = len(steps)
        if n > 1 and len(at) >= 2:
            starts = at[:n] if len(at) >= n else [at[0] + (at[-1] - at[0]) * i / (n - 1) for i in range(n)]
        else:                                          # no usable stages: space the steps evenly
            w = (self.t_rev - self.t_draw) / max(1, n)
            starts = [self.t_draw + i * w for i in range(n)]
        # on a cut, and each step stays long enough to read: a later step waits, but always fits before the reveal
        gap = math.ceil(MIN_STEP_SEC / (2 * P)) * 2 * P
        for i in range(n):
            lo = self.t_draw + 2 * P if i == 0 else starts[i - 1] + gap
            starts[i] = min(max(snap(starts[i]), lo), self.t_rev - (n - i) * gap)
        starts.append(self.t_rev)
        self.subs = []
        for i, text in enumerate(steps):
            a, b = starts[i], min(starts[i + 1], starts[i] + max(12 * P, 5.5)) - 0.12
            if b - a >= 0.9:
                self.subs.append((text, a, b))
        half = self.t_rev + REVEAL_P // 2 * P
        if reveal:
            self.subs.append((reveal, self.t_rev, half - 0.08))
        if cta:
            self.subs.append((cta, half if reveal else self.t_rev, self.t_end))

    # ---- rendering ----
    def render(self, outputs, audio, master_ratio="9:16"):
        """outputs: {ratio: path}. One decode, one encoder per ratio."""
        views = {r: View(self, r) for r in outputs}
        encs = {}
        for r, path in outputs.items():
            (w, h), _ = RATIOS[r]
            q = ["-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-profile:v", "high", "-level", "4.2"] \
                if r == master_ratio else ["-preset", "medium", "-crf", "19"]
            encs[r] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", *(["-i", audio] if audio else []),
                "-map", "0:v", *(["-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if audio else ["-an"]),
                "-c:v", "libx264", *q, "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60",
                "-t", f"{self.total:.3f}", "-movflags", "+faststart", path], stdin=subprocess.PIPE)
        rd = Raw(self.raw, self.sw, self.sh)
        last = None
        try:
            for i in range(self.nf):
                t = i / FPS
                idx = self.src_index(t)
                if idx == self.n - 1:
                    if last is None:
                        last = self._last_frame()
                    src = last
                else:
                    src = rd.get(idx)
                z, cx, cy = self.framing(t)
                for r, v in views.items():
                    encs[r].stdin.write(v.frame(src, t, z, cx, cy).tobytes())
        finally:
            rd.close()
            for e in encs.values():
                e.stdin.close(); e.wait()
        bad = [r for r, e in encs.items() if e.returncode]
        if bad:
            raise SystemExit(f"encode failed for {bad}")

    def still(self, ratio, t):
        idx = self.src_index(t)
        if idx == self.n - 1:
            src = self._last_frame()
        else:
            rd = Raw(self.raw, self.sw, self.sh); src = rd.get(idx).copy(); rd.close()
        z, cx, cy = self.framing(t)
        return View(self, ratio).frame(src, t, z, cx, cy)

    def _last_frame(self):
        buf = subprocess.check_output(["ffmpeg", "-v", "error", "-sseof", "-0.3", "-i", self.raw, "-update", "1",
                                       "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        return Image.frombuffer("RGB", (self.sw, self.sh), buf[-self.sw * self.sh * 3:], "raw", "RGB", 0, 1).copy()


class View:
    """one output ratio: placement of the source plus all overlays"""
    def __init__(self, clip, ratio):
        self.c, self.ratio = clip, ratio
        (self.W, self.H), self.fit = RATIOS[ratio]
        W, H = self.W, self.H
        b = clip.brand
        self.S = S = min(W, H) / 1080
        tall = ratio == "9:16"
        f = b["fonts"]
        F = lambda key, px: ImageFont.truetype(f[key], int(px * S))
        self.sub_f = ImageFont.truetype(b["sub_font"], int((60 if tall else 52) * S))
        self.tag_f = F("heading", 92 if ratio != "16:9" else 88)
        self.follow_f = F("body", 52 if ratio != "16:9" else 46)
        # hook: up to 3 lines, as large as fits 84% of the width
        self.hook_lines, self.hook_f = self._fit_hook(clip.hook_text, f["heading"])
        lw = int(min(W, H) * b["logo_w"]); self.lm = int(min(W, H) * b["logo_m"])
        logo = Image.open(b["logo"]).convert("RGBA")
        self.logo = logo.resize((lw, lw), Image.LANCZOS)
        self.logo_xy = (W - lw - self.lm, int(H * 0.09) if tall else self.lm)   # 9:16: below the platform top bar
        self.big = int(min(W, H) * (0.34 if ratio != "16:9" else 0.30))
        self.logo_big = logo.resize((self.big, self.big), Image.LANCZOS)
        self.sub_y = H * (0.74 if tall else 0.90)
        self.hook_y = H * (0.19 if tall else 0.16)
        # the subtitles' wrapped lines, once
        self.subs = [(wrap_balanced(text, self.sub_f, W * 0.84), a, z) for text, a, z in clip.subs]

    def _fit_hook(self, text, path):
        W = self.W
        for px in range(150 if self.ratio != "16:9" else 128, 70, -6):
            fnt = ImageFont.truetype(path, int(px * self.S))
            lines = wrap(text, fnt, W * 0.84)
            if len(lines) <= 3 and all(fnt.getlength(l) <= W * 0.84 for l in lines):
                if len(lines) == 1 and len(text.split()) > 1:      # last word on its own line, in the accent colour
                    lines = [text.rsplit(" ", 1)[0], text.rsplit(" ", 1)[1]]
                return lines, fnt
        return wrap(text, fnt, W * 0.84)[:3], fnt

    # ---- pieces ----
    def place(self, img, z, cx, cy):
        W, H, sw, sh = self.W, self.H, self.c.sw, self.c.sh
        s = self.fit * z
        dw, dh = sw * s, sh * s
        x0 = W / 2 - cx * dw; y0 = H / 2 - cy * dh
        x0 = min(0, max(W - dw, x0)) if dw >= W else (W - dw) / 2
        y0 = min(0, max(H - dh, y0)) if dh >= H else (H - dh) / 2
        l, t = max(0.0, -x0 / s), max(0.0, -y0 / s)
        r, b = min(sw, (W - x0) / s), min(sh, (H - y0) / s)
        box = (int(l), int(t), int(math.ceil(r)), int(math.ceil(b)))
        fg = img.resize((max(1, int(round((box[2] - box[0]) * s))), max(1, int(round((box[3] - box[1]) * s)))),
                        Image.BILINEAR, box=box)
        if fg.size[0] >= W and fg.size[1] >= H:
            return fg.crop((0, 0, W, H)).convert("RGBA")
        small = img.resize((max(1, W // 16), max(1, int(sh * (W // 16) / sw))), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2))
        bg = small.resize((W, int(W * sh / sw)), Image.BILINEAR)
        bg = bg.crop((0, (bg.size[1] - H) // 2, W, (bg.size[1] - H) // 2 + H)) if bg.size[1] >= H else bg.resize((W, H))
        bg = Image.eval(bg, lambda v: int(v * 0.55))
        bg.paste(fg, (int(round(max(x0, 0))), int(round(max(y0, 0)))))
        return bg.convert("RGBA")

    def stamp(self, base, text, fnt, fill, center, scale=1.0, stroke=0, alpha=1.0):
        if scale <= 0 or alpha <= 0.01 or not text:
            return
        S, pad = self.S, int(40 * self.S)
        bb = fnt.getbbox(text, stroke_width=stroke)
        tw, th = bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad
        layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if stroke:
            d.text((pad - bb[0] + 8 * S, pad - bb[1] + 10 * S), text, font=fnt, fill=(0, 0, 0, 150),
                   stroke_width=stroke, stroke_fill=(0, 0, 0, 150))
        d.text((pad - bb[0], pad - bb[1]), text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=self.c.brand["black"])
        if scale != 1.0:
            layer = layer.resize((max(1, int(tw * scale)), max(1, int(th * scale))), Image.BILINEAR)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
        base.alpha_composite(layer, (int(center[0] - layer.size[0] / 2), int(center[1] - layer.size[1] / 2)))

    def box_line(self, base, text, cx, ybottom, alpha):
        b, S, fnt = self.c.brand, self.S, self.sub_f
        bb = fnt.getbbox(text)
        px, py = int(b["box_pad"][1] * S * 1.6), int(b["box_pad"][0] * S * 2.5)
        asc, desc = fnt.getmetrics()
        w, h = int(bb[2] - bb[0] + 2 * px), asc + desc + 2 * py
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=int(b["box_radius"] * S),
                            fill=b["black"] + (int(255 * b["box_opacity"] * alpha),))
        d.text((px - bb[0], py), text, font=fnt, fill=b["sub_color"] + (int(255 * alpha),))
        base.alpha_composite(layer, (int(cx - w / 2), int(ybottom - h)))
        return h

    def pop(self, t, t0, dur=0.16):
        return 0 if t < t0 else 1.0 + 0.3 * (1 - ease_out((t - t0) / dur))

    def frame(self, src, t, z, cx, cy):
        c, W, S = self.c, self.W, self.S
        b = c.brand
        fr = self.place(src, z, cx, cy)
        # logo top-right; hidden under the end card, back for the last frames so they match frame 0 (loop)
        la = 1.0 if t < c.t_end else max(0.0, (t - (c.total - 0.35)) / 0.3)
        if la > 0:
            lg = self.logo if la >= 1 else self._fade(self.logo, la)
            fr.alpha_composite(lg, self.logo_xy)
        # kinetic hook: starts at 0.1 s so frame 0 is the clean loop frame
        if t < c.t_draw + 0.12 and self.hook_lines:
            a = 1 if t < c.t_draw - 0.1 else max(0, (c.t_draw + 0.12 - t) / 0.22)
            n = len(self.hook_lines)
            gap = self.hook_f.size * 1.12
            for k, line in enumerate(self.hook_lines):
                col = b["accent"] if (k == n - 1 and n > 1) else b["white"]
                self.stamp(fr, line, self.hook_f, col, (W / 2, self.hook_y + k * gap),
                           self.pop(t, 0.1 + k * c.P), int(10 * S), a)
        # subtitles
        for lines, a0, a1 in self.subs:
            if a0 <= t < a1:
                al = min(1, (t - a0) / 0.12, (a1 - t) / 0.12)
                y = self.sub_y
                for line in reversed(lines):
                    y -= self.box_line(fr, line, W / 2, y, al) + int(8 * S)
        if t >= c.t_end:
            self.end_card(fr, t)
        return fr.convert("RGB")

    def _fade(self, im, a):
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * a))); return im

    def end_card(self, fr, t):
        c, W, H, S, b = self.c, self.W, self.H, self.S, self.c.brand
        u = t - c.t_end  # noqa
        out_a = 1 - ease_out((t - (c.total - 0.35)) / 0.3) if t > c.total - 0.35 else 1.0
        fr.alpha_composite(Image.new("RGBA", fr.size, (0, 0, 0, int(200 * min(1, u / 0.15) * out_a))))
        if out_a <= 0.01:
            return
        sc = self.pop(t, c.t_end, 0.22)
        lg = self.logo_big.resize((int(self.big * sc), int(self.big * sc)), Image.LANCZOS)
        if out_a < 1:
            lg = self._fade(lg, out_a)
        cy = H * (0.40 if self.ratio == "9:16" else 0.36)
        fr.alpha_composite(lg, (int(W / 2 - lg.size[0] / 2), int(cy - lg.size[1] / 2)))
        ty = cy + self.big / 2 + 95 * S
        self.stamp(fr, b["tagline"], self.tag_f, b["white"], (W / 2, ty), self.pop(t, c.t_end + c.P), 0, out_a)
        if t >= c.t_end + c.P:
            k = ease_out((t - c.t_end - c.P) / (c.P * 0.9))
            tw = self.tag_f.getlength(b["tagline"])
            x0 = W / 2 - tw / 2
            pts = [(x0 + tw * i / 40, ty + 70 * S + 10 * S * math.sin(i / 40 * math.pi)) for i in range(int(40 * k) + 1)]
            if len(pts) > 1:
                ImageDraw.Draw(fr).line(pts, fill=b["accent"] + (int(255 * out_a),), width=int(12 * S), joint="curve")
        if t >= c.t_end + 2 * c.P:
            a = min(1, (t - c.t_end - 2 * c.P) / 0.15) * out_a
            self.stamp(fr, FOLLOW_LINE, self.follow_f, b["accent"], (W / 2, ty + 175 * S), 1, 0, a)
