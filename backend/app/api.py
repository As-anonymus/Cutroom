import asyncio, logging, re, shutil, uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, UploadFile, WebSocket
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from . import ai, assemble, automation, config, content, firstrun, generate, media, publish, research, security as sec, stories, synth
from .db import DEFAULTS, AICall, Account, Asset, Audit, Automation, Base, Brand, Job, Metric, Post, Project, ProviderState, Secret, Topic, User, engine, get_setting, now, session, set_setting
from .jobs import HANDLERS, enqueue

app = FastAPI(title="Cutroom", docs_url=None, redoc_url=None, openapi_url=None)
pub = APIRouter(prefix="/api"); r = APIRouter(prefix="/api", dependencies=[Depends(sec.current)]); adm = APIRouter(prefix="/api", dependencies=[Depends(sec.owner)])
SECRET_KEYS = {"anthropic_api_key", "openai_compatible_key", "youtube_api_key", "reddit_client_id", "reddit_client_secret", "replicate_token"} | {c for p in publish.PLATFORMS.values() for c in p["creds"]}

@app.middleware("http")
async def headers(req, nxt):
    res = await nxt(req); res.headers.update({"x-content-type-options": "nosniff", "referrer-policy": "same-origin", "x-frame-options": "DENY", "content-security-policy": "default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; connect-src 'self' ws: wss:; frame-ancestors 'none'"}); return res
@app.exception_handler(ValueError)
async def bad(_, e): return JSONResponse({"detail": str(e)}, 400)
def found(s, M, i):
    x = s.get(M, i)
    if not x: raise HTTPException(404, f"{M.__name__} not found")
    return x

# ---------- account
class Cred(BaseModel): email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+$"); password: str = Field(min_length=10, max_length=200); name: str = Field("", max_length=120)
def cookie(res, t): res.set_cookie("cutroom", t, max_age=30 * 86400, httponly=True, samesite="lax", secure=config.PUBLIC_URL.startswith("https"))
@pub.get("/me")
def me(req: Request):
    u = sec.user_for(req.cookies.get("cutroom"))
    with session() as s: n = s.scalar(select(func.count()).select_from(User))
    return {"user": u and u.dict("pw_hash"), "setup": n == 0}
@pub.post("/setup")
def setup(c: Cred, req: Request, res: Response):
    sec.limiter.hit("setup", 5, 60)
    if req.headers.get("x-cutroom") != "1": raise HTTPException(403)
    with session() as s:
        if s.scalar(select(func.count()).select_from(User)): raise HTTPException(409, "This workspace already has an owner")
        u = User(email=c.email.lower(), name=c.name, pw_hash=sec.hash_pw(c.password), role="owner"); s.add(u); s.flush(); cookie(res, sec.new_login(s, u))
    sec.audit(c.email, "workspace created"); return {"ok": True}
@pub.post("/login")
def login(c: Cred, req: Request, res: Response):
    ip = req.client.host if req.client else "?"; sec.limiter.hit(f"login:{ip}", 8, 60); sec.limiter.hit(f"login:{c.email.lower()}", 8, 300)
    if req.headers.get("x-cutroom") != "1": raise HTTPException(403)
    with session() as s:
        u = s.scalars(select(User).where(User.email == c.email.lower())).first()
        good = sec.check_pw(u.pw_hash if u else None, c.password)
        if good: cookie(res, sec.new_login(s, u))
    sec.audit(c.email, "signed in" if good else "failed sign-in", ip)
    if not good: raise HTTPException(401, "Email or password is wrong")
    return {"ok": True}
@r.post("/logout")
def logout(req: Request, res: Response): sec.end_login(req.cookies.get("cutroom")); res.delete_cookie("cutroom"); return {"ok": True}
@adm.get("/users")
def users():
    with session() as s: return [u.dict("pw_hash") for u in s.scalars(select(User))]
@adm.post("/users")
def add_user(c: Cred):
    with session() as s:
        if s.scalars(select(User).where(User.email == c.email.lower())).first(): raise HTTPException(409, "That email already has access")
        s.add(User(email=c.email.lower(), name=c.name, pw_hash=sec.hash_pw(c.password)))
    return {"ok": True}

# ---------- topics
@r.get("/topics")
def topics(q: str = "", days: int = 7):
    with session() as s:
        x = select(Topic).where(Topic.researched_at > now() - timedelta(days=days), Topic.status != "dismissed").order_by(Topic.score.desc()).limit(150)
        if q: x = x.where(Topic.title.ilike(f"%{q}%"))
        return [t.dict() for t in s.scalars(x)]
@r.post("/topics/scan")
def scan(): return {"job": enqueue("research", {}, dedupe=True)}
class TopicPatch(BaseModel): status: str = Field(pattern="^(new|saved|dismissed)$")
@r.patch("/topics/{i}")
def patch_topic(i: str, b: TopicPatch):
    with session() as s: found(s, Topic, i).status = b.status
    return {"ok": True}

# ---------- projects
class Options(BaseModel):
    format: str = "mini documentary"; duration: int = Field(40, ge=10, le=180); aspect: str = Field("9:16", pattern="^(9:16|16:9|1:1|4:5)$"); style: str = Field("", max_length=400); tone: str = Field("", max_length=200); language: str = Field("English", max_length=40)
    voice: str | None = None; voice_speed: float | None = Field(None, ge=.6, le=1.6); captions: str = "bold"; archive: bool = True; approve_storyboard: bool = False; progress_bar: bool = False; video_provider: str = "none"
    visuals: str = Field("images", pattern="^(images|3d)$"); look: str = Field("block", pattern="^(block|clay)$"); tale: str = Field("original", pattern="^(original|known|fact)$")
class NewProject(BaseModel): title: str = Field("", max_length=300); prompt: str = Field("", max_length=6000); topic_id: str | None = None; brand_id: str | None = None; campaign: str = Field("", max_length=120); options: Options = Options(); mode: str = Field("generate", pattern="^(generate|blank)$")
LIST_SKIP = ("timeline", "research", "script", "storyboard")
@r.get("/projects")
def projects():
    with session() as s:
        out = []
        for p in s.scalars(select(Project).order_by(Project.updated_at.desc()).limit(200)): out.append({**p.dict(*LIST_SKIP), "cover": p.thumb_id or next((x["asset_id"] for x in (p.storyboard or {}).get("scenes", []) if x.get("asset_id")), None) or p.render_id or next((c["assetId"] for t in (p.timeline or {}).get("tracks", []) if t["type"] in ("video", "overlay") for c in t["clips"] if c.get("assetId")), None), "scenes": len((p.storyboard or {}).get("scenes", []))})
        return out
@r.post("/projects")
def new_project(b: NewProject):
    with session() as s:
        t = found(s, Topic, b.topic_id) if b.topic_id else None
        if b.mode == "generate" and not (b.prompt.strip() or t): raise HTTPException(400, "Describe the video or pick a topic")
        if b.options.format not in content.FORMATS or b.options.captions not in assemble.CAPTIONS: raise HTTPException(400, "Unknown format or caption style")
        prompt = b.prompt or f"{t.title}. " + (f"Angle: {t.insight['angle']}" if t.insight else "") if t else b.prompt
        p = Project(title=b.title or (t.title if t else b.prompt[:80]) or "Untitled", prompt=prompt, topic_id=b.topic_id, brand_id=b.brand_id, campaign=b.campaign, options=b.options.model_dump())
        if b.mode == "blank": p.timeline = assemble.blank(b.options.aspect)
        else: p.status = "queued"
        if t: t.status = "used"
        s.add(p); s.flush(); job = enqueue("pipeline", {}, p.id, s=s) if b.mode == "generate" else None; return {"id": p.id, "job": job}
@r.get("/projects/{i}")
def project(i: str):
    with session() as s: return found(s, Project, i).dict()
class ProjectPatch(BaseModel): title: str | None = Field(None, min_length=1, max_length=300); options: Options | None = None; storyboard: dict | None = None; meta: dict | None = None; campaign: str | None = None; thumb_id: str | None = None
@r.patch("/projects/{i}")
def patch_project(i: str, b: ProjectPatch):
    with session() as s:
        p = found(s, Project, i)
        for k, v in b.model_dump(exclude_unset=True).items():
            if v is not None: setattr(p, k, v)
        if b.title: p.options = {**p.options, "auto_title": False}
        return p.dict("timeline")
@r.delete("/projects/{i}")
def del_project(i: str, u=Depends(sec.current)):
    with session() as s:
        p = found(s, Project, i); live = s.scalars(select(Post).where(Post.project_id == i, Post.status.in_(["scheduled", "publishing"]))).first()
        if live: raise HTTPException(409, "Unschedule this project's posts first")
        s.execute(update(Job).where(Job.project_id == i, Job.status.in_(["queued", "paused", "running"])).values(status="cancelled")); s.execute(update(Asset).where(Asset.project_id == i).values(project_id=None)); title = p.title; s.delete(p)
    sec.audit(u.email, "project deleted", title); return {"ok": True}
class Tl(BaseModel): rev: int; timeline: dict
def check_tl(t):
    if len(str(t)) > 6_000_000: raise HTTPException(413, "Timeline is too large")
    try:
        assert 16 <= t["width"] <= 4096 and 16 <= t["height"] <= 4096 and 1 <= t["fps"] <= 60
        for tr in t["tracks"]:
            for c in tr["clips"]: assert isinstance(c["id"], str) and 0 <= c["start"] < 7200 and 0 < c["duration"] < 7200 and .1 <= c.get("speed", 1) <= 8
    except (KeyError, TypeError, AssertionError): raise HTTPException(400, "Timeline is not valid")
@r.put("/projects/{i}/timeline")
def put_tl(i: str, b: Tl):
    check_tl(b.timeline)
    with session() as s:
        n = s.execute(update(Project).where(Project.id == i, Project.timeline_rev == b.rev).values(timeline=b.timeline, timeline_rev=b.rev + 1, updated_at=now())).rowcount
        if not n: found(s, Project, i); raise HTTPException(409, "This project changed somewhere else. Reload to get the latest version.")
    return {"rev": b.rev + 1}
class Run(BaseModel): action: str = Field(pattern="^(resume|approve|script|storyboard|visuals|voice|assemble|metadata)$"); notes: str = Field("", max_length=3000)
REDO = {"script": ["script", "check", "storyboard", "voice", "visuals", "audio", "assemble", "metadata", "render", "quality"], "storyboard": ["storyboard", "voice", "visuals", "audio", "assemble", "render", "quality"], "visuals": ["visuals", "assemble", "render", "quality"], "voice": ["voice", "audio", "assemble", "render", "quality"], "assemble": ["assemble", "render", "quality"], "metadata": ["metadata"]}
def busy(s, i): return s.scalars(select(Job).where(Job.project_id == i, Job.type.in_(["pipeline"]), Job.status.in_(["queued", "running"]))).first()
@r.post("/projects/{i}/run")
def run(i: str, b: Run):
    with session() as s:
        p = found(s, Project, i)
        if busy(s, i): raise HTTPException(409, "This project is already being generated")
        s.execute(update(Job).where(Job.project_id == i, Job.type == "pipeline", Job.status == "paused").values(status="cancelled"))
        if b.action in ("visuals", "voice") and p.storyboard: f = "asset_id" if b.action == "visuals" else "voice_id"; p.storyboard = {**p.storyboard, "scenes": [{**x, f: None} for x in p.storyboard["scenes"]], **({"music_id": None} if f == "voice_id" else {})}
        redo = REDO.get(b.action, [])
        if b.action == "voice" and p.storyboard and p.options.get("visuals") == "3d": p.storyboard = {**p.storyboard, "scenes": [{**x, "asset_id": None} for x in p.storyboard["scenes"]]}; redo = [*redo, "visuals"] # 3D scenes are timed to the words
        return {"job": enqueue("pipeline", {"redo": redo, "notes": b.notes, "approved": b.action != "script" and b.action != "storyboard"}, i, s=s)}
class SceneRun(BaseModel): scene: str; prompt: str = Field(max_length=2000)
@r.post("/projects/{i}/scene-image")
def scene_image(i: str, b: SceneRun):
    with session() as s:
        p = found(s, Project, i); 
        if not any(x["id"] == b.scene for x in (p.storyboard or {}).get("scenes", [])): raise HTTPException(404, "Scene not found")
        return {"job": enqueue("scene_image", b.model_dump(), i, s=s)}
class Render(BaseModel): scale: float = Field(1, ge=.25, le=2); crf: int = Field(19, ge=12, le=32)
@r.post("/projects/{i}/render")
def do_render(i: str, b: Render):
    with session() as s: found(s, Project, i)
    return {"job": enqueue("render", b.model_dump(), i, priority=5, dedupe=True)}
class Thumb(BaseModel): t: float | None = Field(None, ge=0); text: str | None = Field(None, max_length=80)
@r.post("/projects/{i}/thumbnail")
def thumb(i: str, b: Thumb): return {"job": enqueue("thumbnail", b.model_dump(), i, priority=5)}
@r.get("/projects/{i}/captions.srt")
def srt(i: str):
    with session() as s: p = found(s, Project, i); return Response(publish.srt(p.timeline or {"tracks": []}), media_type="application/x-subrip", headers={"content-disposition": 'attachment; filename="captions.srt"'})
class Cap(BaseModel): asset_id: str; offset: float = 0; inpoint: float = 0; duration: float; preset: str = "bold"
@r.post("/captions")
def caps(b: Cap):
    with session() as s: a = found(s, Asset, b.asset_id)
    if not a.words: raise HTTPException(409, "Transcribe this clip first")
    w = [dict(w=x["w"], s=x["s"] - b.inpoint, e=x["e"] - b.inpoint) for x in a.words if x["s"] >= b.inpoint and x["e"] <= b.inpoint + b.duration + .05]
    return assemble.caption_clips(w, b.offset, b.preset, b.duration)

# ---------- assets
@r.get("/assets")
def assets(kind: str = "", role: str = "", q: str = "", project: str = "", source: str = "", limit: int = 200):
    with session() as s:
        x = select(Asset).order_by(Asset.created_at.desc()).limit(min(limit, 500))
        for c, v in ((Asset.kind, kind), (Asset.role, role), (Asset.source, source), (Asset.project_id, project)): x = x.where(c == v) if v else x
        if q: x = x.where(or_(Asset.name.ilike(f"%{q}%"), Asset.prompt.ilike(f"%{q}%")))
        return [a.dict("path", "words", "peaks") for a in s.scalars(x)]
class Ids(BaseModel): ids: list[str] = Field(max_length=2000)
@r.post("/assets/lookup")
def lookup(b: Ids):
    with session() as s: return [a.dict("path") for a in s.scalars(select(Asset).where(Asset.id.in_(b.ids)))]
@r.post("/assets/upload")
async def upload(file: UploadFile, project_id: str | None = None):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in media.MIME: raise HTTPException(415, "Use MP4, MOV, WebM, PNG, JPG, WebP, WAV, MP3, M4A, OGG or FLAC")
    p = media.new_path(ext); n = 0
    try:
        with open(p, "wb") as f:
            while b := await file.read(1 << 20):
                n += len(b)
                if n > config.MAX_UPLOAD: raise HTTPException(413, "That file is too large")
                f.write(b)
        a = await asyncio.to_thread(media.register, p, Path(file.filename).name, None, None, source="upload", license="Provided by you", project_id=project_id); return a.dict("path")
    except BaseException: p.unlink(missing_ok=True); raise
class AssetPatch(BaseModel): name: str | None = Field(None, min_length=1, max_length=300); favorite: bool | None = None
@r.patch("/assets/{i}")
def patch_asset(i: str, b: AssetPatch):
    with session() as s: a = found(s, Asset, i); [setattr(a, k, v) for k, v in b.model_dump(exclude_none=True).items()]; return a.dict("path")
def used_in(s, i): return [p.title for p in s.scalars(select(Project)) if i in (p.render_id, p.thumb_id) or any(c.get("assetId") == i for t in (p.timeline or {}).get("tracks", []) for c in t["clips"]) or any(i in (x.get("asset_id"), x.get("voice_id")) for x in (p.storyboard or {}).get("scenes", []))]
@r.delete("/assets/{i}")
def del_asset(i: str):
    with session() as s:
        a = found(s, Asset, i)
        if u := used_in(s, i): raise HTTPException(409, f"In use by {u[0]}" + (f" and {len(u)-1} more" if len(u) > 1 else ""))
        path = media.full(a); s.delete(a)
    path.unlink(missing_ok=True); (config.THUMBS / f"{i}.jpg").unlink(missing_ok=True); return {"ok": True}
@r.get("/media/{i}")
def file(i: str, download: bool = False):
    with session() as s: a = found(s, Asset, i)
    p = media.full(a)
    if not p.exists(): raise HTTPException(404, "The file is missing from disk")
    return FileResponse(p, media_type=a.mime, headers={"cache-control": "private, max-age=86400"}, filename=re.sub(r"[^\w .-]", "", a.name)[:80] + p.suffix if download else None)
@r.get("/thumb/{i}")
def thumb_file(i: str):
    p = config.THUMBS / f"{i}.jpg"
    if not re.fullmatch(r"[0-9a-f]{16}", i) or not p.exists(): raise HTTPException(404)
    return FileResponse(p, headers={"cache-control": "private, max-age=86400"})

# ---------- jobs
GEN = {"gen_images", "gen_video", "gen_voice", "gen_music", "gen_sfx", "transcribe", "matte", "enhance"}
def job_out(j):
    """Payloads stay on the server; a download only says which model it is for."""
    return {**j.dict("payload"), **({"model": j.payload.get("model")} if j.type == "fetch_model" else {})}
class NewJob(BaseModel): type: str; payload: dict = {}; project_id: str | None = None
@r.post("/jobs")
def new_job(b: NewJob):
    if b.type not in GEN: raise HTTPException(400, "Unknown job type")
    if len(str(b.payload)) > 20000: raise HTTPException(413, "Request is too large")
    if b.type in ("gen_images", "gen_video") and not str(b.payload.get("prompt", "")).strip() or b.type == "gen_voice" and not str(b.payload.get("text", "")).strip(): raise HTTPException(400, "Write a prompt first")
    return {"job": enqueue(b.type, b.payload, b.project_id, 3)}
@r.get("/jobs")
def jobs(project: str = "", active: bool = False, limit: int = 60):
    with session() as s:
        x = select(Job).order_by(Job.created_at.desc()).limit(min(limit, 200))
        if project: x = x.where(Job.project_id == project)
        if active: x = x.where(Job.status.in_(["queued", "running", "paused"]))
        return [job_out(j) for j in s.scalars(x)]
@r.post("/jobs/{i}/{act}")
def job_act(i: str, act: str):
    with session() as s:
        j = found(s, Job, i)
        if act == "cancel" and j.status in ("queued", "running", "paused"):
            j.status = "cancelled"
            if j.type == "pipeline" and j.project_id and (p := s.get(Project, j.project_id)): p.status = "draft"
            if j.type == "publish" and (po := s.get(Post, j.payload.get("post_id"))): po.status, po.error = "failed", "Cancelled. Check the platform before retrying: an upload may have started."
        elif act == "retry" and j.status in ("failed", "cancelled", "paused"):
            j.status, j.run_after, j.attempts, j.error = "queued", now(), 0, ""
            if j.type == "publish" and (po := s.get(Post, j.payload.get("post_id"))): po.status = "publishing"
        else: raise HTTPException(409, f"This job is {j.status}")
        return {"ok": True}
@app.websocket("/api/ws")
async def ws(sock: WebSocket):
    o = sock.headers.get("origin", "")
    if not await asyncio.to_thread(sec.user_for, sock.cookies.get("cutroom")) or (o and o.split("//")[-1] != sock.headers.get("host") and not re.match(r"https?://(localhost|127\.0\.0\.1)(:\d+)?$", o)): await sock.close(4401); return
    await sock.accept(); seen = {}
    def poll():
        with session() as s: return [job_out(j) for j in s.scalars(select(Job).where(or_(Job.status.in_(["queued", "running", "paused"]), Job.updated_at > now() - timedelta(seconds=20))).limit(200))]
    async def push():
        while True:
            ch = [j for j in await asyncio.to_thread(poll) if seen.get(j["id"]) != (k := (j["status"], j["progress"], j["message"], j["error"])) and not seen.update({j["id"]: k})]
            if ch: await sock.send_json({"jobs": ch})
            await asyncio.sleep(.7)
    t = asyncio.create_task(push())
    try:
        while True: await sock.receive_text()
    except Exception: pass
    finally: t.cancel()

# ---------- posts
class PostIn(BaseModel):
    project_id: str; platform: str; account_id: str | None = None; title: str = Field("", max_length=300); caption: str = Field("", max_length=5000); hashtags: list[str] = Field([], max_length=30); privacy: str = "private"; thumb_id: str | None = None; options: dict = {}; scheduled_at: datetime | None = None; action: str = Field("draft", pattern="^(draft|schedule|now)$")
def apply_post(s, p, b, u):
    if b.platform not in publish.PLATFORMS: raise HTTPException(400, "Unknown platform")
    pr = found(s, Project, b.project_id); p.project_id, p.platform = pr.id, b.platform
    for k in ("account_id", "title", "caption", "hashtags", "privacy", "options"): setattr(p, k, getattr(b, k))
    p.thumb_id = b.thumb_id or pr.thumb_id; p.asset_id = pr.render_id; p.scheduled_at = b.scheduled_at; p.error = ""; p.status = "draft"
    if b.action != "draft":
        if bad := publish.preflight(p): raise HTTPException(400, ". ".join(bad))
        if b.action == "schedule" and (not b.scheduled_at or b.scheduled_at.tzinfo is None or b.scheduled_at < now()): raise HTTPException(400, "Pick a time in the future")
        if b.action == "now": p.scheduled_at = now()
        p.status = "scheduled"
    s.add(p); s.flush(); return p
@r.get("/posts")
def posts():
    with session() as s:
        t = dict(s.execute(select(Project.id, Project.title)).all()); return [{**p.dict("remote"), "project_title": t.get(p.project_id)} for p in s.scalars(select(Post).order_by(Post.created_at.desc()).limit(500))]
@r.post("/posts")
def add_post(b: PostIn, u=Depends(sec.current)):
    with session() as s: p = apply_post(s, Post(), b, u); out = p.dict("remote")
    if b.action != "draft": sec.audit(u.email, "post " + b.action, f"{b.platform}: {b.title}")
    return out
@r.put("/posts/{i}")
def put_post(i: str, b: PostIn, u=Depends(sec.current)):
    with session() as s:
        p = found(s, Post, i)
        if p.status in ("publishing", "published"): raise HTTPException(409, f"This post is already {p.status}")
        out = apply_post(s, p, b, u).dict("remote")
    if b.action != "draft": sec.audit(u.email, "post " + b.action, f"{b.platform}: {b.title}")
    return out
class Move(BaseModel): scheduled_at: datetime
@r.post("/posts/{i}/move")
def move(i: str, b: Move):
    if b.scheduled_at.tzinfo is None or b.scheduled_at < now(): raise HTTPException(400, "Pick a time in the future")
    with session() as s:
        if not s.execute(update(Post).where(Post.id == i, Post.status.in_(["scheduled", "draft"])).values(scheduled_at=b.scheduled_at)).rowcount: raise HTTPException(409, "This post can no longer be moved")
    return {"ok": True}
@r.delete("/posts/{i}")
def del_post(i: str):
    with session() as s:
        p = found(s, Post, i)
        if p.status in ("publishing", "published"): raise HTTPException(409, "Published posts must be removed on the platform itself")
        s.delete(p)
    return {"ok": True}
@r.get("/posts/{i}/package")
def package(i: str):
    p = config.RENDERS / f"export-{i}.zip"
    if not re.fullmatch(r"[0-9a-f]{16}", i) or not p.exists(): raise HTTPException(404)
    return FileResponse(p, filename="post-package.zip")

# ---------- integrations
@r.get("/integrations")
def integrations():
    with session() as s: have = set(s.scalars(select(Secret.key))); ac = [a.dict() for a in s.scalars(select(Account))]
    return {"platforms": {k: {**{x: v[x] for x in ("name", "creds", "privacy", "limit", "max_s")}, "configured": all(sec.get_secret(c) for c in v["creds"]), "redirect": publish.redirect(k) if k != "export" else None} for k, v in publish.PLATFORMS.items()}, "accounts": ac, "secrets": {k: k in have or bool(sec.get_secret(k)) for k in SECRET_KEYS}, "comfyui": get_setting("comfyui") or {}, "replicate": get_setting("replicate") or {}, "acestep": get_setting("acestep") or {}}
class Sec(BaseModel): value: str = Field(max_length=4000)
@adm.put("/secrets/{k}")
def put_secret(k: str, b: Sec, u=Depends(sec.owner)):
    if k not in SECRET_KEYS: raise HTTPException(404)
    sec.set_secret(k, b.value.strip()); sec.audit(u.email, "credential " + ("saved" if b.value.strip() else "removed"), k); return {"ok": True}
@adm.get("/oauth/{p}/start")
def start(p: str, u=Depends(sec.owner)):
    if p not in publish.PLATFORMS or p == "export": raise HTTPException(404)
    return {"url": publish.auth_url(p, u.id)}
@app.get("/api/oauth/{p}/callback")
def callback(p: str, req: Request, state: str = "", code: str = "", error: str = "", error_description: str = ""):
    from urllib.parse import quote
    u = sec.user_for(req.cookies.get("cutroom"))
    if not u or u.role != "owner": return RedirectResponse("/")
    if error or not code: return RedirectResponse("/integrations?error=" + quote(error_description or error or "Sign-in was cancelled"))
    try: got = publish.finish(state, code, u.id)
    except InvalidToken: return RedirectResponse("/integrations?error=" + quote("That sign-in link expired. Start again."))
    except Exception as e: return RedirectResponse("/integrations?error=" + quote(str(e)[:200]))
    sec.audit(u.email, "account connected", str(got)); return RedirectResponse("/integrations?connected=" + quote(", ".join(g[1] for g in got)))
@adm.delete("/accounts/{i}")
def del_acc(i: str, u=Depends(sec.owner)):
    with session() as s: a = found(s, Account, i); n = a.name; s.execute(update(Post).where(Post.account_id == i, Post.status == "scheduled").values(status="draft", error="The account was disconnected")); s.delete(a)
    sec.audit(u.email, "account disconnected", n); return {"ok": True}

# ---------- AI
@r.get("/ai")
def ai_info():
    pr = {**DEFAULTS["providers"], **get_setting("providers")}; cli = ai.claude_status(pr["claude_cli"]); loc = ai.models()
    with session() as s:
        st = {x.name: x.dict() for x in s.scalars(select(ProviderState))}; week = now() - timedelta(days=7); us = {n: dict(calls=c, tokens_in=i or 0, tokens_out=o or 0) for n, c, i, o in s.execute(select(AICall.provider, func.count(), func.sum(AICall.tokens_in), func.sum(AICall.tokens_out)).where(AICall.created_at > week).group_by(AICall.provider))}
    av = {"claude_cli": (cli["logged_in"], "Signed in" if cli["logged_in"] else "Installed, not signed in" if cli["installed"] else "Not installed"), "ollama": (pr["ollama"]["model"] in loc, "Ready" if pr["ollama"]["model"] in loc else f"{pr['ollama']['model']} not downloaded" if loc else "Not running or no models"), "anthropic_api": (bool(sec.get_secret("anthropic_api_key")), "Key saved" if sec.get_secret("anthropic_api_key") else "No key"), "openai_compatible": (bool(pr["openai_compatible"].get("base_url")), "Configured" if pr["openai_compatible"].get("base_url") else "Not configured")}
    return {"stage": stories.CAT, "providers": [dict(id=k, name=ai.LABEL[k], paid=k in ai.PAID, **pr[k], available=av[k][0], detail=av[k][1], state=st.get(k), usage=us.get(k)) for k in ai.ADAPTERS], "routes": get_setting("routes"), "local_models": loc, "allow_paid": get_setting("allow_paid"), "weekly_threshold": get_setting("weekly_threshold"), "ops": ["query", "discover", "script", "check", "storyboard", "metadata"], "registry": generate.REGISTRY, "voices": generate.VOICES, "sfx": list(synth.SFX_LEN), "moods": list(synth.MOODS), "formats": content.FORMATS, "captions": assemble.CAPTIONS, "generation": get_setting("generation")}
@r.get("/setup-status")
def setup_status(): return firstrun.status()
@adm.post("/models/{k}/download")
def model_download(k: str):
    if k not in firstrun.MODELS: raise HTTPException(404, "Unknown model")
    return {"job": enqueue("fetch_model", {"model": k}, dedupe=True)}
@r.get("/ai/calls")
def calls(project: str = ""):
    with session() as s: x = select(AICall).order_by(AICall.created_at.desc()).limit(100); return [c.dict() for c in s.scalars(x.where(AICall.project_id == project) if project else x)]
EDITABLE = {"allow_paid": bool, "providers": dict, "routes": dict, "weekly_threshold": float, "generation": dict, "research": dict, "safety": dict, "comfyui": dict, "replicate": dict, "acestep": dict}
@r.get("/settings")
def settings(): return {k: get_setting(k) for k in EDITABLE}
@adm.put("/settings/{k}")
def put_setting(k: str, b: dict, u=Depends(sec.owner)):
    if k not in EDITABLE: raise HTTPException(404)
    v = b.get("value")
    if EDITABLE[k] is float and isinstance(v, int): v = float(v)
    if not isinstance(v, EDITABLE[k]) or k == "weekly_threshold" and not .1 <= v <= .99: raise HTTPException(400, "That value is not valid")
    for url in [v.get("url"), v.get("base_url")] + v.get("feeds", []) if isinstance(v, dict) else []:
        if url and not re.match(r"https?://[^\s]+$", url): raise HTTPException(400, f"{url} is not a web address")
    set_setting(k, v); sec.audit(u.email, "setting changed", k); return {"ok": True}
@adm.get("/audit")
def audits():
    with session() as s: return [a.dict() for a in s.scalars(select(Audit).order_by(Audit.id.desc()).limit(200))]

class BrandIn(BaseModel): name: str = Field(min_length=1, max_length=120); data: dict = {}
@r.get("/brands")
def brands():
    with session() as s: return [b.dict() for b in s.scalars(select(Brand).order_by(Brand.created_at))]
@r.post("/brands")
def add_brand(b: BrandIn):
    with session() as s: x = Brand(name=b.name, data=b.data); s.add(x); s.flush(); return x.dict()
@r.put("/brands/{i}")
def put_brand(i: str, b: BrandIn):
    with session() as s: x = found(s, Brand, i); x.name, x.data = b.name, b.data; return x.dict()
@r.delete("/brands/{i}")
def del_brand(i: str):
    with session() as s: s.delete(found(s, Brand, i)); return {"ok": True}
class AutoIn(BaseModel): name: str = Field(min_length=1, max_length=120); enabled: bool = False; mode: str = Field("approval", pattern="^(approval|auto)$"); schedule: dict = {}; config: dict = {}
def set_auto(a, b): a.name, a.enabled, a.mode, a.schedule, a.config = b.name, b.enabled, b.mode, b.schedule, b.config; a.next_run = automation.next_run(b.schedule) if b.enabled else None
@r.get("/automations")
def autos():
    with session() as s: return [a.dict() for a in s.scalars(select(Automation).order_by(Automation.created_at))]
@r.post("/automations")
def add_auto(b: AutoIn):
    with session() as s: a = Automation(); set_auto(a, b); s.add(a); s.flush(); return a.dict()
@r.put("/automations/{i}")
def put_auto(i: str, b: AutoIn):
    with session() as s: a = found(s, Automation, i); set_auto(a, b); return a.dict()
@r.delete("/automations/{i}")
def del_auto(i: str):
    with session() as s: s.delete(found(s, Automation, i)); return {"ok": True}
@r.post("/automations/{i}/run")
def run_auto(i: str):
    with session() as s: found(s, Automation, i)
    return {"job": enqueue("automation", {"automation_id": i}, dedupe=True)}
@r.get("/analytics")
def analytics():
    with session() as s:
        t = dict(s.execute(select(Project.id, Project.title)).all()); out = []
        for p in s.scalars(select(Post).where(Post.status == "published")): h = s.scalars(select(Metric).where(Metric.post_id == p.id).order_by(Metric.created_at)).all(); out.append({**p.dict("remote"), "project_title": t.get(p.project_id), "history": [dict(at=m.created_at.isoformat(), **m.data) for m in h], "unavailable": h[-1].unavailable if h else []})
        return {"posts": out, "metrics": publish.METRICS}
@r.post("/analytics/refresh")
def refresh(): return {"job": enqueue("metrics", {}, dedupe=True)}
@r.get("/dashboard")
def dash():
    with session() as s:
        n = lambda M, *w: s.scalar(select(func.count()).select_from(M).where(*w)); d = shutil.disk_usage(config.DATA)
        return {"projects": n(Project), "assets": n(Asset), "scheduled": n(Post, Post.status == "scheduled"), "published": n(Post, Post.status == "published"), "review": n(Project, Project.status == "review"), "failed": n(Job, Job.status == "failed", Job.updated_at > now() - timedelta(days=2)), "disk_free": d.free, "last_research": s.scalar(select(func.max(Topic.researched_at)))}
@pub.get("/health")
def health():
    with session() as s: s.execute(select(1)); return {"ok": True, "ffmpeg": bool(config.tool("ffmpeg")), "node": bool(config.tool("node"))}

for x in (pub, r, adm): app.include_router(x)
DIST = config.ROOT / "web/dist"
@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"): raise HTTPException(404)
    f = (DIST / path).resolve()
    if path and f.is_relative_to(DIST) and f.is_file(): return FileResponse(f, headers={"cache-control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None)
    if not (DIST / "index.html").exists(): return Response("The interface has not been built. Run: npm run build", 503)
    return FileResponse(DIST / "index.html", headers={"cache-control": "no-store"})
