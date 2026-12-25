"""Storyboard to edited timeline, render, and automatic quality checks."""
import json, math, re, subprocess, tempfile, uuid
from pathlib import Path
from sqlalchemy import select
from . import ai, config, content, generate, media, research, stories, synth
from .db import Asset, Brand, Project, Topic, get_setting, now, session
from .jobs import Cancelled, Fatal, enqueue, handler

nid = lambda: uuid.uuid4().hex[:10]
CAPTIONS = {
    "bold": dict(mode="karaoke", style=dict(font="Montserrat", weight=900, size=.037, uppercase=True, color="#ffffff", highlight="#ffd23f", outline="#000000", outlineWidth=.075, shadow=.5, maxWidth=.8, letterSpacing=-.01)),
    "boxed": dict(mode="box", style=dict(font="Poppins", weight=700, size=.034, color="#ffffff", highlight="#e0452f", shadow=.6, maxWidth=.8)),
    "documentary": dict(mode="reveal", style=dict(font="Playfair Display", weight=700, size=.036, color="#fbf6ea", shadow=.9, maxWidth=.78)),
    "clean": dict(mode="plain", style=dict(font="Inter", weight=600, size=.028, color="#ffffff", bg="#000000", bgOpacity=.62, bgRadius=.3, shadow=0, maxWidth=.8)),
    "punch": dict(mode="pop", style=dict(font="Anton", weight=400, size=.052, uppercase=True, color="#ffffff", highlight="#7df0c2", outline="#000000", outlineWidth=.06, shadow=.4, maxWidth=.84)),
}
def pages(words, per=4, gap=.45):
    """Group words into caption pages that break at pauses and punctuation, never mid-phrase if avoidable."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w); nx = words[i + 1] if i + 1 < len(words) else None
        if not nx or len(cur) >= per or nx["s"] - w["e"] > gap or (re.search(r"[.!?,;:—-]$", w["w"]) and len(cur) >= 2) or sum(len(x["w"]) for x in cur) > 22: out.append(cur); cur = []
    return out
def caption_clips(words, offset, preset, end=None):
    c = CAPTIONS.get(preset, CAPTIONS["bold"]); pg = pages(words, 3 if preset == "punch" else 4); out = []
    for i, p in enumerate(pg):
        s = p[0]["s"]; e = pg[i + 1][0]["s"] if i + 1 < len(pg) and pg[i + 1][0]["s"] - p[-1]["e"] < .5 else p[-1]["e"] + .18
        if end: e = min(e, end)
        out.append(dict(id=nid(), name=" ".join(w["w"] for w in p), start=round(offset + s, 3), duration=round(max(.12, e - s), 3), y=.2, words=[dict(w=w["w"], s=round(w["s"] - s, 3), e=round(w["e"] - s, 3)) for w in p], captionMode=c["mode"], style=dict(c["style"])))
    return out
def track(type, name, clips=(), **k): return dict(id=nid(), type=type, name=name, clips=list(clips), locked=False, hidden=False, muted=False, solo=False, volume=1, **k)
def blank(aspect="9:16", fps=30):
    w, h = generate.SIZES[aspect]
    return dict(version=1, width=w, height=h, fps=fps, background="#000000", markers=[], tracks=[track("text", "Titles"), track("subtitle", "Captions"), track("image", "Images"), track("overlay", "B-roll"), track("transition", "Transitions"), track("video", "Main video"), track("voice", "Voiceover"), track("sfx", "Sound effects"), track("music", "Music")])

def is3d(p): return p["options"].get("visuals") == "3d"
def scene_len(s, i, n, voice, fps=30):
    pad = s.get("pad") or (.55 if s["role"] in ("hook", "turn") else .3 if i < n - 1 else 1.1); return round((voice + pad) * fps) / fps
def lead_in(i): return .08 if i == 0 else .12

def build(p, assets):
    o = p["options"]; board = p["storyboard"]; tl = blank(o.get("aspect", "9:16")); T = {t["type"]: t for t in tl["tracks"]}; t = 0.0; scenes = board["scenes"]
    look = {"dark": dict(saturation=.82, contrast=1.1, vignette=.45), "tense": dict(saturation=.85, contrast=1.1, vignette=.4), "epic": dict(contrast=1.08, vignette=.3), "calm": dict(saturation=.95), "uplifting": dict(saturation=1.06, temperature=.15)}.get(board["mood"], dict(contrast=1.04, vignette=.25))
    prev = None
    for i, s in enumerate(scenes):
        v = assets[s["voice_id"]]; d = scene_len(s, i, len(scenes), v["duration"], tl["fps"]); a = assets[s["asset_id"]]; lead = lead_in(i); toon = a.get("model") == stories.MODEL
        shots = max(1, min(3, round(d / 3.4))) if a["kind"] == "image" else 1 # one still held for 6 s feels static, so reframe it
        cams = [s["camera"]] + (["punch-in", "drift"] if s["camera"] != "punch-in" else ["drift", "zoom-out"])
        for k in range(shots):
            c = dict(id=nid(), assetId=a["id"], sceneId=s["id"], name=f"Scene {s['n']}" + (f" cut {k+1}" if shots > 1 else ""), start=round(t + d * k / shots, 4), duration=round(d / shots, 4), fit="cover", motion=cams[k] if a["kind"] == "image" else "none", motionAmount=.14 if k == 0 else .1, color={} if toon else {**look, "grain": .25})
            if k: c["scale"] = [1, 1.32, 1.14][k]; c["y"] = [0, .05, -.03][k]
            if a["kind"] == "image" and a["width"] > a["height"] * 1.15 and tl["height"] > tl["width"]: c.update(fit="contain", bgBlur=True, scale=1.55 if not k else 1.8)
            if a["kind"] == "video": c["speed"] = 1 if toon else round(max(.6, min(1, a["duration"] / d)), 3); c["volume"] = .25
            T["video"]["clips"].append(c)
        T["voice"]["clips"].append(dict(id=nid(), assetId=v["id"], sceneId=s["id"], name=f"VO {s['n']}", start=round(t + lead, 3), duration=round(v["duration"], 3), volume=1, fadeIn=.01, fadeOut=.03))
        T["subtitle"]["clips"] += [{**c, "sceneId": s["id"]} for c in caption_clips(v["words"] or [], t + lead, o.get("captions", "bold"), v["duration"] + .1)]
        if i and s["transition"] != "cut":
            td = {"whip": .3, "glitch": .3, "zoom": .4}.get(s["transition"], .5)
            T["transition"]["clips"].append(dict(id=nid(), name=s["transition"], transition=s["transition"], start=round(t - td / 2, 3), duration=td))
        fx = s["sfx"] if s["sfx"] != "none" else "whoosh" if i and s["transition"] in ("whip", "slide-left", "wipe-left", "zoom") else None
        if fx:
            x = assets["sfx:" + fx]; amb = x["duration"] > 4; at = t if amb else t - (x["duration"] - .1 if fx == "riser" else .18 if fx == "whoosh" else 0)
            if fx == prev and not amb: x = None # the same effect twice running sounds like a template
            if x: T["sfx"]["clips"].append(dict(id=nid(), assetId=x["id"], name=x["name"], start=round(max(0, at), 3), duration=round(min(x["duration"], d if amb else 9), 3), volume=.16 if amb else .42, fadeIn=.2 if amb else 0, fadeOut=.3 if amb else .05, duck=.35))
        prev = fx
        if s["text_overlay"]: T["text"]["clips"].append(dict(id=nid(), kind="text", sceneId=s["id"], text=s["text_overlay"], start=round(t + .25, 3), duration=round(d - .3 if s.get("big") else min(2.6, d - .3), 3), y=-.39 if s.get("big") else -.29, anim="words", animOut="fade", style=dict(font="Bebas Neue", weight=400, size=.1 if s.get("big") else .062, color="#ffd23f" if s.get("big") else "#ffffff", shadow=.8, letterSpacing=.02, maxWidth=.94 if s.get("big") else .86)))
        tl["markers"].append(dict(id=nid(), t=round(t, 3), label=f"{s['n']} {s['role']}")); t += d
    T["music"]["clips"].append(dict(id=nid(), assetId=board["music_id"], name="Score", start=0, duration=round(t, 3), volume=.34, duck=.55, fadeIn=.4, fadeOut=1.6))
    if o.get("progress_bar"): T["text"]["clips"].append(dict(id=nid(), kind="progress", name="Progress bar", start=0, duration=round(t, 3), y=.497, w=1, h=.006, style=dict(highlight="#ffd23f")))
    return tl

# ---------- project helpers
def load(pid):
    with session() as s:
        p = s.get(Project, pid)
        if not p: raise Fatal("This project was deleted")
        return p.dict()
def save(pid, **kw):
    with session() as s:
        p = s.get(Project, pid)
        if not p: raise Cancelled()
        step = kw.pop("step", None)
        for k, v in kw.items(): setattr(p, k, v)
        if step: p.steps = {**p.steps, step: now().isoformat()}
        p.updated_at = now()
def brand_of(p):
    with session() as s: b = s.get(Brand, p["brand_id"]) if p["brand_id"] else s.scalars(select(Brand)).first(); return content.brand_text(b), (b.data if b else {}) or {}
def performance_note():
    """Feed real results back into writing, only when there are enough to mean something."""
    from .db import Metric, Post
    with session() as s:
        rows = []
        for po in s.scalars(select(Post).where(Post.status == "published")):
            m = s.scalars(select(Metric).where(Metric.post_id == po.id).order_by(Metric.created_at.desc())).first()
            if m and m.data.get("views"): p = s.get(Project, po.project_id); rows.append((m.data["views"], m.data.get("avg_view_pct"), p.title, p.options.get("format")))
    if len(rows) < 4: return ""
    rows.sort(key=lambda r: -r[0]); return "Your published results. Best: " + "; ".join(f"{t} ({f}, {v} views)" for v, _, t, f in rows[:3]) + ". Weakest: " + "; ".join(f"{t} ({f}, {v} views)" for v, _, t, f in rows[-2:]) + "."

STEPS = ["research", "script", "check", "storyboard", "voice", "visuals", "audio", "assemble", "metadata", "render", "quality"]
@handler("pipeline", lane="pipeline", attempts=5)
def pipeline(ctx):
    """Resumable: each finished step is saved, so a pause or crash continues at the next unfinished one."""
    pid = ctx.project_id; until = ctx.payload.get("until", "quality"); redo = ctx.payload.get("redo", []); notes = ctx.payload.get("notes", ""); p = load(pid); gate = p["options"].get("approve_storyboard") and not ctx.payload.get("approved")
    if redo and not (p["steps"].get("_redo") == ctx.id):
        with session() as s: q = s.get(Project, pid); q.steps = {**{k: v for k, v in q.steps.items() if k not in redo}, "_redo": ctx.id}
        p = load(pid)
    brand, bd = brand_of(p); save(pid, status="working")
    for i, st in enumerate(STEPS):
        p = load(pid)
        if st not in p["steps"]:
            def prog(v, m=None, i=i): ctx.progress((i + v) / len(STEPS), m)
            ctx.progress(i / len(STEPS), {"research": "Reading sources", "script": "Writing the script", "check": "Checking facts and policy", "storyboard": "Planning shots", "voice": "Recording narration", "visuals": "Creating visuals", "audio": "Scoring", "assemble": "Editing", "metadata": "Writing titles and captions", "render": "Rendering", "quality": "Quality checks"}[st], True)
            globals()["st_" + st](pid, p, brand, bd, prog, notes)
        if st == until: break
        if st == "storyboard" and gate: save(pid, status="review"); return {"stopped": "storyboard"}
    p = load(pid); save(pid, status="ready" if "render" in p["steps"] else "draft")
    if aid := ctx.payload.get("automation_id"):
        from . import automation; automation.finish(pid, aid)
    return {"project_id": pid}

def st_research(pid, p, brand, bd, prog, notes):
    if is3d(p) and p["options"].get("tale", "original") == "original": return save(pid, research={"query": "", "sources": []}, step="research") # an invented story has nothing to look up
    with session() as s: t = s.get(Topic, p["topic_id"]) if p["topic_id"] else None; t = t.dict() if t else None
    q = p["options"].get("research_query") or (t or {}).get("title") or p["prompt"] or p["title"]
    if len(q.split()) > 8:
        d, _ = ai.run("query", "You turn a video brief into one encyclopedia search query of 2-5 words naming the main subject.", q[:1500], content.obj(query={"type": "string"}), pid); q = d["query"]
    found = research.gather(t, q, p["prompt"])
    if is3d(p) and p["options"].get("tale") == "fact" and not found: raise Fatal("No readable source was found, so the facts could not be checked. Paste a link to an article in the brief, or continue later: Wikipedia limits how often it can be asked")
    res = {"query": q, "sources": found}
    if is3d(p) and p["options"].get("tale") == "fact":
        res["facts"] = stories.mine(res, q, pid)
        if len(res["facts"]) < 4: raise Fatal(f"Only {len(res['facts'])} surprising, checkable facts were found, too few for a video worth watching. Paste a link to a detailed article in the brief")
    save(pid, research=res, step="research")
def st_script(pid, p, brand, bd, prog, notes):
    prior = " ".join(b["narration"] for b in p["script"]["beats"]) if p["script"] and notes else ""
    d = stories.write(p, brand, p["research"], notes, prior) if is3d(p) else content.write_script(p, brand, p["research"], notes, performance_note(), prior); save(pid, script=d, title=d["title"][:300] if p["options"].get("auto_title", True) else p["title"], step="script")
def st_check(pid, p, brand, bd, prog, notes):
    sc = p["script"]
    if is3d(p) and p["options"].get("tale") != "fact": return save(pid, script={**sc, "check": content.fact_check(p, sc, p["research"]) if p["options"].get("tale") == "known" else stories.review(p, sc)}, step="check")
    write = (lambda n, prior: stories.write(p, brand, p["research"], n, prior)) if is3d(p) else (lambda n, prior: content.write_script(p, brand, p["research"], n, prior=prior))
    basis = stories.proof(p["research"] or {}) if is3d(p) else p["research"]; ck = content.fact_check(p, sc, basis)
    bad = lambda k: [c["claim"] for c in k["claims"] if not c["supported"] and not c["from_brief"]]
    if bad(ck) and (p["research"] or {}).get("sources"):
        prog(.5, "Rewriting claims the sources do not support")
        new = write((notes + "\n" if notes else "") + "These claims have no support in the sources. Cut them or replace them with something the sources do say: " + "; ".join(bad(ck)), " ".join(b["narration"] for b in sc["beats"])); nk = content.fact_check(p, new, basis)
        if len(bad(nk)) < len(bad(ck)) and new["quality"]["score"] >= sc["quality"]["score"] - 14: sc, ck = new, nk
        if is3d(p) and bad(ck): sc, ck = stories.cut(sc, ck, bad(ck)) # a fact video says nothing it cannot back up
    save(pid, script={**sc, "check": ck}, step="check")
def st_storyboard(pid, p, brand, bd, prog, notes): save(pid, storyboard=stories.storyboard(p, p["script"], notes) if is3d(p) else content.storyboard(p, p["script"], brand, notes), step="storyboard")
def _scenes(pid, field, ids):
    with session() as s: p = s.get(Project, pid); b = json.loads(json.dumps(p.storyboard)); [x.update({field: ids[x["id"]]}) for x in b["scenes"] if x["id"] in ids]; p.storyboard = b
def st_voice(pid, p, brand, bd, prog, notes):
    todo = [s for s in p["storyboard"]["scenes"] if not s.get("voice_id")]; g = get_setting("generation"); o = p["options"]
    if todo: _scenes(pid, "voice_id", dict(zip([s["id"] for s in todo], generate.voices([dict(text=s["narration"], name=f"{p['title'][:50]} VO {s['n']}") for s in todo], o.get("voice") or bd.get("voice_id") or g["voice"], float(o.get("voice_speed") or g["voice_speed"]), pid, bd.get("pronunciations"), prog))))
    save(pid, step="voice")
def animate(pid, p, only=None, prog=None):
    b = p["storyboard"]; n = len(b["scenes"]); items = []
    with session() as s:
        for i, x in enumerate(b["scenes"]):
            if x["id"] in only if only else not x.get("asset_id"):
                v = s.get(Asset, x["voice_id"]); k = lead_in(i); items.append((x, scene_len(x, i, n, v.duration), [dict(w=w["w"], s=w["s"] + k, e=w["e"] + k) for w in v.words or []]))
    if items: ai.free_local_llm(); return stories.render(b, items, p["options"].get("aspect", "9:16"), p["options"].get("look", "block"), pid, prog, lambda x, i: _scenes(pid, "asset_id", {x["id"]: i}))
def st_visuals(pid, p, brand, bd, prog, notes):
    if is3d(p): animate(pid, p, prog=prog); return save(pid, step="visuals")
    b = p["storyboard"]; asp = p["options"].get("aspect", "9:16"); todo = [s for s in b["scenes"] if not s.get("asset_id")]; gen, used = [], set()
    for s in todo:
        aid = None
        if s["use_archive"] and s["archive_query"].strip() and p["options"].get("archive", True):
            try: aid = generate.archive(s["archive_query"], asp, pid, used)
            except Exception as e: research.log.warning("archive search failed: %s", e)
        if aid:
            with session() as q: used.add(q.get(Asset, aid).source_url)
            _scenes(pid, "asset_id", {s["id"]: aid})
        else: gen.append(s)
    if gen: # each image is saved as it lands, so an interruption loses at most one
        seed = generate.seed_of(pid)
        generate.images([dict(prompt=content.image_prompt(s, b), seed=seed + s["n"] + (generate.random.randrange(9999) if notes else 0), name=f"Scene {s['n']}: {s['visual']}"[:120]) for s in gen], asp, pid, on=prog, done=lambda k, i: _scenes(pid, "asset_id", {gen[k]["id"]: i}))
    prov = p["options"].get("video_provider")
    if prov and prov != "none":
        for s in load(pid)["storyboard"]["scenes"]:
            with session() as q: a = q.get(Asset, s["asset_id"])
            if a.kind != "image" or a.source != "ai": continue
            w, h = generate.GEN[asp]; data, loc, model = generate.VIDEO[prov](s["visual"] + ". " + s["camera"], media.full(a), w, h, min(8, s["duration"]), prog); o = media.new_path(".mp4"); o.write_bytes(data)
            _scenes(pid, "asset_id", {s["id"]: media.register(o, a.name, "video", source="ai", model=model, location=loc, license="See model licence", prompt=s["image_prompt"], project_id=pid).id})
    save(pid, step="visuals")
def st_audio(pid, p, brand, bd, prog, notes):
    b = p["storyboard"]
    with session() as s: tot = sum((s.get(Asset, x["voice_id"]).duration + .6) for x in b["scenes"]) + 1
    if not b.get("music_id"): save(pid, storyboard={**b, "music_id": generate.music(b["mood"], tot, pid, generate.seed_of(pid + b["mood"]))})
    save(pid, step="audio")
def st_assemble(pid, p, brand, bd, prog, notes):
    b = p["storyboard"]; need = {s["sfx"] for s in b["scenes"]} - {"none"} | {"whoosh"}
    fx = {k: generate.sfx(k) for k in need}
    with session() as s:
        ids = [x for c in b["scenes"] for x in (c["asset_id"], c["voice_id"])] + [b["music_id"]]; assets = {i: s.get(Asset, i).dict() for i in ids} | {"sfx:" + k: s.get(Asset, i).dict() for k, i in fx.items()}
    save(pid, timeline=build(p, assets), timeline_rev=p["timeline_rev"] + 1, step="assemble")
def st_metadata(pid, p, brand, bd, prog, notes): save(pid, meta=content.metadata(p, p["script"], p["research"], brand), step="metadata")
def st_render(pid, p, brand, bd, prog, notes):
    a = render(p, prog); th = thumbnail(p); save(pid, render_id=a.id, thumb_id=th, step="render")
def st_quality(pid, p, brand, bd, prog, notes): save(pid, qc=quality(p), step="quality")

# ---------- render
def refs(tl):
    ids = {c["assetId"] for t in tl["tracks"] for c in t["clips"] if c.get("assetId")}
    with session() as s: rows = {i: s.get(Asset, i) for i in ids}
    return {i: dict(path=str(media.full(a)), kind=a.kind, width=a.width, height=a.height) for i, a in rows.items() if a and media.full(a).exists()}, [i for i, a in rows.items() if not a or not media.full(a).exists()]
def node(job, on=None):
    with tempfile.NamedTemporaryFile("w", suffix=".json", dir=config.TMP, delete=False) as f: json.dump(job, f)
    err = tempfile.TemporaryFile("w+"); p = subprocess.Popen([str(config.ROOT / "node_modules/.bin/tsx"), str(config.ROOT / "renderer/render.ts"), f.name], env=config.child_env(), stdout=subprocess.PIPE, stderr=err, text=True); msg = None
    try:
        for line in p.stdout:
            m = json.loads(line)
            if m["event"] == "progress" and on: on(m["value"], m["message"])
            elif m["event"] == "error": msg = m["message"]
        p.wait()
    except BaseException: p.kill(); raise
    finally: Path(f.name).unlink(missing_ok=True)
    if p.returncode or msg: err.seek(0); raise RuntimeError("Render failed: " + (msg or err.read()[-600:]))
def render(p, on=None, scale=1.0, crf=19):
    tl = p["timeline"]; m, missing = refs(tl)
    if missing: raise Fatal(f"{len(missing)} media file(s) used on the timeline are missing. Replace them and export again.")
    if not any(t["clips"] for t in tl["tracks"]): raise Fatal("The timeline is empty")
    o = media.new_path(".mp4", config.RENDERS)
    try: node(dict(timeline=tl, assets=m, out=str(o), scale=scale, crf=crf), on)
    except BaseException: o.unlink(missing_ok=True); raise
    return media.register(o, f"{p['title']} ({int(tl['width']*scale)}x{int(tl['height']*scale)})", "video", role="render", source="render", model="Cutroom renderer", license="Yours", project_id=p["id"])
def thumbnail(p, t=None, text=None):
    tl = json.loads(json.dumps(p["timeline"])); m, _ = refs(tl); text = text if text is not None else (p["meta"] or {}).get("thumbnail_text", "")
    for x in tl["tracks"]:
        if x["type"] in ("text", "subtitle"): x["clips"] = []
    if text: next(x for x in tl["tracks"] if x["type"] == "text")["clips"] = [dict(id="th", kind="text", text=text, start=0, duration=9999, y=.16, style=dict(font="Anton", weight=400, size=.085, uppercase=True, color="#ffffff", outline="#000000", outlineWidth=.05, shadow=.8, maxWidth=.86, lineHeight=1.05))]
    o = media.new_path(".jpg"); node(dict(timeline=tl, assets=m, stills=[dict(t=t if t is not None else 1.2, out=str(o))]))
    return media.register(o, f"{p['title']} thumbnail", "image", role="thumbnail", source="render", license="Yours", project_id=p["id"]).id
@handler("render", lane="render", attempts=2)
def j_render(ctx):
    p = load(ctx.project_id); rev = p["timeline_rev"]; a = render(p, ctx.progress, float(ctx.payload.get("scale", 1)), int(ctx.payload.get("crf", 19))); save(p["id"], render_id=a.id); q = quality({**p, "render_id": a.id}); save(p["id"], qc={**q, "rev": rev}, status="ready"); return {"asset_id": a.id, "qc": q["ok"]}
@handler("thumbnail", lane="render", attempts=2)
def j_thumb(ctx): i = thumbnail(load(ctx.project_id), ctx.payload.get("t"), ctx.payload.get("text")); save(ctx.project_id, thumb_id=i); return {"asset_id": i}

def quality(p):
    """Measure the finished file rather than trusting the plan."""
    with session() as s: a = s.get(Asset, p["render_id"]); path = media.full(a)
    tl = p["timeline"]; pr = media.probe(path); C = []; add = lambda n, ok, d, warn=False: C.append(dict(name=n, status="pass" if ok else "warn" if warn else "fail", detail=d))
    exp = max(c["start"] + c["duration"] for t in tl["tracks"] for c in t["clips"])
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vf", "blackdetect=d=0.4:pix_th=0.06,freezedetect=n=-60dB:d=5", "-af", "ebur128=peak=true,silencedetect=n=-45dB:d=2.5", "-f", "null", "-"], capture_output=True, text=True).stderr
    blk = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r); add("Black frames", not blk, "None found" if not blk else "Black from " + ", ".join(f"{float(x):.1f}s to {float(y):.1f}s" for x, y in blk))
    miss = refs(tl)[1]; add("Missing media", not miss, "All files present" if not miss else f"{len(miss)} missing")
    if pr["has_audio"]:
        pk = [float(x) for x in re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)]; lu = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); add("Audio clipping", not pk or pk[-1] <= -.5, f"True peak {pk[-1] if pk else '?'} dBFS"); L = float(lu[-1]) if lu else -99; add("Loudness", -17 < L < -11, f"{L} LUFS, target -14", True)
        sil = re.findall(r"silence_duration: ([\d.]+)", r); add("Silence", not sil, "No long gaps" if not sil else f"{len(sil)} gap(s) over 2.5 s", True); dv = abs(pr["audio_duration"] - pr["video_duration"]); add("Audio and video sync", dv < .12, f"Streams differ by {dv*1000:.0f} ms")
    else: add("Audio", False, "The export has no sound", True)
    caps = sorted((c for t in tl["tracks"] if t["type"] == "subtitle" for c in t["clips"]), key=lambda c: c["start"]); bad = [c for c, n in zip(caps, caps[1:]) if c["start"] + c["duration"] > n["start"] + .05] + [c for c in caps if c["start"] + c["duration"] > exp + .05]
    fast = [c for c in caps if len(c.get("name", "")) / max(.1, c["duration"]) > 32]; add("Caption timing", not bad, f"{len(caps)} captions" + (f", {len(bad)} overlap" if bad else ", no overlaps")); 
    if caps: add("Caption reading speed", len(fast) <= len(caps) * .1, f"{len(fast)} too fast to read" if fast else "Comfortable", True)
    k = pr["width"] / tl["width"]; add("Aspect ratio", abs(pr["width"] / pr["height"] - tl["width"] / tl["height"]) < .01, f"{pr['width']}x{pr['height']}"); add("Resolution", min(pr["width"], pr["height"]) >= 1080 or k < .99, f"{pr['width']}x{pr['height']}", True)
    add("Duration", abs(pr["duration"] - exp) < .15, f"{pr['duration']:.2f}s, timeline {exp:.2f}s"); frz = re.findall(r"freeze_duration: ([\d.]+)", r); add("Frozen picture", not frz, "None" if not frz else f"{len(frz)} still section(s) over 5 s", True)
    main = sorted((c for t in tl["tracks"] if t["type"] == "video" for c in t["clips"]), key=lambda c: c["start"]); gaps = [n["start"] - (c["start"] + c["duration"]) for c, n in zip(main, main[1:]) if n["start"] - (c["start"] + c["duration"]) > .04]; rep = [1 for x, y in zip(main, main[1:]) if x.get("assetId") == y.get("assetId") and x.get("sceneId") != y.get("sceneId")]
    add("Scene continuity", not gaps and not rep, "Shots connect" if not gaps and not rep else f"{len(gaps)} gap(s), {len(rep)} repeated shot(s)", True)
    cl = ((p.get("script") or {}).get("check") or {}).get("claims", []); un = [c["claim"] for c in cl if not c["supported"]]
    if cl: add("Source support", not un, f"{len(cl)} claims quoted from sources" if not un else "Not found in the sources: " + " / ".join(un)[:400], True)
    return dict(ok=not any(c["status"] == "fail" for c in C), checks=C, asset_id=a.id, rev=p["timeline_rev"], at=now().isoformat())
@handler("scene_image", lane="gpu", attempts=2)
def j_scene(ctx):
    """Reshoot one scene and swap it everywhere it appears on the timeline."""
    pid = ctx.project_id; p = load(pid); b = p["storyboard"]; s = next(x for x in b["scenes"] if x["id"] == ctx.payload["scene"]); pr = ctx.payload["prompt"]
    if is3d(p) and not s.get("voice_id"): raise Fatal("Record the narration first. 3D scenes are timed to the words")
    if is3d(p): i = animate(pid, p, [s["id"]], ctx.progress)[s["id"]]
    else: i = generate.images([dict(prompt=content.image_prompt({**s, "image_prompt": pr}, b), name=f"Scene {s['n']}")], p["options"].get("aspect", "9:16"), pid, on=ctx.progress)[0]
    with session() as q:
        x = q.get(Project, pid); nb = json.loads(json.dumps(x.storyboard)); [c.update(asset_id=i, image_prompt=pr) for c in nb["scenes"] if c["id"] == s["id"]]; x.storyboard = nb
        if x.timeline:
            t = json.loads(json.dumps(x.timeline)); [c.update(assetId=i, fit="cover") or c.pop("bgBlur", None) for tr in t["tracks"] if tr["type"] == "video" for c in tr["clips"] if c.get("sceneId") == s["id"]]; x.timeline = t; x.timeline_rev += 1
    return {"asset_ids": [i]}
