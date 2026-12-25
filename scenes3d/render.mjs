// node render.mjs job.json : {story, plan?, w, h, fps, scenes:[{dur, words, out, times?:[[n, seconds]]}], workers?}
// Draws a 3D story in headless Chrome, one MP4 per scene. With times, writes JPEG stills into out instead. Reports JSON lines like the other workers.
import http from 'node:http'; import { readFileSync, writeFileSync, mkdtempSync, rmSync, mkdirSync, existsSync } from 'node:fs'; import { spawn } from 'node:child_process'; import { tmpdir } from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'
const job = JSON.parse(readFileSync(process.argv[2])), here = import.meta.dirname, say = o => process.stdout.write(JSON.stringify(o) + '\n'), tmp = mkdtempSync(path.join(tmpdir(), 'cutroom-3d-')), three = path.resolve(path.dirname(fileURLToPath(import.meta.resolve('three'))), '..'), M = '/Applications/'
const CHROME = [process.env.CUTROOM_CHROME, M + 'Google Chrome.app/Contents/MacOS/Google Chrome', M + 'Chromium.app/Contents/MacOS/Chromium', M + 'Microsoft Edge.app/Contents/MacOS/Microsoft Edge', M + 'Brave Browser.app/Contents/MacOS/Brave Browser', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(x => x && existsSync(x))
const kids = [], enc = [], type = { '.js': 'text/javascript', '.html': 'text/html', '.json': 'application/json' }, total = job.scenes.reduce((a, s) => a + (s.times?.length ?? Math.round(s.dur * job.fps)), 0); let next = 0, left = job.scenes.length, drawn = 0, ending = false
const quit = (code, error) => { if (ending) return; ending = true; if (error) say({ event: 'error', message: error }); kids.forEach(p => p.kill()); enc.forEach(p => p?.kill()); setTimeout(() => { try { rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }) } catch { } process.exit(code) }, 400) }
process.on('SIGTERM', () => quit(1)); process.on('SIGINT', () => quit(1))
const boss = +(process.env.CUTROOM_PARENT || 0); if (boss) setInterval(() => { try { process.kill(boss, 0) } catch { quit(1) } }, 1000).unref()
let last = Date.now(); setInterval(() => { if (Date.now() - last > 60000) quit(1, 'The 3D renderer stopped responding') }, 5000).unref()
const srv = http.createServer(async (q, s) => {
  const u = new URL(q.url, 'http://x'), i = +u.searchParams.get('scene'); last = Date.now()
  if (u.pathname === '/job') return s.end(JSON.stringify(job))
  if (q.method === 'POST') {
    const c = []; for await (const x of q) c.push(x); const b = Buffer.concat(c), S = job.scenes[i]
    if (u.pathname === '/next') { const n = next < job.scenes.length ? next++ : null; if (n !== null) { if (job.scenes[n].times) mkdirSync(job.scenes[n].out, { recursive: true }); else enc[n] = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(job.fps), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', 'fast', '-crf', '15', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', job.scenes[n].out], { stdio: ['pipe', 'ignore', 'inherit'] }) } return s.end(JSON.stringify(n)) }
    if (u.pathname === '/fail') { s.end(); return quit(1, b.toString().slice(0, 600)) }
    if (u.pathname === '/frame') { if (S.times) writeFileSync(path.join(S.out, `${u.searchParams.get('n').padStart(3, '0')}.jpg`), b); else if (!enc[i].stdin.write(b)) await new Promise(r => enc[i].stdin.once('drain', r)); if (++drawn % 15 === 0) say({ event: 'progress', value: drawn / total, message: `Animating, ${Math.round(drawn / total * 100)}%` }) }
    if (u.pathname === '/done') { if (enc[i]) { enc[i].stdin.end(); const code = await new Promise(r => enc[i].on('close', r)); if (code) return quit(1, 'FFmpeg could not write a scene') } say({ event: 'item', index: i, out: S.out }); if (!--left) quit(0) }
    return s.end()
  }
  const base = u.pathname.startsWith('/three/') ? three : here, f = path.join(base, u.pathname.replace('/three/', '/')); if (!f.startsWith(base)) { s.writeHead(403); return s.end() }
  try { const d = readFileSync(f); s.writeHead(200, { 'content-type': type[path.extname(f)] ?? 'application/octet-stream' }); s.end(d) } catch { s.writeHead(404); s.end() }
})
if (!CHROME) quit(1, '3D stories need Google Chrome, Chromium or Edge. Install one, or set CUTROOM_CHROME to its path')
else srv.listen(0, '127.0.0.1', () => { for (let i = 0; i < Math.min(job.workers ?? 3, job.scenes.length); i++) { const c = spawn(CHROME, ['--headless=new', ...(process.platform === 'darwin' ? ['--use-angle=metal'] : []), '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--mute-audio', '--disable-background-networking', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', `--user-data-dir=${path.join(tmp, 'p' + i)}`, `--window-size=${job.w},${job.h}`, `http://127.0.0.1:${srv.address().port}/page.html`], { stdio: 'ignore' }); c.on('error', e => quit(1, String(e))); kids.push(c) } })
