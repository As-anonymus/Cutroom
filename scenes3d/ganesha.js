import * as K from './kit.js'
const { THREE, clamp, lerp, ease, span, pop, rnd, pose, group } = K, { sin, cos, PI, abs } = Math
K.setLook('clay')
const put = (s, c, x = 0, y = 0, z = 0, r = 0) => { s.add(c.root); c.root.position.set(x, y, z); c.root.rotation.y = r; return c }
const hearts = (s, n, f) => K.swarm(s, n, K.heartGeo(.16), [K.mat(0xff4d7d, { emissive: 0xff2060, emissiveIntensity: .35 }), 0xff8fb0], f)
const lift = (i, t, w = 3, z = 0) => { const q = (t * (.28 + rnd(i) * .2) + rnd(i + 7)) % 1; return { p: [(rnd(i + 1) - .5) * w + sin(t * 2 + i) * .15, .4 + q * 4.2, z + (rnd(i + 3) - .5) * 1.5], s: sin(q * PI) * 1.1, r: [0, sin(t * 2 + i) * .5, 0] } }
export const pads = [.5, .5, .55, .7, .75, .75, .9, .75, 1.5]
export const titles = [[0, 'The Great Race'], [8, 'Family first']]
export const scenes = [
  // 1. the mango, the brothers, the rivalry
  (at) => {
    const s = K.kailash(), m = K.mango(), g = put(s, K.ganesha(), -.86, 0, 0), k = put(s, K.kartikeya(), .86, 0, 0); s.add(m.root); const a = at('Two') - .1, b = at('And') - .05
    return { s, up(t, d, cam) {
      s.tick(t); m.pose(t)
      if (t < a) { g.root.visible = k.root.visible = false; m.root.position.set(0, 2.1, 0); m.root.scale.setScalar(pop(t / .5)); cam([lerp(-.7, .5, t / a), 2, lerp(5.4, 4.3, ease(t / a))], [0, 1.75, 0], 42); return }
      g.root.visible = k.root.visible = true; m.root.scale.setScalar(.62); m.root.position.set(0, 2.95, -.1)
      if (t < b) { const j = abs(sin(t * 7)), j2 = abs(sin(t * 7 + 1.1)); g.root.position.y = j * .42; k.root.position.y = j2 * .5; pose(g, t, { aL: [2.7, .1, .1], aR: [2.7, .1, .1], hx: -.3, mood: 2, flap: 1.6, curl: 1, squash: (1 - j) * .1 }); pose(k, t, { aL: [2.7, .1, .1], aR: [2.7, .1, .1], hx: -.3, mood: 2, squash: (1 - j2) * .1, seed: 2 }); cam([0, 1.7, 8.2], [0, 1.35, 0], 38) }
      else { const q = span(t, b, b + .5), h = sin(t * 9) * .03; g.root.position.y = k.root.position.y = 0; g.root.rotation.y = q * 1.15; k.root.rotation.y = -q * 1.15; const o = { aL: [0, .5, 1.3], aR: [0, .5, 1.3], lean: .16 * q + h, mood: -1, hx: .05 }; pose(g, t, { ...o, curl: 1.3 }); pose(k, t, { ...o, seed: 2 }); const z = span(t, b, d); cam([0, 1.6, lerp(7.4, 5.9, z)], [0, 1.45, 0], 38) }
    } }
  },
  // 2. the rule
  (at) => {
    const s = K.kailash({ top: '#5a6fe8', bottom: '#ffc7a8' }); K.dais(s, -.4); const sh = put(s, K.shiva(), -.78, .42, -.4, .12), pa = put(s, K.parvati(), .78, .42, -.4, -.12), m = K.mango(); s.add(m.root)
    const s2 = K.stage('#141a52', '#7a4fd0', { amb: 1.6 }), gl = K.globe(s2, 1.35); gl.position.y = 1.9; const g = put(s2, K.ganesha()), k = put(s2, K.kartikeya()); g.scale = k.scale = .36
    const stars = K.swarm(s2, 60, new THREE.OctahedronGeometry(.045), [K.mat(0xffffff, { emissive: 0xffffff, emissiveIntensity: 1 })], (i, t) => ({ p: [(rnd(i) - .5) * 9, rnd(i + 5) * 10 - 2, -4 - rnd(i + 2) * 3], s: .7 + sin(t * 4 + i) * .5 }))
    const dash = [...Array(40)].map((_, i) => { const a = i / 40 * 2 * PI, h = group(s2, cos(a) * 2.02, 1.9 + sin(a) * 2.02 * .28, sin(a) * 2.02 * -.96); return K.box(h, .15, .15, .15, K.gold(), 0, 0, 0) }); const c = at('First') - .08
    return { get s() { return this.w }, w: s, up(t, d, cam) {
      if (t < c) { this.w = s; s.tick(t); m.pose(t); m.root.position.set(0, 3.35, .2); m.root.scale.setScalar(.6); pose(sh, t, { aR: [.1, .15, .2], aL: [.9 + sin(t * 3) * .2, .3, .7], talk: 1, hy: .1 }); pose(pa, t, { aR: [.8 + sin(t * 3 + 1) * .15, .25, .8], aL: K.NAMASTE.map(x => x * .4), seed: 1, hz: .05 }); cam([lerp(-.6, .5, t / c), 2, lerp(9.6, 8.6, t / c)], [0, 1.75, 0], 38) }
      else { this.w = s2; const q = t - c, e = d - c; stars(t); gl.rotation.y = -t * .8; [[k, .55], [g, -.25]].forEach(([p, a]) => { const w = a * .8 + sin(t * 2) * .04, r = 1.45; p.root.position.set(sin(w) * r, 1.9 + cos(w) * r, .1); p.root.rotation.set(0, PI / 2 * .8, 0); p.root.rotation.z = -w; pose(p, t, { walk: 1.1, speed: 15, aL: [.5, .1, 1.2], aR: [.5, .1, 1.2], lean: .18, mood: p === k ? 1 : 2 }) }); dash.forEach((b, i) => b.scale.setScalar(pop((q - i / 40 * e * .7) / .22))); cam([sin(q * .3) * .8, 2.6, lerp(9.6, 8.1, ease(q / e))], [0, 1.95, 0], 38) }
    } }
  },
  // 3. the peacock
  (at) => {
    const s = K.kailash(), p = K.peacock(), k = K.kartikeya(); s.add(p.root)
    const s2 = K.stage('#1f7ff0', '#c4ecff', { amb: 1.9 }), sea = K.box(s2, 60, .4, 90, 0x2a9cf0, 0, -9, -25), isl = [...Array(14)].map((_, i) => { const g = group(s2, (rnd(i) - .5) * 24, -8.7, 0); K.box(g, 2 + rnd(i + 1) * 3, .7, 2 + rnd(i + 2) * 3, 0xffe2a0, 0, 0, 0); K.box(g, 1.6 + rnd(i + 1) * 2.4, .9, 1.6 + rnd(i + 2) * 2.4, 0x4fc25a, 0, .35, 0); K.mountain(g, 0, 0, 1 + rnd(i + 4) * 2.6, 1.6, 0x9a7b5c); return g })
    const cl = [...Array(16)].map((_, i) => K.cloud(s2, 0, 0, 0, .7 + rnd(i) * .7, i * 5)), w = at('whoosh!') - .12, z = at('He') + .1, star = group(s2); for (const [x, y] of [[1, .13], [.13, 1], [.3, .3]]) K.add(star, new THREE.OctahedronGeometry(.3), K.mat(0xffffff, { emissive: 0xfff3b0, emissiveIntensity: 1.2 })).scale.set(x, y, .3)
    return { get s() { return this.w }, w: s, up(t, d, cam) {
      if (t < w) {
        this.w = s; s.tick(t); if (p.root.parent !== s) s.add(p.root); p.root.position.set(.1, 0, 0); p.root.rotation.set(0, .55, 0); p.root.scale.setScalar(1); p.pose(t, 0, pop(t / .6)); const j = clamp((t - .15) / .75), e = ease(j)
        if (j < 1) { if (k.root.parent !== s) s.add(k.root); k.root.position.set(lerp(-1.7, .1, e), lerp(0, .75, e) + sin(j * PI) * 1.5, lerp(.7, -.06, e)); k.root.rotation.set(0, lerp(1.4, .55, e), 0); pose(k, t, { aL: [2.4 * sin(j * PI), .4, .2], aR: [2.4 * sin(j * PI), .4, .2], mood: 2, sit: j > .6 ? (j - .6) * 2.5 : 0 }) }
        else { p.seat.add(k.root); k.root.position.set(0, -.5, 0); k.root.rotation.set(0, 0, 0); pose(k, t, { sit: 1, aL: [1.1, 0, .3], aR: [2.6 + sin(t * 12) * .2, .2, .1], mood: 2 }) }
        cam([-.4, 1.9, 9.2], [-.1, 1.55, 0], 38)
      } else {
        this.w = s2; if (p.root.parent !== s2) s2.add(p.root); if (k.root.parent !== p.seat) p.seat.add(k.root); k.root.position.set(0, -.5, 0); k.root.rotation.set(0, 0, 0); const q = t - w, far = Math.pow(clamp((t - z) / (d - z - .25)), 1.7), v = q * 26
        p.root.position.set(lerp(-1.2, .1, ease(q / .5)) + far * 1.6, lerp(-.6, .9, ease(q / .5)) + sin(t * 3) * .12 + far * 7, -far * 62); p.root.rotation.set(-.1, lerp(.7, PI + .3, ease((t - z + .45) / .5)), sin(t * 2.2) * .12); p.root.scale.setScalar(1); p.pose(t, 1, .55); pose(k, t, { sit: 1, aL: [1.2, 0, .3], aR: [1.2, 0, .3], lean: .25, mood: 2 })
        cl.forEach((c, i) => { const dir = t < z - .2 ? 1 : 1, u = (rnd(i + 3) * 60 + v) % 60; c.position.set((rnd(i) * 4 + 2.9) * (i % 2 ? 1 : -1), rnd(i + 8) * 10 - 4.5, u - 57) }); isl.forEach((g, i) => { g.position.z = (rnd(i + 6) * 80 + v) % 80 - 74 }); star.position.set(1.7, 7.9, -60); const tw = clamp((t - d + .42) / .3); star.scale.set(sin(tw * PI) * 9, sin(tw * PI) * 9, .3); star.rotation.z = tw * 1.5; p.root.visible = tw < .45; cam([sin(q) * .3, 1.4, 7.6], [0, 1.25 + far * 1.5, 0], 42)
      }
    } }
  },
  // 4. the mouse
  (at) => {
    const s = K.kailash({ top: '#3aa0f2', bottom: '#ffe3b8' }), g = put(s, K.ganesha(), -.35), m = K.mouse(); s.add(m.root); const a = at('Well,'), b = at('tiny') - .12
    return { s, up(t, d, cam) {
      s.tick(t); const hop = t > b ? abs(sin((t - b) * 8)) * .16 * clamp(1.6 - (t - b)) : 0, dn = span(t, a, a + .4); m.root.position.set(.62, hop, .75); m.root.rotation.y = t > b ? -.25 : -.75; m.root.scale.setScalar(.82); m.pose(t, 0)
      pose(g, t, { hx: dn * .42, hy: dn * .5, aL: [.2 + dn * .5, .35, .5], aR: [.2, .35, .5], mood: t < a ? 1 : 2, flap: t < a ? 1.4 : .3, curl: .3 }); g.root.rotation.y = .1
      if (t < b) cam([0, 1.7, lerp(7, 6.4, t / b)], [0, 1.15, 0], 38); else { const q = ease((t - b) / .9); cam([.75, .75, lerp(4.2, 3.1, q)], [.55, .3, .6], 38) }
    } }
  },
  // 5. too slow, then an idea
  (at) => {
    const s = K.kailash(), g = K.ganesha(), m = K.mouse(); s.add(m.root); m.b.add(g.root); const rocks = [...Array(12)].map((_, i) => { const q = group(s, 0, 0, -1.7 - rnd(i)); K.box(q, .5 + rnd(i) * .5, .4 + rnd(i + 2) * .5, .5, 0xaab8dd, 0, .15, 0); return q }), puff = K.swarm(s, 14, new THREE.SphereGeometry(.13, 12, 10), [K.mat(0xffffff, { transparent: true, opacity: .8 })], (i, t) => { const q = (t * 1.6 + i / 14) % 1; return t < stop ? { p: [-1 - q * 1.3, .15 + q * .5, .2 + (rnd(i) - .5) * .5], s: (1 - q) * 1.3 } : null })
    const stop = at('So') - .05, th = at('And') - .08, id = at('thought.') + .12, bulb = group(s), L = K.mat(0xfff0a0, { emissive: 0xffd400, emissiveIntensity: .9 }); K.ball(bulb, .27, L); K.cyl(bulb, .12, .1, .2, 0x9aa3b5, 0, -.31, 0); const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: K.radial('255,226,110'), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); glow.scale.setScalar(2); bulb.add(glow)
    return { s, up(t, d, cam) {
      s.tick(t); puff(t); const v = Math.min(t, stop) * 1.5; rocks.forEach((r, i) => { r.position.x = 7 - ((i * 1.25 + v) % 15) })
      if (t < th) { if (g.root.parent !== m.b) m.b.add(g.root); const run = t < stop ? 1 : 0, br = clamp((t - stop) / .3); m.root.position.set(0, 0, 0); m.root.rotation.y = 1.15; m.root.scale.setScalar(1.12); m.pose(t, run); g.root.position.set(0, -.28, -.06); g.root.rotation.set(0, 0, 0); pose(g, t, { sit: 1, aL: [1.2 + (run ? sin(t * 16) * .2 : 0), .2, .3], aR: [1.2, .2, .3], lean: run ? .12 + sin(t * 16) * .04 : lerp(.4, 0, br), mood: run ? 1 : 2, flap: run ? 1.6 : .3 }); g.root.scale.multiplyScalar(.9); cam([0, 1.55, 7.6], [0, 1.05, 0], 38) }
      else { if (g.root.parent !== s) s.add(g.root); m.root.position.set(.95, 0, .1); m.root.rotation.y = -.5; m.root.scale.setScalar(.8); m.pose(t, 0); g.root.position.set(-.1, t > id ? abs(sin(clamp((t - id) / .45) * PI)) * .35 : 0, 0); g.root.rotation.y = .12; const on = t > id; pose(g, t, { aR: on ? [2.8, .1, .05] : [1.35, -.25, 1.75], aL: [.15, .35, 1.1], hx: on ? -.12 : -.18, hz: on ? 0 : .16, hy: on ? 0 : -.2, mood: on ? 2 : 0, flap: on ? 1.8 : .3, curl: on ? 1.2 : .7 }); bulb.position.set(.1, 2.75 + sin(t * 4) * .04, .1); cam([0, 1.7, lerp(5.9, 5.2, span(t, th, d))], [0, 1.45, 0], 38) }
      bulb.scale.setScalar(t < th ? 0.0001 : Math.max(.0001, pop((t - id) / .35)))
    } }
  },
  // 6. the walk around his parents
  (at) => {
    const s = K.kailash({ top: '#7468e6', bottom: '#ffb98f' }), dd = K.dais(s, 0); dd.scale.set(.68, 1, .68); const sh = put(s, K.shiva(), -.7, .42, 0, .1), pa = put(s, K.parvati(), .7, .42, 0, -.1), g = put(s, K.ganesha()); g.scale = .7; sh.scale = 1; pa.scale = .95
    const R = 1.88, N = 44, st = [...Array(N)].map((_, i) => { const a = PI / 2 + i / N * 2 * PI, h = group(s, cos(a) * R, .03, sin(a) * R); const c = K.cyl(h, .1, .1, .04, K.mat(0xffc93a, { emissive: 0xffa800, emissiveIntensity: .9 }), 0, 0, 0, 16); c.castShadow = false; return h })
    return { s, up(t, d, cam) {
      s.tick(t); const q = clamp((t - .15) / (d - .35)), a = PI / 2 + q * 2 * PI; g.root.position.set(cos(a) * R, 0, sin(a) * R); g.root.rotation.y = -a; pose(g, t, { walk: .8, speed: 7, aL: K.NAMASTE, aR: K.NAMASTE, flap: .7 }); const look = clamp(Math.atan2(cos(a) * R, Math.max(.4, sin(a) * R + .3)), -.7, .7); pose(sh, t, { hy: look, hx: .12, aL: [.5, .1, .9], aR: [.1, .12, .2] }); pose(pa, t, { hy: look, hx: .14, aR: [.7, -.1, 1.2], aL: [.7, -.1, 1.2], seed: 1 }); st.forEach((h, i) => h.scale.setScalar(Math.max(.0001, pop((q - i / N) * 14)))); cam([.6 - sin(q * 2) * 1.4, lerp(4.4, 3.6, q), lerp(11, 10.4, q)], [0, 1.15, 0], 38)
    } }
  },
  // 7. my whole world
  (at) => {
    const s = K.kailash({ top: '#f07f9c', bottom: '#ffe0a8' }), sh = put(s, K.shiva(), -.8, .42, -.9, .15), pa = put(s, K.parvati(), .88, .42, -.9, -.2), g = put(s, K.ganesha(), .05, 0, 1.1, .25), H = hearts(s, 16, (i, t) => lift(i, t, 3.4, -.3)), e = K.globe(s, .42), w = at('whole') - .15; K.dais(s, -.9).scale.set(.75, 1, .75); g.scale = .7; sh.scale = 1; pa.scale = .95
    return { s, up(t, d, cam) { s.tick(t); H(t); pose(g, t, { aL: K.NAMASTE, aR: K.NAMASTE, hx: -.05, hy: sin(t * 1.4) * .12, curl: .8, flap: .5, mood: 0 }); pose(sh, t, { hx: .22, hy: .2, aL: [.6, -.1, .9], aR: [.2, .1, .3] }); pose(pa, t, { hx: .24, hy: -.22, hz: .08, aL: [.9, -.2, 1.5], aR: [.9, -.2, 1.5], seed: 1 }); e.position.set(.05, 3.55 + sin(t * 2) * .06, -.7); e.rotation.y = t; e.scale.setScalar(Math.max(.0001, pop((t - w) / .4))); const q = ease(t / d); cam([.1, 2, lerp(8.8, 7.7, q)], [.05, 1.65, 0], 38) } }
  },
  // 8. back too late
  (at) => {
    const s = K.kailash(), p = K.peacock(), k = K.kartikeya(), g = put(s, K.ganesha(), -.72, 0, .5, .15), m = K.mango(); s.add(p.root, m.root); const b = at('But') - .1, conf = K.confetti(s, 110, 5, 5)
    return { s, up(t, d, cam) {
      s.tick(t); m.pose(t); m.root.scale.setScalar(.5)
      if (t < b) { const q = ease(t / (b * .72)), l = 1 - q; if (k.root.parent !== p.seat) p.seat.add(k.root); g.root.visible = m.root.visible = false; k.root.position.set(0, -.5, 0); k.root.rotation.set(0, 0, 0); p.root.position.set(lerp(3.4, .1, q), l * 4.2 + (q > .98 ? abs(sin(t * 9)) * .05 : 0), lerp(-9, 0, q)); p.root.rotation.set(0, lerp(-.5, -.35, q), l * -.3); p.pose(t, clamp(l * 3), .7); pose(k, t, { sit: 1, aL: [1.1, 0, .3], aR: [2.7 * q, .2, .1], lean: l * .3, mood: 2 }); conf(-9); cam([0, 1.9, 9], [0, 1.6, 0], 38) }
      else { const u = t - b; if (k.root.parent !== s) s.add(k.root); g.root.visible = m.root.visible = true; k.root.position.set(.88, 0, .1); k.root.rotation.set(0, -.55, 0); p.root.position.set(1.9, 0, -3); p.root.rotation.set(0, -.7, 0); p.pose(t, 0, 1); const j = abs(sin(u * 6)) * .22; g.root.position.y = j; pose(g, t, { aL: [2.85, -.06, .1], aR: [2.85, -.06, .1], mood: 2, flap: 1.8, curl: 1.3 }); m.root.position.set(-.66, 2.75 + j, .62); pose(k, t, { mood: 2, aL: [2.2, .45, 1.9], aR: [2.2, .45, 1.9], hy: -.35, lean: -.1, seed: 2 }); conf(u + .5); cam([0, 1.8, lerp(7.9, 6.9, span(t, b, d))], [0, 1.45, 0], 38) }
    } }
  },
  // 9. together
  (at) => {
    const s = K.kailash({ top: '#ff8f6b', bottom: '#ffe6a6' }); K.dais(s, -.9).scale.set(.75, 1, .75); const sh = put(s, K.shiva(), -.68, .42, -.9, .1), pa = put(s, K.parvati(), .68, .42, -.9, -.1), g = put(s, K.ganesha(), -.56, 0, 1.15, .12), k = put(s, K.kartikeya(), .56, 0, 1.15, -.12), m = K.mouse(), H = hearts(s, 22, (i, t) => lift(i, t, 4.4, -.2)); s.add(m.root); g.scale = k.scale = .74; m.root.position.set(0, 0, 2); m.root.scale.setScalar(.55)
    return { s, up(t, d, cam) { s.tick(t); H(t); m.pose(t, .25); const w = sin(t * 9) * .3; pose(g, t, { aR: [2.7, .35 + w, .2], aL: [.2, 1.1, .3], mood: 2, flap: 1.2, curl: 1, hz: .06 }); pose(k, t, { aL: [2.7, .35 - w, .2], aR: [.2, 1.1, .3], mood: 2, seed: 2, hz: -.06 }); pose(sh, t, { aR: [2.5, .3 + w * .6, .3], aL: [.5, .2, .5], hx: .08 }); pose(pa, t, { aL: [2.5, .3 - w * .6, .3], aR: [.5, .2, .5], hx: .08, seed: 1 }); cam([sin(t * .5) * .5, 2, lerp(9.6, 8.3, ease(t / d))], [0, 1.6, 0], 38) } }
  },
]
