import { create } from 'zustand'
import { Clip, Timeline, timelineEnd } from '@shared/types'
import { api, toast } from '../api'
import { Asset, Assets, Copied, allClips, q } from './ops'
interface Ed {
  id: string; title: string; tl: Timeline; rev: number; sel: string[]; t: number; playing: boolean; rate: number; loop: boolean; pps: number; assets: Assets
  past: Timeline[]; future: Timeline[]; save: 'saved' | 'dirty' | 'saving' | 'error' | 'conflict'; saveError: string; tool: 'select' | 'blade'; snap: boolean; magnet: boolean; safe: boolean; quality: number; clip: Copied[]; snapAt: number | null
}
const EMPTY: Timeline = { version: 1, width: 1080, height: 1920, fps: 30, tracks: [] }
export const useEd = create<Ed>(() => ({ id: '', title: '', tl: EMPTY, rev: 0, sel: [], t: 0, playing: false, rate: 1, loop: false, pps: 60, assets: {}, past: [], future: [], save: 'saved', saveError: '', tool: 'select', snap: true, magnet: true, safe: false, quality: .5, clip: [], snapAt: null }))
export const get = useEd.getState, set = useEd.setState
let key = '', keyAt = 0, timer: any, version = 0
function dirty() { version++; set({ save: get().save === 'conflict' ? 'conflict' : 'dirty' }); clearTimeout(timer); timer = setTimeout(() => flush(), 800) }
/** Apply an edit. Edits sharing a key within a second collapse into one undo step (sliders, typing). */
export function edit(f: (tl: Timeline) => Timeline, k = '') {
  const { tl, past } = get(), n = f(tl); if (n === tl) return
  const same = k && k === key && Date.now() - keyAt < 1000; key = k; keyAt = Date.now()
  set({ tl: n, past: same ? past : [...past.slice(-199), tl], future: [] }); dirty()
}
/** Live updates during a drag: call live() repeatedly, then commit() once. */
export const live = (tl: Timeline) => set({ tl })
export function commit(base: Timeline) { const { tl, past } = get(); key = ''; if (tl !== base) { set({ past: [...past.slice(-199), base], future: [] }); dirty() } }
const keep = (tl: Timeline, sel: string[]) => { const s = new Set(allClips(tl).map(x => x.c.id)); return sel.filter(i => s.has(i)) }
export function undo() { const { past, tl, future, sel } = get(), p = past.at(-1); if (p) { key = ''; set({ tl: p, past: past.slice(0, -1), future: [tl, ...future], sel: keep(p, sel) }); dirty() } }
export function redo() { const { past, tl, future, sel } = get(), n = future[0]; if (n) { key = ''; set({ tl: n, past: [...past, tl], future: future.slice(1), sel: keep(n, sel) }); dirty() } }
let inflight: Promise<boolean> | null = null
export async function flush(): Promise<boolean> {
  clearTimeout(timer); if (inflight) { await inflight; return get().save === 'dirty' ? flush() : get().save === 'saved' }
  const { id, tl, rev, save } = get(); if (save === 'saved') return true; if (save === 'conflict' || !id) return false
  const v = version; set({ save: 'saving' })
  inflight = api(`/projects/${id}/timeline`, 'PUT', { rev, timeline: tl }).then(r => { if (get().id !== id) return true; set({ rev: r.rev, save: v === version ? 'saved' : 'dirty', saveError: '' }); if (v !== version) timer = setTimeout(flush, 500); return true }, e => { set({ save: e.status === 409 ? 'conflict' : 'error', saveError: e.message }); if (e.status !== 409 && e.status !== 400) timer = setTimeout(() => { set({ save: 'dirty' }); flush() }, 5000); return false })
  const ok = await inflight; inflight = null; return ok
}
export async function loadAssets(ids: string[]) { const need = [...new Set(ids)].filter(i => i && !get().assets[i]); if (!need.length) return; const got = await api<Asset[]>('/assets/lookup', 'POST', { ids: need }); set(s => ({ assets: { ...s.assets, ...Object.fromEntries(got.map(a => [a.id, a])) } })) }
export async function open(id: string) {
  clearTimeout(timer); const p = await api(`/projects/${id}`); if (!p.timeline) throw new Error('This project has no edit yet. It appears here once the video has been assembled.')
  const ids = p.timeline.tracks.flatMap((t: any) => t.clips.map((c: Clip) => c.assetId)); set({ assets: {} }); await loadAssets(ids); version++
  const dur = timelineEnd(p.timeline) || 20
  set({ id, title: p.title, tl: p.timeline, rev: p.timeline_rev, sel: [], t: 0, playing: false, past: [], future: [], save: 'saved', saveError: '', pps: Math.max(8, Math.min(160, (innerWidth - 220) / (dur * 1.08))) }); return p
}
export async function overwrite() { const p = await api(`/projects/${get().id}`); set({ rev: p.timeline_rev, save: 'dirty' }); if (await flush()) toast('Your version was kept') }
export const seek = (t: number) => { const { tl } = get(); set({ t: Math.min(q(t, tl.fps), Math.max(0, timelineEnd(tl))) }) }
