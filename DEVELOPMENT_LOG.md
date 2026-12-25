# Development log

## 2026-12-25
- Chose Vite + React over Next.js: a local single-page studio needs no server rendering, and FastAPI can serve the build.
- Chose a database-backed queue over Redis: jobs, retries and quota holds must survive restarts, and it removes a service. Postgres works through DATABASE_URL.
- Rejected Remotion (company licence, headless Chromium) for one shared Canvas compositor used by the browser preview and a Node/Skia renderer piping to FFmpeg.
- Wikimedia returned 403 after a burst of about 50 requests; client is now limited to 4 requests a second.
- GDELT returned 429 on first use, so it is not a dependency.
- ACE-Step endpoints corrected from its published API document (`/release_task`, `/query_result`, `/v1/audio`).
- Wikimedia refused requests again and cited its policy. The client now stays under 10 requests a minute (200 with an optional contact set by the owner), and stops for an hour, or the time asked, after a refusal. The scan uses 2 requests where it used about 25.
- First full run exposed four faults, all fixed: a power pylon in an 1859 story (storyboards now carry a setting that leads every image prompt); the fact checker calling unsupported claims supported (quotes are now checked in code); helper processes outliving a killed worker; and finished images being lost if a later one failed.
- Image generation settles at about 67 s per 576x1024 image on the M3 with 16 GB. The first few were faster (about 40 s). Releasing the text encoder after encoding frees memory but gave no measured speed gain.
- A weekly quota hold was cleared by a successful probe even above the reserve. It now stays until reported use drops below it.
- The page fetcher refuses private network addresses on every redirect.
- The first run of the setup script failed: mflux declares torch 2.13+, Kokoro needs 2.9.1, and a spaCy package was unlisted. Both are now pinned (`ml/overrides.txt`), tested in fresh environments.
- Reels looked as if they hung in playback. Grain changed 24 times a second in 30 fps video, repeating every fifth frame, and the punch-in move was almost still before its jump. Grain now follows the frame rate and the punch-in keeps moving; both have tests. The 5 s freeze check could not see either fault.
