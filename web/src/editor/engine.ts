// Preview playback. The audio clock drives time; frames come from the same compositor the exporter uses.
import { AUDIO_TRACKS, Clip, Timeline, clipEnd, sourceTime, timelineEnd } from '@shared/types'
import { Env, renderFrame } from '@shared/compositor'
import { audible, audioClips, gainAt, voiceSpans } from '@shared/audio'
import { get, set, useEd } from './store'
const url = (id: string) => `/api/media/${id}`, LONG = 600
interface El { el: HTMLVideoElement | HTMLAudioElement; gain?: GainNode; used: number; src: string }
export class Engine {
  images = new Map<string, HTMLImageElement>(); els = new Map<string, El>(); bufs = new Map<string, Promise<AudioBuffer | null>>(); live: { src: AudioBufferSourceNode; g: GainNode }[] = []
  ac?: AudioContext; master?: GainNode; meters: AnalyserNode[] = []; raf = 0; t0 = 0; a0 = 0; gen = 0; canvas?: HTMLCanvasElement; off: () => void; queued = false; failed = new Set<string>(); level = 1
  constructor() {
    this.off = useEd.subscribe((s, p) => {
      if (s.playing !== p.playing) s.playing ? this.start() : this.stop()
      else if (s.playing && (s.tl !== p.tl || s.rate !== p.rate)) { clearTimeout(this.re); this.re = setTimeout(() => get().playing && this.start(), 120) }
      else if (s.playing && s.t !== p.t && Math.abs(s.t - this.clock()) > 0.25) this.start()
      if (!s.playing && (s.t !== p.t || s.tl !== p.tl || s.quality !== p.quality || s.assets !== p.assets)) this.paint()
    })
  }
  re: any
  env: Env = {
    canvas: (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c },
    frame: (c) => {
      const a = get().assets[c.assetId ?? '']; if (!a) return null
      if (a.kind === 'image') { const i = this.image(a.id); return i.complete && i.naturalWidth ? { img: i, w: i.naturalWidth, h: i.naturalHeight } : null }
      const e = this.els.get(c.id)?.el as HTMLVideoElement | undefined; return e && e.readyState >= 2 && e.videoWidth ? { img: e, w: e.videoWidth, h: e.videoHeight } : null
    },
  }
  image(id: string) { let i = this.images.get(id); if (!i) { i = new Image(); i.onload = () => this.paint(); i.onerror = () => this.failed.add(id); i.src = url(id); this.images.set(id, i) } return i }
  ctx() { if (!this.ac) { this.ac = new AudioContext({ latencyHint: 'interactive' }); this.master = this.ac.createGain(); const sp = this.ac.createChannelSplitter(2), an = [0, 1].map(i => { const a = this.ac!.createAnalyser(); a.fftSize = 1024; sp.connect(a, i); return a }); this.master.connect(sp); this.master.connect(this.ac.destination); this.meters = an } this.master!.gain.value = this.level; return this.ac }
  setLevel(v: number) { this.level = v; if (this.master) this.master.gain.value = v }
  buffer(id: string) { let b = this.bufs.get(id); if (!b) { b = fetch(url(id)).then(r => { if (!r.ok) throw new Error('missing'); return r.arrayBuffer() }).then(d => this.ctx().decodeAudioData(d)).catch(() => { this.failed.add(id); return null }); this.bufs.set(id, b) } return b }
  /** Video, stretched audio and very long files play through media elements; everything else is sample accurate. */
  needsEl(c: Clip, type: string) { const a = get().assets[c.assetId ?? '']; return !!a && (a.kind === 'video' || (a.kind === 'audio' && (Math.abs((c.speed ?? 1) * get().rate - 1) > 1e-3 || a.duration > LONG))) }
  element(c: Clip) {
    const a = get().assets[c.assetId!]; let e = this.els.get(c.id)
    if (!e || e.src !== a.id) { if (e) this.drop(c.id); const el = document.createElement(a.kind === 'video' ? 'video' : 'audio') as HTMLVideoElement; el.src = url(a.id); el.preload = 'auto'; el.playsInline = true; el.onseeked = el.onloadeddata = () => this.paint(); e = { el, used: 0, src: a.id }; this.els.set(c.id, e) }
    e.used = performance.now(); return e
  }
  wire(e: El) { if (!e.gain) { const ac = this.ctx(); e.gain = ac.createGain(); e.gain.gain.value = 0; ac.createMediaElementSource(e.el).connect(e.gain).connect(this.master!) } return e.gain }
  drop(id: string) { const e = this.els.get(id); if (e) { e.el.pause(); e.el.removeAttribute('src'); e.el.load(); e.gain?.disconnect(); this.els.delete(id) } }
  clock() { return get().playing && this.ac ? this.t0 + Math.max(0, this.ac.currentTime - this.a0) * get().rate : get().t }
  visuals(tl: Timeline, t: number, ahead: number) { return tl.tracks.filter(x => !x.hidden && (x.type === 'video' || x.type === 'overlay' || x.type === 'image')).flatMap(x => x.clips.filter(c => c.assetId && c.start < t + ahead && clipEnd(c) + 0.6 > t)) }
  sync(t: number, playing: boolean) {
    const { tl, assets, rate } = get(), voice = voiceSpans(tl), now = this.ac?.currentTime ?? 0, want = new Set<string>()
    for (const c of this.visuals(tl, t, 1.5)) if (assets[c.assetId!]?.kind === 'image') this.image(c.assetId!); else if (assets[c.assetId!]) want.add(c.id)
    const byId = new Map(audioClips(tl).map(x => [x.c.id, x]))
    if (playing) for (const { tr, c } of byId.values()) if (this.needsEl(c, tr.type) && c.start < t + 1.5 && clipEnd(c) > t) want.add(c.id)
    for (const id of want) {
      const f = byId.get(id) ?? tl.tracks.flatMap(tr => tr.clips.filter(c => c.id === id).map(c => ({ tr, c })))[0], { c, tr } = f, e = this.element(c), el = e.el, on = t >= c.start - 0.02 && t < clipEnd(c), sp = (c.speed ?? 1) * rate, at = Math.min(sourceTime(c, t), Math.max(0, (el.duration || 1e9) - 0.04)), g = playing ? this.wire(e) : e.gain
      if (playing && on && get().assets[c.assetId!]) {
        if (el.playbackRate !== sp) el.playbackRate = Math.max(.0625, Math.min(16, sp))
        if (el.paused) { if (Math.abs(el.currentTime - at) > 0.05) el.currentTime = at; el.play().catch(() => { }) } else if (Math.abs(el.currentTime - at) > 0.18 && !el.seeking) el.currentTime = at + 0.03
        g?.gain.setTargetAtTime(audible(tl, tr) ? gainAt(tl, tr, c, t, voice) : 0, now, 0.012)
      } else { if (!el.paused) el.pause(); g?.gain.setTargetAtTime(0, now, 0.01); if (Math.abs(el.currentTime - at) > 0.5 / tl.fps && !el.seeking) el.currentTime = at }
    }
    for (const [id, e] of this.els) if (!want.has(id)) { if (!e.el.paused) e.el.pause(); if (performance.now() - e.used > 8000 || this.els.size > 10) this.drop(id) }
  }
  async start() {
    const g = ++this.gen; this.silence(); const s = get(), ac = this.ctx(); if (ac.state !== 'running') await ac.resume(); let from = s.t; if (from >= timelineEnd(s.tl) - 0.02) from = 0
    const list = audioClips(s.tl).filter(({ tr, c }) => AUDIO_TRACKS.includes(tr.type) && !this.needsEl(c, tr.type) && clipEnd(c) > from && audible(s.tl, tr) && !c.muted && s.assets[c.assetId!])
    const near = await Promise.all(list.filter(x => x.c.start < from + 6).map(async x => ({ x, b: await this.buffer(x.c.assetId!) }))); if (g !== this.gen || !get().playing) return
    const voice = voiceSpans(s.tl); this.t0 = from; this.a0 = ac.currentTime + 0.06; set({ t: from })
    const go = ({ x: { tr, c }, b }: { x: typeof list[0]; b: AudioBuffer | null }) => {
      const p = this.clock(), lead = Math.max(0, c.start - p), into = Math.max(0, p - c.start), left = c.duration - into; if (!b || left <= 0.02) return
      const src = ac.createBufferSource(), gn = ac.createGain(), at = Math.max(ac.currentTime + 0.01, this.a0) + lead, n = Math.max(2, Math.ceil(left * 60)), curve = new Float32Array(n); for (let i = 0; i < n; i++) curve[i] = gainAt(s.tl, tr, c, c.start + into + left * i / (n - 1) * 0.9999, voice)
      gn.gain.setValueAtTime(curve[0], ac.currentTime); gn.gain.setValueCurveAtTime(curve, at, left); src.buffer = b; src.connect(gn).connect(this.master!); src.start(at, (c.in ?? 0) + into, left); this.live.push({ src, g: gn })
    }
    near.forEach(go); list.filter(x => x.c.start >= from + 6).forEach(async x => { const b = await this.buffer(x.c.assetId!); if (g === this.gen && get().playing) go({ x, b }) })
    cancelAnimationFrame(this.raf); const loop = () => {
      if (g !== this.gen || !get().playing) return; const t = this.clock(), end = timelineEnd(get().tl)
      if (t >= end) { if (get().loop && end > 0.1) { set({ t: 0 }); this.start() } else set({ playing: false, t: end }); return }
      this.sync(t, true); set({ t }); this.draw(t); this.raf = requestAnimationFrame(loop)
    }; loop()
  }
  silence() { for (const l of this.live) { try { l.src.stop() } catch { } l.g.disconnect() } this.live = [] }
  stop() { this.gen++; cancelAnimationFrame(this.raf); this.silence(); for (const e of this.els.values()) { e.el.pause(); if (e.gain) e.gain.gain.value = 0 } const { t, tl } = get(); set({ t: Math.round(t * tl.fps) / tl.fps }); this.paint() }
  paint() { if (this.queued) return; this.queued = true; requestAnimationFrame(() => { this.queued = false; if (get().playing) return; const { t } = get(); this.sync(t, false); this.draw(t) }) }
  draw(t: number) {
    const { tl, quality } = get(), c = this.canvas; if (!c) return; const W = Math.round(tl.width * quality), H = Math.round(tl.height * quality); if (c.width !== W || c.height !== H) { c.width = W; c.height = H }
    renderFrame(c.getContext('2d'), tl, Math.min(t, Math.max(0, timelineEnd(tl) - 0.5 / tl.fps)), this.env, W, H)
  }
  peak(i: number) { const a = this.meters[i]; if (!a) return -60; const d = new Float32Array(a.fftSize); a.getFloatTimeDomainData(d); let m = 0; for (const x of d) m = Math.max(m, Math.abs(x)); return m ? 20 * Math.log10(m) : -60 }
  destroy() { this.off(); this.gen++; cancelAnimationFrame(this.raf); this.silence(); for (const id of [...this.els.keys()]) this.drop(id); this.ac?.close(); set({ playing: false }) }
}
