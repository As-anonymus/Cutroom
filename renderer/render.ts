// usage: tsx render.ts job.json  - {timeline, assets:{id:{path,kind,width,height}}, out, scale?, crf?, stills?:[{t,out}]}
import { spawn, spawnSync, ChildProcessByStdio } from 'node:child_process'
import { once } from 'node:events'
import { readFileSync, writeFileSync, existsSync, createWriteStream, unlinkSync } from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import { createCanvas, GlobalFonts, loadImage, ImageData } from '@napi-rs/canvas'
import { renderFrame, Env } from '../shared/compositor'
import { audioClips, gainAt, voiceSpans, audible } from '../shared/audio'
import { Clip, Timeline, clipEnd, sourceTime, timelineEnd } from '../shared/types'
import fonts from '../shared/fonts.json' with { type: 'json' }

// Stop if the studio worker that asked for this render is gone; its retry starts a fresh one.
const boss = Number(process.env.CUTROOM_PARENT || 0)
if (boss) setInterval(() => { try { process.kill(boss, 0) } catch { process.exit(1) } }, 1000).unref()

const job = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const say = (o: any) => process.stdout.write(JSON.stringify(o) + '\n')
const req = createRequire(import.meta.url)
for (const [name, f] of Object.entries<any>(fonts)) for (const w of f.weights) for (const sub of [f.subset ?? 'latin', 'latin-ext']) {
  const root = path.resolve(import.meta.dirname, '../node_modules/@fontsource', f.pkg, 'files', `${f.pkg}-${sub}-${w}-normal.woff2`)
  if (existsSync(root)) GlobalFonts.registerFromPath(root, name)
}
const src: Timeline = job.timeline, scale = job.scale ?? 1
const even = (n: number) => Math.round(n / 2) * 2
const W = even(src.width * scale), H = even(src.height * scale), fps = src.fps, end = timelineEnd(src), frames = Math.max(1, Math.round(end * fps))
const assets: Record<string, { path: string; kind: string; width: number; height: number }> = job.assets

class Decoder {
  w: number; h: number; size: number; n = -1; cv: any; cx: any; p: ChildProcessByStdio<null, any, null>; chunks: Buffer[] = []; have = 0; ended = false; wake = () => { }
  constructor(public clip: Clip, a: { path: string; width: number; height: number }) {
    const k = Math.min(1, (Math.max(W, H) * 1.3) / Math.max(a.width, a.height))
    this.w = even(a.width * k); this.h = even(a.height * k); this.size = this.w * this.h * 4
    this.cv = createCanvas(this.w, this.h); this.cx = this.cv.getContext('2d')
    const sp = clip.speed ?? 1
    this.p = spawn('ffmpeg', ['-v', 'error', '-ss', String(clip.in ?? 0), '-i', a.path, '-t', String((clip.duration + 1.2)), '-an',
      '-vf', `setpts=(PTS-STARTPTS)/${sp},fps=${fps},scale=${this.w}:${this.h}`, '-pix_fmt', 'rgba', '-f', 'rawvideo', '-'], { stdio: ['ignore', 'pipe', 'inherit'] }) as any
    this.p.stdout.on('readable', () => this.wake()); this.p.stdout.on('end', () => { this.ended = true; this.wake() })
  }
  async read(): Promise<Buffer | null> {
    while (this.have < this.size) {
      const c = this.p.stdout.read() as Buffer | null
      if (c) { this.chunks.push(c); this.have += c.length; continue }
      if (this.ended || this.p.stdout.readableEnded) return null
      await new Promise<void>(r => { this.wake = r })
    }
    const all = Buffer.concat(this.chunks), f = all.subarray(0, this.size), rest = all.subarray(this.size)
    this.chunks = rest.length ? [rest] : []; this.have = rest.length
    return f
  }
  async seek(i: number) {
    let f: Buffer | null = null
    while (this.n < i) { const x = await this.read(); if (!x) { this.n = i; break } f = x; this.n++ }
    if (f) this.cx.putImageData(new ImageData(new Uint8ClampedArray(f.buffer, f.byteOffset, this.size), this.w, this.h), 0, 0)
  }
  stop() { this.p.kill('SIGKILL') }
}
const images = new Map<string, any>(), decs = new Map<string, Decoder>()
const env: Env = {
  canvas: (w, h) => createCanvas(w, h),
  frame(c) {
    const a = assets[c.assetId ?? '']; if (!a) return null
    if (a.kind === 'image') { const i = images.get(c.assetId!); return i && { img: i, w: i.width, h: i.height } }
    const d = decs.get(c.id); return d ? { img: d.cv, w: d.w, h: d.h } : null
  },
}
async function image(id: string) {
  const im = await loadImage(assets[id].path), k = Math.min(1, (Math.max(W, H) * 1.6) / Math.max(im.width, im.height))
  const cv = createCanvas(Math.round(im.width * k), Math.round(im.height * k)); const x = cv.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, cv.width, cv.height); return cv
}
const visual = src.tracks.filter(t => ['video', 'overlay', 'image'].includes(t.type) && !t.hidden).flatMap(t => t.clips)
for (const c of visual) if (c.assetId && !assets[c.assetId]) throw new Error(`missing asset ${c.assetId} used by clip ${c.name ?? c.id}`)
const PAD = 1.2
async function prepare(t: number) {
  for (const c of visual) {
    if (!c.assetId) continue
    const near = t >= c.start - PAD && t < clipEnd(c) + PAD, vid = assets[c.assetId].kind === 'video'
    if (vid) {
      if (near && t >= c.start - 0.001 - PAD) {
        if (!decs.has(c.id)) decs.set(c.id, new Decoder(c, assets[c.assetId]))
        await decs.get(c.id)!.seek(Math.max(0, Math.round((t - c.start) * fps)))
      } else if (decs.has(c.id) && t > clipEnd(c) + PAD) { decs.get(c.id)!.stop(); decs.delete(c.id) }
    } else if (near && !images.has(c.assetId)) images.set(c.assetId, await image(c.assetId))
  }
  for (const id of images.keys()) if (!visual.some(c => c.assetId === id && t < clipEnd(c) + PAD)) images.delete(id)
}

function mixAudio(out: string) {
  const SR = 48000, N = Math.ceil(end * SR), L = new Float32Array(N), R = new Float32Array(N), voice = voiceSpans(src)
  let any = false
  for (const { tr, c } of audioClips(src)) {
    const a = assets[c.assetId!]; if (!a || a.kind === 'image' || !audible(src, tr) || c.muted) continue
    const sp = c.speed ?? 1, f: string[] = []
    if (c.denoise) f.push('highpass=f=70', 'afftdn=nf=-25')
    let s = sp; while (s > 2) { f.push('atempo=2'); s /= 2 } while (s < 0.5) { f.push('atempo=0.5'); s /= 0.5 } if (Math.abs(s - 1) > 1e-3) f.push(`atempo=${s}`)
    const r = spawnSync('ffmpeg', ['-v', 'error', '-ss', String(c.in ?? 0), '-t', String(c.duration * sp + 0.05), '-i', a.path, '-vn', ...(f.length ? ['-af', f.join(',')] : []), '-ac', '2', '-ar', String(SR), '-f', 'f32le', '-'], { maxBuffer: 1 << 30 })
    if (r.status !== 0 || !r.stdout.length) { if (tr.type === 'video' || tr.type === 'overlay') continue; throw new Error(`audio decode failed for ${c.name ?? c.id}: ${r.stderr}`) }
    any = true
    const pcm = new Float32Array(r.stdout.buffer.slice(r.stdout.byteOffset, r.stdout.byteOffset + (r.stdout.length & ~7))), o = Math.round(c.start * SR), n = Math.min(pcm.length / 2, Math.round(c.duration * SR), N - o)
    let g = 0, dg = 0; const B = 240
    for (let i = 0; i < n; i++) {
      if (i % B === 0) { g = gainAt(src, tr, c, c.start + i / SR, voice); dg = (gainAt(src, tr, c, c.start + (i + B) / SR, voice) - g) / B }
      L[o + i] += pcm[i * 2] * g; R[o + i] += pcm[i * 2 + 1] * g; g += dg
    }
  }
  if (!any) return false
  const pcm = Buffer.alloc(N * 8); for (let i = 0; i < N; i++) { pcm.writeFloatLE(L[i], i * 8); pcm.writeFloatLE(R[i], i * 8 + 4) }
  const r = spawnSync('ffmpeg', ['-v', 'error', '-y', '-f', 'f32le', '-ar', String(SR), '-ac', '2', '-i', '-', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.84:level=false', '-ar', String(SR), '-c:a', 'pcm_s16le', out], { input: pcm, maxBuffer: 1 << 28 })
  if (r.status !== 0) throw new Error('audio mix failed: ' + r.stderr)
  return true
}

const canvas = createCanvas(W, H), ctx = canvas.getContext('2d')
if (job.stills) {
  for (const s of job.stills) { for (const d of decs.values()) d.stop(); decs.clear(); await prepare(s.t); renderFrame(ctx, src, s.t, env, W, H); writeFileSync(s.out, canvas.toBuffer('image/jpeg', 90)) }
  for (const d of decs.values()) d.stop()
  say({ event: 'done' }); process.exit(0)
}
const wav = job.out + '.mix.wav'
say({ event: 'progress', value: 0.01, message: 'mixing audio' })
const hasAudio = mixAudio(wav)
const enc = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', String(fps), '-i', '-', ...(hasAudio ? ['-i', wav] : []),
  '-c:v', 'libx264', '-preset', job.preset ?? 'veryfast', '-crf', String(job.crf ?? 19), '-pix_fmt', 'yuv420p', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
  ...(hasAudio ? ['-c:a', 'aac', '-b:a', '192k', '-shortest'] : []), '-movflags', '+faststart', job.out], { stdio: ['pipe', 'inherit', 'inherit'] })
let resume = () => { }, broken = false; const closed = once(enc, 'close')
enc.stdin.on('error', () => { broken = true; resume() }); enc.stdin.on('drain', () => resume()); enc.on('close', () => resume())
for (let i = 0; i < frames && !broken; i++) {
  const t = i / fps
  await prepare(t); renderFrame(ctx, src, t, env, W, H)
  if (!enc.stdin.write(Buffer.from(canvas.data())) && !broken) await new Promise<void>(r => { resume = r })
  if (i % 15 === 0) say({ event: 'progress', value: 0.03 + 0.96 * i / frames, message: `frame ${i}/${frames}` })
}
enc.stdin.end(); const [code] = await closed
if (hasAudio) unlinkSync(wav)
for (const d of decs.values()) d.stop()
if (code !== 0) { say({ event: 'error', message: `encoder exited ${code}` }); process.exit(1) }
say({ event: 'done', out: job.out, width: W, height: H, duration: end }); process.exit(0)
