import array, hashlib, json, os, re, shutil, subprocess, uuid
from pathlib import Path
from . import config
from .db import Asset, session

EXT = {"video": {".mp4", ".mov", ".webm", ".m4v", ".mkv"}, "image": {".png", ".jpg", ".jpeg", ".webp"}, "audio": {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"}}
MIME = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".m4v": "video/mp4", ".mkv": "video/x-matroska", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".flac": "audio/flac"}
def ff(*a, **k):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, a)], capture_output=True, **k)
    if r.returncode: raise RuntimeError("ffmpeg: " + r.stderr.decode(errors="replace")[-400:])
    return r.stdout
def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
    if r.returncode: raise ValueError("This file could not be read as media")
    d = json.loads(r.stdout); v = next((s for s in d["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None); a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    w, h = (v["width"], v["height"]) if v else (0, 0)
    if v and any(abs(int(x.get("rotation", 0))) % 180 == 90 for x in v.get("side_data_list", [])): w, h = h, w
    n, _, m = (v or {}).get("avg_frame_rate", "0/1").partition("/"); fps = float(n) / float(m or 1) if float(m or 1) else 0
    return dict(width=w, height=h, duration=float(d["format"].get("duration") or 0), has_audio=bool(a), has_video=bool(v), fps=fps, codec=(v or {}).get("codec_name"), audio_duration=float((a or {}).get("duration") or 0), video_duration=float((v or {}).get("duration") or 0))
def peaks(path, n_per_s=50):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    a = array.array("h", raw[:len(raw) // 2 * 2]); st = 8000 // n_per_s
    return [round(max(map(abs, a[i:i + st]), default=0) / 32768, 3) for i in range(0, min(len(a), 8000 * 1200), st)]
def new_path(ext, sub=config.MEDIA): return sub / f"{uuid.uuid4().hex}{ext}"
def register(path, name, kind=None, s=None, **meta):
    """Validate a file by content, derive its thumbnail and waveform, and add it to the library."""
    path = Path(path).resolve(); assert path.is_relative_to(config.DATA)
    ext = path.suffix.lower(); kind = kind or next((k for k, v in EXT.items() if ext in v), None); p = probe(path)
    if kind in ("image", "video") and not p["has_video"] or kind == "audio" and not p["has_audio"]: raise ValueError(f"The file does not contain {kind}")
    if p["width"] * p["height"] > 100_000_000: raise ValueError("Image dimensions are too large")
    a = Asset(kind=kind, name=name[:300], path=str(path.relative_to(config.DATA)), mime=MIME.get(ext, "application/octet-stream"), size=path.stat().st_size, width=p["width"], height=p["height"], duration=0 if kind == "image" else p["duration"], has_audio=p["has_audio"] and kind != "image", **meta)
    if a.has_audio: a.peaks = peaks(path)
    def go(s): s.add(a); s.flush()
    if s: go(s)
    else:
        with session() as s2: go(s2)
    if kind != "audio":
        ff(*(["-ss", min(1, p["duration"] / 3)] if kind == "video" else []), "-i", path, "-frames:v", 1, "-vf", "scale=360:360:force_original_aspect_ratio=decrease:force_divisible_by=2", "-update", 1, config.THUMBS / f"{a.id}.jpg")
    return a
def full(a): return config.DATA / a.path
def ml(script, req, on=None, timeout=3600, on_item=None):
    """Run a model worker in its own process so a crash or leak cannot take the queue down."""
    if not config.ML_PY.exists(): raise RuntimeError("Local model environment is missing. Run scripts/setup.sh")
    p = subprocess.Popen([config.ML_PY, config.ROOT / "ml" / script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=config.child_env())
    import collections, threading
    err = collections.deque(maxlen=30); threading.Thread(target=lambda: [err.append(l) for l in p.stderr], daemon=True).start()
    timer = threading.Timer(timeout, p.kill); timer.start(); items, fail = [], None
    try:
        p.stdin.write(json.dumps(req, default=str)); p.stdin.close()
        for line in p.stdout:
            m = json.loads(line)
            if m["event"] == "item":
                items.append(m)
                if on_item: on_item(m)
            elif m["event"] == "error": fail = m["message"]
            elif m["event"] == "progress" and on: on(m["value"], m["message"])
        p.wait()
    except BaseException: p.kill(); raise
    finally: timer.cancel()
    if fail or p.returncode: raise RuntimeError(f"{script}: {fail or ''.join(err)[-500:] or p.returncode}")
    return items
