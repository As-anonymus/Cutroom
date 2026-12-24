# Development log

## 2026-12-25
- Chose Vite + React over Next.js: a local single-page studio needs no server rendering, and FastAPI can serve the build.
- Chose a database-backed queue over Redis: jobs, retries and quota holds must survive restarts, and it removes a service. Postgres works through DATABASE_URL.
- Rejected Remotion (company licence, headless Chromium) for one shared Canvas compositor used by the browser preview and a Node/Skia renderer piping to FFmpeg.
- Wikimedia returned 403 after a burst of about 50 requests; client is now limited to 4 requests a second.
- GDELT returned 429 on first use, so it is not a dependency.
- ACE-Step endpoints corrected from its published API document (`/release_task`, `/query_result`, `/v1/audio`).
