# Project status

Updated: 2026-12-25. Working end to end on free local models. Not yet connected to any social account.

## Verified by running
- **Prompt to finished video** with local models only: research, script, fact check, storyboard, narration, five FLUX.2 images, score, edit, titles, 1080x1920 MP4 (32.8 s), 13 of 13 quality checks passed.
- **Discovered topic to finished video:** a news topic from the scan, with claims quoted from the article (40.5 s).
- **3D animated story from one idea**, made in AI Studio with local models only: story, scene plan, narration, nine animated scenes, score, edit, 1080x1920 MP4 (47.8 s), 13 of 13 quality checks. One scene was then edited and animated again alone, in under 8 seconds.
- **Two hand-made 3D stories** (`samples/ganesha.mp4`, `samples/lava-tower.mp4`) through the same renderer, 13 of 13 checks each.
- **Recovery:** with no model available the job paused and used no retry. After `kill -9` on the worker mid-run, a new worker continued at the unfinished step.
- **Discovery:** live scan of 11 sources.
- **Editor in Chromium:** add, drag, trim, split, reorder, transitions, undo, titles, canvas move and scale, captions from voice, playback, export dialog.
- **Publishing without an account:** export package, a post scheduled 20 seconds ahead, and refusal to queue a YouTube post with no account.
- **Background removal** on a generated image.
- **Clean install:** `npm run setup` and every local model in brand-new Python environments (language model download excluded).
- **Automated tests:** `npm test`. Platform uploads are tested against simulated responses only.

## Not verified
See TODO.md. In short: posting to real accounts, Claude as the writer, Docker, Postgres, ComfyUI, Replicate, ACE-Step, Safari and Firefox.

## Known limits
- In the image style, scenes are animated still images. In the 3D style, stories can only use the characters, places, actions and objects in `scenes3d/catalog.json`. True AI video needs an NVIDIA GPU machine or a paid service.
- On a 16 GB Mac a 30 to 40 second video took about 12 minutes with models already downloaded, mostly images (67 s each) and the local language model.
- A 3D story took about 5 minutes on the same Mac: about 45 s of animation, the rest mostly writing, titles and export.
- The local model sometimes picks an odd action for a 3D scene. Change it in the scene editor and animate that scene again.
- The 9B local model writes acceptable scripts, not excellent ones. The fact checker catches unsupported claims by matching quotes; read the script before publishing.

## Constraints from the owner
- Must be free of cost. `allow_paid` defaults to false and is enforced in `ai.route` and `generate.paid_gate`.
- Claude only through the owner's own `claude auth login` or their own API key. Never reuse another session's credentials.
- Editor look: Premiere (coloured tracks, meters) and CapCut (tabbed media panel, player, details).
