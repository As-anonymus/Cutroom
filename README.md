# Cutroom

A self-hosted studio that turns a topic into an edited short video and publishes it through official platform APIs. It runs on your own computer and costs nothing by default.

[![Cutroom in ten seconds: one idea, live editing, publishing and analytics](docs/cutroom.gif)](docs/cutroom.mp4)

[Watch the full video with sound](docs/cutroom.mp4) (44 seconds). The analytics numbers in it are sample data.

## Setup

You need a Mac with Apple Silicon and 16 GB of memory for everything here. About 20 GB of free disk space is comfortable. On Linux the picture model is not available; the rest is less tested.

1. Install [Homebrew](https://brew.sh) if you do not have it, and Google Chrome, Chromium, Edge or Brave.
2. Get the code and run the setup. It installs Node, FFmpeg, uv, eSpeak NG and Ollama if they are missing, then the Python environments and the writing model.

        git clone https://github.com/As-anonymus/Cutroom.git cutroom
        cd cutroom
        npm run setup

3. Start it and open http://localhost:8787. The first visit creates the owner account.

        npm start

4. Open **AI models > Setup**. It lists what this computer still needs, with a Download button for each model and a command to copy for each missing program.

### Models

The models are too big for GitHub, so this repository does not contain them. The Setup page downloads them from their publishers, once.

| Model | Used for | Size | License | |
| --- | --- | --- | --- | --- |
| [Qwen 3.5 9B](https://ollama.com/library/qwen3.5) | Scripts, fact check, scene plans | 6.6 GB | Apache-2.0 | Needed |
| [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M) | Narration | 0.4 GB | Apache-2.0 | Needed |
| [FLUX.2 klein 4B](https://huggingface.co/Runpod/FLUX.2-klein-4B-mflux-4bit) | Pictures | 4.6 GB | Apache-2.0 | Optional |
| [faster-whisper base](https://huggingface.co/Systran/faster-whisper-base) | Captions for audio you upload | 0.15 GB | MIT | Optional |

To run the setup without the 6.6 GB writing model: `SKIP_MODELS=1 npm run setup`, then download it later from the Setup page or with `ollama pull qwen3.5:9b`.

## Usage

1. **Pick a topic.** Type an idea in **AI Studio**, or open **Discover** and scan for topics people are looking up now.
2. **Choose a style.** *3D animated story* can be a tale, your own idea, or real facts told by characters. The other style uses pictures and narration.
3. **Generate.** The project page shows each step as it runs. Expect several minutes for a short video on a 16 GB Mac.
4. **Edit.** Open the video in the **Video Editor** to cut, move and trim clips, change captions, music and filters, then export an MP4.
5. **Publish.** Connect your own accounts in **Integrations**, then post or schedule from **Publishing** and see the week in **Content Calendar**. Without a connected account, export a package and upload it yourself.
6. **Analytics** shows the numbers each platform reports for your posts.

Press Ctrl-C in the terminal to stop Cutroom. Your projects stay in `data/`, which git ignores. `npm run backup` saves a copy.

## Good to know

**Works with no keys:** topic discovery, script, storyboard, FLUX.2 images, Kokoro narration, generated music and sound effects, captions, the editor, MP4 export.

**3D animated stories:** choose that style in AI Studio and type an idea. A language model writes the story and picks characters, places and actions from a fixed set; the app animates them in 3D on this computer. Needs Google Chrome, Chromium or Edge installed. No generative video model is involved.

**Better with Claude:** `npm install -g @anthropic-ai/claude-code`, then `claude auth login`. Cutroom calls that CLI on your machine; it never sees or stores your login. The local model takes over when Claude is signed out or at a limit.

**Needed to publish:** your own developer app for each platform, entered in Integrations. See [DEPLOYMENT.md](DEPLOYMENT.md). Without one, use the export package.

Use a Chromium browser. The preview relies on Canvas filters and letter spacing that Safari may not support.

More: [ARCHITECTURE.md](ARCHITECTURE.md), [MODEL_REGISTRY.md](MODEL_REGISTRY.md), [PROJECT_STATUS.md](PROJECT_STATUS.md), [TODO.md](TODO.md).
