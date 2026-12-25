# Deployment

## On your computer (recommended)
    npm run setup
    npm start

Open http://localhost:8787 and create the owner account. The server listens on this computer only. Stop with Ctrl-C; unfinished jobs continue at the next start.

3D animated stories open Chrome, Chromium or Edge in the background. If yours is in an unusual place, set `CUTROOM_CHROME` to its full path.

## Docker
3D animated stories do not work in the container: the image has no browser. The rest of the app is unaffected.

    cp .env.example .env    # set POSTGRES_PASSWORD and CUTROOM_SECRET_KEY
    docker compose up --build

Runs Postgres, the API and the worker. FLUX image generation needs Apple silicon and is unavailable in the container: upload images, use archive photos, or connect ComfyUI. Ollama is expected on the host. The Docker files have been syntax-checked but **the image has not been built or run**, and Postgres has not been tested.

## On a server
Put a TLS proxy in front, set `CUTROOM_PUBLIC_URL=https://your-domain`, and create the owner account before opening it to the internet, because the first visitor becomes the owner. TikTok requires an https address for web apps.

## Social accounts
Add the redirect address shown in Integrations to your developer app, paste the app's id and secret, then press Connect account.

| Platform | Where to create the app | Limits to know |
|---|---|---|
| YouTube | Google Cloud Console: enable YouTube Data API v3 and YouTube Analytics API, create a Web OAuth client | Uploads stay private until Google audits the project |
| Instagram | Meta for Developers: Business app with Facebook Login and Instagram | Professional account linked to a Page. App review needed for accounts you do not own |
| Facebook | Same Meta app | Pages only, Reels of 3 to 90 seconds |
| TikTok | TikTok for Developers: Login Kit and Content Posting API with Direct Post | Posts are visible only to you until TikTok audits the app |

Publishing code is tested against simulated platform responses. It has not yet posted to a real account, so make the first post private.

## Backup and restore
`npm run backup` writes a private archive to `backups/`. It contains the encryption key, so store it safely. To restore: stop the studio, unpack the archive into an empty data folder, start again. For Postgres, load `cutroom.sql` with `psql` first.

## Upgrading
Back up, update the code, run `npm run setup`, then `npm start`. Migrations run at start.
