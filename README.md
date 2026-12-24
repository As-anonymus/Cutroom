# Cutroom

A self-hosted studio that turns a topic into an edited short video and publishes it through official platform APIs. It runs on your own computer and costs nothing by default.

    npm run setup     # once: installs tools, Python environments and the local language model
    npm start         # http://localhost:8787

The first visit creates the owner account. Models for images, voice and speech download on first use, so the first video takes much longer than the next.

**Works with no keys:** topic discovery, script, storyboard, FLUX.2 images, Kokoro narration, generated music and sound effects, captions, the editor, MP4 export.

**Better with Claude:** `npm install -g @anthropic-ai/claude-code`, then `claude auth login`. Cutroom calls that CLI on your machine; it never sees or stores your login. The local model takes over when Claude is signed out or at a limit.

**Needed to publish:** your own developer app for each platform, entered in Integrations. See [DEPLOYMENT.md](DEPLOYMENT.md). Without one, use the export package.

Use a Chromium browser. The preview relies on Canvas filters and letter spacing that Safari may not support.

More: [ARCHITECTURE.md](ARCHITECTURE.md), [MODEL_REGISTRY.md](MODEL_REGISTRY.md), [PROJECT_STATUS.md](PROJECT_STATUS.md), [TODO.md](TODO.md).
