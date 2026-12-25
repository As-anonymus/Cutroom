// node promo/render.mjs out.mp4 [WxH] [--stills t,t,t]   Draws the promo frame by frame in headless Chrome, then adds promo/sound.py's track.
import http from 'node:http'; import { readFileSync, writeFileSync, mkdtempSync, rmSync, existsSync, readdirSync } from 'node:fs'; import { spawn, execFileSync } from 'node:child_process'; import { tmpdir } from 'node:os'; import path from 'node:path'
const root = path.resolve(import.meta.dirname, '..'), out = path.resolve(process.argv[2]), [w, h] = (process.argv[3] ?? '1920x1080').split('x').map(Number), si = process.argv.indexOf('--stills'), stills = si > 0 ? process.argv[si + 1].split(',').map(Number) : null
const FPS = 60, END = 23.75 * 1.875, N = 3, total = Math.round(END * FPS), tmp = mkdtempSync(path.join(tmpdir(), 'promo-')), chrome = process.env.CUTROOM_CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const parts = stills ? [{ i: 0, ts: stills }] : [...Array(N)].map((_, i) => ({ i, from: Math.floor(total * i / N), to: Math.floor(total * (i + 1) / N) })), enc = [], kids = []; let left = parts.length, drawn = 0
const type = { '.js': 'text/javascript', '.html': 'text/html', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.woff2': 'font/woff2' }, seg = i => path.join(tmp, i + '.mp4')
const quit = (code, m) => { if (m) console.error(m); kids.forEach(k => k.kill()); setTimeout(() => { rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); process.exit(code) }, 500) }
const srv = http.createServer(async (q, s) => {
  const u = new URL(q.url, 'http://x'), i = +u.searchParams.get('i')
  if (q.method === 'POST') {
    const c = []; for await (const x of q) c.push(x); const b = Buffer.concat(c)
    if (u.pathname === '/fail') { s.end(); return quit(1, b.toString()) }
    if (u.pathname === '/frame') { if (stills) writeFileSync(`${out}-${String(drawn).padStart(2, '0')}.jpg`, b); else if (!enc[i].stdin.write(b)) await new Promise(r => enc[i].stdin.once('drain', r)); if (++drawn % 200 === 0) console.log(`${drawn}/${total}`) }
    if (u.pathname === '/done') { if (enc[i]) { enc[i].stdin.end(); await new Promise(r => enc[i].on('close', r)) } if (!--left) { if (!stills) finish(); quit(0) } }
    return s.end()
  }
  if (u.pathname === '/part') return s.end(JSON.stringify({ w, h, fps: FPS, edits: readdirSync(path.join(root, 'samples/promo/editor')).length, ...parts[i] }))
  const f = path.join(root, decodeURIComponent(u.pathname)); if (!f.startsWith(root)) { s.writeHead(403); return s.end() }
  try { const d = readFileSync(f); s.writeHead(200, { 'content-type': type[path.extname(f)] ?? 'application/octet-stream', 'cache-control': 'max-age=999' }); s.end(d) } catch { s.writeHead(404); s.end() }
})
function finish() {
  writeFileSync(path.join(tmp, 'l.txt'), parts.map(p => `file '${seg(p.i)}'`).join('\n')); const wav = path.join(root, 'samples/promo/sound.wav')
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', path.join(tmp, 'l.txt'), ...(existsSync(wav) ? ['-i', wav, '-c:a', 'aac', '-b:a', '256k', '-shortest'] : []), '-c:v', 'copy', '-movflags', '+faststart', out], { stdio: 'inherit' }); console.log('wrote', out)
}
srv.listen(0, '127.0.0.1', () => { for (const p of parts) {
  if (!stills) enc[p.i] = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(FPS), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', seg(p.i)], { stdio: ['pipe', 'ignore', 'inherit'] })
  kids.push(spawn(chrome, ['--headless=new', '--use-angle=metal', '--no-first-run', '--mute-audio', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', `--user-data-dir=${path.join(tmp, 'c' + p.i)}`, `http://127.0.0.1:${srv.address().port}/promo/page.html?i=${p.i}`], { stdio: 'ignore' }))
} })
