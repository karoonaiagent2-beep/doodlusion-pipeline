# Original procedural background music in several genres. Pure synthesis, no samples, no loops from
# anywhere else -> nothing for Content ID to match, safe for monetization.
# usage: python3 music_genres.py out.wav dur_sec [seed] [genre]
#   genre: lofi | synthwave | chiptune | ambient | house | marimba | jazz   (default: picked from seed)
import numpy as np, sys, wave, os, subprocess
from scipy.signal import lfilter, butter

SR = 44100
GENRES = ["lofi", "synthwave", "chiptune", "ambient", "house", "marimba", "jazz"]


def f(n): return 440.0 * 2 ** ((n - 69) / 12)
def lp(x, fc, o=2): b, a = butter(o, min(fc, SR / 2 - 100) / (SR / 2)); return lfilter(b, a, x)
def hp(x, fc, o=2): b, a = butter(o, fc / (SR / 2), 'high'); return lfilter(b, a, x)
def bp(x, lo, hi, o=2): b, a = butter(o, [lo / (SR / 2), hi / (SR / 2)], 'band'); return lfilter(b, a, x)
def tt(length): return np.arange(int(length * SR)) / SR


def env_adsr(n, a=0.005, d=0.1, s=0.7, r=0.05):
    e = np.ones(n) * s
    ia, idd, ir = int(a * SR), int(d * SR), int(r * SR)
    ia = min(ia, n); e[:ia] = np.linspace(0, 1, ia) if ia else e[:ia]
    j = min(n, ia + idd); e[ia:j] = np.linspace(1, s, j - ia) if j > ia else e[ia:j]
    ir = min(ir, n); e[n - ir:] *= np.linspace(1, 0, ir) if ir else 1
    return e


# ---------- block-wise comb/allpass (fast Schroeder reverb + delay) ----------
def comb(x, d, g):
    y = x.copy()
    for k in range(d, len(x), d):
        e = min(len(x), k + d); y[k:e] += g * y[k - d:e - d]
    return y


def allpass(x, d, g):
    y = np.zeros_like(x); xp = np.concatenate([np.zeros(d), x])
    for k in range(0, len(x), d):
        e = min(len(x), k + d)
        prev = y[k - d:e - d] if k >= d else np.zeros(e - k)
        y[k:e] = -g * x[k:e] + xp[k:e] + g * prev
    return y


def reverb(x, size=1.0, damp=6000):
    y = np.zeros_like(x)
    for d, g in ((1557, 0.80), (1617, 0.79), (1491, 0.78), (1422, 0.77)):
        y += comb(x, int(d * size), min(0.93, g + (size - 1) * 0.12))
    for d in (225, 556, 441):
        y = allpass(y, d, 0.5)
    return lp(y / 4, damp)


def delay(x, sec, fb=0.35):
    return comb(np.concatenate([np.zeros(int(sec * SR)), x])[:len(x)], int(sec * SR), fb)


# ---------- mixer with buses (drums are kept off the ducked bus) ----------
class Mix:
    def __init__(s, dur):
        s.N = int(SR * (dur + 3)); s.bus = {}
    def add(s, sig, start, pan=0.5, g=1.0, bus="main"):
        if bus not in s.bus: s.bus[bus] = np.zeros((2, s.N))
        i = int(start * SR)
        if i < 0: sig = sig[-i:]; i = 0
        j = min(s.N, i + len(sig))
        if i >= s.N or j <= i: return
        s.bus[bus][0, i:j] += sig[:j - i] * g * (1 - pan)
        s.bus[bus][1, i:j] += sig[:j - i] * g * pan
    def get(s, b): return s.bus.get(b, np.zeros((2, s.N)))


# ---------- instruments ----------
def sine(fr, t): return np.sin(2 * np.pi * fr * t)
def saw(fr, t):  # band-limited-ish saw: sum of harmonics up to ~10 kHz
    out = np.zeros_like(t); k = 1
    while k * fr < 10000 and k < 40: out += ((-1) ** (k + 1)) * np.sin(2 * np.pi * k * fr * t) / k; k += 1
    return out * 0.6
def pulse(fr, t, duty=0.25):
    ph = (fr * t) % 1.0; return np.where(ph < duty, 1.0, -1.0)
def tri(fr, t): ph = (fr * t) % 1.0; return 4 * np.abs(ph - 0.5) - 1


def rhodes(note, length, vel=1.0):
    t = tt(length); fr = f(note); idx = 1.6 * vel * np.exp(-t * 3.5) + 0.2
    s = np.sin(2 * np.pi * fr * t + idx * np.sin(2 * np.pi * fr * t)) + 0.1 * np.exp(-t * 12) * sine(fr * 14, t)
    return s * np.exp(-t * 1.2) * env_adsr(len(t), 0.004, 0, 1, 0.06) * (1 + 0.1 * sine(4.5, t))


def pluck(note, length, bright=0.5, decay=0.996, rng=None):  # Karplus-Strong
    n = int(length * SR); D = max(2, int(round(SR / f(note))))
    r = rng if rng is not None else np.random.default_rng(int(note))
    exc = np.zeros(n); exc[:D] = lp(r.uniform(-1, 1, D), 800 + 7000 * bright)
    a = np.zeros(D + 2); a[0] = 1; a[D] = -decay * 0.5; a[D + 1] = -decay * 0.5
    y = lfilter([1], a, exc); return y * env_adsr(n, 0.001, 0, 1, 0.03) / (np.max(np.abs(y)) + 1e-9)


def marimba(note, length, vel=1.0):
    t = tt(length); fr = f(note)
    s = sine(fr, t) * np.exp(-t * 5) + 0.35 * sine(fr * 3.93, t) * np.exp(-t * 18) + 0.12 * sine(fr * 9.2, t) * np.exp(-t * 40)
    return s * np.minimum(1, t / 0.002) * vel


def bell(note, length):
    t = tt(length); fr = f(note)
    s = np.sin(2 * np.pi * fr * t + 2.0 * np.exp(-t * 2.5) * np.sin(2 * np.pi * fr * 3.5 * t))
    return s * np.exp(-t * 1.4) * np.minimum(1, t / 0.003)


def pad(notes, length, kind="saw", cutoff=2500, att=0.4, rel=0.6):
    t = tt(length); s = np.zeros_like(t)
    for nn in notes:
        for det in (-0.12, 0.0, 0.11):
            fr = f(nn + det)
            s += (saw(fr, t + np.random.rand()) if kind == "saw" else tri(fr, t + np.random.rand()))
    s = lp(s / (3 * len(notes)), cutoff)
    return s * env_adsr(len(t), att, 0.2, 0.85, rel)


def sub_bass(note, length, kind="sine", cutoff=600):
    t = tt(length); fr = f(note)
    if kind == "saw": s = lp(saw(fr, t) + 0.5 * sine(fr / 2, t), cutoff)
    elif kind == "tri": s = tri(fr, t)
    else: s = sine(fr, t) + 0.25 * sine(2 * fr, t) * np.exp(-t * 6)
    return s * env_adsr(len(t), 0.004, 0.15, 0.8, 0.03)


# drums
def kick(punch=1.0, length=0.35, f0=50, sweep=110):
    t = tt(length); s = np.sin(2 * np.pi * np.cumsum(f0 + sweep * np.exp(-t * 35)) / SR)
    return (s * np.exp(-t * 7) + 0.3 * punch * np.exp(-t * 300) * np.random.uniform(-1, 1, len(t))) * 0.9
def snare(length=0.25, tone=190, crisp=1.0):
    t = tt(length); n = np.random.uniform(-1, 1, len(t))
    return 0.5 * sine(tone, t) * np.exp(-t * 25) + crisp * bp(n, 1200, 9000) * np.exp(-t * 16)
def clap():
    t = tt(0.3); n = bp(np.random.uniform(-1, 1, len(t)), 900, 5000); e = np.zeros_like(t)
    for o in (0, 0.011, 0.022): e += np.exp(-np.maximum(0, t - o) * 90) * (t >= o)
    e += 0.6 * np.exp(-np.maximum(0, t - 0.03) * 18) * (t >= 0.03)
    return n * e
def hat(length=0.06, open_=False):
    t = tt(0.35 if open_ else length)
    return hp(np.random.uniform(-1, 1, len(t)), 7000) * np.exp(-t * (9 if open_ else 70))
def shaker(length=0.12):
    t = tt(length); return hp(np.random.uniform(-1, 1, len(t)), 5000) * np.sin(np.pi * t / length) ** 2
def rim():
    t = tt(0.08); return (sine(1700, t) + 0.6 * sine(820, t)) * np.exp(-t * 60)
def chip_noise(length=0.08, period=1):
    n = int(length * SR); x = np.repeat(np.random.choice([-1.0, 1.0], n // period + 1), period)[:n]
    return x * np.exp(-np.arange(n) / SR * 40)
def chip_kick():
    t = tt(0.15); return pulse(np.maximum(40, 180 * np.exp(-t * 25)), t, 0.5) * np.exp(-t * 20)


# ---------- harmony + melody ----------
MAJ = [0, 2, 4, 5, 7, 9, 11]; MIN = [0, 2, 3, 5, 7, 8, 10]; PENT_MAJ = [0, 2, 4, 7, 9]; PENT_MIN = [0, 3, 5, 7, 10]


def chord(root, quality):
    q = {"M7": [0, 4, 7, 11], "m7": [0, 3, 7, 10], "m9": [0, 3, 7, 10, 14], "M9": [0, 4, 7, 11, 14],
         "7": [0, 4, 7, 10], "M": [0, 4, 7], "m": [0, 3, 7], "add9": [0, 4, 7, 14], "sus2": [0, 2, 7]}[quality]
    return [root + i for i in q]


def melody(rng, key, scale, chords, bars, beats=4, density=0.55, lo=67, hi=86, grid=0.5):
    """Motif-based melody: 2-bar rhythm motif, phrase form A A' A B, chord tones on strong beats."""
    pool = sorted(n for o in range(-24, 36, 12) for d in scale for n in [key + o + d] if lo <= n <= hi)
    steps = int(2 * beats / grid)
    rhythm = [i for i in range(steps) if (i % int(1 / grid) == 0 and rng.random() < density + 0.2) or rng.random() < density * 0.45]
    if 0 not in rhythm: rhythm = [0] + rhythm
    notes = []; cur = pool[len(pool) // 2]
    def phrase(bar0, vary):
        nonlocal cur
        out = []
        for k, i in enumerate(rhythm):
            pos = i * grid; bar = bar0 + int(pos // beats)
            ch = chords[bar % len(chords)]
            strong = (pos % 2 == 0)
            if strong:  # nearest chord tone
                cands = [p for p in pool if (p - ch[0]) % 12 in [(c - ch[0]) % 12 for c in ch[:3]]]
                cur = min(cands, key=lambda p: abs(p - cur) + rng.random() * 3)
            else:
                idx = pool.index(min(pool, key=lambda p: abs(p - cur)))
                idx = int(np.clip(idx + rng.choice([-2, -1, -1, 1, 1, 2]), 0, len(pool) - 1)); cur = pool[idx]
            nxt = rhythm[k + 1] * grid if k + 1 < len(rhythm) else 2 * beats
            out.append((bar0 * beats + pos, min(nxt - pos, 1.5), cur))
        return out
    base = phrase(0, False)
    for b0 in range(0, bars, 2):
        form = (b0 // 2) % 4
        if form in (0, 2):
            notes += [(s + b0 * beats, l, n) for s, l, n in base]
        else:
            ph = phrase(b0, True)
            if form == 3:  # resolve the last note to the root
                s, l, n = ph[-1]; ph[-1] = (s, max(l, 1.0), min(pool, key=lambda p: (abs((p - key) % 12), abs(p - n))))
            notes += ph
    return notes


def finish(mix_lr, dur, out, comp=1.3, crackle=0.0, rng=None):
    st = mix_lr[:, :int(SR * dur)]
    if crackle:
        n = st.shape[1]; c = np.zeros(n); idx = rng.integers(0, n, int(dur * 25)); c[idx] = rng.uniform(-1, 1, len(idx))
        c = lp(c, 4000) + 0.02 * lp(rng.normal(0, 1, n), 1200)
        st = st + crackle * np.stack([c, c])
    n = st.shape[1]; fade = np.ones(n); fi, fo = int(0.5 * SR), int(2.5 * SR)
    fade[:fi] = np.linspace(0, 1, fi); fade[-fo:] = np.linspace(1, 0, fo); st *= fade
    st = np.tanh(st / (np.max(np.abs(st)) + 1e-9) * comp) / np.tanh(comp) * 0.6
    w = wave.open(out, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st.T * 32767).astype(np.int16).tobytes()); w.close()


def duck(n, beat, depth=0.6, every=1.0, rel=0.18):
    t = np.arange(n) / SR; ph = (t % (beat * every))
    return 1 - depth * np.exp(-ph / rel)


# ---------- genres ----------
def g_lofi(dur, rng, out):
    bpm = rng.uniform(72, 86); beat = 60 / bpm; bar = 4 * beat; key = 48 + int(rng.choice([0, 2, 3, 5, 7, -2]))
    progs = [[(2, "m9"), (7, "7"), (0, "M9"), (9, "m7")], [(0, "M7"), (4, "m7"), (9, "m7"), (5, "M7")],
             [(5, "M7"), (4, "m7"), (2, "m7"), (0, "M9")]]
    prog = progs[rng.integers(len(progs))]; chords = [chord(key + r, q) for r, q in prog]
    M = Mix(dur); nb = int(dur / bar) + 2; sw = 0.58  # swung 8ths
    for b in range(nb):
        st = b * bar; ch = chords[b % 4]
        voi = [n + 12 if n < 55 else n for n in ch]
        for pos, ln, vel in ([(0, 1.9, 0.9), (2 + sw, 1.3, 0.7)] if b % 2 else [(0, 3.5, 0.9)]):
            for k, v in enumerate(voi): M.add(lp(rhodes(v, ln * beat + 0.3, vel), 2600), st + pos * beat + k * 0.012, 0.4 + 0.05 * k, 0.11)
        M.add(sub_bass(ch[0] - 12, beat * 1.6), st, 0.5, 0.45); M.add(sub_bass(ch[0] - 12 + 7, beat * 0.8), st + (2 + sw) * beat, 0.5, 0.35)
        if b >= 1:
            for pos in (0, 1 + sw * 0.9, 2.5 if rng.random() < 0.5 else 2 + sw): M.add(lp(kick(0.4), 3000), st + pos * beat, 0.5, 0.55, "drums")
            for pos in (1, 3): M.add(lp(snare(0.3, 200, 0.9), 5000), st + pos * beat + 0.01, 0.52, 0.30, "drums")
            for k in range(8): M.add(lp(hat(0.05), 9000), st + (k // 2 + (sw if k % 2 else 0)) * beat, 0.62, 0.10 if k % 2 else 0.14, "drums")
    mel = melody(rng, key + 12, PENT_MAJ, chords, nb, density=0.35, lo=72, hi=88)
    for s, l, n in mel:
        if s >= 4 * 4: M.add(lp(pluck(n, l * beat + 0.4, 0.3, 0.995, rng), 3000), s * beat, 0.6, 0.18)
    main = M.get("main"); main = main + 0.3 * np.stack([reverb(main[0]), reverb(main[1])])
    main *= (1 + 0.04 * np.sin(2 * np.pi * 0.3 * np.arange(main.shape[1]) / SR))  # tape wobble-ish
    finish(main + M.get("drums"), dur, out, 1.5, crackle=0.06, rng=rng); return bpm


def organ(notes, length):
    t = tt(length); s = np.zeros_like(t)
    for nn in notes:
        fr = f(nn); s += sine(fr, t) + 0.5 * sine(2 * fr, t) + 0.3 * sine(3 * fr, t) + 0.15 * sine(4 * fr, t)
    return s / len(notes) * env_adsr(len(t), 0.005, 0.05, 0.8, 0.03)


def pick(rng, xs): return xs[int(rng.integers(len(xs)))]


def g_synthwave(dur, rng, out):
    """Variation axes: tempo/feel, progression, arp pattern, bass pattern, lead voice, drum pattern."""
    feel = pick(rng, ["drive", "drive", "chill"])  # chill = slower half-time
    bpm = rng.uniform(100, 114) if feel == "drive" else rng.uniform(84, 94)
    beat = 60 / bpm; bar = 4 * beat; key = 45 + int(rng.choice([0, 1, 2, 4, 5, -2, -3]))
    prog = pick(rng, [[(0, "m"), (8, "M"), (3, "M"), (10, "M")], [(0, "m"), (5, "m"), (8, "M"), (10, "M")],
                      [(0, "m"), (10, "M"), (8, "M"), (7, "M")], [(8, "M"), (10, "M"), (0, "m"), (0, "m")],
                      [(0, "m"), (3, "M"), (10, "M"), (5, "m")]])
    chords = [chord(key + r, q) for r, q in prog]; M = Mix(dur); nb = int(dur / bar) + 2
    arp_kind = pick(rng, ["up", "updown", "octave", "eighths"]); bass_kind = pick(rng, ["octave8", "roll16", "pulse"])
    lead_kind = pick(rng, ["saw", "bell", "pulse"]); pad_cut = rng.uniform(1300, 2600)
    four = feel == "drive" and rng.random() < 0.6; lead_from = int(pick(rng, [4, 8]))
    for b in range(nb):
        st = b * bar; ch = chords[b % 4]
        M.add(pad([n + 12 for n in ch], bar + 0.4, "saw", pad_cut, 0.25, 0.4), st, 0.5, 0.35)
        if bass_kind == "octave8":
            for k in range(8): M.add(sub_bass(ch[0] - 12 + (12 if k % 2 else 0), beat * 0.45, "saw", 700), st + k * beat / 2, 0.5, 0.42)
        elif bass_kind == "roll16":
            for k in range(16): M.add(sub_bass(ch[0] - 12, beat * 0.22, "saw", 600), st + k * beat / 4, 0.5, 0.36 if k % 4 else 0.46)
        else:
            for pos, ln in ((0, 1.4), (1.5, 0.4), (2, 1.4), (3.5, 0.4)): M.add(sub_bass(ch[0] - 12, beat * ln, "saw", 800), st + pos * beat, 0.5, 0.45)
        c = [ch[0] + 24, ch[1] + 24, ch[2] + 24]
        pat = {"up": c + [c[1] + 12 * (b % 2)], "updown": c + [c[1]], "octave": [c[0], c[0] + 12, c[2], c[0] + 12],
               "eighths": c + [c[0] + 12]}[arp_kind]
        steps, div = (8, 2) if arp_kind == "eighths" else (16, 4)
        for k in range(steps):
            t = tt(beat / div * 0.9); nn = pat[k % len(pat)]
            s_ = lp(saw(f(nn), t), 3500 * (0.5 + 0.5 * np.sin(np.pi * b / 8) ** 2) + 600) * np.exp(-t * 10)
            M.add(s_, st + k * beat / div, 0.35 if k % 2 else 0.65, 0.10, "arp")
        if b >= 1:
            kicks = range(4) if four else ((0, 2.5) if feel == "chill" else (0, 2))
            for k in kicks: M.add(kick(0.8, 0.4, 48, 130), st + k * beat, 0.5, 0.75, "drums")
            for pos in ((2,) if feel == "chill" else (1, 3)): M.add(snare(0.45, 180, 1.2), st + pos * beat, 0.5, 0.45, "snare")
            for k in range(8): M.add(hat(0.04), st + k * beat / 2 + beat / 4, 0.6, 0.07, "drums")
    mel = melody(rng, key + 12, MIN, chords, nb, density=rng.uniform(0.3, 0.5), lo=69, hi=86)
    for s, l, n in mel:
        if s >= lead_from * 4:
            t = tt(l * beat + 0.1)
            if lead_kind == "bell": v = bell(n, l * beat + 0.6) * 0.8; g = 0.14
            else:
                v = lp(pulse(f(n), t, 0.35) * 0.5 + saw(f(n + 0.07), t) * (0.5 if lead_kind == "saw" else 0.1), 4000) * env_adsr(len(t), 0.01, 0.1, 0.8, 0.08); g = 0.12
            M.add(v, s * beat, 0.5, g, "lead")
    n = M.N; dk = duck(n, beat, 0.65, 1 if four else 2)
    main = (M.get("main") + M.get("arp")) * dk
    lead = M.get("lead"); lead = lead + 0.45 * np.stack([delay(lead[0], beat * 0.75, 0.35), delay(lead[1], beat * 0.5, 0.35)])
    sn = M.get("snare"); sn = sn + 0.8 * np.stack([reverb(sn[0], 1.3), reverb(sn[1], 1.3)])
    wet = main + lead; wet = wet + 0.25 * np.stack([reverb(wet[0], 1.2), reverb(wet[1], 1.2)])
    finish(wet + sn + M.get("drums"), dur, out, 1.6)
    return f"{bpm:.0f} {feel} arp={arp_kind} bass={bass_kind} lead={lead_kind}"


def g_chiptune(dur, rng, out):
    bpm = rng.uniform(128, 148); beat = 60 / bpm; bar = 4 * beat; key = 48 + int(rng.choice([0, 2, 5, 7, -3]))
    prog = [(0, "M"), (7, "M"), (9, "m"), (5, "M")] if rng.random() < 0.5 else [(0, "M"), (5, "M"), (7, "M"), (0, "M")]
    chords = [chord(key + r, q) for r, q in prog]; M = Mix(dur); nb = int(dur / bar) + 2
    for b in range(nb):
        st = b * bar; ch = chords[b % 4]
        for k in range(8):
            nn = ch[0] - 12 + (12 if k % 2 else 0); t = tt(beat / 2 * 0.85)
            M.add(tri(f(nn), t) * env_adsr(len(t), 0.002, 0, 1, 0.01), st + k * beat / 2, 0.5, 0.40)
        if b % 2 == 1 or b >= 4:  # fast chord arpeggio
            for k in range(32):
                t = tt(beat / 8); nn = ch[k % 3] + 12
                M.add(pulse(f(nn), t, 0.125) * 0.5, st + k * beat / 8, 0.5, 0.06)
        if b >= 1:
            for pos in (0, 1.5, 2) if b % 2 else (0, 2, 2.5): M.add(chip_kick(), st + pos * beat, 0.5, 0.45)
            for pos in (1, 3): M.add(chip_noise(0.12, 2), st + pos * beat, 0.5, 0.28)
            for k in range(8): M.add(chip_noise(0.03, 1), st + k * beat / 2, 0.5, 0.07)
    mel = melody(rng, key + 12, MAJ, chords, nb, density=0.6, lo=72, hi=91, grid=0.25)
    for s, l, n in mel:
        if s >= 2 * 4:
            t = tt(l * beat * 0.92); vib = 1 + 0.004 * np.sin(2 * np.pi * 6 * t) * (t > 0.15)
            ph = np.cumsum(f(n) * vib) / SR; s_ = np.where((ph % 1) < 0.25, 1.0, -1.0)
            M.add(s_ * env_adsr(len(t), 0.002, 0.05, 0.7, 0.02), s * beat, 0.5, 0.16)
    m = M.get("main"); m = m + 0.25 * np.stack([delay(m[0], beat * 0.75, 0.2), delay(m[1], beat * 0.5, 0.2)])
    finish(lp(m, 9000), dur, out, 1.2); return bpm


def g_ambient(dur, rng, out):
    bpm = rng.uniform(60, 70); beat = 60 / bpm; bar = 4 * beat; key = 48 + int(rng.choice([0, 2, 4, 5, 7]))
    prog = [(0, "add9"), (9, "m7"), (5, "M7"), (7, "sus2")]
    chords = [chord(key + r, q) for r, q in prog]; M = Mix(dur); nb = int(dur / (2 * bar)) + 2
    for b in range(nb):
        st = b * 2 * bar; ch = chords[b % 4]
        M.add(pad([n + 12 for n in ch], 2 * bar + 2.5, "tri", 1600, 1.5, 2.0), st, 0.5, 0.55)
        M.add(sub_bass(ch[0] - 12, 2 * bar + 1, "sine"), st, 0.5, 0.30)
        t = st
        while t < st + 2 * bar:
            if rng.random() < 0.55:
                nn = key + 24 + int(rng.choice(PENT_MAJ)) + 12 * int(rng.random() < 0.3)
                M.add(bell(nn, 3.0), t, rng.uniform(0.25, 0.75), 0.10)
            t += beat * rng.choice([0.5, 1, 1.5])
        for k in range(16): M.add(shaker(0.1), st + k * beat / 2, 0.7, 0.015 if k % 2 else 0.025)
    m = M.get("main"); m = m + 0.6 * np.stack([reverb(m[0], 1.45, 5000), reverb(m[1], 1.5, 5000)])
    m = m + 0.3 * np.stack([delay(m[0], beat * 0.75, 0.4), delay(m[1], beat, 0.4)])
    finish(m, dur, out, 1.1); return bpm


def g_house(dur, rng, out):
    """Variation axes: progression, chord instrument, stab rhythm, bass pattern, lead voice, percussion."""
    bpm = rng.uniform(116, 126); beat = 60 / bpm; bar = 4 * beat; key = 48 + int(rng.choice([0, 1, 2, 3, 5, -2, -4]))
    prog = pick(rng, [[(0, "m7"), (5, "m7"), (10, "7"), (3, "M7")], [(2, "m7"), (7, "7"), (0, "M7"), (0, "M7")],
                      [(0, "m9"), (0, "m9"), (8, "M7"), (10, "7")], [(5, "M7"), (7, "7"), (4, "m7"), (9, "m7")],
                      [(0, "M7"), (9, "m7"), (2, "m7"), (7, "7")]])
    chords = [chord(key + r, q) for r, q in prog]; M = Mix(dur); nb = int(dur / bar) + 2
    stab = pick(rng, [[0.5, 1.75, 2.5, 3.25], [0.75, 1.5, 2.75, 3.5], [0.5, 1.5, 2.5, 3.5], [0, 0.75, 2.25, 3]])
    keys_kind = pick(rng, ["saw", "organ", "piano"]); bass_kind = pick(rng, ["offbeat", "roll", "octave"])
    lead_kind = pick(rng, ["marimba", "pluck", "bell", "none"]); perc = pick(rng, ["shaker", "rim", "none"])
    for b in range(nb):
        st = b * bar; ch = chords[b % 4]
        for pos in stab:
            vs = [n + 12 for n in ch]
            if keys_kind == "organ": M.add(lp(organ(vs, beat * 0.4), 3500), st + pos * beat, 0.45, 0.16)
            else:
                for k, v in enumerate(vs):
                    if keys_kind == "piano": sig = rhodes(v, beat * 0.6, 0.9)
                    else: t = tt(beat * 0.35); sig = lp(saw(f(v), t) + 0.3 * pulse(f(v + 12), t, 0.5), 2600) * np.exp(-t * 9)
                    M.add(sig, st + pos * beat, 0.35 + 0.1 * k, 0.07 if keys_kind == "saw" else 0.09)
        r = ch[0] - 12
        if bass_kind == "offbeat":
            for k in range(4): M.add(sub_bass(r + (12 if k == 3 else 0), beat * 0.4, "saw", 500), st + (k + 0.5) * beat, 0.5, 0.55)
        elif bass_kind == "roll":
            for k in range(16):
                if k % 4: M.add(sub_bass(r, beat * 0.2, "saw", 450), st + k * beat / 4, 0.5, 0.42)
        else:
            for k in range(8): M.add(sub_bass(r + (12 if k % 2 else 0), beat * 0.35, "saw", 600), st + k * beat / 2, 0.5, 0.40 if k % 2 else 0.5)
        if b >= 1:
            for k in range(4): M.add(kick(1.0, 0.35, 50, 120), st + k * beat, 0.5, 0.85, "drums")
            for pos in (1, 3): M.add(clap(), st + pos * beat, 0.5, 0.35, "drums")
            for k in range(4): M.add(hat(open_=True), st + (k + 0.5) * beat, 0.6, 0.12, "drums")
            for k in range(16): M.add(hat(0.03), st + k * beat / 4, 0.4, 0.04 if k % 2 else 0.06, "drums")
            if perc == "shaker":
                for k in range(8): M.add(shaker(0.1), st + k * beat / 2, 0.7, 0.05)
            elif perc == "rim":
                for pos in (0.75, 2.25, 3.75): M.add(rim(), st + pos * beat, 0.3, 0.12, "drums")
    if lead_kind != "none":
        mel = melody(rng, key + 12, PENT_MIN, chords, nb, density=rng.uniform(0.35, 0.55), lo=72, hi=88)
        for s, l, n in mel:
            if s >= 8 * 4:
                if lead_kind == "marimba": v = marimba(n, l * beat + 0.3) * 0.9 + 0.3 * marimba(n + 12, l * beat + 0.3)
                elif lead_kind == "pluck": v = lp(pluck(n, l * beat + 0.3, 0.7, 0.994, rng), 5000) * 0.8
                else: v = bell(n, l * beat + 0.8) * 0.7
                M.add(v, s * beat, 0.55, 0.16)
    n = M.N; m = M.get("main") * duck(n, beat, 0.7)
    m = m + 0.2 * np.stack([reverb(m[0]), reverb(m[1])])
    finish(m + M.get("drums"), dur, out, 1.7)
    return f"{bpm:.0f} keys={keys_kind} bass={bass_kind} lead={lead_kind} perc={perc}"


def g_marimba(dur, rng, out):
    bpm = rng.uniform(100, 114); beat = 60 / bpm; bar = 4 * beat; key = 55 + int(rng.choice([0, 2, -2, -5, 5]))
    prog = [(0, "M"), (5, "M"), (9, "m"), (7, "M")] if rng.random() < 0.5 else [(0, "M"), (9, "m"), (5, "M"), (7, "M")]
    chords = [chord(key + r, q) for r, q in prog]; M = Mix(dur); nb = int(dur / bar) + 2
    for b in range(nb):
        st = b * bar; ch = chords[b % 4]
        for k, pos in enumerate((0, 1, 2, 3)):  # pizzicato bass
            nn = ch[0] - 12 if k % 2 == 0 else ch[2] - 24
            while nn < 40: nn += 12
            M.add(lp(pluck(nn, beat * 0.9, 0.25, 0.99, rng), 1500), st + pos * beat, 0.5, 0.45)
        for pos in (0.5, 1.5, 2.5, 3.5):  # ukulele-ish strums off-beat
            for k, v in enumerate([n + 12 for n in ch]): M.add(pluck(v, beat * 0.5, 0.6, 0.993, rng), st + pos * beat + k * 0.012, 0.35, 0.055)
        if b >= 1:
            for k in range(8): M.add(shaker(), st + k * beat / 2, 0.65, 0.05 if k % 2 else 0.08)
            for pos in (1, 3): M.add(rim(), st + pos * beat, 0.4, 0.22)
            M.add(lp(kick(0.2, 0.3, 60, 80), 2500), st, 0.5, 0.35); M.add(lp(kick(0.2, 0.3, 60, 80), 2500), st + 2.5 * beat, 0.5, 0.25)
    mel = melody(rng, key, PENT_MAJ, chords, nb, density=0.55, lo=67, hi=88)
    for s, l, n in mel:
        if s >= 2 * 4:
            M.add(marimba(n, 1.2), s * beat, 0.6, 0.28)
            if l >= 1 and rng.random() < 0.5: M.add(marimba(n, 0.6, 0.6), (s + 0.25) * beat, 0.6, 0.15)  # roll-ish
    m = M.get("main"); m = m + 0.18 * np.stack([reverb(m[0]), reverb(m[1])])
    finish(m, dur, out, 1.4); return bpm


def g_jazz(dur, rng, out, seed=1):
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "music.py"), out, str(dur), str(seed)],
                       check=True, capture_output=True, text=True)
    return " ".join(r.stdout.split()[2:])


def render(out, dur, seed=1, genre=None):
    genre = genre or GENRES[seed % len(GENRES)]
    rng = np.random.default_rng(seed); np.random.seed(seed)
    fn = {"lofi": g_lofi, "synthwave": g_synthwave, "chiptune": g_chiptune, "ambient": g_ambient,
          "house": g_house, "marimba": g_marimba}.get(genre)
    bpm = fn(dur, rng, out) if fn else g_jazz(dur, rng, out, seed)
    return genre, bpm


if __name__ == "__main__":
    out = sys.argv[1]; dur = float(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    g = sys.argv[4] if len(sys.argv) > 4 else None
    genre, bpm = render(out, dur, seed, g); print("ok", genre, dur, bpm)
