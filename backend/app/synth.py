"""Procedural music and sound design (numpy). Not a neural model: original, licence-free and labelled as such."""
import numpy as np
import wave
SR = 48000
def save(path, x):
    x = np.asarray(x, "float64"); x = np.stack([x, x], 1) if x.ndim == 1 else x; m = np.abs(x).max() or 1
    with wave.open(str(path), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x / m * .82 * 32767).astype("<i2").tobytes())
def T(d): return np.arange(int(d * SR)) / SR
def lp(x, fc):
    """Zero-phase FFT low-pass; fc may only be a constant."""
    f = np.fft.rfft(x); q = np.fft.rfftfreq(len(x), 1 / SR); return np.fft.irfft(f / (1 + (q / fc) ** 4), len(x))
def bp(x, lo, hi): return lp(x, hi) - lp(x, lo)
def env(n, a, r): e = np.ones(n); a, r = min(n, int(a * SR)), min(n, int(r * SR)); e[:a] = np.linspace(0, 1, a) if a else 1; e[n - r:] *= np.linspace(1, 0, r) ** 1.6 if r else 1; return e
SFX_LEN = {"whoosh": .7, "impact": 1.6, "riser": 2.2, "click": .08, "pop": .16, "ding": 1.4, "sub-drop": 1.5, "glitch": .45, "rain": 8, "wind": 8, "room": 8, "crackle": 6}
def sfx(kind, seed=0, dur=None):
    r = np.random.default_rng(seed); d = dur or SFX_LEN[kind]; t = T(d); n = len(t); N = r.standard_normal(n); p = t / d
    def sweep(lo, hi, shape): # crossfade band-passed noise layers to fake a moving filter
        c = np.geomspace(lo, hi, 7); pos = shape * 6; return sum(bp(N, f * .7, f * 1.4) * np.clip(1 - np.abs(pos - i), 0, 1) for i, f in enumerate(c))
    if kind == "whoosh": m = sweep(300, 5000, np.sin(p * np.pi)) * np.sin(p * np.pi) ** 2; return np.stack([m * (1 - p * .7), m * (.3 + p * .7)], 1)
    if kind == "riser": return sweep(200, 7000, p) * p ** 2 + .25 * np.sin(2 * np.pi * np.cumsum(110 * 2 ** (p * 2)) / SR) * p ** 2
    if kind == "impact": return np.sin(2 * np.pi * np.cumsum(38 + 90 * np.exp(-t * 28)) / SR) * np.exp(-t * 4) + .5 * lp(N, 1800) * np.exp(-t * 16) + .08 * lp(N, 500) * np.exp(-t * 2)
    if kind == "sub-drop": return np.sin(2 * np.pi * np.cumsum(28 + 75 * np.exp(-t * 2.6)) / SR) * env(n, .01, .7)
    if kind == "click": return bp(N, 1500, 9000) * np.exp(-t * 180)
    if kind == "pop": return np.sin(2 * np.pi * np.cumsum(300 + 900 * p) / SR) * np.exp(-t * 32)
    if kind == "ding": return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in ((1318, 1, 4), (2637, .45, 6), (3951, .2, 9), (5274, .1, 12)))
    if kind == "glitch": g = np.repeat(r.random(int(d * 40) + 1) > .45, SR // 40)[:n]; return g * (np.sign(np.sin(2 * np.pi * 180 * t)) * .3 + np.round(N * 2) / 4)
    if kind == "rain": return (bp(N, 900, 9000) * .5 + (r.random(n) > .9996) * r.random(n) * 9) * env(n, .5, .8)
    if kind == "wind": return bp(N, 120, 700) * (.6 + .4 * np.sin(2 * np.pi * .23 * t + 1)) * env(n, .8, 1)
    if kind == "room": return (lp(N, 220) + .08 * np.sin(2 * np.pi * 60 * t)) * env(n, .5, .8)
    if kind == "crackle": return lp((r.random(n) > .9992) * r.standard_normal(n) * 12, 7000) + .03 * bp(N, 500, 4000)
    raise ValueError(kind)
MOODS = {  # bpm, root midi, chord degrees (semitones, minor?), drums, brightness
    "tense": (92, 45, [(0, 1), (0, 1), (-4, 0), (-2, 0)], .5, 700), "curious": (104, 50, [(0, 1), (5, 0), (3, 0), (-2, 0)], .6, 1500), "uplifting": (112, 48, [(0, 0), (7, 0), (9, 1), (5, 0)], .8, 2400), "dark": (76, 41, [(0, 1), (1, 0), (0, 1), (-4, 0)], .35, 500),
    "playful": (118, 53, [(0, 0), (9, 1), (5, 0), (7, 0)], .8, 2800), "epic": (88, 43, [(0, 1), (-4, 0), (3, 0), (-2, 0)], 1, 1400), "calm": (72, 50, [(0, 0), (5, 0), (9, 1), (5, 0)], 0, 1200), "driving": (124, 45, [(0, 1), (3, 0), (-2, 0), (5, 1)], 1, 1800)}
def music(mood, dur, seed=0):
    """Pad, bass, arpeggio and drums that enter in stages, so a short video has an arc instead of a loop."""
    bpm, root, prog, drums, bright = MOODS.get(mood, MOODS["curious"]); r = np.random.default_rng(seed); beat = 60 / bpm; bar = beat * 4; n = int(dur * SR); hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    L, R = np.zeros(n + SR * 4), np.zeros(n + SR * 4)
    def put(x, at, g=1, pan=.5): i = int(at * SR); x = x[:max(0, len(L) - i)]; L[i:i + len(x)] += x * g * np.cos(pan * np.pi / 2); R[i:i + len(x)] += x * g * np.sin(pan * np.pi / 2)
    saw = lambda f, t: sum(np.sin(2 * np.pi * f * k * t + k) / k for k in range(1, 9))
    kt = T(.28); kick = np.sin(2 * np.pi * np.cumsum(46 + 110 * np.exp(-kt * 38)) / SR) * np.exp(-kt * 11); ht = T(.05); hat = bp(r.standard_normal(len(ht)), 7000, 15000) * np.exp(-ht * 85); st = T(.2); snare = (bp(r.standard_normal(len(st)), 900, 7000) * np.exp(-st * 22) + .4 * np.sin(2 * np.pi * 190 * st) * np.exp(-st * 26))
    bars = int(np.ceil(dur / bar)); pat = r.permutation([0, 1, 2, 3, 2, 1, 4, 2]); hat_on = r.random(16) > .35
    for b in range(bars):
        at = b * bar; prog_ = b / max(1, bars); off, minor = prog[(b // (2 if bpm > 100 else 1)) % 4]; m = root + off; ch = [m, m + (3 if minor else 4), m + 7, m + 12, m + (15 if minor else 16)]
        t = T(bar + 1.2); e = env(len(t), .5, 1.3)
        for j, x in enumerate(ch[:4]):
            for det in (-.06, .07): put(lp(saw(hz(x + 12 + det), t), bright * (.5 + .7 * prog_)) * e, at, .055, .5 + det * 5 * (1 if j % 2 else -1))
        if prog_ >= .1:
            bt = T(beat * 1.8)
            for q in (0, 2.5): put(lp(saw(hz(m - 12), bt), 260) * env(len(bt), .01, .3), at + q * beat, .3)
        if prog_ >= .2:
            at_ = T(.5)
            for q in range(8): x = ch[pat[q]] + 24; put((np.sin(2 * np.pi * hz(x) * at_) + .3 * np.sin(4 * np.pi * hz(x) * at_)) * np.exp(-at_ * 9), at + q * beat / 2, .07, .3 + .4 * (q % 2))
        last = b == bars - 1
        if drums and prog_ >= .3 and not last:
            for q in (0, 2) if drums < .7 else (0, 1.5, 2): put(kick, at + q * beat, .55 * drums)
            for q in (1, 3): put(snare, at + q * beat, .16 * drums, .5)
            for q in range(16):
                if hat_on[q]: put(hat, at + q * beat / 4, .05 * drums * (1 if q % 4 == 2 else .55), .62)
    x = np.stack([L[:n], R[:n]], 1); d = int(.23 * SR)
    for g, k in ((.22, 1), (.12, 2), (.06, 3)): x[d * k:] += x[:-d * k, ::-1] * g
    return np.tanh(x * 1.3) * env(n, .05, min(2, dur / 5))[:, None]
