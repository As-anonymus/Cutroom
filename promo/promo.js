// The Cutroom promo. Every screen is a capture of the app and every clip is a video it made. Cut to 128 bpm: one bar is 1.875 s.
import * as THREE from 'three'
const I = new URLSearchParams(location.search).get('i'), post = (u, b) => fetch(u, { method: 'POST', body: b })
addEventListener('error', e => post('/fail', e.message + ' ' + e.lineno)); addEventListener('unhandledrejection', e => post('/fail', String(e.reason?.stack ?? e.reason)))
const job = await (await fetch('/part?i=' + I)).json(), { w: W, h: H } = job, TALL = H > W, U = Math.min(W, H) / 1080
const INK = '#0c0c0e', HOT = '#ff7a45', CREAM = '#f6efe4', SUN = '#ffd23f', BAR = 1.875, BEAT = BAR / 4
for (const [n, f] of [['Big', 'archivo-black/files/archivo-black-latin-400-normal'], ['UI', 'inter/files/inter-latin-500-normal'], ['Tall', 'anton/files/anton-latin-400-normal']]) document.fonts.add(await new FontFace(n, `url(/node_modules/@fontsource/${f}.woff2)`).load())
const cv = new OffscreenCanvas(W, H), g = cv.getContext('2d'), img = async u => { const i = new Image(); i.src = u; await i.decode(); return i }
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), out = x => 1 - (1 - clamp(x)) ** 4, inn = x => clamp(x) ** 3, io = x => { x = clamp(x); return x < .5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2 }, back = x => { x = clamp(x); return 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2 }, mix = (a, b, k) => a + (b - a) * k, rnd = n => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x) }

// ---------- 3D: real screens and clips as cards in space
const gl = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); gl.setSize(W, H); gl.setClearColor(0, 0)
const cam = new THREE.PerspectiveCamera(TALL ? 52 : 34, W / H, .1, 200)
const tex = i => { const t = new THREE.Texture(i); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16; t.needsUpdate = true; return t }
function card(t, w, h, r = .06) {
  const s = new THREE.Shape(), x = -w / 2, y = -h / 2; s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r); s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h); s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r); s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y)
  const q = new THREE.ShapeGeometry(s, 10), p = q.attributes.position, uv = q.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, (p.getX(i) + w / 2) / w, (p.getY(i) + h / 2) / h)
  return new THREE.Mesh(q, new THREE.MeshBasicMaterial({ map: t, side: THREE.DoubleSide, transparent: true }))
}
const CLIPS = ['buzzy', 'ganesha', 'lava', 'storm', 'news'], ctex = {}, seen = {}
for (const c of CLIPS) ctex[c] = tex(await img(`/samples/promo/clips/${c}/001.jpg`))
async function play(c, t) { const n = 1 + Math.floor(Math.max(0, t) * 30) % 235; if (seen[c] === n) return; seen[c] = n; ctex[c].image = await img(`/samples/promo/clips/${c}/${String(n).padStart(3, '0')}.jpg`); ctex[c].needsUpdate = true }
const shot = {}; for (const s of ['editor', 'discover', 'calendar', 'analytics', 'publishing']) shot[s] = tex(await img(`/samples/promo/shots/${s}.jpg`))
let edAt = 0; async function editing(t) { const n = 1 + Math.min(job.edits - 1, Math.floor(Math.max(0, t) * 30)); if (n === edAt) return; edAt = n; shot.editor.image = await img(`/samples/promo/editor/${String(n).padStart(3, '0')}.jpg`); shot.editor.needsUpdate = true }
const logo = await img('/web/public/icon.svg')
const world = () => new THREE.Scene(), draw = s => { gl.render(s, cam); g.drawImage(gl.domElement, 0, 0) }, look = (p, l = [0, 0, 0], roll = 0) => { cam.position.set(...p); cam.up.set(Math.sin(roll), Math.cos(roll), 0); cam.lookAt(...l) }

// ---------- type
const font = (px, f = 'Big') => { g.font = `${px}px ${f}` }
function fit(s, w, px, f) { font(px, f); const m = g.measureText(s).width; return m > w ? px * w / m : px }
function slam(s, x, y, w, px, col, k, { f = 'Big', from = 1.5, tilt = 0, split = true, align = 'center' } = {}) { // k: seconds since it hit
  if (k < 0) return; px = fit(s, w, px, f); const e = out(k / .28), z = mix(from, 1, e) + k * .012
  g.save(); g.translate(x, y); g.rotate(tilt); g.scale(z, z); font(px, f); g.textAlign = align; g.textBaseline = 'middle'; g.globalAlpha = clamp(k / .05)
  const d = (1 - e) * 26 * U; if (split && d > .4) { g.globalCompositeOperation = 'source-over'; g.fillStyle = '#19e3ff'; g.fillText(s, -d, 0); g.fillStyle = '#ff2d6b'; g.fillText(s, d, 0) }
  g.fillStyle = col; g.fillText(s, 0, 0); g.restore()
}
const fill = c => { g.fillStyle = c; g.fillRect(0, 0, W, H) }
const pill = (x, y, w, h, r, c) => { g.fillStyle = c; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill() }
function wipe(col, k) { // a slab that crosses the frame and reveals the next scene behind it
  if (k <= 0 || k >= 1) return; const a = io(k) * 2.6 - .8, s = W * .28; g.fillStyle = col; g.beginPath(); const x0 = (a - .8) * W, x1 = a * W; g.moveTo(x0 + s, 0); g.lineTo(x1 + s, 0); g.lineTo(x1, H); g.lineTo(x0, H); g.fill() }
function rays(cx, cy, n, a, t, c) { g.save(); g.translate(cx, cy); g.rotate(t * .25); g.fillStyle = c; g.globalAlpha = a; const R = W + H; for (let i = 0; i < n; i++) { g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, R, i * 2 * Math.PI / n, (i + .5) * 2 * Math.PI / n); g.fill() } g.restore() }

// ---------- scenes: [bars, draw(t seconds into the scene, length)]
const IDEA = 'A tiny robot who is scared of the dark', PH = 9 / 16
const S = [
  [2, async (t, L) => { // the prompt
    fill(INK); const n = Math.floor(clamp((t - .35) / 2.1) * IDEA.length), hit = t - 3.0, z = 1 + t * .03 + (hit > 0 ? inn(hit / .75) * 7 : 0), w = TALL ? W * .88 : 1240 * U, h = (TALL ? 250 : 150) * U
    const gr = g.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * .6); gr.addColorStop(0, `rgba(255,122,69,${.10 + .16 * out(t / 3)})`); gr.addColorStop(1, 'rgba(255,122,69,0)'); g.fillStyle = gr; g.fillRect(0, 0, W, H)
    g.save(); g.translate(W / 2, H / 2); g.scale(z, z); g.globalAlpha = out(t / .3)
    g.shadowColor = HOT; g.shadowBlur = 60 * U * out(t / 2); pill(-w / 2, -h / 2, w, h, 34 * U, '#1d1d21'); g.shadowBlur = 0; g.lineWidth = 3 * U; g.strokeStyle = HOT; g.stroke()
    g.textAlign = 'left'; g.textBaseline = 'middle'; font(46 * U, 'UI'); g.fillStyle = CREAM; const s = IDEA.slice(0, n), cur = Math.floor(t * 3.2) % 2 && n >= IDEA.length ? 0 : 1; let lines = [s]
    if (TALL && s.length > 21) lines = [s.slice(0, 20), s.slice(20)]
    lines.forEach((l, i) => g.fillText(l, -w / 2 + 50 * U, (i - (lines.length - 1) / 2) * 62 * U)); const last = lines.at(-1); if (cur) { g.fillStyle = HOT; g.fillRect(-w / 2 + 56 * U + g.measureText(last).width, ((lines.length - 1) / 2) * 62 * U - 28 * U, 5 * U, 56 * U) }
    const b = 210 * U, press = hit > -.12 && hit < .1 ? .93 : 1, bx = TALL ? w / 2 - b / 2 - 28 * U : w / 2 - b / 2 - 28 * U, by = TALL ? h / 2 + 70 * U : 0; g.save(); g.translate(bx, by); g.scale(press, press); pill(-b / 2, -47 * U, b, 94 * U, 22 * U, HOT); g.fillStyle = '#1c0d05'; g.textAlign = 'center'; font(36 * U); g.fillText('Create', 0, 2 * U); g.restore(); g.restore()
    if (hit > .3) { g.globalAlpha = inn((hit - .3) / .4); fill(CREAM); g.globalAlpha = 1 }
  }],
  [2, async (t, L) => { // out bursts the real video
    fill(HOT); rays(W / 2, H / 2, 18, .16, t, '#fff'); for (const c of CLIPS) await play(c, t + 1)
    const w = world(), k = out(t / .55), hero = card(ctex.buzzy, 2 * PH * 2, 4 * 1, .12); hero.scale.setScalar(mix(.05, TALL ? .92 : .98, back(t / .5))); hero.rotation.set(0, mix(-2.6, -.2 + t * .1, k), mix(.5, .03, k)); w.add(hero)
    for (let i = 0; i < 26; i++) { const c = card(ctex[CLIPS[i % 5]], PH * 1.7, 1.7, .08), a = i * 2.4, r = 2.5 + rnd(i) * 3.4, z = -16 + ((rnd(i + 9) * 24 + t * 6.5 + k * 8) % 26); c.position.set(Math.cos(a) * r * (TALL ? .75 : 1.35), Math.sin(a) * r * (TALL ? 1.3 : .8), z - 4); c.rotation.set(Math.sin(a) * .4, -Math.cos(a) * .5, (rnd(i + 3) - .5) * .6); c.material.opacity = clamp((5 - c.position.z) / 3) * clamp((c.position.z + 19) / 4); if (c.position.z > 1 && Math.abs(c.position.x) < 2.2) c.visible = false; if (Math.abs(c.position.y) < 1.9 && !TALL) c.position.y += c.position.y < 0 ? -2.1 : 2.1; w.add(c) }
    look([Math.sin(t) * .3, 0, TALL ? 6.6 : 8.6 - t * .25], [0, 0, 0], Math.sin(t * .8) * .03); draw(w)
    const px = (TALL ? 170 : 230) * U; if (TALL) { slam('ONE IDEA.', W / 2, H * .1, W * .9, px, INK, t - .12); slam('ONE VIDEO.', W / 2, H * .9, W * .9, px, CREAM, t - BEAT * 4) } else { slam('ONE', W * .185, H * .4, W * .3, px, INK, t - .12); slam('IDEA.', W * .185, H * .6, W * .3, px, INK, t - .12 - BEAT / 2); slam('ONE', W * .815, H * .4, W * .3, px, CREAM, t - BEAT * 4); slam('VIDEO.', W * .815, H * .6, W * .3, px, CREAM, t - BEAT * 4.5) }
  }],
  [2, async (t, L) => { // everything it does, one word a beat
    const words = ['SCRIPT', 'STORYBOARD', 'VOICE', 'VISUALS', 'MUSIC', 'CAPTIONS', 'EDIT', 'DONE.'], i = Math.min(7, Math.floor(t / BEAT)), k = t - i * BEAT, P = [[INK, CREAM], [HOT, INK], [CREAM, INK], ['#2b4bff', CREAM], [SUN, INK], [INK, SUN], ['#ff2d6b', CREAM], [HOT, INK]][i]
    fill(P[0]); const e = out(k / .25)
    g.save(); g.globalAlpha = .13; font(fit(words[i], W * 3, 420 * U)); g.fillStyle = P[1]; g.textBaseline = 'middle'; g.textAlign = 'left'; const m = g.measureText(words[i] + '  ').width; for (let r = 0; r * 380 * U < H + 380 * U; r++) for (let q = -1; q * m < W + m; q++) g.fillText(words[i], q * m + ((r % 2 ? 1 : -1) * t * 260 * U) % m, r * 380 * U + 60 * U); g.restore()
    if (i === 2 || i === 4) for (let b = 0; b < 64; b++) { const a = Math.abs(Math.sin(b * .7 + t * 14) * Math.sin(b * .23 + t * 5)) * H * .34 * e, x = b / 64 * W; g.globalAlpha = .28; g.fillStyle = i === 2 ? HOT : '#ff2d6b'; g.fillRect(x + W / 256, H / 2 - a, W / 128, a * 2); g.globalAlpha = 1 }
    slam(words[i], W / 2, H / 2, W * .9, 330 * U, P[1], k + .02, { from: 1.8, tilt: [-.05, .03, 0, -.03, .05, 0, -.06, 0][i] })
    const n = 8, bw = Math.min(W * .8, 900 * U) / n; for (let q = 0; q < n; q++) pill(W / 2 - bw * n / 2 + q * bw + 6 * U, H * .9, bw - 12 * U, 14 * U, 7 * U, q <= i ? P[1] : P[1] + '40')
  }],
  [2, async (t, L) => { // three looks
    const lab = [['3D STORIES', 'ganesha'], ['KIDS REELS', 'lava'], ['AI IMAGES', 'storm']], bg = ['#2b4bff', '#ff2d6b', INK]; for (const [, c] of lab) await play(c, t + .2)
    const n = 3; for (let i = 0; i < n; i++) { const at = i * BEAT * 1.5, k = out((t - at) / .4); if (t < at) continue; const s = TALL ? [0, H * i / n, W, H / n] : [W * i / n, 0, W / n, H]; g.save(); g.beginPath(); if (TALL) g.rect(mix(i % 2 ? W : -W, 0, k), s[1], s[2], s[3]); else g.rect(s[0], mix(i % 2 ? H : -H, 0, k), s[2], s[3]); g.clip(); g.fillStyle = bg[i]; g.fillRect(...s); const im = ctex[lab[i][1]].image, z = Math.max(s[2] / im.width, s[3] / im.height) * (1.1 + t * .03), cy = TALL ? .42 : .5; g.drawImage(im, s[0] + s[2] / 2 - im.width * z / 2, s[1] + s[3] / 2 - im.height * z * cy, im.width * z, im.height * z); const gd = g.createLinearGradient(0, s[1] + s[3] * .5, 0, s[1] + s[3]); gd.addColorStop(0, 'rgba(0,0,0,0)'); gd.addColorStop(1, 'rgba(0,0,0,.85)'); g.fillStyle = gd; g.fillRect(...s)
      const lx = s[0] + s[2] / 2, ly = s[1] + s[3] * (TALL ? .84 : .9), px = fit(lab[i][0], s[2] * .86, 96 * U); font(px); const lw = g.measureText(lab[i][0]).width + 50 * U; g.restore(); if (t - at > .15) { const e = back((t - at - .15) / .3); g.save(); g.translate(lx, ly); g.scale(e, e); g.rotate(-.025); pill(-lw / 2, -px * .72, lw, px * 1.44, 14 * U, [SUN, CREAM, HOT][i]); g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle'; font(px); g.fillText(lab[i][0], 0, px * .04); g.restore() } }
  }],
  [2.75, async (t, L) => { // the editor being used: scrub, split, reorder, trim, grade
    fill('#17171b'); const gr = g.createRadialGradient(W / 2, H * .6, 0, W / 2, H * .6, W * .7); gr.addColorStop(0, '#ff7a4566'); gr.addColorStop(1, '#ff7a4500'); g.fillStyle = gr; g.fillRect(0, 0, W, H); await editing(t - .1)
    const w = world(), c = card(shot.editor, 16, 9, .22); w.add(c) // keys: [seconds, camera x y z, target x y, roll]; the camera goes where the work is
    const K = TALL ? [[0, -5, -5, 6, -4, -2.4, .1], [.95, -2.4, -3.6, 9, -1.8, -1.5, .04], [1.9, -4, -3.4, 8.4, -4, -2.6, -.03], [2.7, -2, -3, 9, -2.4, -1.6, .03], [3.3, -4.2, 1, 10, -4.2, .8, -.02], [4.3, -1.5, .5, 15, -1.5, .4, 0], [L, -.6, .2, 17, -.6, .2, 0]] : [[0, -6, -6.5, 5.2, -4.4, -2.2, .12], [.95, -2.4, -5.2, 6.6, -1.6, -1.3, .05], [1.9, -4.4, -5.2, 5.4, -4, -2.5, -.05], [2.7, -2.4, -4.4, 6, -2.6, -2, .04], [3.3, -5, -.4, 8.4, -3.6, .8, -.03], [4.3, -.6, -.6, 13.4, -.4, -.2, 0], [L, 0, 0, 16.6, 0, -.7, 0]]
    let q = K.findIndex(k => k[0] > t); if (q < 1) q = K.length - 1; const a = K[q - 1], b = K[q], e = io((t - a[0]) / (b[0] - a[0])), m = [1, 2, 3, 4, 5, 6].map(z => mix(a[z], b[z], e)); look([m[0], m[1], m[2]], [m[3], m[4], 0], m[5]); draw(w)
    const acts = [['SCRUB', .1], ['CUT', .95], ['MOVE', 1.35], ['TRIM', 2.05], ['GRADE', 2.95], ['PLAY', 4.0]], n = acts.findLastIndex(x => t >= x[1]); if (n >= 0) { const [s, at] = acts[n], px = (TALL ? 200 : 190) * U; g.save(); g.shadowColor = 'rgba(0,0,0,.7)'; g.shadowBlur = 40 * U; slam(s, TALL ? W / 2 : W * .97, H * (TALL ? .14 : .15), W * .8, px, n % 2 ? HOT : CREAM, t - at, { align: TALL ? 'center' : 'right', split: false }); g.restore() }
    const z = t - BEAT * 8.5; if (z > 0) { const y = H - 150 * U * out(z / .3) - (TALL ? H * .1 : 0); g.fillStyle = HOT; g.fillRect(0, y, W, 150 * U); slam('A REAL EDITOR. BUILT IN.', W / 2, y + 78 * U, W * .9, 104 * U, INK, z, { split: false, from: 1.1 }) }
  }],
  [2, async (t, L) => { // fact check, with claims from the space station run
    fill(CREAM); rays(W / 2, H * 1.2, 26, .5, t * .3, '#fff'); const rows = [['16 sunrises a day', 1], ['Longer than an Airbus A380', 1], ['Made of cheese', 0]], y0 = TALL ? H * .42 : H * .47, rh = (TALL ? 170 : 150) * U, rw = Math.min(W * .88, 1180 * U)
    slam('CHECKS', W / 2 - (TALL ? 0 : 440 * U), TALL ? H * .16 : H * .2, TALL ? W * .9 : W * .36, 143 * U, INK, t - .05); slam('ITS FACTS.', W / 2 + (TALL ? 0 : 360 * U), TALL ? H * .26 : H * .2, TALL ? W * .9 : W * .43, 143 * U, HOT, t - .05 - BEAT)
    rows.forEach(([s, ok], i) => { const at = BEAT * (1.5 + i * 1.5), k = t - at; if (k < 0) return; const e = back(k / .35), y = y0 + i * rh, x = W / 2 - rw / 2, m = k - BEAT * .75; g.save(); g.translate((1 - out(k / .3)) * W * (i % 2 ? .6 : -.6) + (!ok && m > 0 && m < .3 ? Math.sin(m * 90) * 14 * U * (1 - m / .3) : 0), 0); g.shadowColor = 'rgba(60,30,10,.18)'; g.shadowBlur = 34 * U; g.shadowOffsetY = 10 * U; pill(x, y - rh * .41, rw, rh * .82, 26 * U, '#fff'); g.shadowColor = 'transparent'; const px = fit(s, rw - 240 * U, 62 * U); font(px); g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillStyle = !ok && m > 0 ? '#b9b0a5' : INK; g.fillText(s, x + 44 * U, y + 3 * U); if (!ok && m > 0) { g.fillStyle = '#e5203f'; g.fillRect(x + 36 * U, y - 4 * U, (g.measureText(s).width + 16 * U) * out(m / .2), 10 * U) }
      if (m > 0) { const z = back(m / .22), cx = x + rw - 80 * U; g.translate(cx, y); g.scale(z, z); g.beginPath(); g.arc(0, 0, 42 * U, 0, 7); g.fillStyle = ok ? '#12a150' : '#e5203f'; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 11 * U; g.lineCap = g.lineJoin = 'round'; g.beginPath(); if (ok) { g.moveTo(-18 * U, 1 * U); g.lineTo(-5 * U, 15 * U); g.lineTo(19 * U, -14 * U) } else { g.moveTo(-14 * U, -14 * U); g.lineTo(14 * U, 14 * U); g.moveTo(14 * U, -14 * U); g.lineTo(-14 * U, 14 * U) } g.stroke() } g.restore() })
  }],
  [1.5, async (t, L) => { // discover
    fill('#101013'); const w = world(), c = card(shot.discover, 16, 9, .22); w.add(c); const a = io(t / L); look([mix(3.4, -1.5, a) - (TALL ? 2.6 : 0), mix(1.2, .1, a), mix(5.2, TALL ? 7 : 6.6, a)], [mix(.2, -1.2, a) - (TALL ? 2.9 : 0), mix(2.6, -.6, a), 0], mix(-.14, .05, a)); draw(w)
    const gd = g.createLinearGradient(0, 0, 0, H); gd.addColorStop(0, 'rgba(16,16,19,.1)'); gd.addColorStop(.55, 'rgba(16,16,19,.45)'); gd.addColorStop(1, 'rgba(16,16,19,.96)'); g.fillStyle = gd; g.fillRect(0, 0, W, H)
    slam('NO IDEA?', W / 2, H * (TALL ? .72 : .62), W * .86, 220 * U, CREAM, t - .05); slam("IT FINDS WHAT'S TRENDING", W / 2, H * (TALL ? .82 : .84), W * .88, 130 * U, SUN, t - BEAT * 2)
  }],
  [2, async (t, L) => { // one video, four platforms
    fill('#2b4bff'); rays(W / 2, H / 2, 22, .1, t, '#fff'); await play('ganesha', t + 1); const P = [['YOUTUBE', '#ff2b2b', '#fff'], ['INSTAGRAM', '#ff4fa3', INK], ['TIKTOK', '#19e3d6', INK], ['FACEBOOK', '#fff', '#1456d8']], im = ctex.ganesha.image, cy = H * (TALL ? .5 : .54), ph = (TALL ? 760 : 620) * U, pw = ph * PH
    const pos = TALL ? [[.27, .24], [.73, .24], [.27, .76], [.73, .76]] : [[.17, .4], [.83, .4], [.17, .74], [.83, .74]]
    P.forEach(([s, c, ink], i) => { const at = BEAT * (1 + i), k = t - at; if (k < 0) return; const x = pos[i][0] * W, y = pos[i][1] * H, e = out(k / .3); g.strokeStyle = c; g.lineWidth = 12 * U; g.setLineDash([34 * U, 22 * U]); g.lineDashOffset = -t * 420 * U; g.beginPath(); g.moveTo(W / 2, cy); g.lineTo(mix(W / 2, x, e), mix(cy, y, e)); g.stroke(); g.setLineDash([]); const z = back((k - .1) / .32); if (k > .1) { g.save(); g.translate(x, y); g.rotate((i % 2 ? 1 : -1) * .04); g.scale(z, z); const px = fit(s, W * (TALL ? .36 : .23), 84 * U); font(px); const lw = g.measureText(s).width + 60 * U; pill(-lw / 2, -px * .85, lw, px * 1.7, 24 * U, c); g.fillStyle = ink; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(s, 0, px * .05); g.restore() } })
    const e = back(t / .4), b = 1 + .03 * Math.exp(-((t % BEAT) / BEAT) * 5); g.save(); g.translate(W / 2, cy); g.scale(e * b, e * b); g.shadowColor = 'rgba(0,0,0,.45)'; g.shadowBlur = 60 * U; pill(-pw / 2, -ph / 2, pw, ph, 34 * U, INK); g.shadowBlur = 0; g.beginPath(); g.roundRect(-pw / 2, -ph / 2, pw, ph, 34 * U); g.clip(); g.drawImage(im, -pw / 2, -ph / 2, pw, ph); g.restore()
    slam('PUBLISH EVERYWHERE', W / 2, H * .11, W * .9, (TALL ? 120 : 150) * U, CREAM, t - .06); slam('Connect your own accounts', W / 2, H * .945, W * .8, 46 * U, '#ffffffcc', t - BEAT * 5, { f: 'UI', split: false, from: 1.05 })
  }],
  [1.5, async (t, L) => { // calendar
    fill(CREAM); const w = world(), c = card(shot.calendar, 16, 9, .22); w.add(c); const a = io(t / L); look(TALL ? [mix(-3.2, 3, a), mix(1.2, 2.4, a), mix(8.4, 8, a)] : [mix(-3.6, 2.6, a), mix(-1, 1.6, a), mix(6.2, 7, a)], TALL ? [mix(-2.8, 3.4, a), 2.2, 0] : [mix(-1.6, 1.8, a), mix(2.5, 2, a), 0], mix(.09, -.05, a)); draw(w)
    const y = H * (TALL ? .72 : .74); g.fillStyle = SUN; g.save(); g.translate(0, y); g.rotate(-.03); g.fillRect(-W * .1, -20 * U + (1 - out(t / .3)) * H, W * 1.2, H); g.restore(); slam('PLAN THE WHOLE WEEK', W / 2, H * (TALL ? .8 : .87), W * .88, 160 * U, INK, t - .1, { tilt: -.03 })
  }],
  [2, async (t, L) => { // analytics, with sample numbers and a label that says so
    fill('#101013'); const w = world(), c = card(shot.analytics, 16, 9, .22); w.add(c); const a = io(t / L); look(TALL ? [mix(1, -2.6, a), -.6, mix(10, 8.4, a)] : [mix(3.8, .8, a), mix(-2.4, -.4, a), mix(7.4, 9.6, a)], TALL ? [mix(.6, -2.6, a), 2, 0] : [mix(1, .9, a), mix(2.2, .4, a), 0], mix(-.08, .02, a)); draw(w)
    g.fillStyle = 'rgba(12,12,14,.62)'; g.fillRect(0, 0, W, H); const rows = [['VIEWS', 163500, HOT], ['LIKES', 13568, '#ff4fa3'], ['COMMENTS', 1796, '#19e3d6'], ['SHARES', 3103, SUN]]
    rows.forEach(([s, v, col], i) => { const k = t - BEAT * (.8 + i * .75); if (k < 0) return; const e = out(k / .8), x = W * (TALL ? .08 : i % 2 ? .53 : .07), y = H * (TALL ? .3 + i * .135 : .36 + Math.floor(i / 2) * .27), bw = W * (TALL ? .84 : .4); g.textAlign = 'left'; g.textBaseline = 'middle'; g.globalAlpha = clamp(k / .1); font(118 * U); g.fillStyle = CREAM; g.fillText(Math.round(v * e).toLocaleString('en-US'), x, y); font(38 * U); g.fillStyle = col; g.textAlign = 'right'; g.fillText(s, x + bw, y + 14 * U); pill(x, y + 72 * U, bw * e, 16 * U, 8 * U, col); g.globalAlpha = 1 })
    slam("SEE WHAT'S WORKING", W / 2, H * (TALL ? .15 : .15), W * .9, 140 * U, CREAM, t - .05); g.globalAlpha = .8; font(30 * U, 'UI'); g.textAlign = 'right'; g.fillStyle = CREAM; g.fillText('Sample data', W - 40 * U, H - 40 * U); g.globalAlpha = 1
  }],
  [2, async (t, L) => { // price
    fill(SUN); rays(W / 2, H / 2, 20, .35, t, '#ffb800'); const k = t - BEAT; slam('$0', W / 2, H * (TALL ? .4 : .42), W * .8, 620 * U, INK, t - .02, { from: 3 })
    slam('RUNS ON YOUR OWN MAC', W / 2, H * (TALL ? .62 : .79), W * .86, 110 * U, INK, k - BEAT); slam('NO SUBSCRIPTION. FREE AI MODELS.', W / 2, H * (TALL ? .68 : .9), W * .86, 62 * U, '#a3480f', k - BEAT * 2.5, { from: 1.15 })
  }],
  [2, async (t, L) => { // sign-off
    fill(INK); for (const c of CLIPS) await play(c, t + 3); const w = world(); for (let i = 0; i < 40; i++) { const a = (i % 20) / 20 * Math.PI * 2 + t * (i < 20 ? .2 : -.2), c = card(ctex[CLIPS[(i * 2 + (i > 19)) % 5]], PH * 3.1, 3.1, .1), R = 7.4; c.position.set(Math.sin(a) * R, (i < 20 ? 1.75 : -1.75) + .2, -Math.cos(a) * R); c.rotation.y = -a; w.add(c) }
    look([0, .2, .01], [0, .2, -8]); draw(w); g.fillStyle = `rgba(12,12,14,${.1 + .3 * out(t / .6)})`; g.fillRect(0, 0, W, H); const hz = g.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * .5); hz.addColorStop(0, 'rgba(12,12,14,.8)'); hz.addColorStop(1, 'rgba(12,12,14,0)'); g.fillStyle = hz; g.fillRect(0, 0, W, H)
    const e = back((t - .05) / .45), z = 190 * U * e, y = H * (TALL ? .38 : .3); if (e > 0) g.drawImage(logo, W / 2 - z / 2, y - z / 2, z, z)
    slam('CUTROOM', W / 2, H * (TALL ? .5 : .52), W * .84, 230 * U, CREAM, t - BEAT * .5); slam('Type an idea. Get a video.', W / 2, H * (TALL ? .58 : .7), W * .84, 74 * U, HOT, t - BEAT * 2, { from: 1.1 }); const f = inn((t - L + .5) / .45); if (f > 0) { g.globalAlpha = f; fill('#000'); g.globalAlpha = 1 }
  }]]
const starts = []; let acc = 0; for (const [b] of S) { starts.push(acc); acc += b * BAR }
const WIPES = { 3: '#ff2d6b', 4: HOT, 5: INK, 6: '#2b4bff', 7: HOT, 8: INK, 9: HOT, 10: INK, 11: HOT }, hits = starts.slice(1)
async function frame(t) {
  let i = starts.findLastIndex(s => t >= s - 1e-6); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; const k = t - starts[i]
  const q = Math.exp(-k * 9) * (i ? 1 : 0), beat = Math.exp(-((t % BEAT) / BEAT) * 5) * (i > 1 ? 1 : 0); g.save(); g.translate(W / 2, H / 2); const z = 1 + .05 * q + .008 * beat; g.scale(z, z); g.rotate(Math.sin(t * 61) * .006 * q); g.translate(-W / 2 + Math.sin(t * 97) * 16 * q * U, -H / 2 + Math.cos(t * 83) * 16 * q * U); await S[i][1](k, S[i][0] * BAR); g.restore(); g.globalAlpha = 1
  for (const j in WIPES) wipe(WIPES[j], (t - starts[j] + .2) / .42)
  if (i === 1 && k < .3) { g.fillStyle = `rgba(255,255,255,${.95 * (1 - k / .3) ** 2})`; g.fillRect(0, 0, W, H) }
}
const ts = job.ts ?? Array.from({ length: job.to - job.from }, (_, n) => (job.from + n) / job.fps)
for (const t of ts) { await frame(t); await post(`/frame?i=${I}`, await cv.convertToBlob({ type: 'image/jpeg', quality: .95 })) }
await post(`/done?i=${I}`)
