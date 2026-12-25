"""Model adapters. Each declares where it runs, its licence, and whether it costs money."""
import platform
import base64, hashlib, json, random, re, time
from urllib.parse import urlsplit
import httpx
from . import ai, config, media, research, synth
from .db import Asset, get_setting, session
from .jobs import Fatal, handler
from .security import get_secret

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
GEN = {"9:16": (576, 1024), "16:9": (1024, 576), "1:1": (768, 768), "4:5": (704, 880)}
R = lambda id, kind, name, lic, com, loc, paid, need, note, integrated=True: dict(id=id, kind=kind, name=name, license=lic, commercial=com, location=loc, paid=paid, needs=need, note=note, integrated=integrated)
REGISTRY = [
    R("flux_local", "image", "FLUX.2 [klein] 4B, 4-bit", "Apache-2.0", "Yes", "local", False, "Apple Silicon, 16 GB", "Text to image and reference-guided editing through mflux."),
    R("zimage", "image", "Z-Image Turbo", "Apache-2.0", "Yes", "local", False, "Apple Silicon, 16 GB+", "Strong alternative. Heavier than FLUX.2 klein on this machine.", False),
    R("archive", "image", "Openverse and Wikimedia photos", "Per item: CC0, PD, CC BY", "Yes, with credit", "remote", False, "Internet", "Real openly licensed photos. Licence and credit stored per asset."),
    R("cutroom_3d", "video", "Cutroom 3D stories", "Yours", "Yes", "local", False, "Chrome, Chromium or Edge", "Animated by code from a scene plan, using three.js. Not generative video."),
    R("motion_still", "video", "Animated stills", "Built in", "Yes", "local", False, "Nothing", "Camera moves on images in the compositor. Not generative video."),
    R("comfyui", "video", "ComfyUI server: Wan 2.2, LTX, HunyuanVideo", "Depends on model loaded", "Check model", "self-hosted", False, "A GPU machine you control", "Runs your exported API workflow. Text and image to video."),
    R("replicate", "video", "Replicate hosted models", "Depends on model", "Check model", "remote", True, "API token, billed per run", "Remote inference. Off unless paid providers are allowed."),
    R("wan22", "video", "Wan 2.2 TI2V 5B", "Apache-2.0", "Yes", "self-hosted", False, "24 GB VRAM", "Best licence and quality balance. Use through ComfyUI."),
    R("ltx2", "video", "LTX-2 19B", "LTX-2 Community License", "Conditional", "self-hosted", False, "Large NVIDIA GPU", "Video with synchronised sound. Use through ComfyUI."),
    R("hunyuan15", "video", "HunyuanVideo 1.5 8.3B", "Tencent Hunyuan Community", "Conditional", "self-hosted", False, "NVIDIA, 14 GB with offload", "Read the licence's territory terms first. Use through ComfyUI."),
    R("cogvideox", "video", "CogVideoX 5B", "CogVideoX licence", "Registration may apply", "self-hosted", False, "NVIDIA GPU", "Older quality. Not preferred.", False),
    R("mochi", "video", "Mochi 1", "Apache-2.0", "Yes", "self-hosted", False, "Large NVIDIA GPU", "Text to video only. Superseded by Wan 2.2.", False),
    R("kokoro", "voice", "Kokoro 82M", "Apache-2.0", "Yes", "local", False, "Any Mac", "Natural narration, word timings, pronunciation overrides."),
    R("chatterbox", "voice", "Chatterbox", "MIT", "Yes", "local", False, "GPU advised", "Expressive control. Candidate for emotional delivery.", False),
    R("fish", "voice", "Fish Speech S2", "Fish Audio Research License", "No, without a paid licence", "local", False, "GPU", "Rejected as a default because of its licence.", False),
    R("xtts", "voice", "XTTS v2", "Coqui Public Model License", "No", "local", False, "GPU", "Rejected: non-commercial weights.", False),
    R("procedural", "audio", "Cutroom score and sound design", "Yours", "Yes", "local", False, "Nothing", "Synthesised music and effects. Not a neural model."),
    R("acestep", "audio", "ACE-Step 1.5", "MIT", "Yes", "self-hosted", False, "4 GB+ VRAM", "Better music. Connect a running ACE-Step API server.", True),
    R("stableaudio", "audio", "Stable Audio Open", "Stability AI Community", "Conditional", "local", False, "GPU", "Good effects; licence needs review above revenue limits.", False),
    R("whisper", "speech", "faster-whisper base", "MIT", "Yes", "local", False, "Any Mac", "Automatic captions with word timings."),
    R("denoise", "speech", "FFmpeg afftdn", "LGPL/GPL", "Yes", "local", False, "Nothing", "Noise reduction in preview exports and final render."),
]
VOICES = [dict(id=i, name=n, lang=l, style=s) for i, n, l, s in (
    ("am_michael", "Michael", "en-US", "Warm narrator"), ("af_heart", "Heart", "en-US", "Intimate, expressive"), ("af_bella", "Bella", "en-US", "Bright, energetic"), ("am_fenrir", "Fenrir", "en-US", "Deep, dramatic"), ("am_puck", "Puck", "en-US", "Quick, playful"), ("af_nicole", "Nicole", "en-US", "Whispered"), ("bm_george", "George", "en-GB", "Documentary"), ("bf_emma", "Emma", "en-GB", "Composed"), ("bm_fable", "Fable", "en-GB", "Storyteller"),
    ("hf_alpha", "Alpha", "hi", "Hindi, clear"), ("hm_omega", "Omega", "hi", "Hindi, steady"), ("ef_dora", "Dora", "es", "Spanish"), ("ff_siwis", "Siwis", "fr", "French"), ("if_sara", "Sara", "it", "Italian"), ("pf_dora", "Dora", "pt-BR", "Portuguese"))]
def seed_of(t): return int(hashlib.sha1(t.encode()).hexdigest()[:8], 16)
def paid_gate(what):
    if not get_setting("allow_paid"): raise Fatal(f"{what} costs money and paid providers are turned off in Settings.")

def images(items, aspect, project_id=None, refs=(), on=None, steps=None, size=None, done=None):
    """items: [{prompt, seed?, name?}] -> asset ids, in order. done(index, asset_id) runs as each image lands."""
    if not (platform.system() == "Darwin" and platform.machine() == "arm64"): raise Fatal("Local image generation needs an Apple silicon Mac. On this machine, upload images or use archive photos.")
    w, h = size or GEN[aspect]; steps = steps or get_setting("generation")["image_steps"]; outs = [media.new_path(".png") for _ in items]; ids = [None] * len(items)
    def keep(m):
        k = m["index"]; i = items[k]; ids[k] = media.register(outs[k], i.get("name") or i["prompt"][:80], "image", source="ai", model="FLUX.2 klein 4B (4-bit)", location="local", license="Apache-2.0 model; output yours", prompt=i["prompt"], project_id=project_id).id
        if done: done(k, ids[k])
    with ai.GPU:
        ai.free_local_llm()
        media.ml("image_gen.py", dict(steps=steps, reference_paths=[str(r) for r in refs], items=[dict(prompt=i["prompt"], seed=i.get("seed") or random.randrange(1 << 31), width=w, height=h, out=str(o)) for i, o in zip(items, outs)]), on, on_item=keep)
    return ids

SAFE_HOSTS = re.compile(r"(staticflickr\.com|wikimedia\.org|nasa\.gov|rawpixel\.com|si\.edu|met(museum)?\.org|clevelandart\.org|sciencemuseumgroup\.org\.uk|nypl\.org|loc\.gov|openverse\.org)$")
def archive(query, aspect, project_id=None, used=()):
    lic = "cc0,pdm,by" + (",by-sa" if get_setting("safety").get("allow_sharealike") else "")
    j = research.get("https://api.openverse.org/v1/images/", params=dict(q=query, page_size=12, license=lic, mature="false", **({"aspect_ratio": "tall"} if aspect == "9:16" else {}))).json()
    if not j["results"] and aspect == "9:16": j = research.get("https://api.openverse.org/v1/images/", params=dict(q=query, page_size=12, license=lic, mature="false")).json()
    want = research.tokens(query)
    for x in j["results"]:
        if x["foreign_landing_url"] in used or min(x.get("width") or 800, x.get("height") or 800) < 600: continue
        if not (want & research.tokens(x["title"] + " " + " ".join(t["name"] for t in x.get("tags") or []))) or not SAFE_HOSTS.search(urlsplit(x["url"]).hostname or ""): continue
        try:
            r = research.get(x["url"]); ct = r.headers.get("content-type", "")
            if not ct.startswith("image/") or len(r.content) > 30_000_000: continue
            p = media.new_path(".png" if "png" in ct else ".webp" if "webp" in ct else ".jpg"); p.write_bytes(r.content)
            nm = f"CC {x['license'].upper()} {x.get('license_version') or ''}".strip() if x["license"] not in ("cc0", "pdm") else {"cc0": "CC0", "pdm": "Public domain"}[x["license"]]
            return media.register(p, x["title"] or query, "image", source="archive", model=x["source"], location="remote", license=nm, attribution=f"{x['title']} by {x.get('creator') or 'unknown'} ({nm}, {x['source']})", source_url=x["foreign_landing_url"], prompt=query, project_id=project_id).id
        except Exception as e: research.log.info("archive image skipped: %s", e)
    return None

def voices(items, voice, speed=1.0, project_id=None, pron=None, on=None):
    if not any(v["id"] == voice for v in VOICES): raise Fatal(f"Unknown voice {voice}")
    outs = [media.new_path(".wav") for _ in items]
    with ai.GPU: res = media.ml("tts.py", dict(voice=voice, speed=speed, pronunciations=pron or {}, items=[dict(text=i["text"], out=str(o)) for i, o in zip(items, outs)]), on)
    return [media.register(o, i.get("name") or i["text"][:60], "audio", role="voice", source="ai", model=f"Kokoro 82M / {voice}", license="Apache-2.0 model; output yours", prompt=i["text"], words=r["words"], project_id=project_id).id for i, o, r in zip(items, outs, res)]
def music(mood, dur, project_id=None, seed=None):
    p = media.new_path(".wav"); synth.save(p, synth.music(mood, dur, seed if seed is not None else random.randrange(1 << 30)))
    return media.register(p, f"{mood.title()} score, {dur:.0f}s", "audio", role="music", source="procedural", model="Cutroom synth", license="Yours", prompt=mood, project_id=project_id).id
def sfx(kind):
    with session() as s:
        from sqlalchemy import select
        a = s.scalars(select(Asset).where(Asset.role == "sfx", Asset.prompt == kind, Asset.source == "procedural")).first()
        if a and media.full(a).exists(): return a.id
    p = media.new_path(".wav"); synth.save(p, synth.sfx(kind, seed_of(kind)))
    return media.register(p, kind.replace("-", " ").capitalize(), "audio", role="sfx", source="procedural", model="Cutroom synth", license="Yours", prompt=kind).id

# ---------- generative video through servers the user connects
def _fill(o, v):
    if isinstance(o, dict): return {k: _fill(x, v) for k, x in o.items()}
    if isinstance(o, list): return [_fill(x, v) for x in o]
    if isinstance(o, str):
        if o in v: return v[o]
        for k, x in v.items(): o = o.replace(k, str(x))
    return o
def comfyui(prompt, image, w, h, dur, on):
    c = get_setting("comfyui") or {}
    if not c.get("url") or not c.get("workflow"): raise Fatal("Add a ComfyUI address and an exported API workflow in Integrations first.")
    base = c["url"].rstrip("/"); name = ""
    if image: name = httpx.post(base + "/upload/image", files={"image": (image.name, image.read_bytes())}, timeout=60).raise_for_status().json()["name"]
    wf = _fill(c["workflow"], {"{{prompt}}": prompt, "{{image}}": name, "{{width}}": w, "{{height}}": h, "{{frames}}": int(dur * 24) // 8 * 8 + 1, "{{seed}}": random.randrange(1 << 31)})
    pid = httpx.post(base + "/prompt", json={"prompt": wf}, timeout=60).raise_for_status().json()["prompt_id"]; t0 = time.time()
    while time.time() - t0 < 3600:
        time.sleep(3); on(min(.95, (time.time() - t0) / 600), "Generating on your ComfyUI server"); hist = httpx.get(f"{base}/history/{pid}", timeout=30).json().get(pid)
        if not hist: continue
        if hist.get("status", {}).get("status_str") == "error": raise RuntimeError("ComfyUI reported an error for this workflow")
        for o in hist.get("outputs", {}).values():
            for f in (o.get("videos") or []) + (o.get("gifs") or []) + (o.get("images") or []):
                if f["filename"].endswith((".mp4", ".webm")): return httpx.get(base + "/view", params={k: f[k] for k in ("filename", "subfolder", "type")}, timeout=300).raise_for_status().content, "self-hosted", c.get("model") or "ComfyUI workflow"
    raise RuntimeError("ComfyUI did not finish within an hour")
def replicate(prompt, image, w, h, dur, on):
    paid_gate("Replicate"); tok = get_secret("replicate_token"); model = (get_setting("replicate") or {}).get("model", "")
    if not tok or not re.fullmatch(r"[\w.-]+/[\w.-]+", model): raise Fatal("Add a Replicate token and a model such as owner/name in Integrations.")
    inp = {"prompt": prompt, "aspect_ratio": "9:16" if h > w else "16:9" if w > h else "1:1"}
    if image: inp["image"] = "data:image/png;base64," + base64.b64encode(image.read_bytes()).decode()
    H = {"authorization": f"Bearer {tok}"}; d = httpx.post(f"https://api.replicate.com/v1/models/{model}/predictions", json={"input": inp}, headers=H, timeout=60).raise_for_status().json(); t0 = time.time()
    while d["status"] in ("starting", "processing"):
        if time.time() - t0 > 1800: raise RuntimeError("Replicate timed out")
        time.sleep(3); on(min(.95, (time.time() - t0) / 240), "Generating remotely on Replicate"); d = httpx.get(f"https://api.replicate.com/v1/predictions/{d['id']}", headers=H, timeout=30).raise_for_status().json()
    if d["status"] != "succeeded": raise RuntimeError(f"Replicate: {d.get('error') or d['status']}")
    u = d["output"][0] if isinstance(d["output"], list) else d["output"]; return httpx.get(u, timeout=300, follow_redirects=True).raise_for_status().content, "remote", model
VIDEO = {"comfyui": comfyui, "replicate": replicate}

@handler("gen_images", lane="gpu", attempts=3)
def j_images(ctx):
    p = ctx.payload; refs = []
    with session() as s: refs = [media.full(a) for i in p.get("reference_ids", []) if (a := s.get(Asset, i)) and a.kind == "image"]
    n = max(1, min(8, int(p.get("count", 1)))); base = p.get("seed")
    return {"asset_ids": images([dict(prompt=p["prompt"], seed=base + i if base else None) for i in range(n)], p.get("aspect", "9:16"), ctx.project_id, refs, ctx.progress, p.get("steps"))}
@handler("gen_video", lane="gpu", attempts=3)
def j_video(ctx):
    p = ctx.payload; prov = p.get("provider") or get_setting("generation")["video"]
    if prov not in VIDEO: raise Fatal("No generative video provider is connected. This Mac cannot run one well; connect a ComfyUI server in Integrations, or use animated stills.")
    img = None
    if p.get("image_id"):
        with session() as s: a = s.get(Asset, p["image_id"]); img = media.full(a) if a and a.kind == "image" else None
    w, h = GEN[p.get("aspect", "9:16")]; data, loc, model = VIDEO[prov](p["prompt"], img, w, h, float(p.get("duration", 5)), ctx.progress)
    o = media.new_path(".mp4"); o.write_bytes(data); return {"asset_ids": [media.register(o, p["prompt"][:80], "video", source="ai", model=model, location=loc, license="See model licence", prompt=p["prompt"], project_id=ctx.project_id).id]}
@handler("gen_voice", lane="gpu", attempts=3)
def j_voice(ctx): p = ctx.payload; return {"asset_ids": voices([dict(text=p["text"])], p.get("voice") or get_setting("generation")["voice"], float(p.get("speed", 1)), ctx.project_id, p.get("pronunciations"), ctx.progress)}
@handler("gen_music", lane="render", attempts=2)
def j_music(ctx):
    p = ctx.payload; ace = (get_setting("acestep") or {}).get("url")
    if p.get("provider") == "acestep":
        if not ace: raise Fatal("Add your ACE-Step server address in Integrations first.")
        base = ace.rstrip("/"); dur = max(10, min(600, float(p.get("duration", 45))))
        tid = httpx.post(base + "/release_task", json={"prompt": (p.get("prompt") or p["mood"]) + ", instrumental", "lyrics": "", "audio_duration": dur, "audio_format": "mp3", "batch_size": 1}, timeout=60).raise_for_status().json()["data"]["task_id"]; t0 = time.time(); res = None
        while time.time() - t0 < 1800 and not res:
            time.sleep(2); ctx.progress(min(.95, (time.time() - t0) / 120), "Composing on your ACE-Step server"); d = httpx.post(base + "/query_result", json={"task_id_list": [tid]}, timeout=30).raise_for_status().json()["data"][0]
            if d["status"] == 2: raise RuntimeError("ACE-Step reported a failure")
            if d["status"] == 1: res = json.loads(d["result"]) if isinstance(d["result"], str) else d["result"]
        if not res: raise RuntimeError("ACE-Step timed out")
        f = (res[0] if isinstance(res, list) else res)["file"]; o = media.new_path(".mp3"); o.write_bytes(httpx.get(base + f if f.startswith("/v1/audio") else base + "/v1/audio", params=None if f.startswith("/v1/audio") else {"path": f}, timeout=300).raise_for_status().content)
        return {"asset_ids": [media.register(o, (p.get("prompt") or p["mood"])[:80], "audio", role="music", source="ai", model="ACE-Step", location="self-hosted", license="MIT model", project_id=ctx.project_id).id]}
    return {"asset_ids": [music(p.get("mood", "curious"), max(4, min(300, float(p.get("duration", 45)))), ctx.project_id)]}
@handler("gen_sfx", lane="render", attempts=2)
def j_sfx(ctx):
    if ctx.payload["kind"] not in synth.SFX_LEN: raise Fatal("Unknown sound")
    return {"asset_ids": [sfx(ctx.payload["kind"])]}
def _src(ctx, *kinds):
    with session() as s: a = s.get(Asset, ctx.payload["asset_id"])
    if not a or a.kind not in kinds: raise Fatal("That file type is not supported here")
    return a
@handler("transcribe", lane="gpu", attempts=2)
def j_transcribe(ctx):
    a = _src(ctx, "audio", "video")
    if not a.has_audio: raise Fatal("This clip has no audio")
    with ai.GPU: r = media.ml("transcribe.py", dict(path=str(media.full(a)), model=ctx.payload.get("model", "base")), ctx.progress)[0]
    with session() as s: s.get(Asset, a.id).words = r["words"]
    return {"asset_id": a.id, "words": len(r["words"]), "language": r["language"]}
@handler("matte", lane="gpu", attempts=2)
def j_matte(ctx):
    a = _src(ctx, "image"); o = media.new_path(".png")
    with ai.GPU: media.ml("matte.py", dict(path=str(media.full(a)), out=str(o)), ctx.progress)
    return {"asset_ids": [media.register(o, a.name + " (cutout)", "image", source="edit", model="U2-Net via rembg", license=a.license, attribution=a.attribution, source_url=a.source_url, prompt=a.prompt, project_id=a.project_id).id]}
@handler("enhance", lane="render", attempts=2)
def j_enhance(ctx):
    a = _src(ctx, "audio"); o = media.new_path(".wav")
    media.ff("-i", media.full(a), "-af", "highpass=f=75,afftdn=nf=-25,equalizer=f=3200:t=q:w=1:g=2.5,acompressor=threshold=-20dB:ratio=3:attack=8:release=120,loudnorm=I=-16:TP=-1.5", "-ar", 48000, o)
    return {"asset_ids": [media.register(o, a.name + " (enhanced)", "audio", role=a.role, source="edit", model="FFmpeg voice chain", license=a.license, words=a.words, project_id=a.project_id).id]}
