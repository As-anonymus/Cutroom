"""The promo's track, cut to the same 128 bpm grid as promo.js. Run from backend: .venv/bin/python ../promo/sound.py"""
import sys; sys.path.insert(0, ".")
import numpy as np
from pathlib import Path
from app import synth
from app.synth import SR, T, bp, lp, env
BAR, BEAT, END = 1.875, 1.875 / 4, 23.75 * 1.875; n = int((END + 1) * SR); L, R, SL, SR_ = (np.zeros(n) for _ in range(4)); rng = np.random.default_rng(4); hz = lambda m: 440 * 2 ** ((m - 69) / 12)
def put(x, at, g=1, pan=.5, duck=False):
    x = np.stack([x, x], 1) if x.ndim == 1 else x; i = int(at * SR); x = x[:max(0, n - i)]; a, b = (SL, SR_) if duck else (L, R); a[i:i + len(x)] += x[:, 0] * g * np.cos(pan * np.pi / 2) * 1.41; b[i:i + len(x)] += x[:, 1] * g * np.sin(pan * np.pi / 2) * 1.41
saw = lambda f, t: sum(np.sin(2 * np.pi * f * k * t + k * k) / k for k in range(1, 14))
t = T(.34); kick = np.tanh(1.8 * np.sin(2 * np.pi * np.cumsum(47 + 170 * np.exp(-t * 42)) / SR) * np.exp(-t * 8.5)); t = T(.24); N = rng.standard_normal(len(t)); clap = bp(N, 900, 8500) * (np.exp(-t * 24) + .6 * np.exp(-np.abs(t - .012) * 300)); t = T(.05); hat = bp(rng.standard_normal(len(t)), 7500, 16000) * np.exp(-t * 80); t = T(.2); ohat = bp(rng.standard_normal(len(t)), 7000, 16000) * np.exp(-t * 17)
S = [2, 2, 2, 2, 2.75, 2, 1.5, 2, 1.5, 2, 2, 2]; st = np.cumsum([0] + S) * BAR # the same bars as promo.js
# prompt: key clicks, a pulse and a riser into the drop
for i in range(38): put(synth.sfx("click", i), .35 + 2.1 * i / 38 + rng.uniform(-.012, .012), .34, .45 + rng.uniform(0, .1))
for b in range(6): put(kick * .5, b * BEAT, .45)
t = T(3.2); put(sum(lp(saw(hz(m), t), 500) for m in (45, 52, 57)) * env(len(t), 1.2, .3), 0, .035); put(synth.sfx("riser", 1), st[1] - 2.2, .4); put(synth.sfx("click", 99), 3.0, 1.1); put(synth.sfx("pop", 2), 3.0, .8)
CH = [(45, 1), (41, 0), (48, 0), (43, 0)]
bars = int(END / BAR)
for b in range(2, bars):
    at = b * BAR; root, minor = CH[b % 4]; full = b >= 4; last = b >= 22; brk = 13 <= b < 15
    for q in range(4):
        if not last or (b == 22 and q == 0): put(kick, at + q * BEAT, .8)
        if q % 2 and not last: put(clap, at + q * BEAT, .34)
        if not last: put(ohat, at + (q + .5) * BEAT, .16, .6)
        for h in range(4):
            if full and not last and not brk: put(hat, at + (q + h / 4) * BEAT, .10 + .05 * (h % 2), .4)
            if not last and (q * 4 + h) % 4: t = T(BEAT / 4 * .95); put(np.tanh(2 * lp(saw(hz(root - 12 + (12 if (q * 4 + h) % 8 == 7 else 0)), t), 420 if full else 260)) * env(len(t), .004, .03), at + (q + h / 4) * BEAT, .30, .5, True)
    ch = [root + 12, root + 12 + (3 if minor else 4), root + 19, root + 24]
    for q in ([0, .75, 1.5, 2.5, 3.25] if not last else [0]):
        t = T(.22 if not last else 2.6); e = np.exp(-t * (11 if not last else 1.5)) * env(len(t), .003, .04)
        for m in ch: 
            for d in (-.09, .09): put(lp(saw(hz(m + d), t), 3200 if full else 1500) * e, at + q * BEAT, .055, .5 + d * 4, True)
    if full and not last:
        for i in range(16): m = [ch[0], ch[2], ch[1], ch[3]][(i * 3 + b) % 4] + 12; t = T(.13); put((np.sin(2 * np.pi * hz(m) * t) + .3 * np.sign(np.sin(2 * np.pi * hz(m) * t))) * np.exp(-t * 26), at + i * BEAT / 4, .07, .3 + .4 * (i % 2), True)
g = np.ones(n) # the mix breathes around each kick
for b in range(2 * 4, 22 * 4): i = int(b * BEAT * SR); k = np.arange(int(.24 * SR)) / (.24 * SR); g[i:i + len(k)] = np.minimum(g[i:i + len(k)], .25 + .75 * k)
L += SL * g; R += SR_ * g
for i, x in enumerate(st[1:-1], 1): put(synth.sfx("impact", i), x, .75 if i in (1, 10, 11) else .5); put(synth.sfx("whoosh", i), x - .4, .4) if i > 1 else None
for i in range(8): put(synth.sfx("whoosh", 20 + i), st[2] + i * BEAT - .12, .16)
for i in range(3): put(synth.sfx("impact", 30 + i), st[3] + i * BEAT * 1.5, .3)
for i, ok in enumerate((1, 1, 0)): put(synth.sfx("ding" if ok else "glitch", 40), st[5] + BEAT * (1.5 + i * 1.5) + BEAT * .75, .3 if ok else .34)
put(synth.sfx("sub-drop", 3), st[1], .7); put(synth.sfx("riser", 5), st[10] - 2.2, .32); put(synth.sfx("sub-drop", 6), st[10], .7)
for i in range(4): put(synth.sfx("pop", 50 + i), st[7] + BEAT * (1 + i), .5); put(synth.sfx("whoosh", 60 + i), st[7] + BEAT * (1 + i) - .2, .2); put(synth.sfx("pop", 70 + i), st[9] + BEAT * (.8 + i * .75), .35)
for x in (.95, 1.35, 2.05, 2.95, 3.25, 3.6, 4.0): put(synth.sfx("click", int(x * 100)), st[4] + x, .8)
x = np.stack([L, R], 1)[:int(END * SR)]; x = np.tanh(x / np.percentile(np.abs(x), 99.7) * 1.15); f = int(.5 * SR); x[-f:] *= np.linspace(1, 0, f)[:, None]
synth.save(Path("../samples/promo/sound.wav"), x)
