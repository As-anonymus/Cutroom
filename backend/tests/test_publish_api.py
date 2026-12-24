import json, re, subprocess
from datetime import timedelta
import httpx, pytest
from fastapi.testclient import TestClient
from app import automation, config, media, publish
from app.db import Account, Asset, Job, Post, Project, now, session
from app.jobs import claim, run_job
from app.security import encrypt, get_secret, set_secret
@pytest.fixture(scope="session")
def mp4(tmp_path_factory):
    p = tmp_path_factory.mktemp("v") / "v.mp4"; subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=108x192:r=10:d=4", "-f", "lavfi", "-i", "sine=d=4", "-pix_fmt", "yuv420p", "-shortest", str(p)], check=True); return p
@pytest.fixture
def post(mp4):
    def make(platform, privacy, **k):
        f = media.new_path(".mp4"); f.write_bytes(mp4.read_bytes()); a = media.register(f, "v", source="render")
        with session() as s:
            p = Project(title="T", prompt=""); s.add(p); s.flush(); ac = Account(platform=platform, external_id="42", name="n", token=encrypt(json.dumps(dict(access="tok", refresh="r")))); s.add(ac); s.flush()
            po = Post(**{**dict(project_id=p.id, platform=platform, account_id=ac.id, asset_id=a.id, title="Title", caption="Cap", hashtags=["x"], privacy=privacy, status="scheduled", scheduled_at=now() - timedelta(seconds=1)), **k}); s.add(po); s.flush(); return po.id
    return make
def P(i):
    with session() as s: return s.get(Post, i)
def go():
    with session() as s:
        for j in s.query(Job).filter(Job.type == "publish"): j.run_after = now()
    run_job(claim("net", "w"))
@pytest.fixture
def net(monkeypatch):
    calls = []; box = {}
    def h(req): calls.append((req.method, str(req.url), req.content, dict(req.headers))); return box["f"](req)
    monkeypatch.setattr(publish, "http", lambda **k: httpx.Client(transport=httpx.MockTransport(h))); monkeypatch.setattr(publish.time, "sleep", lambda s: None); return calls, box

def test_youtube_resumes_after_dropped_upload(post, net):
    calls, box = net; i = post("youtube", "public"); st = {"n": 0}
    def f(r):
        if r.method == "POST" and "uploadType=resumable" in str(r.url): return httpx.Response(200, headers={"location": "https://up/1"})
        if r.method == "PUT":
            if r.headers["content-range"].startswith("bytes */"): return httpx.Response(308, headers={"range": "bytes=0-999"})
            st["n"] += 1
            if st["n"] == 1: raise httpx.ReadError("dropped")
            assert r.headers["content-range"].startswith("bytes 1000-"); return httpx.Response(200, json={"id": "vid"})
        return httpx.Response(200, json={"items": [{"status": {"privacyStatus": "private"}}]})
    box["f"] = f; publish.due(); publish.due(); go(); assert P(i).status == "publishing" and not P(i).published_at
    go(); p = P(i); assert p.status == "published" and p.external_id == "vid" and "locked to private" in p.error
    assert sum("uploadType=resumable" in c[1] for c in calls) == 1
def test_instagram_lost_publish_response_does_not_double_post(post, net):
    calls, box = net; i = post("instagram", "public"); st = {"pub": 0}
    def f(r):
        u = str(r.url)
        if u.endswith("/media"): return httpx.Response(200, json={"id": "c1"})
        if "rupload" in u: return httpx.Response(200, json={"success": True})
        if u.endswith("/media_publish"): st["pub"] += 1; raise httpx.ReadTimeout("lost")
        return httpx.Response(200, json={"status_code": "PUBLISHED" if st["pub"] else "FINISHED"})
    box["f"] = f; publish.due(); go(); go(); assert st["pub"] == 1 and P(i).status == "published"
def test_facebook_reel(post, net):
    calls, box = net; i = post("facebook", "public")
    def f(r):
        if b"upload_phase=start" in r.content: return httpx.Response(200, json={"video_id": "9"})
        if r.method == "GET": return httpx.Response(200, json={"status": {"video_status": "ready", "publishing_phase": {"status": "complete"}}, "permalink_url": "/reel/9"})
        return httpx.Response(200, json={"success": True})
    box["f"] = f; publish.due(); go(); assert P(i).status == "published" and P(i).url == "https://facebook.com/reel/9"
def test_tiktok_refuses_disallowed_audience(post, net):
    calls, box = net; i = post("tiktok", "PUBLIC_TO_EVERYONE"); box["f"] = lambda r: httpx.Response(200, json={"data": {"privacy_level_options": ["SELF_ONLY"]}, "error": {"code": "ok"}})
    publish.due(); go(); p = P(i); assert p.status == "failed" and "does not allow" in p.error and len(calls) == 1
def test_rejection_is_never_shown_as_published(post, net):
    _, box = net; i = post("youtube", "public"); box["f"] = lambda r: httpx.Response(403, json={"error": {"message": "quotaExceeded"}})
    publish.due(); go(); p = P(i); assert p.status != "published" and not p.url and not p.published_at
def test_future_posts_wait(post): i = post("youtube", "public", scheduled_at=now() + timedelta(hours=1)); publish.due(); assert P(i).status == "scheduled"
def test_secrets_encrypted_at_rest():
    set_secret("replicate_token", "hunter2-token"); assert get_secret("replicate_token") == "hunter2-token"
    with session() as s: assert b"hunter2" not in s.connection().exec_driver_sql("select enc from secrets").scalar()
def test_schedule_keeps_local_time_across_dst():
    from datetime import datetime, timezone
    sch = dict(time="09:00", days=list(range(7)), tz="Europe/London"); a = automation.next_run(sch, datetime(2026, 3, 28, 12, tzinfo=timezone.utc)); assert a.hour == 9 and a.astimezone(timezone.utc).hour == 8
def test_auto_mode_gate_blocks_unsupported_claims():
    with session() as s: p = Project(title="T", prompt="", qc={"ok": True}, script={"beats": [], "check": {"policy_risk": "none", "claims": [{"supported": False}]}}, research={"sources": [{}]}); s.add(p); s.flush(); assert any("not supported" in x for x in automation.gate(p))

@pytest.fixture
def c():
    from app.api import app
    c = TestClient(app, headers={"x-cutroom": "1"}); assert c.post("/api/setup", json=dict(email="a@b.co", password="long-enough-pw", name="A")).status_code == 200; return c
def test_auth_csrf_and_setup_once(c):
    from app.api import app
    x = TestClient(app); assert x.get("/api/projects").status_code == 401 and x.get("/api/media/abc").status_code == 401
    assert x.post("/api/setup", json=dict(email="e@v.il", password="long-enough-pw", name=""), headers={"x-cutroom": "1"}).status_code >= 400
    assert c.post("/api/projects", json=dict(title="x", prompt="", mode="blank"), headers={"x-cutroom": ""}).status_code == 403
    bad = [x.post("/api/login", json=dict(email="a@b.co", password="wrong-password"), headers={"x-cutroom": "1"}).status_code for _ in range(15)]; assert bad[0] == 401 and bad[-1] == 429
def test_timeline_conflict_and_validation(c):
    i = c.post("/api/projects", json=dict(title="x", prompt="", mode="blank")).json()["id"]; p = c.get(f"/api/projects/{i}").json(); u = f"/api/projects/{i}/timeline"
    assert c.put(u, json=dict(rev=p["timeline_rev"], timeline=p["timeline"])).status_code == 200; assert c.put(u, json=dict(rev=p["timeline_rev"], timeline=p["timeline"])).status_code == 409
    t = json.loads(json.dumps(p["timeline"])); t["tracks"][0]["clips"] = [dict(id="a", start=0, duration=-1)]; assert c.put(u, json=dict(rev=p["timeline_rev"] + 1, timeline=t)).status_code == 400
def test_upload_checks_content(c):
    assert c.post("/api/assets/upload", files={"file": ("x.exe", b"MZ")}).status_code == 415; assert c.post("/api/assets/upload", files={"file": ("x.mp4", b"not a video")}).status_code >= 400
def test_secrets_never_returned(c):
    c.put("/api/secrets/replicate_token", json=dict(value="sk-very-secret")); assert "sk-very-secret" not in c.get("/api/integrations").text + c.get("/api/settings").text + c.get("/api/audit").text
def test_path_traversal(c):
    for u in ("/..%2f..%2fbackend/app/api.py", "/%2e%2e/%2e%2e/package.json", "/api/thumb/..%2f..%2fsecret.key"): assert "import" not in c.get(u).text[:200] and "workspaces" not in c.get(u).text
