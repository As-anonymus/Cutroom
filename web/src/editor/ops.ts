// Pure timeline edits. Every function returns a new Timeline and never mutates its input.
import { AUDIO_TRACKS, Clip, Key, Timeline, Track, TrackType, TransitionKind, clipEnd, keyed } from '@shared/types'
export interface Asset { id: string; kind: 'image' | 'video' | 'audio'; role: string; name: string; duration: number; width: number; height: number; has_audio: boolean; peaks?: number[] | null; words?: { w: string; s: number; e: number }[] | null; project_id?: string; source: string; model: string; license: string; created_at: string }
export type Assets = Record<string, Asset>
export const MIN = 0.1, EPS = 1e-4
export const nid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4)
export const q = (t: number, fps: number) => Math.round(Math.max(0, t) * fps) / fps
export const GROUP = (t: TrackType) => t === 'video' || t === 'overlay' || t === 'image' ? 'visual' : t === 'text' || t === 'subtitle' ? 'text' : t === 'transition' ? 'transition' : 'audio'
export const NAME: Record<TrackType, string> = { text: 'Titles', subtitle: 'Captions', image: 'Images', overlay: 'B-roll', transition: 'Transitions', video: 'Main video', voice: 'Voiceover', sfx: 'Sound effects', music: 'Music' }
const sorted = (c: Clip[]) => [...c].sort((a, b) => a.start - b.start)
export const each = (tl: Timeline, f: (tr: Track) => Track): Timeline => ({ ...tl, tracks: tl.tracks.map(f) })
export const find = (tl: Timeline, id: string) => { for (const tr of tl.tracks) { const c = tr.clips.find(c => c.id === id); if (c) return { tr, c } } }
export const allClips = (tl: Timeline) => tl.tracks.flatMap(tr => tr.clips.map(c => ({ tr, c })))
export const patch = (tl: Timeline, ids: string[], p: Partial<Clip> | ((c: Clip, tr: Track) => Partial<Clip>)) => each(tl, tr => tr.locked || !tr.clips.some(c => ids.includes(c.id)) ? tr : { ...tr, clips: tr.clips.map(c => ids.includes(c.id) ? { ...c, ...(typeof p === 'function' ? p(c, tr) : p) } : c) })
export const patchTrack = (tl: Timeline, id: string, p: Partial<Track>) => each(tl, t => t.id === id ? { ...t, ...p } : t)
const shiftKeys = (k: Key[] | undefined, d: number, dur: number) => k?.length ? [{ t: 0, v: keyed(k, d) }, ...k.filter(x => x.t > d + EPS && x.t <= d + dur + EPS).map(x => ({ ...x, t: x.t - d }))] : k
const cutKeys = (k: Key[] | undefined, dur: number) => k?.length ? [...k.filter(x => x.t < dur - EPS), { t: dur, v: keyed(k, dur) }] : k
const cutWords = (w: Clip['words'], dur: number) => w?.filter(x => x.s < dur - 0.02).map(x => ({ ...x, e: Math.min(x.e, dur) }))
const shiftWords = (w: Clip['words'], d: number) => w?.filter(x => x.s >= d - 0.02).map(x => ({ ...x, s: Math.max(0, x.s - d), e: x.e - d }))
/** Fields that change when a clip's start moves by d while its content stays in place. */
const headCut = (c: Clip, d: number): Partial<Clip> => ({ start: c.start + d, duration: c.duration - d, in: (c.in ?? 0) + d * (c.speed ?? 1), ...(d >= 0 ? { volumeKeys: shiftKeys(c.volumeKeys, d, c.duration - d), opacityKeys: shiftKeys(c.opacityKeys, d, c.duration - d), words: shiftWords(c.words, d) } : { volumeKeys: c.volumeKeys?.map(k => ({ ...k, t: k.t - d })), opacityKeys: c.opacityKeys?.map(k => ({ ...k, t: k.t - d })), words: c.words?.map(w => ({ ...w, s: w.s - d, e: w.e - d })) }) })
const wordsName = (c: Clip): Clip => c.words ? { ...c, name: c.words.map(w => w.w).join(' ') } : c

export function split(tl: Timeline, ids: string[] | null, at: number): Timeline {
  const t = q(at, tl.fps), m = 1 / tl.fps - EPS
  return each(tl, tr => tr.locked || (!ids && tr.type === 'transition') ? tr : { ...tr, clips: tr.clips.flatMap(c => {
    if ((ids && !ids.includes(c.id)) || t - c.start < m || clipEnd(c) - t < m || c.transition) return [c]
    const r = t - c.start, a: Clip = { ...c, duration: r, fadeOut: 0, animOut: 'none', volumeKeys: cutKeys(c.volumeKeys, r), opacityKeys: cutKeys(c.opacityKeys, r), words: cutWords(c.words, r) }, b: Clip = { ...c, ...headCut(c, r), id: nid(), fadeIn: 0, anim: 'none' }
    return [a, b].filter(x => !x.words || x.words.length).map(wordsName)
  }) })
}
export function trim(tl: Timeline, id: string, edge: 'l' | 'r', to: number, assets: Assets, ripple = false): Timeline {
  const f = find(tl, id); if (!f || f.tr.locked) return tl
  const { tr, c } = f, o = sorted(tr.clips), i = o.findIndex(x => x.id === id), prev = o[i - 1], next = o[i + 1], a = c.assetId ? assets[c.assetId] : undefined, timed = a && a.kind !== 'image', sp = c.speed ?? 1
  if (edge === 'l') {
    let s = Math.min(q(to, tl.fps), clipEnd(c) - MIN); if (prev && !ripple) s = Math.max(s, clipEnd(prev)); if (timed) s = Math.max(s, c.start - (c.in ?? 0) / sp); s = Math.max(0, s)
    const n = wordsName({ ...c, ...headCut(c, s - c.start) }); if (!timed) n.in = c.in; if (n.words && !n.words.length) return tl
    if (!ripple) return patch(tl, [id], n)
    return each(tl, x => x.id !== tr.id ? x : { ...x, clips: x.clips.map(y => y.id === id ? { ...n, start: c.start } : y.start >= clipEnd(c) - EPS ? { ...y, start: y.start - (s - c.start) } : y) })
  }
  let e = Math.max(q(to, tl.fps), c.start + MIN); if (next && !ripple) e = Math.min(e, next.start); if (timed && a.duration) e = Math.min(e, c.start + (a.duration - (c.in ?? 0)) / sp)
  const d = e - c.start; if (c.words && !cutWords(c.words, d)?.length) return tl
  const out = patch(tl, [id], { duration: d }), delta = e - clipEnd(c)
  return ripple ? each(out, x => x.id !== tr.id ? x : { ...x, clips: x.clips.map(y => y.id !== id && y.start >= clipEnd(c) - EPS ? { ...y, start: y.start + delta } : y) }) : out
}
/** Closest start at or around `s` where a clip of length d fits without covering another clip. */
export function fit(clips: Clip[], s: number, d: number): number {
  const o = sorted(clips), gaps: [number, number][] = []; let p = 0
  for (const c of o) { if (c.start - p >= d - EPS) gaps.push([p, c.start - d]); p = Math.max(p, clipEnd(c)) }
  gaps.push([p, Infinity])
  let best = p, bd = Infinity
  for (const [a, b] of gaps) { const x = Math.min(Math.max(s, a), Math.max(a, b)), dist = Math.abs(x - s); if (dist < bd - EPS) { bd = dist; best = x } }
  return best
}
export function move(tl: Timeline, ids: string[], dt: number, toTrack?: string): Timeline {
  const sel = allClips(tl).filter(({ tr, c }) => ids.includes(c.id) && !tr.locked); if (!sel.length) return tl
  const d = Math.max(-Math.min(...sel.map(x => x.c.start)), Math.round(dt * tl.fps) / tl.fps), dest = toTrack && sel.length === 1 ? tl.tracks.find(t => t.id === toTrack && !t.locked && GROUP(t.type) === GROUP(sel[0].tr.type)) : undefined
  const moved = new Set(sel.map(x => x.c.id)); let out = each(tl, tr => ({ ...tr, clips: tr.clips.filter(c => !moved.has(c.id)) }))
  // A group shifts as one block when it can; otherwise each clip settles in the nearest free gap.
  for (const { tr, c } of sel.sort((a, b) => a.c.start - b.c.start)) out = each(out, x => { if (x.id !== (dest ?? tr).id) return x; const s = fit(x.clips, c.start + d, c.duration); return { ...x, clips: sorted([...x.clips, { ...c, start: s }]) } })
  return out
}
/** Move one main-track clip to a new place in the order, closing the gap it leaves. Scene companions and transitions follow. */
export function reorder(tl: Timeline, id: string, center: number): Timeline {
  const f = find(tl, id); if (!f || f.tr.locked) return tl
  const o = sorted(f.tr.clips), rest = o.filter(c => c.id !== id); let i = rest.findIndex(c => { const s = c.start > f.c.start ? c.start - f.c.duration : c.start; return center < s + c.duration / 2 }); if (i < 0) i = rest.length
  const seq = [...rest.slice(0, i), f.c, ...rest.slice(i)], at = new Map<string, number>(); let p = o[0].start
  // Keep intentional gaps attached to the clip that followed them.
  const gap = new Map(o.map((c, k) => [c.id, k ? Math.max(0, c.start - clipEnd(o[k - 1])) : 0])); seq.forEach((c, k) => { if (k) p += gap.get(c.id)!; at.set(c.id, p); p += c.duration })
  return shiftWith(tl, f.tr.id, at)
}
function shiftWith(tl: Timeline, trackId: string, at: Map<string, number>): Timeline {
  const main = tl.tracks.find(t => t.id === trackId)!, delta = new Map(main.clips.map(c => [c.id, (at.get(c.id) ?? c.start) - c.start])), scene = new Map(sorted(main.clips).reverse().filter(c => c.sceneId).map(c => [c.sceneId!, delta.get(c.id)!])) // a scene follows its first shot
  return each(tl, tr => {
    if (tr.id === trackId) return { ...tr, clips: sorted(tr.clips.map(c => ({ ...c, start: c.start + delta.get(c.id)! }))) }
    if (tr.locked) return tr
    if (tr.type === 'transition') { const ns = Math.min(...main.clips.map(c => at.get(c.id) ?? c.start)); return { ...tr, clips: sorted(tr.clips.map(c => { const inc = main.clips.find(m => m.start > c.start - 1e-3 && m.start < clipEnd(c) + 1e-3); return inc ? { ...c, start: c.start + delta.get(inc.id)! } : c }).filter(c => c.start + c.duration / 2 > ns + EPS)) } }
    return { ...tr, clips: sorted(tr.clips.map(c => c.sceneId && scene.has(c.sceneId) ? { ...c, start: Math.max(0, c.start + scene.get(c.sceneId)!) } : c)) }
  })
}
export function remove(tl: Timeline, ids: string[], ripple = false): Timeline {
  return each(tl, tr => {
    const gone = tr.locked ? [] : sorted(tr.clips.filter(c => ids.includes(c.id))); if (!gone.length) return tr
    return { ...tr, clips: tr.clips.filter(c => !gone.includes(c)).map(c => ripple ? { ...c, start: c.start - gone.filter(g => g.start < c.start - EPS).reduce((n, g) => n + g.duration, 0) } : c) }
  })
}
export function closeGaps(tl: Timeline, trackId: string): Timeline { const tr = tl.tracks.find(t => t.id === trackId); if (!tr || tr.locked) return tl; const at = new Map<string, number>(); let p = 0; for (const c of sorted(tr.clips)) { at.set(c.id, p); p += c.duration } return tr.type === 'video' ? shiftWith(tl, trackId, at) : each(tl, x => x.id === trackId ? { ...x, clips: x.clips.map(c => ({ ...c, start: at.get(c.id)! })) } : x) }
export const newTrack = (type: TrackType, n = 0): Track => ({ id: nid(), type, name: NAME[type] + (n ? ` ${n + 1}` : ''), clips: [], locked: false, hidden: false, muted: false, solo: false, volume: 1 })
export function addTrack(tl: Timeline, type: TrackType): { tl: Timeline; id: string } {
  const same = tl.tracks.filter(t => t.type === type), t = newTrack(type, same.length), order: TrackType[] = ['text', 'subtitle', 'image', 'overlay', 'transition', 'video', 'voice', 'sfx', 'music']
  let i = same.length ? (AUDIO_TRACKS.includes(type) ? tl.tracks.lastIndexOf(same[same.length - 1]) + 1 : tl.tracks.indexOf(same[0])) : tl.tracks.findIndex(x => order.indexOf(x.type) > order.indexOf(type)); if (i < 0) i = tl.tracks.length
  return { tl: { ...tl, tracks: [...tl.tracks.slice(0, i), t, ...tl.tracks.slice(i)] }, id: t.id }
}
/** Insert a clip at its start time on a free track of the type, making a track when all are occupied there. */
export function add(tl: Timeline, type: TrackType, clip: Omit<Clip, 'id'> & { id?: string }, trackId?: string): { tl: Timeline; id: string } {
  const c: Clip = { ...clip, id: clip.id ?? nid(), start: q(clip.start, tl.fps) }, free = (t: Track) => !t.locked && t.clips.every(x => clipEnd(x) <= c.start + EPS || x.start >= clipEnd(c) - EPS)
  const want = tl.tracks.find(t => t.id === trackId && !t.locked && GROUP(t.type) === GROUP(type)); let tr = want ?? tl.tracks.find(t => t.type === type && free(t)), base = tl
  if (!tr && type === 'video') tr = tl.tracks.find(t => t.type === 'video' && !t.locked)
  if (!tr) { const n = addTrack(tl, type); base = n.tl; tr = base.tracks.find(t => t.id === n.id)! }
  return { id: c.id, tl: each(base, x => x.id !== tr!.id ? x : { ...x, clips: sorted([...x.clips, { ...c, start: fit(x.clips, c.start, c.duration) }]) }) }
}
export function assetClip(a: Asset, start: number, tl: Timeline): { type: TrackType; clip: Omit<Clip, 'id'> } {
  const base = { assetId: a.id, name: a.name, start }
  if (a.kind === 'audio') { const type: TrackType = a.role === 'music' ? 'music' : a.role === 'voice' || a.words?.length ? 'voice' : a.role === 'sfx' || a.duration < 4 ? 'sfx' : 'music'; return { type, clip: { ...base, duration: a.duration, volume: type === 'music' ? 0.35 : 1, ...(type === 'music' ? { duck: 0.6, fadeIn: 0.5, fadeOut: 1 } : {}) } } }
  const ar = a.width / Math.max(1, a.height), far = Math.abs(Math.log(ar / (tl.width / tl.height))) > 0.7
  return { type: 'video', clip: { ...base, duration: a.kind === 'image' ? 4 : a.duration, fit: far ? 'contain' : 'cover', bgBlur: far, ...(a.kind === 'image' ? { motion: 'zoom-in' as const, motionAmount: 0.1 } : { volume: 1 }) } }
}
export function duplicate(tl: Timeline, ids: string[]): { tl: Timeline; ids: string[] } { const sel = allClips(tl).filter(x => ids.includes(x.c.id)), end = Math.max(0, ...sel.map(x => clipEnd(x.c))), s0 = Math.min(...sel.map(x => x.c.start)); return paste(tl, sel.map(({ tr, c }) => ({ type: tr.type, trackId: tr.id, clip: c })), end, s0) }
export interface Copied { type: TrackType; trackId: string; clip: Clip }
export function paste(tl: Timeline, items: Copied[], at: number, from = Math.min(...items.map(i => i.clip.start))): { tl: Timeline; ids: string[] } { const ids: string[] = []; for (const i of [...items].sort((a, b) => a.clip.start - b.clip.start)) { const r = add(tl, i.type, { ...structuredClone(i.clip), id: nid(), sceneId: undefined, start: at + i.clip.start - from }, tl.tracks.some(t => t.id === i.trackId) ? i.trackId : undefined); tl = r.tl; ids.push(r.id) } return { tl, ids } }
export function setSpeed(tl: Timeline, id: string, sp: number, assets: Assets): Timeline {
  const f = find(tl, id); if (!f || f.tr.locked) return tl; const { c, tr } = f, old = c.speed ?? 1, a = c.assetId ? assets[c.assetId] : undefined; let d = Math.max(MIN, q(c.duration * old / sp, tl.fps)); if (a?.duration) d = Math.min(d, (a.duration - (c.in ?? 0)) / sp)
  const next = sorted(tr.clips).find(x => x.start >= clipEnd(c) - EPS), over = next ? Math.max(0, c.start + d - next.start) : 0
  return each(tl, x => x.id !== tr.id ? x : { ...x, clips: x.clips.map(y => y.id === id ? { ...y, speed: sp, duration: d, volumeKeys: y.volumeKeys?.map(k => ({ ...k, t: k.t * old / sp })) } : over && y.start >= clipEnd(c) - EPS ? { ...y, start: y.start + over } : y) })
}
/** Cuts in the main track that can hold a transition. */
export const cuts = (tl: Timeline) => tl.tracks.filter(t => t.type === 'video').flatMap(t => { const o = sorted(t.clips); return o.slice(1).filter((c, i) => Math.abs(clipEnd(o[i]) - c.start) < 0.05).map(c => c.start) })
export function setTransition(tl: Timeline, at: number, kind: TransitionKind | null, duration = 0.4): Timeline {
  let tr = tl.tracks.find(t => t.type === 'transition'); if (!tr) { const n = addTrack(tl, 'transition'); tl = n.tl; tr = tl.tracks.find(t => t.id === n.id)! } if (tr.locked) return tl
  const near = cuts(tl).filter(c => Math.abs(c - at) > EPS).map(c => Math.abs(c - at)), d = q(Math.min(duration, ...near.map(n => n * 0.9)), tl.fps) || 2 / tl.fps
  return each(tl, x => x.id !== tr!.id ? x : { ...x, clips: sorted([...x.clips.filter(c => at < c.start - EPS || at > clipEnd(c) + EPS), ...(kind ? [{ id: nid(), name: kind, transition: kind, start: at - d / 2, duration: d }] : [])]) })
}
export function snapPoints(tl: Timeline, skip: string[], playhead: number) { return [0, playhead, ...(tl.markers ?? []).map(m => m.t), ...allClips(tl).filter(x => !skip.includes(x.c.id) && x.tr.type !== 'subtitle').flatMap(x => [x.c.start, clipEnd(x.c)])] }
export function snap(ts: number[], points: number[], tol: number): { d: number; at: number } | null { let b: { d: number; at: number } | null = null; for (const t of ts) for (const p of points) if (Math.abs(p - t) <= tol && (!b || Math.abs(p - t) < Math.abs(b.d))) b = { d: p - t, at: p }; return b }
/** Rewrite caption text while keeping timing: word for word when counts match, otherwise spread by length. */
export function retime(words: NonNullable<Clip['words']>, text: string) { const n = text.split(/\s+/).filter(Boolean); if (!n.length) return words; if (n.length === words.length) return words.map((w, i) => ({ ...w, w: n[i] })); const s = words[0].s, e = words[words.length - 1].e, tot = n.reduce((a, x) => a + x.length + 1, 0); let p = s; return n.map(w => { const d = (e - s) * (w.length + 1) / tot, o = { w, s: p, e: p + d }; p += d; return o }) }
