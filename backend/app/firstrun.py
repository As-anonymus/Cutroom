"""What a new computer still needs: free open models and a few programs. Models are downloaded from their publishers, never shipped with the code."""
import json, os, platform, re, shutil
from pathlib import Path
import httpx
from . import ai, config, media
from .db import DEFAULTS, get_setting
from .jobs import Fatal, handler

HUB = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub")
def writer(): return ({**DEFAULTS["providers"], **get_setting("providers")}["ollama"].get("model")) or "qwen3.5:9b"
MODELS = {
    "writer": dict(name="Qwen 3.5 9B", does="Writes scripts, checks facts and plans scenes", gb=6.6, license="Apache-2.0", needed=True, by="Ollama"),
    "voice": dict(name="Kokoro 82M", does="Reads the narration aloud", gb=.4, license="Apache-2.0", needed=True, repo="hexgrad/Kokoro-82M", files=["config.json", "*.pth", "voices/*.pt"], proof=["kokoro-v1_0.pth", "voices/af_heart.pt"], by="Hugging Face"),
    "images": dict(name="FLUX.2 klein 4B", does="Draws pictures for the Images and narration style", gb=4.6, license="Apache-2.0", needed=False, repo="Runpod/FLUX.2-klein-4B-mflux-4bit", files=None, proof=["transformer/*.safetensors", "text_encoder/*.safetensors", "vae/*.safetensors"], by="Hugging Face"),
    "captions": dict(name="faster-whisper base", does="Captions audio you upload yourself", gb=.15, license="MIT", needed=False, repo="Systran/faster-whisper-base", files=None, proof=["model.bin", "tokenizer.json"], by="Hugging Face")}
def have(k):
    m = MODELS[k]
    if k == "writer": return writer() in ai.models()
    d = HUB / ("models--" + m["repo"].replace("/", "--")) / "snapshots"
    return any(all(whole(s, p) for p in m["proof"]) for s in (d.iterdir() if d.exists() else []))
def whole(snap, pattern):
    """Files appear one by one, and big weights come in numbered parts, so one file does not prove a download finished."""
    got = [f.name for f in snap.glob(pattern) if f.exists()]; parts = re.search(r"-of-(\d+)", got[0]) if got else None
    for idx in snap.glob(pattern.replace("*.safetensors", "*.index.json")) if "*.safetensors" in pattern else []:
        return set(json.loads(idx.read_text())["weight_map"].values()) <= set(got)
    return len(got) >= (int(parts[1]) if parts else 1)
CHROMES = ["Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser"]
def status():
    mac = platform.system() == "Darwin"; running = False
    try: running = httpx.get(config.OLLAMA_URL + "/api/version", timeout=2).status_code == 200
    except httpx.HTTPError: pass
    chrome = bool(os.environ.get("CUTROOM_CHROME")) or any(Path(f"/Applications/{c}.app").exists() for c in CHROMES) or any(config.tool(c) for c in ("google-chrome", "chromium", "chromium-browser"))
    tools = [dict(name="FFmpeg", ok=bool(config.tool("ffmpeg")), does="Builds the video file", fix="brew install ffmpeg"), dict(name="Node.js", ok=bool(config.tool("node")), does="Renders the timeline", fix="brew install node"), dict(name="Ollama", ok=running, does="Runs the writing model", fix="ollama serve" if config.tool("ollama") else "brew install ollama"), dict(name="Python tools for voice and images", ok=config.ML_PY.exists(), does="Run the media models", fix="npm run setup"), dict(name="Chrome, Chromium, Edge or Brave", ok=chrome, does="Draws the 3D stories", fix="brew install --cask google-chrome")]
    models = [dict(id=k, ok=have(k), **{x: m[x] for x in ("name", "does", "gb", "license", "needed", "by")}) for k, m in MODELS.items() if k != "images" or (mac and platform.machine() == "arm64")]
    if (w := writer()) != "qwen3.5:9b": models[0].update(name=w, gb=None, license="See the model's page")
    return dict(models=models, tools=tools, disk_free=shutil.disk_usage(HUB if HUB.exists() else Path.home()).free, ready=all(t["ok"] for t in tools[:4]) and all(m["ok"] for m in models if m["needed"]))

@handler("fetch_model", lane="net", attempts=3)
def fetch(ctx):
    k = ctx.payload["model"]; m = MODELS[k]
    if have(k): return {"model": k}
    if m["gb"] and shutil.disk_usage(Path.home()).free < (m["gb"] + 2) * 1e9: raise Fatal(f"{m['name']} needs about {m['gb'] + 2:.0f} GB of free space")
    if k != "writer": media.ml("fetch.py", dict(repo=m["repo"], files=m["files"]), ctx.progress, timeout=6 * 3600)
    else:
        try:
            with httpx.stream("POST", config.OLLAMA_URL + "/api/pull", json={"model": writer()}, timeout=httpx.Timeout(30, read=600)) as r:
                for line in r.iter_lines():
                    d = json.loads(line or "{}")
                    if d.get("error"): raise RuntimeError(f"Ollama: {d['error']}")
                    if d.get("total"): ctx.progress(min(.99, d.get("completed", 0) / d["total"]), f"Downloading {d.get('completed', 0) / 1e9:.1f} of {d['total'] / 1e9:.1f} GB")
        except httpx.ConnectError as e: raise Fatal("Ollama is not running. Install it with: brew install ollama. Then restart Cutroom") from e
    if not have(k): raise RuntimeError(f"{m['name']} did not finish downloading")
    return {"model": k}
