# Architecture

    Browser (React) ── /api, /api/ws ── FastAPI ── SQLite or Postgres ── worker
         │                                                                ├─ ml/ (own Python env, one process per task)
         └── shared/compositor.ts ◄──────── same code ──────────►         └─ renderer/ (Node + Skia → FFmpeg)

## Rules that hold the design together
1. **One compositor.** `shared/compositor.ts` draws a frame at time t. The browser preview and the exporter both call it. `shared/audio.ts` does the same for loudness over time. A new effect goes there and nowhere else.
2. **The timeline is one JSON document** (`shared/types.ts`). Times are seconds, positions are fractions of the frame. AI assembly writes it, the editor edits it, the renderer reads it. Track 0 is the top layer.
3. **The queue is the database.** Jobs are claimed with a conditional update, hold a 90 s lease, and return to the queue if the worker dies. `Paused` waits for a time without using an attempt; `Fatal` never retries; anything else backs off.
4. **The pipeline saves after each step** (`projects.steps`), so any interruption resumes at the next unfinished step.
5. **A post is published only when the platform says so.** Upload ids are stored as soon as they exist, so a retry continues an upload and does not create a second post.

## Backend (`backend/app`)
| File | Role |
|---|---|
| `jobs.py` | Queue, leases, retries. Lanes: pipeline 2, gpu 1, render 1, net 3 |
| `ai.py` | Provider adapters, routing, quota holds, output validation |
| `research.py` | Discovery sources, scoring, source text for scripts |
| `content.py` | Script writer, style checks, fact check, storyboard, titles |
| `generate.py`, `synth.py`, `media.py` | Images, voice, music, effects, asset library |
| `stories.py` | 3D stories: story writer, stage planner, scene renderer |
| `assemble.py` | Pipeline, automatic edit, render, quality checks |
| `publish.py`, `automation.py` | OAuth, uploads, metrics, schedules, auto-publish gate |
| `security.py`, `api.py` | Sessions, encryption, rate limits, audit, routes |

## 3D animated stories (`scenes3d`)
A project with `visuals: "3d"` runs the same pipeline with a different writer, planner and visuals step.
- `catalog.json` lists every character, place, action, object, effect and shot. The planner's instructions, the plan reader and the scene editor are all built from it, so a plan can only ask for things that can be drawn.
- Three kinds of story: `original` is invented and gets only a safety review; `known` retells a traditional tale; `fact` lets invented characters explore a real subject, needs a source, and goes through the same fact check and rewrite as other videos.
- The planner writes one short line per scene, and `stories.read_plan` turns it into fields, repairing small slips. As full JSON the same plan took the local model over five minutes; as lines it takes about 30 seconds.
- `play.js` draws a plan. `kit.js` holds the characters and shapes. `ganesha.js` and `lava-tower.js` are two hand-made stories.
- `render.mjs` opens headless Chrome and writes one MP4 per scene. Each pose is a function of time, so scenes render in parallel and one scene can be redone alone.
- Scenes are timed to the recorded words, so new narration means animating again.
- To add something, add its name to `catalog.json` and its drawing to `play.js`. A test fails if a name has no drawing.

## First run (`backend/app/firstrun.py`)
Models are not in the repository. `/api/setup-status` reports missing programs and models, and a `fetch_model` job downloads one from Ollama or Hugging Face. A model counts as present only when all its weight files are.

## Product video (`promo`)
`sound.py` writes the soundtrack and `render.mjs` draws the frames. Both read captures from `samples/promo`, which git ignores, so rendering it again needs those captures.

## AI limits
A provider is tried in route order. A limit puts it on hold until the reset time it reported, or with growing delays when none was given. If every provider is held, the job pauses until the earliest reset. When a provider reports weekly use at or above the reserve (90% by default), it is held until the official reset. After a hold ends, one call goes through as a probe; the hold clears only if that call succeeds and reported use is below the reserve.

## Editor (`web/src/editor`)
`ops.ts` holds pure edits (tested). `store.ts` holds state, undo and autosave with revision checks. `engine.ts` plays audio on the Web Audio clock and draws frames. `Timeline`, `Panels`, `Inspector` and `Editor` are the interface.

## Security
Argon2 passwords, HttpOnly session cookie, a required custom header on writes (CSRF), login rate limit, Fernet-encrypted credentials, upload checks by content, audit log. Fetched web text is passed to models as data. The web fetcher refuses private network addresses and follows robots.txt for article pages.
