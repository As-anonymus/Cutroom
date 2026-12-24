import { lazy, StrictMode, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, NavLink, Route, Routes, Link, useLocation } from 'react-router-dom'
import { BarChart3, CalendarDays, Clapperboard, Compass, Cpu, FolderOpen, LayoutDashboard, ListVideo, Plug, Send, Settings as Cog, Sparkles, X, RotateCw } from 'lucide-react'
import './fonts'; import './style.css'
import { api, attempt, connect, Job, JOBS, useApp } from './api'
import { Bar, cx, Err, Field, Status } from './ui'
import { Dashboard, Discover, Library } from './pages/create'
import { Studio, ProjectPage } from './pages/studio'
import { Calendar, Publishing, Analytics } from './pages/publish'
import { Models, Integrations, SettingsPage } from './pages/system'
const Editor = lazy(() => import('./editor/Editor')), EditorHome = lazy(() => import('./editor/Editor').then(m => ({ default: m.EditorHome })))
const NAV = [['/', 'Dashboard', LayoutDashboard], ['/discover', 'Discover', Compass], ['/studio', 'AI Studio', Sparkles], ['/editor', 'Video Editor', Clapperboard], ['/library', 'Asset Library', FolderOpen], ['/calendar', 'Content Calendar', CalendarDays], ['/publishing', 'Publishing', Send], ['/analytics', 'Analytics', BarChart3], ['/models', 'AI Models', Cpu], ['/integrations', 'Integrations', Plug], ['/settings', 'Settings', Cog]] as const

function Auth({ setup }: { setup: boolean }) {
  const [f, set] = useState({ email: '', password: '', name: '' }), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  return <main className="grid h-full place-items-center p-5"><form className="w-full max-w-[340px] space-y-4" onSubmit={async e => { e.preventDefault(); setBusy(true); try { await api(setup ? '/setup' : '/login', 'POST', f); location.reload() } catch (x: any) { setErr(x.message); setBusy(false) } }}>
    <img src="/icon.svg" alt="" className="size-10" /><div><h1>{setup ? 'Set up your studio' : 'Sign in to Cutroom'}</h1><p className="mt-1 text-dim">{setup ? 'This account owns the workspace. It stays on this computer.' : 'Use your workspace account.'}</p></div>
    {setup && <Field label="Name"><input className="in" value={f.name} autoComplete="name" onChange={e => set({ ...f, name: e.target.value })} /></Field>}
    <Field label="Email"><input className="in" type="email" required autoComplete="username" value={f.email} onChange={e => set({ ...f, email: e.target.value })} /></Field>
    <Field label="Password" hint={setup ? 'At least 10 characters' : undefined}><input className="in" type="password" required minLength={10} autoComplete={setup ? 'new-password' : 'current-password'} value={f.password} onChange={e => set({ ...f, password: e.target.value })} /></Field>
    <Err>{err}</Err><button className="btn btn-p w-full" disabled={busy}>{setup ? 'Create studio' : 'Sign in'}</button></form></main>
}
function JobTray() {
  const jobs = useApp(s => s.jobs), [open, set] = useState(false), all = Object.values(jobs).sort((a, b) => b.created_at.localeCompare(a.created_at)), act = all.filter(j => ['queued', 'running', 'paused'].includes(j.status)), run = act.find(j => j.status === 'running')
  useEffect(() => { api<Job[]>('/jobs?limit=25').then(js => useApp.setState(s => ({ jobs: { ...Object.fromEntries(js.map(j => [j.id, j])), ...s.jobs } }))).catch(() => { }) }, [])
  const go = (j: Job, a: string) => attempt(() => api(`/jobs/${j.id}/${a}`, 'POST')).then(async () => { const js = await api<Job[]>('/jobs?limit=25'); useApp.setState(s => ({ jobs: { ...s.jobs, ...Object.fromEntries(js.map(x => [x.id, x])) } })) })
  return <div className="relative"><button className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left hover:bg-raise" onClick={() => set(!open)} aria-expanded={open}><ListVideo size={17} className={run ? 'text-time' : 'text-dim'} /><span className="hidden min-w-0 flex-1 lg:block"><span className="block truncate">{run ? run.message || JOBS[run.type] : act.length ? `${act.length} waiting` : 'No active jobs'}</span>{run && <span className="mt-1 block"><Bar v={run.progress} tone="time" /></span>}</span></button>
    {open && <div className="panel absolute bottom-0 left-full z-50 ml-2 max-h-[70vh] w-[min(360px,75vw)] overflow-y-auto border border-line p-2 shadow-2xl"><div className="flex items-center justify-between px-2 py-1"><h2>Jobs</h2><button className="btn btn-g ico" aria-label="Close jobs" onClick={() => set(false)}><X size={15} /></button></div>
      {!all.length && <p className="px-2 pb-3 text-dim">Work you start shows up here and survives restarts.</p>}
      {all.slice(0, 30).map(j => <div key={j.id} className="rounded-lg px-2 py-2 hover:bg-raise"><div className="flex items-center justify-between gap-2">{j.project_id ? <Link to={`/studio/${j.project_id}`} className="font-medium hover:underline">{JOBS[j.type] ?? j.type}</Link> : <span className="font-medium">{JOBS[j.type] ?? j.type}</span>}<Status s={j.status} /></div>
        {j.status === 'running' && <div className="my-1.5"><Bar v={j.progress} tone="time" /></div>}<p className="break-words text-[12px] text-dim">{j.status === 'failed' ? j.error : j.status === 'succeeded' ? '' : j.message}</p>
        <div className="flex gap-1">{['queued', 'running', 'paused'].includes(j.status) && <button className="btn btn-g btn-s -ml-2" onClick={() => go(j, 'cancel')}>Cancel</button>}{['failed', 'cancelled', 'paused'].includes(j.status) && <button className="btn btn-g btn-s -ml-2" onClick={() => go(j, 'retry')}><RotateCw size={12} />{j.status === 'paused' ? 'Try now' : 'Retry'}</button>}</div></div>)}</div>}</div>
}
function Shell() {
  const { toasts, online } = useApp(), loc = useLocation(), full = /^\/editor\/.+/.test(loc.pathname)
  useEffect(connect, [])
  return <div className="flex h-full">
    {!full && <nav className="flex w-[52px] flex-none flex-col bg-panel p-1.5 lg:w-[208px] lg:p-2.5" aria-label="Main"><Link to="/" className="mb-3 flex items-center gap-2.5 px-1.5 py-1.5 text-[15px] font-semibold"><img src="/icon.svg" alt="" className="size-7" /><span className="hidden lg:block">Cutroom</span></Link>
      <div className="flex-1 space-y-0.5 overflow-y-auto">{NAV.map(([to, l, I]) => <NavLink key={to} to={to} end={to === '/'} title={l} className={({ isActive }) => cx('flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] font-medium', isActive ? 'bg-hover text-ink' : 'text-dim hover:bg-raise hover:text-ink')}><I size={17} strokeWidth={1.8} /><span className="hidden lg:block">{l}</span></NavLink>)}</div><JobTray /></nav>}
    <main className="min-w-0 flex-1">{!online && <div className="bg-warn/15 px-4 py-1.5 text-warn">Reconnecting to the studio server</div>}<Suspense fallback={<div className="p-8 text-dim">Opening</div>}><Routes>
      <Route path="/" element={<Dashboard />} /><Route path="/discover" element={<Discover />} /><Route path="/studio" element={<Studio />} /><Route path="/studio/:id" element={<ProjectPage />} /><Route path="/editor" element={<EditorHome />} /><Route path="/editor/:id" element={<Editor />} /><Route path="/library" element={<Library />} /><Route path="/calendar" element={<Calendar />} /><Route path="/publishing" element={<Publishing />} /><Route path="/analytics" element={<Analytics />} /><Route path="/models" element={<Models />} /><Route path="/integrations" element={<Integrations />} /><Route path="/settings" element={<SettingsPage />} /><Route path="*" element={<div className="p-10"><h1>Page not found</h1><Link className="btn mt-4" to="/">Go to dashboard</Link></div>} /></Routes></Suspense></main>
    <div className="pointer-events-none fixed bottom-4 right-4 z-[100] w-[min(360px,calc(100vw-2rem))] space-y-2" aria-live="polite">{toasts.map(t => <div key={t.id} className={cx('rounded-lg border px-3 py-2.5 shadow-xl', t.bad ? 'border-bad/50 bg-[#36201f]' : 'border-line bg-raise')}>{t.text}</div>)}</div></div>
}
function Root() { const user = useApp(s => s.user), [setup, set] = useState(false), [err, setErr] = useState(''); useEffect(() => { api('/me').then(d => { set(d.setup); useApp.setState({ user: d.user }) }).catch(e => setErr(e.message)) }, []); return err ? <div className="p-10"><Err>{err}</Err></div> : user === undefined ? null : user ? <Shell /> : <Auth setup={setup} /> }
createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><Root /></BrowserRouter></StrictMode>)
