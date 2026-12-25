// Building blocks for toy-style 3D stories: block characters, props, sets. Every pose is a function of time, so renders repeat exactly.
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
export { THREE }
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), lerp = (a, b, p) => a + (b - a) * p
export const ease = x => { x = clamp(x); return x * x * (3 - 2 * x) }, span = (t, a, b) => ease((t - a) / (b - a))
export const pop = x => { x = clamp(x); return x === 0 ? 0 : 1 + 2.2 * Math.pow(x - 1, 3) + 1.2 * Math.pow(x - 1, 2) }
export const rnd = n => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x) }
const { sin, cos, PI, abs } = Math
const mats = new Map()
export function mat(color, o = {}) {
  const k = color + JSON.stringify(o); if (!mats.has(k)) mats.set(k, new THREE.MeshStandardMaterial({ color, roughness: .62, metalness: 0, ...o })); return mats.get(k)
}
export const gold = () => mat(0xffc02e, { roughness: .32, metalness: .25, emissive: 0x7a4200, emissiveIntensity: .35 })
const M = c => c?.isMaterial ? c : mat(c)
export function add(parent, geo, c, x = 0, y = 0, z = 0) { const m = new THREE.Mesh(geo, M(c)); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; parent.add(m); return m }
// 'clay' rounds every shape into a soft figure; 'block' keeps crisp game-like edges.
let look = 'clay'; export const setLook = l => { look = l }
export const box = (p, w, h, d, c, x, y, z, r = .06) => { const m = Math.min(w, h, d); return add(p, new RoundedBoxGeometry(w, h, d, look === 'clay' ? 5 : 2, look === 'clay' ? Math.min(m * .47, .3) : Math.min(r * .5, m * .3)), c, x, y, z) }
export const ball = (p, r, c, x, y, z) => add(p, new THREE.SphereGeometry(r, 28, 20), c, x, y, z)
export const cyl = (p, a, b, h, c, x, y, z, n = 24) => add(p, new THREE.CylinderGeometry(a, b, h, n), c, x, y, z)
export const group = (p, x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); p.add(g); return g }

// ---- characters. They face +z; armL is on +x.
export function face(head, w, z, y, o = {}) {
  const f = group(head, 0, y, z), eyes = []
  for (const s of [-1, 1]) {
    const e = group(f, s * w, .05, 0); box(e, .13, .19, .05, 0x1d1420, 0, 0, 0, .05); const g = box(e, .05, .06, .03, mat(0xffffff, { emissive: 0xffffff, emissiveIntensity: .6 }), .025, .045, .025, .02); g.castShadow = false; eyes.push(e)
    if (o.lash) box(e, .17, .03, .05, 0x1d1420, s * .02, .11, .005, .01)
  }
  const brows = [-1, 1].map(s => box(f, .17, .04, .04, o.brow ?? 0x2a1a16, s * w, .23, 0, .015))
  const smile = o.mouth === false ? null : add(f, new THREE.TorusGeometry(.085, .02, 8, 20, PI), 0x5b1f24, 0, -.13, .01); if (smile) smile.rotation.z = PI
  const open = o.mouth === false ? null : box(f, .13, .13, .04, 0x7a1f2b, 0, -.17, 0, .05)
  if (o.mouth !== false) for (const s of [-1, 1]) { const b = box(f, .11, .06, .02, mat(0xff7f86, { transparent: true, opacity: .55 }), s * (w + .08), -.1, -.005, .02); b.castShadow = false }
  return { eyes, brows, smile, open, y: .23 }
}
export function person({ skin, top, bottom, skirt, belly = 0, scale = 1, head = .74 }) {
  const root = new THREE.Group(), tilt = group(root), c = { root, tilt }
  root.scale.setScalar(scale); c.scale = scale
  c.hips = group(tilt, 0, .74, 0)
  c.legs = [1, -1].map(s => { const l = group(c.hips, s * .22, 0, 0); if (!skirt) box(l, .4, .46, .44, bottom, 0, -.2, 0, .08); box(l, .3, .4, .32, skirt ? skin : skin, 0, -.5, 0, .07); box(l, .33, .14, .44, skin, 0, -.67, .06, .06); return l })
  if (skirt) { box(c.hips, .92, .34, .56, bottom, 0, -.08, 0, .1); box(c.hips, 1.06, .36, .68, bottom, 0, -.36, 0, .1); box(c.hips, 1.08, .07, .7, gold(), 0, -.53, 0, .03) }
  c.body = group(c.hips); box(c.body, .84, .84, .48, top, 0, .42, 0, .1); if (belly) box(c.body, .74, .58, .34, top, 0, .3, .15 + belly * .11, .16)
  c.arms = [1, -1].map(s => { const a = group(c.body, s * .55, .74, 0); box(a, .27, .46, .3, skin, 0, -.17, 0, .08); const f = group(a, 0, -.38, 0); box(f, .25, .4, .28, skin, 0, -.14, 0, .08); box(f, .29, .08, .32, gold(), 0, -.22, 0, .03); const hand = group(f, 0, -.36, 0); return { a, f, hand } })
  c.head = group(c.body, 0, .88, 0); c.headSize = head
  return c
}
const necklace = (c, col = gold()) => { box(c.body, .5, .07, .06, col, 0, .74, .25, .03); box(c.body, .16, .16, .06, col, 0, .64, .27, .05) }
export function crown(h, y, s = 1, jewel = 0xe0264f) { const g = group(h, 0, y, 0); g.scale.setScalar(s); box(g, .7, .16, .66, gold(), 0, .06, 0, .05); box(g, .5, .2, .48, gold(), 0, .22, 0, .07); box(g, .3, .2, .3, gold(), 0, .39, 0, .07); ball(g, .09, gold(), 0, .54, 0); box(g, .13, .15, .06, mat(jewel, { roughness: .2, emissive: jewel, emissiveIntensity: .3 }), 0, .12, .34, .03); return g }

export function ganesha() {
  const skin = 0xf6a58c, c = person({ skin, top: skin, bottom: 0xffb21a, belly: 1, scale: .82 })
  const H = c.head; box(H, .92, .8, .74, skin, 0, .4, 0, .2)
  c.ears = [1, -1].map(s => { const e = group(H, s * .42, .48, -.05); box(e, .56, .72, .12, skin, s * .27, -.02, 0, .06); box(e, .38, .52, .06, 0xffc7b5, s * .28, -.03, .05, .03); return e })
  c.trunk = []; let p = group(H, 0, .28, .36); for (let i = 0; i < 7; i++) { const w = .29 - i * .022; box(p, w, .2, w, skin, 0, -.07, 0, .07); c.trunk.push(p); p = group(p, 0, -.145, 0) }
  for (const s of [1, -1]) { const k = box(H, .09, s > 0 ? .26 : .13, .09, 0xfffbea, s * .24, s > 0 ? .1 : .15, .42, .04); k.rotation.x = -.5 }
  c.face = face(H, .25, .375, .47, { mouth: false, brow: 0xb8604a }); box(H, .05, .2, .04, 0xe0264f, 0, .68, .37, .02); box(H, .22, .035, .04, 0xffd76a, 0, .62, .37, .015)
  crown(H, .8, 1); necklace(c); const sash = box(c.body, .2, .98, .94, 0xe0264f, 0, .42, .02, .05); sash.rotation.z = .62; sash.scale.y = .92
  box(c.hips, .9, .13, .56, 0xe0264f, 0, .02, 0, .05); return c
}
export function kartikeya() {
  const c = person({ skin: 0xc98556, top: 0xc98556, bottom: 0xe23b2e, scale: .82 }), H = c.head
  box(H, .76, .74, .7, 0xc98556, 0, .38, 0, .13); box(H, .82, .3, .76, 0x231819, 0, .66, -.03, .1); box(H, .82, .6, .24, 0x231819, 0, .42, -.3, .08)
  c.face = face(H, .18, .355, .38); for (const i of [0, 1, 2]) box(H, .3 - i * .03, .025, .03, 0xffffff, 0, .555 + i * .04, .355, .01)
  crown(H, .78, .92, 0x2a7bff); necklace(c); const s = box(c.body, .2, .96, .53, 0x1f6fe0, 0, .42, .02, .05); s.rotation.z = -.62; s.scale.y = .92; box(c.hips, .9, .13, .56, 0xffc02e, 0, .02, 0, .05)
  const v = group(c.body, -.18, .5, -.36); v.rotation.z = .5; cyl(v, .03, .03, 1.9, 0x8a5a2b); const t = add(v, new THREE.OctahedronGeometry(.18), gold(), 0, 1.08, 0); t.scale.set(.75, 1.5, .3); return c
}
export function shiva() {
  const k = 0x86b9ee, c = person({ skin: k, top: k, bottom: 0xe88a2c, scale: 1.12 }), H = c.head
  box(H, .74, .72, .68, k, 0, .37, 0, .13); const hair = 0x2b1d22; box(H, .82, .26, .76, hair, 0, .68, -.03, .1); box(H, .86, .92, .24, hair, 0, .22, -.32, .1); box(H, .42, .32, .4, hair, 0, .92, -.03, .12); box(H, .2, .2, .2, hair, 0, 1.13, -.03, .08)
  const m = add(H, new THREE.TorusGeometry(.13, .035, 10, 24, PI * 1.15), mat(0xfff6c9, { emissive: 0xfff0a0, emissiveIntensity: .7 }), .2, .98, .2); m.rotation.z = PI * .75
  c.face = face(H, .18, .345, .35); for (const i of [0, 1, 2]) box(H, .34, .026, .03, 0xffffff, 0, .53 + i * .045, .345, .01); box(H, .05, .13, .04, 0xd8263c, 0, .575, .352, .02)
  const sn = 0x3fae58; const r = add(c.body, new THREE.TorusGeometry(.31, .07, 10, 28), sn, 0, .8, .03); r.rotation.x = PI / 2 - .25; box(c.body, .16, .14, .2, sn, .26, .72, .33, .05); for (const s of [1, -1]) ball(c.body, .02, 0x111111, .26 + s * .05, .77, .42)
  for (let i = 0; i < 6; i++) box(c.legs[i % 2], .42, .05, .46, 0x3a2116, 0, -.06 - (i >> 1) * .13, 0, .02); return c
}
export function parvati() {
  const c = person({ skin: 0xdfa273, top: 0xe0267a, bottom: 0xe0267a, skirt: true, scale: 1.05 }), H = c.head
  box(H, .7, .7, .66, 0xdfa273, 0, .36, 0, .13); const hair = 0x2a171b; box(H, .78, .24, .74, hair, 0, .66, -.03, .1); box(H, .84, 1.05, .22, hair, 0, .12, -.31, .1); for (const s of [1, -1]) { box(H, .12, .5, .3, hair, s * .38, .42, -.1, .05); ball(H, .06, gold(), s * .39, .18, .1) }
  c.face = face(H, .17, .335, .34, { lash: true }); ball(H, .04, 0xd8263c, 0, .56, .33); crown(H, .74, .84, 0x21b573); necklace(c)
  const s = box(c.body, .26, 1.02, .54, 0xffa62b, 0, .42, .01, .05); s.rotation.z = .6; s.scale.y = .92; return c
}
/** Pose a character. aL/aR are [raise forward, out to the side, elbow bend]. */
export function pose(c, t, o = {}) {
  const { walk = 0, speed = 9, aL = [0, .08, .15], aR = [0, .08, .15], hx = 0, hy = 0, hz = 0, lean = 0, roll = 0, talk = 0, mood = 0, crouch = 0, sit = 0, seed = 0, squash = 0, sad = 0 } = o
  const w = sin(t * speed), br = sin(t * 2.6 + seed) * .012
  c.root.scale.set(c.scale * (1 + squash * .5), c.scale * (1 - squash), c.scale * (1 + squash * .5))
  c.tilt.rotation.set(lean, 0, roll); c.tilt.position.y = abs(sin(t * speed)) * .09 * walk - crouch * .22
  c.legs.forEach((l, i) => { l.rotation.x = (i ? 1 : -1) * w * .75 * walk - sit * 1.45; l.rotation.z = sit * (i ? -.28 : .28) })
  c.body.scale.y = 1 + br
  c.arms.forEach((m, i) => { const a = i ? aR : aL, s = i ? -1 : 1; m.a.rotation.set(-a[0] + (i ? -1 : 1) * w * .7 * walk, 0, s * a[1]); m.f.rotation.x = -a[2] })
  c.head.rotation.set(hx + br * 2, hy, hz + sin(t * 1.7 + seed) * .025)
  const bl = ((t + seed * 1.37) % 3.1) < .12 ? .1 : 1, F = c.face
  F.eyes.forEach(e => { e.scale.y = bl * (1 + Math.max(0, mood - 1) * .35) }); F.brows.forEach((b, i) => { b.position.y = F.y + (mood > 1 ? .07 : 0); b.rotation.z = mood < 0 ? (i ? .4 : -.4) * -1 * -mood : 0 })
  if (F.open) { const k = mood > 1 ? 1.25 : talk ? .35 + abs(sin(t * 13)) * .9 : 0; F.open.visible = k > .1; F.open.scale.set(.9, Math.max(.05, k), 1); F.smile.visible = !F.open.visible; F.smile.rotation.z = sad ? 0 : PI; F.smile.position.y = sad ? -.2 : -.13; if (sad) F.brows.forEach((b, i) => { b.rotation.z = (i ? -.35 : .35) * sad }) }
  if (c.ears) c.ears.forEach((e, i) => { e.rotation.y = (i ? 1 : -1) * (.25 + (sin(t * 5) * .5 + .5) * .35 * (o.flap ?? .6)) })
  if (c.trunk) c.trunk.forEach((q, i) => { q.rotation.x = (i ? .02 : -.2) - i * .055 * (1 + (o.curl ?? .4) * 2.2) * 1; q.rotation.z = sin(t * 2.4 - i * .5) * .07 })
}
export const NAMASTE = [.72, -.36, 1.45]

export function mouse() {
  const root = new THREE.Group(), b = group(root, 0, .3, 0), g = 0x9a8f9c; box(b, .46, .38, .74, g, 0, 0, 0, .16); const h = group(b, 0, .12, .44); box(h, .4, .36, .4, g, 0, 0, 0, .14); box(h, .2, .17, .2, 0xb9aebb, 0, -.06, .24, .07); ball(h, .05, 0xff7f9a, 0, -.02, .36)
  const ears = [1, -1].map(s => { const e = group(h, s * .2, .2, -.05); const o = cyl(e, .17, .17, .07, g, 0, .08, 0); o.rotation.x = PI / 2; const i = cyl(e, .11, .11, .08, 0xffb3c4, 0, .08, .01); i.rotation.x = PI / 2; return e })
  const eyes = [1, -1].map(s => { const e = group(h, s * .12, .06, .2); ball(e, .055, 0x1d1420); ball(e, .02, 0xffffff, .015, .02, .045); return e })
  for (const s of [1, -1]) box(h, .05, .08, .03, 0xffffff, s * .03, -.17, .3, .01)
  box(b, .5, .1, .4, 0xe0264f, 0, .19, -.03, .04); box(b, .52, .05, .42, gold(), 0, .14, -.03, .02)
  const tail = []; let p = group(b, 0, .02, -.36); for (let i = 0; i < 6; i++) { box(p, .06, .06, .17, 0xffa3b5, 0, 0, -.07, .03); tail.push(p); p = group(p, 0, 0, -.14) }
  const legs = [[.15, .24], [-.15, .24], [.15, -.24], [-.15, -.24]].map(([x, z]) => { const l = group(b, x, -.12, z); box(l, .12, .22, .14, 0xffa3b5, 0, -.08, 0, .04); return l })
  return { root, b, h, ears, pose(t, run = 0) { b.position.y = .3 + abs(sin(t * 16)) * .07 * run; legs.forEach((l, i) => { l.rotation.x = sin(t * 16 + (i % 3 ? PI : 0)) * .9 * run }); tail.forEach((q, i) => { q.rotation.y = sin(t * 5 - i * .6) * .25; q.rotation.x = .16 }); h.rotation.x = sin(t * 3) * .05; ears.forEach((e, i) => { e.rotation.z = (i ? 1 : -1) * (.15 + abs(sin(t * 4)) * .12) }); eyes.forEach(e => { e.scale.y = (t + .8) % 2.4 < .12 ? .1 : 1 }) } }
}
export function peacock() {
  const root = new THREE.Group(), b = group(root, 0, .95, 0), blue = 0x1660d8, teal = 0x12a79a; box(b, .62, .58, 1.05, blue, 0, 0, 0, .22); const n = group(b, 0, .18, .42); box(n, .3, .8, .32, blue, 0, .32, .06, .12); const h = group(n, 0, .78, .1); box(h, .4, .36, .42, blue, 0, 0, 0, .13); box(h, .14, .1, .24, 0xffb21a, 0, -.03, .28, .04)
  for (const s of [1, -1]) { box(h, .03, .16, .2, 0xffffff, s * .195, .03, .05, .01); ball(h, .055, 0x1d1420, s * .2, .03, .07) }
  for (let i = -1; i < 2; i++) { const k = group(h, 0, .16, -.02); k.rotation.z = i * .4; box(k, .03, .24, .03, teal, 0, .1, 0, .01); ball(k, .055, 0x2fe0c0, 0, .25, 0) }
  const wings = [1, -1].map(s => { const w = group(b, s * .3, .14, .05); box(w, .85, .08, .7, teal, s * .4, 0, 0, .04); const o = group(w, s * .8, 0, 0); box(o, .7, .07, .52, 0x2fc7e0, s * .3, 0, -.05, .03); return { w, o, s } })
  const fan = group(b, 0, .1, -.5); const plumes = []; for (let r = 0; r < 2; r++) for (let i = 0; i < 9 - r; i++) { const q = group(fan, 0, 0, -.06 * r); const L = r ? 1.15 : 1.65; box(q, .13, L, .035, r ? 0x0f8f6c : 0x17b083, 0, L / 2, 0, .015); const e = cyl(q, .17, .17, .05, 0x2fe0c0, 0, L, 0); e.rotation.x = PI / 2; const f = cyl(q, .11, .11, .07, 0xffb21a, 0, L, .005); f.rotation.x = PI / 2; const g = cyl(q, .06, .06, .09, 0x1a2fae, 0, L, .01); g.rotation.x = PI / 2; plumes.push({ q, a: (i - (8 - r) / 2) * .29 }) }
  const legs = [1, -1].map(s => { const l = group(b, s * .16, -.25, 0); box(l, .08, .62, .08, 0xffb21a, 0, -.3, 0, .02); box(l, .2, .06, .28, 0xffb21a, 0, -.63, .06, .02); return l })
  const seat = group(b, 0, .3, -.08)
  return { root, b, seat, pose(t, fly = 0, open = 1) { const f = sin(t * 11); wings.forEach(({ w, o, s }) => { w.rotation.z = s * lerp(-1.25, f * .75, fly); o.rotation.z = s * lerp(-.2, sin(t * 11 - .9) * .6, fly) }); b.position.y = .95 + f * -.07 * fly; plumes.forEach(({ q, a }, i) => { q.rotation.z = a * lerp(.28, 1, open) + sin(t * 3 + i) * .02; q.rotation.x = 0 }); fan.rotation.x = lerp(-1.45, -.35, open); legs.forEach(l => { l.rotation.x = fly * 1.1 }); n.rotation.x = fly * .35; h.rotation.x = -fly * .3 + sin(t * 3) * .05 } }
}
export function mango() {
  const root = new THREE.Group(), g = group(root); const m = ball(g, .5, mat(0xffa51f, { roughness: .35, emissive: 0xff7a00, emissiveIntensity: .28 })); m.scale.set(.86, 1.12, .8); const k = ball(g, .4, mat(0xff5a3c, { roughness: .35, transparent: true, opacity: .55 }), .12, .2, .03); k.scale.set(.86, .9, .85); cyl(g, .03, .04, .16, 0x6b3f1d, 0, .6, 0); const l = box(g, .44, .04, .2, 0x35b34a, .22, .68, 0, .02); l.rotation.z = .35
  const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: radial('255,214,90'), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); glow.scale.setScalar(3.4); glow.position.z = -.45; root.add(glow)
  const rays = group(root, 0, 0, -.55); for (let i = 0; i < 12; i++) { const r = new THREE.Mesh(new THREE.PlaneGeometry(.16, 1.1), new THREE.MeshBasicMaterial({ color: 0xffe08a, transparent: true, opacity: .5, depthWrite: false, side: 2 })); const q = group(rays); q.rotation.z = i * PI / 6; r.position.y = 1.25; q.add(r) }
  return { root, g, rays, glow, pose(t) { g.rotation.y = t * 1.6; g.position.y = sin(t * 2.6) * .07; rays.rotation.z = t * .5; const s = 1 + sin(t * 4) * .06; rays.scale.setScalar(s); glow.scale.setScalar(3.4 * s) } }
}
export function radial(rgb) { const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, `rgba(${rgb},.95)`); g.addColorStop(.35, `rgba(${rgb},.4)`); g.addColorStop(1, `rgba(${rgb},0)`); x.fillStyle = g; x.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c) }
export function heartGeo(s = .3) { const h = new THREE.Shape(); h.moveTo(0, -.9); h.bezierCurveTo(-1.5, .1, -.9, 1.1, 0, .45); h.bezierCurveTo(.9, 1.1, 1.5, .1, 0, -.9); return new THREE.ExtrudeGeometry(h, { depth: .35, bevelSize: .1, bevelThickness: .1, bevelSegments: 3, curveSegments: 14 }).scale(s, s, s).center() }
/** A burst or stream of small things. fn(i, t) returns {p:[x,y,z], s, r}. */
export function swarm(p, n, geo, colors, fn) { const L = [...Array(n)].map((_, i) => { const m = add(p, geo, colors[i % colors.length]); m.castShadow = false; return m }); return t => L.forEach((m, i) => { const v = fn(i, t); m.visible = !!v && v.s > .001; if (m.visible) { m.position.set(...v.p); m.scale.setScalar(v.s); m.rotation.set(...(v.r ?? [0, 0, 0])) } }) }

// ---- sets
export function stage(top, bottom, { fog = 0, sun = [5, 9, 7], power = 2.3, amb = 1.75, ground = 0xdfe9ff } = {}) {
  const s = new THREE.Scene(), c = document.createElement('canvas'); c.width = 4; c.height = 512; const x = c.getContext('2d'), g = x.createLinearGradient(0, 0, 0, 512); g.addColorStop(0, top); g.addColorStop(1, bottom); x.fillStyle = g; x.fillRect(0, 0, 4, 512)
  const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace; s.background = tx; if (fog) s.fog = new THREE.Fog(bottom, fog, fog * 3.6)
  s.add(new THREE.HemisphereLight(0xffffff, ground, amb)); const d = new THREE.DirectionalLight(0xfff0d6, power); d.position.set(...sun); d.castShadow = true; d.shadow.mapSize.set(2048, 2048); d.shadow.radius = 5; d.shadow.normalBias = .03; const k = d.shadow.camera; k.left = k.bottom = -8; k.right = k.top = 8; k.far = 40; s.add(d, d.target); const r = new THREE.DirectionalLight(0x9cc4ff, .9); r.position.set(-4, 4, -6); s.add(r); s.sun = d; return s
}
export function cloud(p, x, y, z, s = 1, seed = 1) { const g = group(p, x, y, z); g.scale.setScalar(s); const m = mat(0xffffff, { roughness: 1, emissive: 0xbcd4ff, emissiveIntensity: .25 }); for (let i = 0; i < 5; i++) { const b = box(g, .8 + rnd(seed + i) * .8, .5 + rnd(seed + i * 3) * .5, .8, m, (i - 2) * .6, rnd(seed + i * 7) * .3, rnd(seed + i * 5) * .4, .22); b.castShadow = false } return g }
export function mountain(p, x, z, h, w, c = 0x7d8fc4) { const g = group(p, x, 0, z); g.rotation.y = rnd(x + z) * 1.5; const n = 9; for (let i = 0; i < n; i++) { const k = 1 - i / (n + .6); box(g, w * k, h / n + .05, w * k, i > 5 ? 0xffffff : i > 4 ? 0xc9d6f5 : c, (rnd(x + i) - .5) * .25, h / n * (i + .5), (rnd(z + i) - .5) * .25, .12) } return g }
export function pine(p, x, z, s = 1) { const g = group(p, x, 0, z); g.scale.setScalar(s); box(g, .22, .5, .22, 0x7a4b2a, 0, .25, 0, .04); [[1.2, .5, .65], [.9, .45, 1.08], [.55, .42, 1.46]].forEach(([w, h, y], i) => { box(g, w, h, w, 0x2f9e6b, 0, y, 0, .1); box(g, w * .86, .1, w * .86, 0xffffff, 0, y + h / 2, 0, .04) }) }
export function kailash(o = {}) {
  const s = stage(o.top ?? '#3f8cf0', o.bottom ?? '#ffd9c4', { fog: 17, ground: 0xc9d8ff }); box(s, 60, 1, 60, 0xeef4ff, 0, -.5, 0, .02)
  ;[[-6.5, -17, 8.5, 9], [1, -25, 14, 15], [7.5, -19, 9, 9.5], [-15, -22, 10, 11], [16, -23, 10, 11]].forEach(a => mountain(s, ...a)); [[-3.6, -3.6, 1], [3.8, -4.2, 1.25], [-5, -6, 1.4], [5.6, -6.4, 1.2], [-2.6, -7, 1.1], [2.4, -8, 1.3]].forEach(a => pine(s, ...a))
  const cl = [[-4, 6.5, -9, 1.1], [3.5, 7.6, -10, 1.3], [0, 9.4, -12, 1.5]].map((a, i) => cloud(s, ...a, i * 9 + 2))
  const snow = swarm(s, 70, new THREE.BoxGeometry(.05, .05, .05), [mat(0xffffff, { emissive: 0xffffff, emissiveIntensity: .7 })], (i, t) => ({ p: [(rnd(i) - .5) * 9 + sin(t + i) * .3, 7 - ((t * (.5 + rnd(i + 9) * .6) + rnd(i + 4) * 7) % 7), rnd(i + 2) * 8.5 - 6.5], s: .6 + rnd(i + 6), r: [t + i, t, 0] }))
  s.tick = t => { snow(t); cl.forEach((c, i) => { c.position.x += 0; c.userData.x ??= c.position.x; c.position.x = c.userData.x + t * .12 * (i + 1) }) }; return s
}
export function dais(s, z = 0) { const g = group(s, 0, 0, z); cyl(g, 2.25, 2.4, .22, 0xffcf8a, 0, .11, 0, 8); cyl(g, 1.95, 2.05, .2, 0xff9d6b, 0, .32, 0, 8); return g }
export function globe(p, r = 1) {
  const g = group(p); const sea = ball(g, r, mat(0x2a8ff0, { roughness: .4 })); sea.receiveShadow = false
  for (let i = 0; i < 230; i++) { const y = 1 - 2 * (i + .5) / 230, a = i * 2.39996, q = Math.sqrt(1 - y * y), v = new THREE.Vector3(cos(a) * q, y, sin(a) * q), n = sin(v.x * 3.1 + 1) + sin(v.y * 3.7 + 2.2) + sin(v.z * 3.3 + .4) + sin(v.x * 5 + v.z * 4); if (n < .1 && abs(y) < .9) continue; const b = box(g, .2 * r, .2 * r, .1 * r + (n > 1.9 ? .1 * r : 0), abs(y) > .86 ? 0xffffff : n > 1.9 ? 0xc9a56a : 0x4fc25a, v.x * r, v.y * r, v.z * r, .03); b.lookAt(v.clone().multiplyScalar(9)) } return g
}

export function sign(p, text, w, h, { bg = '#1b2140', fg = '#ffffff', x = 0, y = 0, z = 0, size = .6 } = {}) {
  const c = document.createElement('canvas'); c.width = 1024; c.height = Math.round(1024 * h / w); const q = c.getContext('2d'), L = text.split('\n'), f = c.height * size / L.length; q.fillStyle = bg; q.fillRect(0, 0, c.width, c.height); q.fillStyle = fg; q.textAlign = 'center'; q.textBaseline = 'middle'; q.font = `900 ${f}px "Arial Black", Arial`; const wide = Math.max(...L.map(l => q.measureText(l).width)); if (wide > 940) q.font = `900 ${f * 940 / wide}px "Arial Black", Arial`
  L.forEach((l, i) => q.fillText(l, c.width / 2, c.height * (i + .54) / L.length)); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; const g = group(p, x, y, z); box(g, w + .16, h + .16, .12, 0xffffff, 0, 0, -.07, .04); const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t })); m.position.z = .004; g.add(m); return g
}
export function lava(p, y = 0, n = 13, u = 1.5) {
  const g = group(p, 0, y, 0), C = [0xff3d0a, 0xff6a13, 0xffa21c].map(c => mat(c, { emissive: c, emissiveIntensity: .75, roughness: .5 })), L = []
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { const m = add(g, new THREE.BoxGeometry(u * .98, 1, u * .98), C[Math.floor(rnd(i * 31 + j) * 3)], (i - (n - 1) / 2) * u, -.5, (j - (n - 1) / 2) * u); m.castShadow = false; L.push([m, rnd(i * 7 + j * 3) * 6.28]) }
  const sp = swarm(g, 26, new THREE.BoxGeometry(.14, .14, .14), [mat(0xffc12e, { emissive: 0xffa000, emissiveIntensity: 1 })], (i, t) => { const q = (t * (.45 + rnd(i) * .4) + rnd(i + 5)) % 1; return { p: [(rnd(i + 1) - .5) * 9, q * 3.4, (rnd(i + 2) - .5) * 9], s: 1 - q, r: [t * 3 + i, t * 2, 0] } })
  return { g, tick(t) { L.forEach(([m, a]) => { m.position.y = -.5 + sin(t * 2.2 + a) * .16 }); sp(t) } }
}
export const confetti = (p, n = 90, spread = 5, top = 6) => swarm(p, n, new THREE.BoxGeometry(.13, .02, .09), [0xff4d6d, 0xffd23f, 0x3ddc97, 0x3fa7ff, 0xc77dff], (i, t) => { const q = t * (1.5 + rnd(i) * 1.3) - rnd(i + 3) * 1.6; return q < 0 ? null : { p: [(rnd(i + 1) - .5) * spread + sin(t * 3 + i) * .2, Math.max(.03, top - (q % (top + 1))), (rnd(i + 2) - .5) * spread * .8], s: 1.2, r: [t * 6 + i, t * 4, i] } })
/** Players for the block-game story: original designs. */
export function pip({ shirt = 0xff8a1f, hat = 0x23b5a0, pants = 0x3056c9, sk = 0xf2b98a } = {}) {
  const c = person({ skin: shirt, top: shirt, bottom: pants, scale: .84 }), H = c.head; box(H, .82, .8, .78, sk, 0, .42, 0, .1); c.face = face(H, .19, .395, .4, { brow: 0x6b3d1f }); c.arms.forEach(m => box(m.hand, .27, .16, .3, sk, 0, 0, 0, .05))
  box(H, .88, .3, .84, hat, 0, .8, 0, .1); box(H, .9, .12, .88, 0xffffff, 0, .67, 0, .04); box(H, .22, .22, .22, 0xffffff, 0, 1.03, 0, .06); box(c.body, .7, .74, .34, 0x7a4be0, 0, .42, -.4, .08); box(c.body, .5, .3, .12, 0xffd23f, 0, .32, -.6, .04); for (const s of [1, -1]) box(c.body, .12, .8, .52, 0x7a4be0, s * .28, .43, .01, .03); c.legs.forEach(l => box(l, .38, .2, .5, 0xffffff, 0, -.66, .05, .05)); return c
}
export function rex() {
  const sk = 0xb9784c, c = person({ skin: 0x20232f, top: 0x20232f, bottom: 0x20232f, scale: .98 }), H = c.head; box(H, .8, .78, .76, sk, 0, .41, 0, .1); c.face = face(H, .18, .385, .4, { brow: 0xc41f2d }); const red = 0xf02d3f; box(H, .84, .24, .8, red, 0, .76, 0, .06); for (let i = 0; i < 5; i++) { const k = box(H, .2, .4, .3, red, (i - 2) * .17, .94 + (i % 2) * .08, .1 - (i % 2) * .2, .04); k.rotation.z = (2 - i) * .16 }
  box(c.body, .5, .42, .06, gold(), 0, .48, .26, .04); box(c.hips, .9, .12, .54, gold(), 0, .02, 0, .03); for (const m of c.arms) box(m.a, .36, .2, .4, gold(), 0, .02, 0, .05); const cape = group(c.body, 0, .8, -.28); box(cape, .8, 1.15, .06, red, 0, -.55, 0, .03); c.cape = cape; c.legs.forEach(l => box(l, .38, .2, .5, gold(), 0, -.66, .05, .05)); c.arms.forEach(m => box(m.hand, .27, .16, .3, sk, 0, 0, 0, .05)); return c
}
