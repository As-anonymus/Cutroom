import { AUDIO_TRACKS, Clip, Timeline, Track, clipEnd, keyed } from './types'
// The single definition of loudness over time. Preview (Web Audio) and export both sample it.
const RAMP = 0.25
export interface Span { s: number; e: number }
export function audible(tl: Timeline, tr: Track) {
  const solo = tl.tracks.some(t => t.solo)
  return !tr.muted && (!solo || !!tr.solo)
}
/** Voice activity, merged across gaps short enough that ducking should not pump. */
export function voiceSpans(tl: Timeline): Span[] {
  const s = tl.tracks.filter(t => t.type === 'voice' && audible(tl, t)).flatMap(t => t.clips.filter(c => !c.muted).map(c => ({ s: c.start, e: clipEnd(c) }))).sort((a, b) => a.s - b.s)
  const out: Span[] = []
  for (const x of s) { const l = out[out.length - 1]; if (l && x.s - l.e < 0.8) l.e = Math.max(l.e, x.e); else out.push({ ...x }) }
  return out
}
export function gainAt(tl: Timeline, tr: Track, c: Clip, t: number, voice: Span[]): number {
  if (t < c.start || t > clipEnd(c) || c.muted || !audible(tl, tr)) return 0
  const r = t - c.start
  let g = (c.volume ?? 1) * (tr.volume ?? 1) * keyed(c.volumeKeys, r)
  if (c.fadeIn && r < c.fadeIn) g *= Math.sin((r / c.fadeIn) * Math.PI / 2)
  const left = c.duration - r
  if (c.fadeOut && left < c.fadeOut) g *= Math.sin(Math.max(0, left / c.fadeOut) * Math.PI / 2)
  const duck = c.duck ?? 0
  if (duck > 0 && tr.type !== 'voice') {
    let a = 0
    for (const v of voice) a = Math.max(a, Math.min(1, Math.max(0, Math.min((t - v.s + RAMP) / RAMP, (v.e + RAMP - t) / RAMP))))
    g *= 1 - duck * a
  }
  return g
}
export const audioClips = (tl: Timeline) => tl.tracks.flatMap(tr => (AUDIO_TRACKS.includes(tr.type) || tr.type === 'video' || tr.type === 'overlay') ? tr.clips.filter(c => c.assetId).map(c => ({ tr, c })) : [])
