# Project status

Updated: 2026-12-25. Phase: UI build in progress. Nothing below is "done" unless listed under Verified.

## Verified by running
- Live topic sources: Google Trends RSS, Hacker News, Wikipedia pageviews, RSS feeds.
- Kokoro voice with word timings (`ml/tts.py`, needs torch 2.9.x; torch 2.13+ breaks curated_transformers).
- Alembic initial migration on SQLite.

## Written, not yet run
- Backend: `backend/app/*` (ai, jobs, research, content, generate, assemble, publish, automation, api, worker).
- `shared/compositor.ts`, `shared/audio.ts`, `renderer/render.ts`.
- Web: `src/{main,ui,api,fonts}.tsx`, `pages/create.tsx`.

## Exact next steps
1. Write `web/src/pages/studio.tsx` (exports Studio, ProjectPage), `pages/publish.tsx` (Calendar, Publishing, Analytics), `pages/system.tsx` (Models, Integrations, SettingsPage), `web/src/editor/Editor.tsx` (default Editor, named EditorHome), then `npm run typecheck -w web`.
2. Smoke test renderer with a tiny timeline, then the full pipeline with the local model.
3. Backend tests in `backend/tests`, scripts/setup.sh, scripts/start.sh, docker-compose, docs.

## Downloads in progress at last update
- `ollama pull qwen3.5:9b` (7.6 GB), `Runpod/FLUX.2-klein-4B-mflux-4bit` (first run of `ml/image_gen.py`).
- `rembg` still has to be installed in `ml/.venv` for `ml/matte.py`.

## Constraints from the owner
- Must be free of cost. `allow_paid` defaults to false and is enforced in `ai.route` and `generate.paid_gate`.
- Claude: only through the person's own `claude auth login`. The CLI is not installed or signed in on this Mac yet. Never reuse a parent session's credentials.
- Editor look: Premiere (coloured tracks, meters) and CapCut (tabbed media panel, player, details).
