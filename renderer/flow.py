"""Full-screen moving graphics for DOODLUSION (owner, 2027-01-01): no drawing, no hand, no text, seamless loop, 60 fps.

Scenes (spec.render.scene):
  lace   circle-inversion fractal on a hexagonal lattice, poured through a two-pole conformal map = endless spiral zoom
  tiles  the same on a square lattice
  waves  op-art wave bands over a horizon with a striped orb; the world wraps into a planet and back
Everything else comes from spec.render.seed and spec.render.palette. All motion is periodic in the clip length, so the
last frame runs into the first. Each anti-aliasing sample has its own moment in time, which gives motion blur for free.
"""
import cmath, math
import numpy as np
from numba import njit, prange

FPS = 60
BPM = 86.3681          # tempo the owner approved 2026-12-31
BEATS = 24
TAU = 2 * math.pi
S3 = math.sqrt(3.0)
SCENES = ("lace", "tiles", "waves")
# black > deep orange > brand orange > white are fixed (brand.json); only the last three (the cool side) change
ACCENTS = {"teal": ("8fd3d0", "0f5570", "08142c"), "violet": ("c9b6f2", "5a3aa0", "160a30"),
           "rose": ("f5b3c0", "a02450", "28060f"), "emerald": ("a9e0b4", "146b4a", "04201a"),
           "azure": ("a6cdf7", "1c55b0", "06123a"), "mono": ("c9c4ba", "5c564d", "141210")}


def _lin(h):
    return [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)]


def palette(name):
    return np.array([_lin(c) for c in ("000000", "4a2006", "FCA003", "fff6e2") + ACCENTS[name]])


@njit(fastmath=True, inline="always")
def fold(x, y, sq):
    """move into the cell of the nearest lattice point (spacing 2)"""
    if sq:
        return x - 2 * round(x * .5), y - 2 * round(y * .5)
    r = y / S3; q = (x - r) * 0.5; s = -q - r
    rq = round(q); rr = round(r); rs = round(s)
    dq = abs(rq - q); dr = abs(rr - r); ds = abs(rs - s)
    if dq > dr and dq > ds: rq = -rr - rs
    elif dr > ds: rr = -rq - rs
    return x - (2 * rq + rr), y - S3 * rr


@njit(fastmath=True, inline="always")
def pal(t, P):
    n = P.shape[0]; t = (t - math.floor(t)) * n; i = int(t) % n; f = t - int(t); f = f * f * (3 - 2 * f); j = (i + 1) % n
    return P[i, 0] + (P[j, 0] - P[i, 0]) * f, P[i, 1] + (P[j, 1] - P[i, 1]) * f, P[i, 2] + (P[j, 2] - P[i, 2]) * f


@njit(parallel=True, fastmath=True, cache=True)
def _lace(W, H, A, P, iters, wave, sq):
    n = A.shape[0]; out = np.zeros((H, W, 3), np.float32); m = min(W, H)
    ox = (.125, .625, .375, .875); oy = (.375, .125, .875, .625)
    for j in prange(H):
        for i in range(W):
            R = G = B = 0.0
            for a in range(n):
                pxr, pxi, qr, qi, kr, ki, tr, ti, s, phase, glow, ring = A[a]
                X = (i + ox[a % 4] - W / 2) / m * 2; Y = (j + oy[a % 4] - H / 2) / m * 2
                ar = X - pxr; ai = Y - pxi; br = X - qr; bi = Y - qi
                ra = ar * ar + ai * ai + 1e-7; rb = br * br + bi * bi + 1e-7
                rho = 0.5 * math.log(ra / rb); th = math.atan2(ai * br - ar * bi, ar * br + ai * bi)
                x = kr * rho - ki * th + tr; y = kr * th + ki * rho + ti
                dr = ar / ra - br / rb; di = -ai / ra + bi / rb
                sc = math.sqrt((kr * kr + ki * ki) * (dr * dr + di * di)); px = 2.0 / m
                trap = 1.6; itf = 0.0; acc = 0.0; edge = 0.5
                for k in range(iters):
                    fp = sc * px                       # size of one pixel at this depth: stop before detail aliases
                    if fp > 0.6: break
                    x, y = fold(x, y, sq)
                    r2 = x * x + y * y + 1e-9
                    w = 1.0 if fp < 0.15 else (0.6 - fp) / 0.45
                    rr = r2 + (1 - w) * 0.6
                    if rr < trap: trap = rr
                    e = abs(r2 - s * 0.80) + (1 - w) * 0.5
                    if e < edge: edge = e
                    acc += w * math.exp(-5 * r2); itf += w * min(1.0, r2)
                    q = s / r2; x *= q; y *= q; sc *= q
                hh = phase - wave * rho + 0.085 * itf + 0.10 * acc
                r, g, b = pal(hh, P); r1, g1, b1 = pal(hh + 0.42, P)
                k1 = math.exp(-7 * trap); r += (r1 - r) * k1; g += (g1 - g) * k1; b += (b1 - b) * k1
                lum = 0.14 + 1.15 * min(1.0, edge * 3.2)
                d = rho - ring; d = d - 7.0 * round(d / 7.0); lum *= 1 + 1.1 * math.exp(-d * d * 5)
                hi = math.exp(-trap * 30) * 0.28
                pg = glow * (0.010 / (ra + 0.010) + 0.010 / (rb + 0.010))
                R += r * lum + hi + pg; G += g * lum + hi * .72 + pg * .55; B += b * lum + hi * .35 + pg * .18
            out[j, i, 0] = R / n; out[j, i, 1] = G / n; out[j, i, 2] = B / n
    return out


@njit(fastmath=True, inline="always")
def _ss(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a))); return x * x * (3 - 2 * x)


@njit(fastmath=True)
def _shade(x, y, u, oy, P, Q, vy, fp):
    """x: 2-periodic and even, y up with the horizon at 0. Q: wave n1, n2, band frequency, ridge n1, ridge n2, orb radius,
    bands per loop, orb spins per loop, colour cycles, colour offset. vy: how fast y moves here (units per second),
    fp: size of a pixel in y"""
    T = TAU; n1, n2, bf, r1, r2_, rad, nb, no, nc, c0 = Q
    ax = abs(x - 2 * round(x * .5)); q = math.pi * ax
    refl = y < 0; Y = y
    if refl:
        d = -y; Y = d + 0.05 * math.sin(26 * d / (0.35 + d) - T * 10 * u) * (0.25 + d) + 0.02 * math.cos(3 * q + T * 2 * u)
        ax = abs(ax + 0.02 * math.sin(40 * d / (0.3 + d) - T * 13 * u)); q = math.pi * ax
        if Y < 0: Y = -Y
    m = 0.10 + 0.16 * math.cos(q) + 0.07 * math.cos(r1 * q) + 0.035 * abs(math.sin(4 * q)) + 0.02 * abs(math.sin(r2_ * q))
    dx = ax; dy = Y - oy; ro = math.sqrt(dx * dx + dy * dy)
    hh = Y - m
    amp = 0.13 * math.exp(-0.55 * max(0.0, hh))
    wv = amp * (math.cos(n1 * q + 0.8 * math.sin(T * u)) + 0.55 * math.cos(n2 * q - T * u) * math.cos(T * u))
    v = hh + wv + 0.30 * math.exp(-ro * ro * 7.0)
    s = math.sin(T * (bf * math.log(1.0 + 1.9 * max(-0.4, v)) - nb * u))
    # bands that would sweep past faster than ~3 a second melt together, like motion blur: no strobing (photosensitive viewers)
    hz = abs(vy) * bf * 1.9 / (1.0 + 1.9 * max(-0.4, v)); keep = (1 - _ss(2.0, 4.0, hz)) * (1 - _ss(.25, .6, fp * bf * 1.9 / (1.0 + 1.9 * max(-0.4, v))))
    e = 0.5 + (_ss(-0.12, 0.12, s) - 0.5) * keep
    r, g, b = pal(c0 + 0.16 * v - nc * u, P); a2, b2, c2 = pal(c0 + 0.47 + 0.16 * v - nc * u, P)
    sh = 0.72 + 0.38 * (0.64 + (abs(s) - 0.64) * keep)
    R = (r * e + a2 * .35 * (1 - e)) * sh; G = (g * e + b2 * .35 * (1 - e)) * sh; B = (b * e + c2 * .35 * (1 - e)) * sh
    gl = math.exp(-max(0.0, ro - rad) * 9) * 0.5
    R += gl; G += 0.36 * gl; B += 0.02 * gl
    ins = _ss(rad + .006, rad - .006, ro)
    if ins > 0:
        nz = math.sqrt(max(0.0, 1 - (ro / rad) ** 2)); w = math.atan2(dy, dx + 1e-9) / T
        c = _ss(.3, .7, 0.5 + 0.5 * math.sin(T * (3.2 * math.log(ro + 0.02) + no * u) + 6 * T * w)); f = 0.25 + 0.95 * nz
        R += ins * ((c + 0.02) * f - R); G += ins * ((0.63 * c + 0.01) * f - G); B += ins * ((0.18 * c + 0.02) * f - B)
    mt = _ss(0.004, -0.004, hh)
    if mt > 0:
        li = keep * _ss(.80, .97, math.sin(T * (9 * (-hh) + 1.2 * math.sin(3 * q) + 0.7 * math.cos(8 * q) - 3 * u)))
        r, g, b = pal(c0 + .3 - 1.4 * hh + 2 * u, P); rim = math.exp(hh * 55) * 0.7
        R += mt * (li * r * .9 + 0.006 + rim - R); G += mt * (li * g * .9 + 0.008 + rim * .36 - G)
        B += mt * (li * b * .9 + 0.018 + rim * .03 - B)
    if refl:
        d = -y; f = 0.78 - 0.25 * min(1.0, d); R *= f * .8; G *= f * .95; B = B * f * 1.1 + 0.02
        hl = math.exp(-d * 40) * .6; R += hl; G += hl * .36; B += hl * .02
    return R, G, B


@njit(parallel=True, fastmath=True, cache=True)
def _waves(W, H, A, P, Q):
    n = A.shape[0]; out = np.zeros((H, W, 3), np.float32); M = min(W, H)
    ox = (.125, .625, .375, .875); oys = (.375, .125, .875, .625)
    for j in prange(H):
        for i in range((W + 1) // 2):
            R = G = B = 0.0
            for a in range(n):
                u, z, oy, p0, q0, h0, p1, q1, h1 = A[a]   # poles below (sea) and above (sky) now and one frame later
                X = (i + ox[a % 4] - W / 2) / M * 2 * z; Y = -(j + oys[a % 4] - H / 2) / M * 2 * z
                # two-pole conformal map: pole far below = a flat horizon, pole in the middle = a tiny planet
                X2 = X * X + 1e-7
                y = .9 * (.5 * math.log((X2 + (Y - p0) ** 2) / (X2 + (Y - q0) ** 2)) - h0)
                y1 = .9 * (.5 * math.log((X2 + (Y - p1) ** 2) / (X2 + (Y - q1) ** 2)) - h1)
                x = 2 / math.pi * abs(math.atan2(X, Y - p0) + math.atan2(X, q0 - Y))
                fp = 1.8 * z / M * (1 / math.sqrt(X2 + (Y - p0) ** 2) + 1 / math.sqrt(X2 + (Y - q0) ** 2))
                a1, b1, c1 = _shade(x, y, u, oy, P, Q, (y1 - y) * FPS, fp); R += a1; G += b1; B += c1
            for c, v in ((0, R), (1, G), (2, B)):
                out[j, i, c] = v / n; out[j, W - 1 - i, c] = v / n
    return out


class Scene:
    def __init__(self, render, beats=BEATS):
        self.name = render.get("scene", "lace"); self.pal_name = render.get("palette", "teal"); seed = int(render.get("seed", 1))
        if self.name not in SCENES or self.pal_name not in ACCENTS:
            raise SystemExit(f"flow: unknown scene/palette {self.name}/{self.pal_name}; scenes {SCENES}, palettes {tuple(ACCENTS)}")
        self.total = beats * 60 / BPM; self.nf = round(self.total * FPS); self.P = palette(self.pal_name)
        g = np.random.default_rng([seed, SCENES.index(self.name)]); pick = lambda xs: xs[int(g.integers(len(xs)))]
        if self.name == "waves":
            self.Q = np.array([pick([2, 3, 4, 5, 6]), pick([5, 7, 9]), g.uniform(7.5, 12), pick([2, 3, 5]), pick([7, 9, 11]),
                               g.uniform(.13, .22), pick([13, 15, 17]), pick([5, 6, 8]), pick([1, 2]), g.uniform(0, 1)], float)
            self.p = dict(oy=g.uniform(.9, 1.05), amp=g.uniform(.25, .36), off=g.uniform(0, TAU), start=pick([0, 12]))
            return
        sq = self.name == "tiles"; self.sq = sq
        vec = (lambda a, b: complex(2 * a, 2 * b)) if sq else (lambda a, b: complex(2 * a + b, S3 * b))
        arms = pick([(5, 0), (5, 1), (5, 2), (6, 1), (4, 3), (6, 0), (7, 1)] if sq else
                    [(5, 0), (4, 2), (5, 1), (6, 0), (6, 1), (5, 3), (7, 0), (4, 4)])
        V = vec(*arms); self.K = V / (2j * math.pi)      # one turn around a pole = one lattice step, so no seam
        turns, twist, best = g.uniform(6.8, 8.6), g.uniform(0, 1.6) * pick([-1, 1]), None
        for a in range(-24, 25):
            for b in range(-24, 25):
                f = vec(a, b) / self.K; c = abs(f.real - turns) + .8 * abs(f.imag - twist)
                if best is None or c < best[0]: best = (c, vec(a, b))
        self.flow = best[1]                              # lattice step per loop = the endless zoom
        self.wave = g.uniform(.10, .24) * pick([-1, 1, 1])
        self.p = dict(orbit=pick([1, -1, 0]), ang=g.uniform(0, TAU), sway=g.uniform(.25, .7), s0=g.uniform(1.15, 1.3) if sq else g.uniform(1.07, 1.13),
                      s1=g.uniform(.14, .22) if sq else g.uniform(.09, .14), sp=g.uniform(0, TAU), cyc=pick([3, 4]), c0=g.uniform(0, 1),
                      far=g.uniform(.7, 1.1), cp=g.uniform(0, TAU))

    def _params(self, t):
        u = t / self.total; p = self.p
        if self.name == "waves":
            def poles(w):                                # the planet rises into the frame, stays, and sinks again
                m = .5 - .5 * math.cos(TAU * (w + p["start"] / 24)); m = m * m * (3 - 2 * m)
                lo, hi, top = -2.1 * (1 - m), 4 + 8 * m, -.30 + .74 * m
                return [lo, hi, math.log((top - lo) / (hi - top))]
            return [u, 1.0 + .05 * math.cos(TAU * u), p["oy"] + p["amp"] * math.cos(TAU * 2 * u + p["off"])] + poles(u) + poles(u + 1 / FPS / self.total)
        c = .5 - .5 * math.cos(TAU * u + p["cp"])        # poles apart (double spiral) <-> one pole centred (tunnel)
        ang = p["ang"] + TAU * p["orbit"] * u + p["sway"] * math.sin(TAU * u)
        a = -(.10 + p["far"] * (1 - c) ** 1.3) * cmath.exp(1j * ang); q = (.75 + 2.6 * c) * cmath.exp(1j * ang)
        T = (u + .03 * math.sin(TAU * 2 * u - 1)) * self.flow
        glow = .9 * (.55 + .225 * math.cos(TAU * t * BPM / 60) ** 2)
        return [a.real, a.imag, q.real, q.imag, self.K.real, self.K.imag, T.real, T.imag,
                p["s0"] + p["s1"] * math.sin(TAU * u + p["sp"]), p["c0"] + p["cyc"] * u, glow, -3.5 + 7 * ((u * 6) % 1)]

    def frame(self, W, H, t, samples=4, shutter=0.6):
        A = np.array([self._params(t + a / samples * shutter / FPS) for a in range(samples)])
        o = _waves(W, H, A, self.P, self.Q) if self.name == "waves" else _lace(W, H, A, self.P, 11, self.wave, self.sq)
        o = np.clip(o, 0, None); o = o / (1 + .12 * o)
        return (np.clip(o, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)


def art(render):
    """grey fingerprint picture for pipeline/image_guard.py: three moments of the loop side by side, 0..1"""
    s = Scene(render)
    return np.hstack([s.frame(180, 774, s.total * k / 3) for k in range(3)]).mean(2).astype(np.float32) / 255
