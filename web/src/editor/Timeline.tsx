import { memo, PointerEvent as PE, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeftRight, Captions, Eye, EyeOff, Film, Headphones, Image, Layers, Lock, LockOpen, Mic, Music, Sparkle, Trash2, Type, Volume2, VolumeX } from 'lucide-react'
import { AUDIO_TRACKS, Clip, clipEnd, keyed, Timeline as TL, timelineEnd, Track, TrackType } from '@shared/types'
import { cx } from '../ui'
import { attempt } from '../api'
import { add, assetClip, closeGaps, find, GROUP, move, patch, patchTrack, reorder, setTransition, snap, snapPoints, split, trim } from './ops'
import { commit, edit, get, live, loadAssets, seek, set, useEd } from './store'
export const HEAD = 172, H: Record<TrackType, number> = { video: 58, overlay: 42, image: 42, text: 28, subtitle: 28, transition: 24, voice: 44, sfx: 34, music: 40 }, COL: Record<TrackType, string> = { video: '#3f6fb5', overlay: '#5a62b8', image: '#7a5bb0', text: '#a8577f', subtitle: '#b0653f', transition: '#8d7a35', voice: '#2f8a68', sfx: '#2f7f8e', music: '#4d8a3c' }
const ICON: Record<TrackType, any> = { video: Film, overlay: Layers, image: Image, text: Type, subtitle: Captions, transition: ArrowLeftRight, voice: Mic, sfx: Sparkle, music: Music }
export const tc = (t: number, fps: number) => { const f = Math.round(t * fps), s = Math.floor(f / fps), p = (n: number) => String(n).padStart(2, '0'); return `${p(Math.floor(s / 3600))}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}:${p(f % fps)}` }

const Wave = memo(({ peaks, c, w, h }: { peaks: number[]; c: Clip; w: number; h: number }) => {
  const ref = useRef<HTMLCanvasElement>(null), cw = Math.min(6000, Math.max(1, Math.round(w)))
  useEffect(() => {
    const cv = ref.current!, x = cv.getContext('2d')!; cv.width = cw; cv.height = h; x.fillStyle = 'rgba(255,255,255,.5)'; const a = (c.in ?? 0) * 50, n = c.duration * (c.speed ?? 1) * 50, v = c.volume ?? 1
    for (let i = 0; i < cw; i += 2) { const s = Math.floor(a + n * i / cw), e = Math.max(s + 1, Math.floor(a + n * (i + 2) / cw)); let m = 0; for (let k = s; k < e && k < peaks.length; k++) if (peaks[k] > m) m = peaks[k]; const y = Math.min(h, m * h * Math.min(1.4, v)); x.fillRect(i, h - y, 1.3, y) }
  }, [peaks, c.in, c.duration, c.speed, c.volume, cw, h])
  return <canvas ref={ref} className="pointer-events-none absolute inset-x-0 bottom-0" style={{ width: '100%', height: h }} />
})
/** Volume rubber band with draggable points. Alt-click the clip to add one. */
function Band({ c, h, pps }: { c: Clip; h: number; pps: number }) {
  const ks = c.volumeKeys ?? [], y = (v: number) => (1 - Math.min(1, v / 1.5)) * (h - 6) + 3
  const down = (i: number) => (e: PE<SVGCircleElement>) => {
    e.stopPropagation(); if (e.altKey) return edit(tl => patch(tl, [c.id], { volumeKeys: ks.filter((_, k) => k !== i) }))
    const base = get().tl, x0 = e.clientX, y0 = e.clientY, el = e.currentTarget; el.setPointerCapture(e.pointerId); set({ sel: [c.id] })
    el.onpointermove = m => live(patch(base, [c.id], { volumeKeys: ks.map((k, j) => j === i ? { t: Math.min(c.duration, Math.max(0, k.t + (m.clientX - x0) / pps)), v: Math.min(1.5, Math.max(0, k.v - (m.clientY - y0) / (h - 6) * 1.5)) } : k).sort((a, b) => a.t - b.t) })); el.onpointerup = () => { el.onpointermove = el.onpointerup = null; commit(base) }
  }
  if (!ks.length) return null; const s = [...ks].sort((a, b) => a.t - b.t)
  return <svg className="absolute inset-0 size-full overflow-visible"><polyline fill="none" stroke="#ffe08a" strokeWidth="1.3" points={[[0, keyed(ks, 0)], ...s.map(k => [k.t, k.v]), [c.duration, keyed(ks, c.duration)]].map(([t, v]) => `${t * pps},${y(v)}`).join(' ')} />{ks.map((k, i) => <circle key={i} cx={k.t * pps} cy={y(k.v)} r="4" fill="#ffe08a" className="cursor-move" onPointerDown={down(i)} />)}</svg>
}

const ClipView = memo(({ c, tr, pps, on }: { c: Clip; tr: Track; pps: number; on: boolean }) => {
  const a = useEd(s => c.assetId ? s.assets[c.assetId] : undefined), w = Math.max(3, c.duration * pps), h = H[tr.type] - 4, audio = AUDIO_TRACKS.includes(tr.type), thumbs = !audio && a && a.kind !== 'audio', label = c.words ? c.words.map(x => x.w).join(' ') : c.text || c.name || c.transition || c.kind, gone = c.assetId && !a
  const down = (edge?: 'l' | 'r') => (e: PE<HTMLDivElement>) => {
    if (e.button || tr.locked) return; e.stopPropagation(); const s = get()
    const box = e.currentTarget.closest('[data-lane]')!.getBoundingClientRect(), at = (e.clientX - box.left) / pps
    if (s.tool === 'blade' && !edge) return edit(tl => split(tl, [c.id], at))
    if (e.altKey && audio && !edge) return edit(tl => patch(tl, [c.id], { volumeKeys: [...(c.volumeKeys ?? [{ t: 0, v: 1 }]), { t: at - c.start, v: keyed(c.volumeKeys, at - c.start) }].sort((x, y) => x.t - y.t) }))
    const multi = e.shiftKey || e.metaKey || e.ctrlKey; let ids = s.sel.includes(c.id) ? s.sel : multi ? [...s.sel, c.id] : [c.id]; if (multi && s.sel.includes(c.id)) return set({ sel: s.sel.filter(i => i !== c.id) }); set({ sel: ids })
    const base = s.tl, x0 = e.clientX, el = e.currentTarget, pts = snapPoints(base, edge ? [c.id] : ids, s.t); let moved = false; el.setPointerCapture(e.pointerId); const sc = el.closest<HTMLElement>('[data-scroll]')!, sl = sc.scrollLeft
    const mv = (m: globalThis.PointerEvent) => {
      if (!moved && Math.abs(m.clientX - x0) < 3 && m.type !== 'scroll' && !(Math.abs(m.clientY - e.clientY) > 8)) return; moved = true
      const r = sc.getBoundingClientRect(); if (m.clientX > r.right - 30) sc.scrollLeft += 14; else if (m.clientX < r.left + HEAD + 20) sc.scrollLeft -= 14
      let d = (m.clientX - x0 + sc.scrollLeft - sl) / pps, hit = null; const tol = get().snap && !m.altKey ? 7 / pps : 0
      if (edge) { const e0 = edge === 'l' ? c.start : clipEnd(c); hit = tol ? snap([e0 + d], pts, tol) : null; if (hit) d += hit.d; live(trim(base, c.id, edge, e0 + d, get().assets, get().magnet && tr.type === 'video' && !m.shiftKey)) }
      else {
        const row = document.elementsFromPoint(m.clientX, m.clientY).map(x => x.closest<HTMLElement>('[data-lane]')).find(Boolean)?.dataset.lane, same = !row || row === tr.id
        if (get().magnet && tr.type === 'video' && ids.length === 1 && same) live(reorder(base, c.id, c.start + c.duration / 2 + d))
        else { hit = tol ? snap([c.start + d, clipEnd(c) + d], pts, tol) : null; if (hit) d += hit.d; live(move(base, ids, d, same ? undefined : row)) }
      }
      set({ snapAt: hit?.at ?? null })
    }
    el.onpointermove = mv; el.onpointerup = el.onpointercancel = () => { el.onpointermove = el.onpointerup = el.onpointercancel = null; set({ snapAt: null }); if (moved) commit(base); else if (!multi) set({ sel: [c.id] }) }
  }
  return <div role="button" tabIndex={0} aria-label={`${label}, ${c.duration.toFixed(1)} seconds`} aria-pressed={on} data-clip={c.id} className={cx('tl-clip', on && 'sel', (c.muted || gone) && 'opacity-50')} style={{ left: c.start * pps, width: w, background: gone ? '#7a2f2a' : COL[tr.type], cursor: tr.locked ? 'default' : undefined }} onPointerDown={down()} onFocus={e => { if (e.currentTarget.matches(':focus-visible')) set({ sel: [c.id] }) }}
    onDragOver={e => { if (e.dataTransfer.types.includes('cut/transition')) e.preventDefault() }}>
    {thumbs && w > 14 && <div className="pointer-events-none absolute inset-0" style={{ background: `url(/api/thumb/${a.id}) left center / auto 100% repeat-x`, opacity: .78 }} />}
    {a?.peaks && w > 6 && <Wave peaks={a.peaks} c={c} w={w} h={audio ? h - 4 : 16} />}
    {w > 24 && <span className="pointer-events-none absolute left-1.5 right-1 top-0.5 truncate text-[11px] font-medium leading-4 text-white" style={{ textShadow: '0 1px 3px #000' }}>{gone ? 'Missing file' : label}{c.speed && c.speed !== 1 ? ` ${c.speed}x` : ''}</span>}
    {audio && <>{!!c.fadeIn && <i className="pointer-events-none absolute inset-y-0 left-0" style={{ width: c.fadeIn * pps, background: 'linear-gradient(to bottom right,rgba(0,0,0,.55) 50%,transparent 50%)' }} />}{!!c.fadeOut && <i className="pointer-events-none absolute inset-y-0 right-0" style={{ width: c.fadeOut * pps, background: 'linear-gradient(to bottom left,rgba(0,0,0,.55) 50%,transparent 50%)' }} />}<Band c={c} h={h} pps={pps} /></>}
    {!tr.locked && w > 14 && <><div className="tl-h left-0" onPointerDown={down('l')} /><div className="tl-h right-0" onPointerDown={down('r')} /></>}</div>
})

const Head = memo(({ tr }: { tr: Track }) => {
  const I = ICON[tr.type], p = (x: Partial<Track>) => edit(tl => patchTrack(tl, tr.id, x)), au = GROUP(tr.type) === 'audio' || tr.type === 'video' || tr.type === 'overlay', [ren, setRen] = useState(false), n = useEd(s => s.tl.tracks.filter(t => t.type === tr.type).length)
  const B = ({ on, l, i: Ic, f }: any) => <button title={l} aria-label={`${l} ${tr.name}`} aria-pressed={on} onClick={f} className={cx('grid size-5 place-items-center rounded hover:bg-hover', on ? 'text-accent' : 'text-faint')}><Ic size={12} /></button>
  return <div className="group sticky left-0 z-20 flex flex-none items-center gap-1 border-r border-line bg-panel pl-2 pr-1" style={{ width: HEAD, boxShadow: `inset 3px 0 0 ${COL[tr.type]}` }}><I size={13} className="flex-none text-dim" />
    {ren ? <input autoFocus aria-label="Track name" className="min-w-0 flex-1 bg-black/40 text-[12px] outline-none" defaultValue={tr.name} onBlur={e => { setRen(false); if (e.target.value.trim()) p({ name: e.target.value.trim() }) }} onKeyDown={e => { e.stopPropagation(); if (e.key === 'Enter') e.currentTarget.blur() }} /> : <span className="min-w-0 flex-1 truncate text-[12px]" title={`${tr.name}. Double-click to rename`} onDoubleClick={() => setRen(true)}>{tr.name}</span>}
    {n > 1 && !tr.clips.length && <B l="Delete empty track" i={Trash2} f={() => edit(tl => ({ ...tl, tracks: tl.tracks.filter(t => t.id !== tr.id) }))} />}
    <B l={tr.locked ? 'Unlock' : 'Lock'} on={tr.locked} i={tr.locked ? Lock : LockOpen} f={() => p({ locked: !tr.locked })} />{GROUP(tr.type) !== 'audio' && <B l={tr.hidden ? 'Show' : 'Hide'} on={tr.hidden} i={tr.hidden ? EyeOff : Eye} f={() => p({ hidden: !tr.hidden })} />}{au && <B l={tr.muted ? 'Unmute' : 'Mute'} on={tr.muted} i={tr.muted ? VolumeX : Volume2} f={() => p({ muted: !tr.muted })} />}{GROUP(tr.type) === 'audio' && <B l="Solo" on={tr.solo} i={Headphones} f={() => p({ solo: !tr.solo })} />}</div>
})
const Lane = memo(({ tr, pps, width, sel }: { tr: Track; pps: number; width: number; sel: string[] }) => <div className="flex border-b border-line/50" style={{ height: H[tr.type] }}><Head tr={tr} /><div data-lane={tr.id} className={cx('relative', tr.locked && 'bg-[repeating-linear-gradient(135deg,transparent_0_6px,rgba(255,255,255,.035)_6px_12px)]')} style={{ width, opacity: tr.hidden || tr.muted ? .45 : 1 }}
  onContextMenu={e => { if (tr.clips.length > 1 && !tr.locked) { e.preventDefault(); edit(tl => closeGaps(tl, tr.id)) } }}>{tr.clips.map(c => <ClipView key={c.id} c={c} tr={tr} pps={pps} on={sel.includes(c.id)} />)}</div></div>)

function Ruler({ width, view, left }: { width: number; view: number; left: number }) {
  const ref = useRef<HTMLCanvasElement>(null), { pps, tl } = useEd(), vw = Math.max(1, view - HEAD)
  useLayoutEffect(() => {
    const c = ref.current!, d = devicePixelRatio, x = c.getContext('2d')!; c.width = vw * d; c.height = 26 * d; x.scale(d, d); x.font = '10px Inter'; x.fillStyle = '#8b8b96'; x.strokeStyle = '#4a4a53'
    const st = [1 / tl.fps, 5 / tl.fps, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300].find(s => s * pps >= 68) ?? 600, sub = st / 5
    for (let i = Math.floor(left / pps / sub); i * sub * pps < left + vw; i++) { const X = i * sub * pps - left, big = i % 5 === 0; x.beginPath(); x.moveTo(X + .5, 26); x.lineTo(X + .5, big ? 14 : 21); x.stroke(); if (big) x.fillText(st < 1 ? tc(i * sub, tl.fps).slice(3) : tc(i * sub, tl.fps).slice(3, 8), X + 4, 12) }
  }, [pps, vw, left, tl.fps])
  const go = (e: PE<HTMLDivElement>) => { const b = e.currentTarget.getBoundingClientRect(); seek((e.clientX - b.left) / pps) }
  return <div className="sticky top-0 z-30 flex h-[26px] bg-panel"><div className="sticky left-0 z-10 flex flex-none items-center border-r border-line bg-panel px-2 text-[11px] text-faint" style={{ width: HEAD }}>{tl.tracks.length} tracks</div>
    <div className="relative cursor-col-resize" style={{ width }} onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); go(e) }} onPointerMove={e => e.buttons && go(e)}><canvas ref={ref} className="sticky" style={{ left: HEAD, width: vw, height: 26 }} />{(tl.markers ?? []).map(m => <button key={m.id} title={`${m.label || 'Marker'}. Alt-click to delete`} aria-label={`Marker ${m.label ?? ''}`} onPointerDown={e => { e.stopPropagation(); e.altKey ? edit(t => ({ ...t, markers: t.markers!.filter(x => x.id !== m.id) })) : seek(m.t) }} className="absolute top-0 h-2.5 w-2 -translate-x-1 bg-accent" style={{ left: m.t * pps, clipPath: 'polygon(0 0,100% 0,100% 60%,50% 100%,0 60%)' }} />)}</div></div>
}
function Playhead() {
  const ref = useRef<HTMLDivElement>(null), at = useEd(s => s.snapAt), pps = useEd(s => s.pps)
  useEffect(() => {
    const put = () => { const { t, pps, playing } = get(), el = ref.current; if (!el) return; const X = HEAD + t * pps; el.style.transform = `translateX(${X}px)`; const sc = el.closest<HTMLElement>('[data-scroll]'); if (playing && sc && (X > sc.scrollLeft + sc.clientWidth - 40 || X < sc.scrollLeft + HEAD)) sc.scrollLeft = X - HEAD - 60 }
    put(); return useEd.subscribe((s, p) => { if (s.t !== p.t || s.pps !== p.pps) put() })
  }, [])
  return <><div ref={ref} className="pointer-events-none absolute bottom-0 left-0 top-0 z-[25] w-px bg-white"><i className="sticky top-[14px] -ml-[5px] block h-3 w-[11px] bg-white" style={{ clipPath: 'polygon(0 0,100% 0,100% 50%,50% 100%,0 50%)' }} /></div>{at != null && <div className="pointer-events-none absolute bottom-0 top-0 z-[24] w-px bg-[#ffd23f]" style={{ left: HEAD + at * pps }} />}</>
}
export function TimelineView() {
  const tl = useEd(s => s.tl), pps = useEd(s => s.pps), sel = useEd(s => s.sel), tool = useEd(s => s.tool), ref = useRef<HTMLDivElement>(null), [v, setV] = useState({ w: 800, l: 0 }), [box, setBox] = useState<any>(null), width = Math.max(v.w - HEAD, (timelineEnd(tl) + 8) * pps)
  useEffect(() => {
    const el = ref.current!, ro = new ResizeObserver(() => setV(x => ({ ...x, w: el.clientWidth }))); ro.observe(el)
    const wh = (e: WheelEvent) => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); const { pps } = get(), r = el.getBoundingClientRect(), x = Math.max(0, e.clientX - r.left - HEAD), t = (x + el.scrollLeft) / pps, n = Math.min(900, Math.max(2, pps * Math.exp(-e.deltaY * .006))); set({ pps: n }); requestAnimationFrame(() => { el.scrollLeft = t * n - x }) }
    el.addEventListener('wheel', wh, { passive: false }); return () => { ro.disconnect(); el.removeEventListener('wheel', wh) }
  }, [])
  const drop = (e: React.DragEvent) => {
    const id = e.dataTransfer.getData('cut/asset'), tk = e.dataTransfer.getData('cut/transition'), r = ref.current!.getBoundingClientRect(), t = Math.max(0, (e.clientX - r.left - HEAD + ref.current!.scrollLeft) / pps); if (!id && !tk) return; e.preventDefault()
    if (tk) { const c = [...new Set(get().tl.tracks.filter(x => x.type === 'video').flatMap(x => x.clips.map(c => c.start)))].filter(Boolean).sort((a, b) => Math.abs(a - t) - Math.abs(b - t))[0]; if (c != null) edit(tl => setTransition(tl, c, tk as any)); return }
    const lane = (e.target as HTMLElement).closest<HTMLElement>('[data-lane]')?.dataset.lane
    attempt(async () => { await loadAssets([id]); const a = get().assets[id], { type, clip } = assetClip(a, t, get().tl), tr = get().tl.tracks.find(x => x.id === lane), ok = tr && GROUP(tr.type) === GROUP(type), h = get().snap ? snap([t, t + clip.duration], snapPoints(get().tl, [], get().t), 9 / pps) : null; let nid = ''; edit(tl => { const r = add(tl, ok ? tr!.type : type, { ...clip, start: Math.max(0, t + (h?.d ?? 0)) }, ok ? lane : undefined); nid = r.id; return r.tl }); set({ sel: [nid] }) })
  }
  const down = (e: PE<HTMLDivElement>) => {
    const lane = (e.target as HTMLElement).closest('[data-lane]'); if (!lane || e.button) return; const el = ref.current!, r = el.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY; let drag = false; el.setPointerCapture(e.pointerId)
    el.onpointermove = m => { if (!drag && Math.hypot(m.clientX - x0, m.clientY - y0) < 5) return; drag = true; const b = { l: Math.min(x0, m.clientX), t: Math.min(y0, m.clientY), r: Math.max(x0, m.clientX), b: Math.max(y0, m.clientY) }; setBox({ left: b.l - r.left + el.scrollLeft, top: b.t - r.top + el.scrollTop, width: b.r - b.l, height: b.b - b.t }); set({ sel: [...el.querySelectorAll<HTMLElement>('[data-clip]')].filter(c => { const q = c.getBoundingClientRect(); return q.right > b.l && q.left < b.r && q.bottom > b.t && q.top < b.b }).map(c => c.dataset.clip!).filter(i => !find(get().tl, i)?.tr.locked) }) }
    el.onpointerup = el.onpointercancel = () => { el.onpointermove = el.onpointerup = el.onpointercancel = null; setBox(null); if (!drag) { set({ sel: [] }); seek((x0 - r.left - HEAD + el.scrollLeft) / pps) } }
  }
  return <div ref={ref} data-scroll className="relative min-h-0 min-w-0 flex-1 overflow-auto bg-[#161618]" style={{ cursor: tool === 'blade' ? 'crosshair' : undefined }} onScroll={e => { const l = e.currentTarget.scrollLeft; setV(x => ({ ...x, l })) }} onDragOver={e => { if ([...e.dataTransfer.types].some(t => t.startsWith('cut/'))) e.preventDefault() }} onDrop={drop} onPointerDown={down}>
    <div className="relative min-h-full" style={{ width: width + HEAD }}><Ruler width={width} view={v.w} left={v.l} />{tl.tracks.map(tr => <Lane key={tr.id} tr={tr} pps={pps} width={width} sel={sel} />)}<Playhead />{box && <div className="pointer-events-none absolute z-40 border border-white/60 bg-white/10" style={box} />}</div></div>
}
