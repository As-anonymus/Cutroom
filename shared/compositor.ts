import { Clip, DEFAULT_COLOR, DEFAULT_STYLE, TextStyle, Timeline, Track, clipEnd, keyed } from './types'
// Draws frame t of a timeline on any Canvas2D-compatible context (browser canvas or Skia in Node).
export interface Frame { img: any; w: number; h: number }
export interface Env {
  frame(clip: Clip, t: number): Frame | null
  canvas(w: number, h: number): any
}
type Ctx = any
const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v))
const ease = (p: number) => { p = clamp(p); return p * p * (3 - 2 * p) }
const outCubic = (p: number) => 1 - Math.pow(1 - clamp(p), 3)
const outBack = (p: number) => { p = clamp(p); const c = 1.9; return 1 + (c + 1) * Math.pow(p - 1, 3) + c * Math.pow(p - 1, 2) }
const hash = (n: number) => { const x = Math.sin(n * 127.1) * 43758.5453; return x - Math.floor(x) }
export const styleOf = (c: Clip): TextStyle => ({ ...DEFAULT_STYLE, ...c.style })
const active = (tr: Track, t: number) => tr.clips.filter(c => t >= c.start && t < clipEnd(c))

const pool = new Map<string, any>()
function layer(env: Env, key: string, W: number, H: number) {
  const k = `${key}:${W}x${H}`
  let c = pool.get(k); if (!c) { c = env.canvas(W, H); pool.set(k, c); if (pool.size > 24) pool.delete(pool.keys().next().value!) }
  const x = c.getContext('2d'); x.setTransform(1, 0, 0, 1, 0, 0); x.globalAlpha = 1; x.filter = 'none'; x.globalCompositeOperation = 'source-over'; x.clearRect(0, 0, W, H)
  return { c, x }
}

// Grain and glitches change on whole frames. A fixed 24 a second against 30 fps repeats every fifth frame, which looks like stutter.
let rate = 30
export const flicker = (t: number, fps: number) => Math.floor(t * (fps >= 48 ? fps / 2 : fps) + 1e-3)
// Keeps pushing in on both sides of the jump, so the shot never looks frozen.
export const punchZoom = (p: number, a: number) => 1 + a * (p < 0.45 ? p : p + 0.5)
function drawVisual(ctx: Ctx, env: Env, c: Clip, t: number, W: number, H: number) {
  const f = env.frame(c, t); if (!f || !f.w || !f.h) return
  const p = clamp((t - c.start) / Math.max(0.01, c.duration)), r = t - c.start
  const col = { ...DEFAULT_COLOR, ...c.color }, cr = c.crop ?? { l: 0, t: 0, r: 0, b: 0 }
  const sx = f.w * cr.l, sy = f.h * cr.t, sw = Math.max(1, f.w * (1 - cr.l - cr.r)), sh = Math.max(1, f.h * (1 - cr.t - cr.b))
  let alpha = (c.opacity ?? 1) * keyed(c.opacityKeys, r)
  if (c.fadeIn) alpha *= clamp(r / c.fadeIn)
  if (c.fadeOut) alpha *= clamp((c.duration - r) / c.fadeOut)
  if (alpha <= 0) return
  const filters: string[] = []
  if (col.brightness !== 1) filters.push(`brightness(${col.brightness})`)
  if (col.contrast !== 1) filters.push(`contrast(${col.contrast})`)
  if (col.saturation !== 1) filters.push(`saturate(${col.saturation})`)
  if (c.blur) filters.push(`blur(${(c.blur * H / 100).toFixed(1)}px)`)
  const cover = Math.max(W / sw, H / sh), contain = Math.min(W / sw, H / sh)
  if (c.fit === 'contain' && c.bgBlur) {
    // The backdrop is blurred at low resolution: same look, a fraction of the cost.
    const q = 0.12, w = Math.ceil(W * q), h = Math.ceil(H * q), b = layer(env, 'bg', w, h)
    b.x.filter = `blur(${Math.max(1, h * 0.03)}px) brightness(0.55)`
    b.x.drawImage(f.img, sx, sy, sw, sh, (w - sw * cover * q * 1.2) / 2, (h - sh * cover * q * 1.2) / 2, sw * cover * q * 1.2, sh * cover * q * 1.2)
    ctx.save(); ctx.globalAlpha = alpha; ctx.imageSmoothingEnabled = true; ctx.drawImage(b.c, 0, 0, W, H); ctx.restore()
  }
  const a = c.motionAmount ?? 0.12
  let z = 1, mx = 0, my = 0
  switch (c.motion) {
    case 'zoom-in': z = 1 + a * p; break
    case 'zoom-out': z = 1 + a * (1 - p); break
    case 'pan-left': z = 1 + a; mx = a / 2 * (1 - 2 * p); break
    case 'pan-right': z = 1 + a; mx = -a / 2 * (1 - 2 * p); break
    case 'pan-up': z = 1 + a; my = a / 2 * (1 - 2 * p); break
    case 'pan-down': z = 1 + a; my = -a / 2 * (1 - 2 * p); break
    case 'drift': z = 1 + a * (0.6 + 0.4 * p); mx = a * 0.2 * Math.sin(p * Math.PI); my = -a * 0.15 * p; break
    case 'punch-in': z = punchZoom(p, a); break
    case 'shake': z = 1 + a * 0.6; mx = a * 0.12 * Math.sin(r * 31); my = a * 0.12 * Math.cos(r * 37); break
  }
  const s = (c.fit === 'contain' ? contain : cover) * (c.scale ?? 1) * z, dw = sw * s, dh = sh * s
  ctx.save(); ctx.globalAlpha = alpha
  ctx.translate(W / 2 + ((c.x ?? 0) + mx) * W, H / 2 + ((c.y ?? 0) + my) * H)
  if (c.rotation) ctx.rotate(c.rotation * Math.PI / 180)
  if (c.flip) ctx.scale(-1, 1)
  if (filters.length) ctx.filter = filters.join(' ')
  ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(f.img, sx, sy, sw, sh, -dw / 2, -dh / 2, dw, dh)
  ctx.filter = 'none'
  if (col.temperature) {
    ctx.globalCompositeOperation = 'soft-light'; ctx.globalAlpha = alpha * Math.min(0.6, Math.abs(col.temperature) * 0.6)
    ctx.fillStyle = col.temperature > 0 ? '#ff8a1f' : '#1f78ff'; ctx.fillRect(-dw / 2, -dh / 2, dw, dh)
  }
  ctx.restore()
  if (col.vignette) {
    const g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35, W / 2, H / 2, Math.hypot(W, H) / 2)
    g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, `rgba(0,0,0,${clamp(col.vignette) * alpha})`)
    ctx.save(); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); ctx.restore()
  }
  if (col.grain) grain(ctx, env, W, H, t, col.grain * alpha)
}
let tile: any = null
function grain(ctx: Ctx, env: Env, W: number, H: number, t: number, amt: number) {
  const N = 256
  if (!tile) {
    tile = env.canvas(N, N); const x = tile.getContext('2d'), d = x.createImageData(N, N)
    for (let i = 0; i < N * N; i++) { const v = hash(i + 1) * 255; d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = v; d.data[i * 4 + 3] = 255 }
    x.putImageData(d, 0, 0)
  }
  const n = flicker(t, rate), s = Math.max(1, H / 960) * N, ox = -hash(n) * s, oy = -hash(n + 7) * s
  ctx.save(); ctx.globalCompositeOperation = 'overlay'; ctx.globalAlpha = clamp(amt) * 0.35
  for (let y = oy; y < H; y += s) for (let x = ox; x < W; x += s) ctx.drawImage(tile, x, y, s, s)
  ctx.restore()
}

function transition(ctx: Ctx, env: Env, kind: string, a: Clip | undefined, b: Clip, t: number, p: number, W: number, H: number) {
  const A = layer(env, 'A', W, H), B = layer(env, 'B', W, H), e = ease(p)
  if (a) drawVisual(A.x, env, a, Math.min(t, clipEnd(a) + 1), W, H)
  drawVisual(B.x, env, b, Math.max(t, b.start), W, H)
  const put = (c: any, x = 0, y = 0, al = 1, z = 1, f = 'none') => { ctx.save(); ctx.globalAlpha = clamp(al); ctx.filter = f; ctx.translate(W / 2 + x, H / 2 + y); ctx.scale(z, z); ctx.drawImage(c, -W / 2, -H / 2); ctx.restore() }
  const clip = (path: () => void) => { ctx.save(); ctx.beginPath(); path(); ctx.clip(); ctx.drawImage(B.c, 0, 0); ctx.restore() }
  switch (kind) {
    case 'dip-black': case 'dip-white':
      put(p < 0.5 ? A.c : B.c); ctx.save(); ctx.globalAlpha = 1 - Math.abs(p - 0.5) * 2; ctx.fillStyle = kind === 'dip-black' ? '#000' : '#fff'; ctx.fillRect(0, 0, W, H); ctx.restore(); break
    case 'wipe-left': put(A.c); clip(() => ctx.rect(W * (1 - e), 0, W, H)); break
    case 'wipe-up': put(A.c); clip(() => ctx.rect(0, H * (1 - e), W, H)); break
    case 'iris': put(A.c); clip(() => ctx.arc(W / 2, H / 2, Math.hypot(W, H) / 2 * e, 0, Math.PI * 2)); break
    case 'slide-left': put(A.c, -W * e); put(B.c, W * (1 - e)); break
    case 'slide-up': put(A.c, 0, -H * e); put(B.c, 0, H * (1 - e)); break
    case 'zoom': put(A.c, 0, 0, 1, 1 + e * 0.8); put(B.c, 0, 0, e, 1.25 - 0.25 * e); break
    case 'whip': {
      const bl = Math.sin(p * Math.PI) * W * 0.02, f = bl > 1 ? `blur(${bl.toFixed(1)}px)` : 'none'
      put(A.c, -W * e, 0, 1, 1, f); put(B.c, W * (1 - e), 0, 1, 1, f); break
    }
    case 'blur': { const bl = Math.sin(p * Math.PI) * H * 0.02; put(A.c, 0, 0, 1, 1, `blur(${bl.toFixed(1)}px)`); put(B.c, 0, 0, e, 1, `blur(${bl.toFixed(1)}px)`); break }
    case 'glitch': {
      const src = p < 0.5 ? A.c : B.c, n = flicker(t, rate), k = Math.sin(p * Math.PI); put(src)
      for (let i = 0; i < 9; i++) { const y = hash(n * 13 + i) * H, h = H * (0.02 + hash(n + i) * 0.07); ctx.drawImage(src, 0, y, W, h, (hash(n * 3 + i) - 0.5) * W * 0.25 * k, y, W, h) }
      break
    }
    default: put(A.c); put(B.c, 0, 0, e)
  }
}

export const fontOf = (st: TextStyle, px: number) => `${st.weight} ${px}px "${st.font}", "Noto Sans Devanagari", sans-serif`
interface Tok { text: string; x: number; w: number; i: number }
interface Line { toks: Tok[]; w: number }
function layout(ctx: Ctx, st: TextStyle, words: string[], px: number, maxW: number, breaks: Set<number>): Line[] {
  ctx.font = fontOf(st, px); ctx.letterSpacing = `${(st.letterSpacing * px).toFixed(2)}px`
  const sp = ctx.measureText(' ').width, lines: Line[] = []; let cur: Line = { toks: [], w: 0 }
  words.forEach((w, i) => {
    const mw = ctx.measureText(w).width
    if (cur.toks.length && (cur.w + sp + mw > maxW || breaks.has(i))) { lines.push(cur); cur = { toks: [], w: 0 } }
    const x = cur.toks.length ? cur.w + sp : 0
    cur.toks.push({ text: w, x, w: mw, i }); cur.w = x + mw
  })
  if (cur.toks.length) lines.push(cur)
  return lines
}
function rr(ctx: Ctx, x: number, y: number, w: number, h: number, r: number) { ctx.beginPath(); ctx.roundRect(x, y, w, h, Math.max(0, Math.min(r, w / 2, h / 2))) }

/** Draws text or a caption page; returns its bounding box in pixels for on-canvas selection. */
export function drawText(ctx: Ctx, c: Clip, t: number, W: number, H: number): { x: number; y: number; w: number; h: number } {
  const st = styleOf(c), r = t - c.start, cap = !!c.words?.length, up = (s: string) => st.uppercase ? s.toUpperCase() : s
  let words: string[] = [], breaks = new Set<number>()
  if (cap) words = c.words!.map(w => up(w.w))
  else {
    let text = c.text ?? ''
    if (c.kind === 'counter') { const p = outCubic(r / Math.min(1.6, c.duration * 0.7)), v = (c.from ?? 0) + ((c.to ?? 100) - (c.from ?? 0)) * p; text = (text || '{n}').replace('{n}', Math.round(v).toLocaleString('en-US')) }
    if (c.anim === 'typewriter') text = text.slice(0, Math.ceil(text.length * clamp(r / Math.min(c.duration * 0.6, text.length * 0.045))))
    text.split('\n').forEach((ln, i) => { if (i) breaks.add(words.length); words.push(...ln.split(/\s+/).filter(Boolean).map(up)) })
  }
  let px = st.size * H
  const maxW = st.maxWidth * W
  ctx.save(); ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left'; ctx.lineJoin = 'round'
  // A single word wider than the column shrinks the block rather than spilling out of frame.
  ctx.font = fontOf(st, px); ctx.letterSpacing = `${(st.letterSpacing * px).toFixed(2)}px`
  const widest = Math.max(1, ...words.map(w => ctx.measureText(w).width)); if (widest > maxW) px *= maxW / widest
  const lines = layout(ctx, st, words, px, maxW, breaks), lh = px * st.lineHeight, bw = Math.max(0, ...lines.map(l => l.w)), bh = lines.length * lh
  const cx = W * (0.5 + (c.x ?? 0)), cy = H * (0.5 + (c.y ?? 0))
  let al = c.opacity ?? 1, dx = 0, dy = 0, z = c.scale ?? 1, blur = 0
  const D = 0.32, out = c.duration - r
  const anim = (k: string | undefined, q: number) => {
    if (!k || k === 'none' || k === 'typewriter' || k === 'words') return
    if (k !== 'pop' && k !== 'bounce') al *= clamp(q * 1.4)
    if (k === 'pop') { z *= 0.6 + 0.4 * outBack(q); al *= clamp(q * 3) }
    if (k === 'bounce') { dy -= (1 - outBack(q)) * H * 0.06; al *= clamp(q * 3) }
    if (k === 'slide-up') dy += (1 - outCubic(q)) * H * 0.04
    if (k === 'slide-left') dx += (1 - outCubic(q)) * W * 0.12
    if (k === 'blur-in') blur = (1 - outCubic(q)) * px * 0.35
  }
  if (r < D) anim(c.anim, r / D)
  if (c.animOut && out < D) anim(c.animOut, out / D)
  if (c.fadeIn) al *= clamp(r / c.fadeIn)
  if (c.fadeOut) al *= clamp(out / c.fadeOut)
  ctx.globalAlpha = clamp(al); ctx.translate(cx + dx, cy + dy); if (c.rotation) ctx.rotate(c.rotation * Math.PI / 180); ctx.scale(z, z)
  if (blur > 0.5) ctx.filter = `blur(${blur.toFixed(1)}px)`
  const left = (l: Line) => st.align === 'left' ? -bw / 2 : st.align === 'right' ? bw / 2 - l.w : -l.w / 2
  if (st.bgOpacity > 0 && lines.length) {
    ctx.save(); ctx.globalAlpha = clamp(al) * st.bgOpacity; ctx.fillStyle = st.bg
    const pad = px * 0.32; rr(ctx, -bw / 2 - pad, -bh / 2 - pad * 0.6, bw + pad * 2, bh + pad * 1.2, st.bgRadius * px); ctx.fill(); ctx.restore()
  }
  const mode = c.captionMode ?? 'karaoke'
  const now = cap ? c.words!.findIndex((w, i) => r >= w.s && r < (c.words![i + 1]?.s ?? Infinity)) : -1
  lines.forEach((l, li) => {
    const y = -bh / 2 + li * lh + lh * 0.5 + px * 0.35, x0 = left(l)
    for (const k of l.toks) {
      let wa = 1, wz = 1, wy = 0, fill = st.color
      if (cap) {
        const on = k.i === now, wr = r - c.words![k.i].s
        if ((mode === 'reveal' || mode === 'pop') && wr < 0) continue
        if (mode === 'pop') wz = 0.75 + 0.25 * outBack(wr / 0.16)
        if (mode === 'karaoke' && on) { fill = st.highlight; wz = 1 + 0.07 * Math.sin(clamp(wr / 0.18) * Math.PI) }
        if (mode === 'pop' && on) fill = st.highlight
        if (mode === 'box' && on) { ctx.save(); ctx.fillStyle = st.highlight; rr(ctx, x0 + k.x - px * 0.14, y - px * 0.88, k.w + px * 0.28, px * 1.12, px * 0.16); ctx.fill(); ctx.restore() }
      } else if (c.anim === 'words') { const q = clamp((r - k.i * 0.09) / 0.22); wa = q; wy = (1 - outCubic(q)) * px * 0.4 }
      ctx.save(); ctx.globalAlpha = clamp(al * wa); ctx.translate(x0 + k.x + k.w / 2, y + wy); ctx.scale(wz, wz)
      ctx.font = fontOf(st, px)
      if (st.shadow > 0) { ctx.shadowColor = st.shadowColor; ctx.shadowBlur = px * st.shadow * 0.5; ctx.shadowOffsetY = px * st.shadow * 0.12 }
      if (st.outlineWidth > 0) { ctx.strokeStyle = st.outline; ctx.lineWidth = px * st.outlineWidth * 2; ctx.strokeText(k.text, -k.w / 2, 0); ctx.shadowColor = 'transparent' }
      ctx.fillStyle = fill; ctx.fillText(k.text, -k.w / 2, 0); ctx.restore()
    }
  })
  ctx.restore()
  return { x: cx - bw * z / 2, y: cy - bh * z / 2, w: bw * z, h: bh * z }
}
function drawGraphic(ctx: Ctx, c: Clip, t: number, W: number, H: number) {
  const st = styleOf(c), r = t - c.start, w = (c.w ?? 1) * W, h = (c.h ?? 0.008) * H, x = W * (0.5 + (c.x ?? 0)) - w / 2, y = H * (0.5 + (c.y ?? 0)) - h / 2
  ctx.save(); ctx.globalAlpha = (c.opacity ?? 1) * (c.fadeIn ? clamp(r / c.fadeIn) : 1) * (c.fadeOut ? clamp((c.duration - r) / c.fadeOut) : 1)
  if (c.kind === 'progress') { ctx.fillStyle = 'rgba(255,255,255,.25)'; ctx.fillRect(x, y, w, h); ctx.fillStyle = st.highlight; ctx.fillRect(x, y, w * clamp(r / c.duration), h) }
  else { ctx.fillStyle = st.bg; rr(ctx, x, y, w * outCubic(r / 0.35), h, st.bgRadius * h); ctx.fill() }
  ctx.restore()
}

export function renderFrame(ctx: Ctx, tl: Timeline, t: number, env: Env, W = tl.width, H = tl.height) {
  rate = tl.fps || 30
  ctx.save(); ctx.globalAlpha = 1; ctx.filter = 'none'; ctx.fillStyle = tl.background ?? '#000'; ctx.fillRect(0, 0, W, H)
  const trans = tl.tracks.filter(x => x.type === 'transition' && !x.hidden).flatMap(x => active(x, t))[0]
  // Tracks are listed top to bottom, so paint in reverse.
  for (const tr of [...tl.tracks].reverse()) {
    if (tr.hidden) continue
    if (tr.type === 'video') {
      const inc = trans && tr.clips.find(c => c.start > trans.start - 1e-3 && c.start < clipEnd(trans) + 1e-3)
      if (trans && inc) {
        const prev = tr.clips.filter(c => c.start < inc.start && Math.abs(clipEnd(c) - inc.start) < 0.05)[0]
        transition(ctx, env, trans.transition ?? 'crossfade', prev, inc, t, (t - trans.start) / trans.duration, W, H)
      } else for (const c of active(tr, t)) drawVisual(ctx, env, c, t, W, H)
    } else if (tr.type === 'overlay' || tr.type === 'image') for (const c of active(tr, t)) drawVisual(ctx, env, c, t, W, H)
    else if (tr.type === 'text' || tr.type === 'subtitle') for (const c of active(tr, t)) (c.kind === 'progress' || c.kind === 'box') ? drawGraphic(ctx, c, t, W, H) : drawText(ctx, c, t, W, H)
  }
  ctx.restore()
}
