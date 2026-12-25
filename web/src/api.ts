import { useCallback, useEffect, useRef, useState } from 'react'
import { create } from 'zustand'
export class ApiError extends Error { constructor(m: string, public status: number) { super(m) } }
export async function api<T = any>(path: string, method = 'GET', body?: any): Promise<T> {
  let r: Response
  try { r = await fetch('/api' + path, { method, headers: { 'x-cutroom': '1', ...(body && !(body instanceof FormData) ? { 'content-type': 'application/json' } : {}) }, body: body instanceof FormData ? body : body && JSON.stringify(body) }) }
  catch { throw new ApiError('Cannot reach the studio server. Check that it is running.', 0) }
  if (!r.ok) { const d = await r.json().catch(() => ({})); const m = Array.isArray(d.detail) ? d.detail.map((x: any) => `${x.loc?.at(-1)}: ${x.msg}`).join('. ') : d.detail; if (r.status === 401 && path !== '/login') useApp.setState({ user: null }); throw new ApiError(m || `Request failed (${r.status})`, r.status) }
  return r.json()
}
export interface Job { id: string; type: string; status: string; progress: number; message: string; error: string; project_id?: string; result?: any; created_at: string; run_after: string; attempts: number; max_attempts: number }
interface App { user: any; jobs: Record<string, Job>; toasts: { id: number; text: string; bad?: boolean }[]; online: boolean }
export const useApp = create<App>(() => ({ user: undefined, jobs: {}, toasts: [], online: true }))
export function toast(text: string, bad = false) { const id = Date.now() + Math.random(); useApp.setState(s => ({ toasts: [...s.toasts.slice(-3), { id, text, bad }] })); setTimeout(() => useApp.setState(s => ({ toasts: s.toasts.filter(t => t.id !== id) })), bad ? 8000 : 4000) }
export const attempt = async <T,>(f: () => Promise<T>, done?: string): Promise<T | undefined> => { try { const r = await f(); if (done) toast(done); return r } catch (e: any) { toast(e.message, true) } }
type L = (j: Job) => void; const subs = new Set<L>()
export function onJob(f: L) { subs.add(f); return () => { subs.delete(f) } }
export function connect() {
  let sock: WebSocket, dead = false, wait = 1000
  const go = () => {
    sock = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`)
    sock.onopen = () => { wait = 1000; useApp.setState({ online: true }) }
    sock.onmessage = e => { const js: Job[] = JSON.parse(e.data).jobs; useApp.setState(s => ({ jobs: { ...s.jobs, ...Object.fromEntries(js.map(j => [j.id, j])) } })); js.forEach(j => subs.forEach(f => f(j))) }
    sock.onclose = () => { if (!dead) { useApp.setState({ online: false }); setTimeout(go, wait); wait = Math.min(15000, wait * 2) } }
  }
  go(); return () => { dead = true; sock.close() }
}
/** Resolves when a job finishes; rejects with its error. */
export function waitJob(id: string, on?: (j: Job) => void): Promise<any> {
  return new Promise((res, rej) => { const see = (j: Job) => { if (j.id !== id) return; on?.(j); if (j.status === 'succeeded') { off(); res(j.result) } else if (j.status === 'failed' || j.status === 'cancelled') { off(); rej(new Error(j.error || 'Cancelled')) } }; const off = onJob(see); const j = useApp.getState().jobs[id]; if (j) see(j) })
}
export function useGet<T = any>(path: string | null, refreshOn?: (j: Job) => boolean) {
  const [data, setData] = useState<T>(), [error, setError] = useState(''), ref = useRef(refreshOn); ref.current = refreshOn
  const cur = useRef(path); cur.current = path
  const reload = useCallback(async () => { if (!path) return; try { const d = await api<T>(path); if (cur.current === path) { setData(d); setError('') } } catch (e: any) { if (cur.current === path) setError(e.message) } }, [path])
  useEffect(() => { reload() }, [reload])
  useEffect(() => onJob(j => { if (ref.current?.(j)) reload() }), [reload])
  return { data, error, reload, setData }
}
export const done = (j: Job) => ['succeeded', 'failed', 'cancelled', 'paused'].includes(j.status)
export const ago = (d?: string | null) => { if (!d) return 'never'; const s = (Date.now() - +new Date(d)) / 1000; return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : `${Math.floor(s / 86400)} d ago` }
export const when = (d?: string | null) => d ? new Date(d).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : ''
export const secs = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
export const JOBS: Record<string, string> = { pipeline: 'Making video', research: 'Topic scan', fetch_model: 'Model download', render: 'Export', gen_images: 'Images', gen_video: 'AI video', gen_voice: 'Voiceover', gen_music: 'Music', gen_sfx: 'Sound effect', transcribe: 'Transcription', matte: 'Background removal', enhance: 'Voice cleanup', publish: 'Publishing', metrics: 'Analytics refresh', automation: 'Automation', thumbnail: 'Cover image', scene_image: 'Scene reshoot' }
