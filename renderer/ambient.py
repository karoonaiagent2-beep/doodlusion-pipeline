"""Ambient loops from recorded instruments (owner, 2026-12-31: same tempo, no synth sound): soft piano, harp, cello,
strings and choir from the FluidR3 soundfont (MIT licence), smeared and placed in a long generated hall.
The seed picks key, chords and pattern. Everything wraps circularly, so the loop has no seam.
Needs: fluidsynth, fluid-soundfont-gm (apt), mido. Usage: python renderer/ambient.py out.wav [seed] [beats]"""
import os, subprocess, sys, tempfile, wave
import mido
import numpy as np
from scipy.signal import butter, sosfiltfilt

SR = 48000
BPM = 86.3681
SF2 = next((p for p in (os.path.expanduser("~/sf2/FluidR3_GM.sf2"), "/usr/share/sounds/sf2/FluidR3_GM.sf2") if os.path.exists(p)), "FluidR3_GM.sf2")
# voicings in D: low root, then four to five open notes; arp notes are played as soft eighths
CHORDS = {"D": ([38, 50, 57, 64, 66, 69], [62, 69, 74, 76, 78, 76, 74, 69]), "Bm": ([35, 47, 54, 62, 64, 69], [59, 66, 74, 76, 78, 76, 74, 66]),
          "G": ([31, 43, 55, 59, 66, 69], [59, 67, 74, 78, 81, 78, 74, 67]), "A": ([33, 45, 57, 62, 64, 71], [57, 64, 74, 76, 81, 76, 74, 64]),
          "Em": ([40, 52, 59, 62, 66, 67], [59, 64, 71, 74, 78, 74, 71, 64]), "F#m": ([42, 54, 57, 61, 64, 69], [57, 64, 69, 73, 76, 73, 69, 64])}
PROGS = [("D", "Bm", "G", "A"), ("G", "D", "Em", "Bm"), ("Bm", "G", "D", "A"), ("Em", "G", "D", "A"), ("D", "F#m", "G", "Em"), ("G", "A", "Bm", "D")]


def render(out, seed=1, beats=24):
    B = 60 / BPM; N = round(beats * B * SR); rng = np.random.default_rng(seed); W = tempfile.mkdtemp(prefix="amb_")
    F = np.fft.rfftfreq(N, 1 / SR); hum = lambda s: rng.normal(0, s)

    def play(notes, prog, name):
        """(beat, length in beats, midi note, velocity) -> stereo at unit level, wrapped to the loop length"""
        m = mido.MidiFile(ticks_per_beat=960); tr = mido.MidiTrack(); m.tracks.append(tr)
        tr.append(mido.MetaMessage("set_tempo", tempo=int(B * 1e6))); tr.append(mido.Message("program_change", program=prog))
        ev, t = [], 0
        for b, l, n, v in notes:
            ev += [(max(0, b), 1, n, int(v)), (max(0, b) + l, 0, n, 0)]
        for b, on, n, v in sorted(ev):
            k = int(round(b * 960)); tr.append(mido.Message("note_on" if on else "note_off", note=n, velocity=v, time=k - t)); t = k
        p = os.path.join(W, name); m.save(p + ".mid")
        subprocess.run(["fluidsynth", "-ni", "-q", "-R", "0", "-C", "0", "-g", "0.8", "-r", str(SR), "-T", "raw", "-O", "float",
                        "-F", p + ".raw", SF2, p + ".mid"], check=True, capture_output=True)
        a = np.fromfile(p + ".raw", "<f4").reshape(-1, 2).astype(float); o = np.zeros((N, 2))
        for s in range(0, len(a), N):
            c = a[s:s + N]; o[:len(c)] += c
        return o / np.sqrt((o ** 2).mean())

    def filt(x, lo=None, hi=None):
        g = np.ones(len(F))
        if hi: g /= np.sqrt(1 + (F / hi) ** 4)
        if lo: g /= np.sqrt(1 + (lo / np.maximum(F, 1e-3)) ** 4)
        return np.fft.irfft(np.fft.rfft(x, axis=0) * g[:, None], N, axis=0)

    def hall(x, rt=6.0, dark=3200):
        t = np.arange(N) / SR; ir = np.zeros((N, 2))
        for lo, hi, k in ((60, 400, 1.0), (400, 1500, .85), (1500, dark, .5), (dark, 9000, .22)):
            z = sosfiltfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), rng.normal(size=(N, 2)), axis=0)
            ir += z * np.exp(-6.9 * t / (rt * k))[:, None] * (1 - np.exp(-t / .05))[:, None]
        ir = np.roll(ir, int(.03 * SR), 0); ir /= np.sqrt((ir ** 2).sum(0))
        return np.fft.irfft(np.fft.rfft(x, axis=0) * np.fft.rfft(ir, axis=0), N, axis=0)

    def smear(x, win=.35):
        """spectral smear of recorded sound: keeps the timbre, removes the attacks"""
        n = int(win * SR) // 2 * 2; w = np.hanning(n)[:, None]; o = np.zeros((N, 2))
        for p in range(0, N, n // 4):
            i = (p + np.arange(n)) % N; X = np.fft.rfft(x[i] * w, axis=0)
            ph = np.exp(2j * np.pi * rng.random((len(X), 1))) * np.exp(.5j * rng.normal(size=X.shape))
            o[i] += np.fft.irfft(abs(X) * ph, n, axis=0) * w
        return o / np.sqrt((o ** 2).mean())

    prog = PROGS[int(rng.integers(len(PROGS)))]; key = int(rng.choice([-4, -2, 0, 0, 2, 3])); L = beats / 4
    shift = int(rng.integers(8)); harp_at = [(0, 3, L - 2), (0, 2, 3.5), (1, 3, 4.5)][int(rng.integers(3))]
    pn, hp, ce, st, co, lo = [], [], [], [], [], []
    for c, name in enumerate(prog):
        ch, arp = CHORDS[name]; ch = [n + key for n in ch]; arp = [n + key for n in arp]; b0 = c * L
        for n in ch[2:]:
            st.append((b0, L + .3, n, 62)); co.append((b0 + .5, L - .2, n + (0 if n > 60 else 12), 58))
        ce += [(b0, L - .1, ch[1], 66), (b0 + L / 2, L / 2, ch[2], 50)]
        for k in range(2):
            lo.append((b0 + L / 2 * k, L / 2 - .5, ch[0] if ch[0] >= 33 else ch[0] + 12, 46 - 8 * k))
        for k in range(int(2 * L)):                       # soft eighth notes carry the tempo
            if c % 2 and (k + shift) % 9 in (5, 8): continue
            pn.append((b0 + k * .5 + abs(hum(.012)), 2.2, arp[(k + shift * (c > 1)) % 8],
                       np.clip(43 + 7 * (k % 8 == 0) + 3 * (k % 4 == 0) + hum(3), 28, 58)))
        for k, n in zip(harp_at, (ch[3] + 12, ch[4] + 12, ch[5] + 12)):
            hp.append((b0 + k + abs(hum(.015)), 3, n, 46 + hum(4)))
    piano, harp, cello = play(pn, 0, "pn"), play(hp, 46, "hp"), play(ce, 42, "ce")
    strg, choir, low = play(st, 48, "st"), play(co, 52, "co"), play(lo, 0, "lo")
    felt = filt(piano, 120, 1500); bed = filt(smear(strg + .6 * choir + .5 * cello), 90, 1900)
    shape = np.sqrt(1 / np.maximum(F, 60)) * (F > 150) / np.sqrt(1 + (F / 2600) ** 4)
    air = np.fft.irfft(np.fft.rfft(rng.normal(size=(N, 2)), axis=0) * shape[:, None], N, axis=0); air /= np.sqrt((air ** 2).mean())
    u = np.arange(N)[:, None] / N
    swell = .62 + .38 * np.sin(2 * np.pi * 4 * u - 1.2); tide = (.5 + .5 * np.sin(2 * np.pi * 2 * u - .8)) ** 2
    dry = .30 * felt + .10 * filt(harp, 200, 3000) + .16 * filt(cello, 60, 1400) + .18 * filt(low, 35, 500)
    send = .45 * felt + .30 * filt(harp, 250, 4500) + .22 * cello + .18 * filt(choir, 200, 2600) + .10 * low
    mix = filt(1.35 * dry + .30 * hall(send) + .55 * bed * swell + .03 * air * (.35 + tide), 32, 9000)
    mix /= np.abs(mix).max() * 1.12
    with wave.open(out, "wb") as o:
        o.setnchannels(2); o.setsampwidth(2); o.setframerate(SR); o.writeframes((mix * 32767).astype("<i2").tobytes())
    return f"{'-'.join(prog)} key{key:+d}"


if __name__ == "__main__":
    print("ok ambient", render(sys.argv[1], *(int(x) for x in sys.argv[2:4])))
