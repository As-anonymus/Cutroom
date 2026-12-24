"""Official publishing APIs only. A post is 'published' only after the platform confirms it."""
import base64, hashlib, json, secrets, time, zipfile
from datetime import timedelta
from urllib.parse import urlencode
import httpx
from sqlalchemy import select, update
from . import config, media
from .db import Account, Asset, Login, Metric, Post, Project, Setting, get_setting, now, session
from .jobs import FAILED, Fatal, Paused, enqueue, handler
from .security import decrypt, encrypt, fernet, get_secret

GV = "v27.0"; G = f"https://graph.facebook.com/{GV}"; YT = "https://www.googleapis.com"; TT = "https://open.tiktokapis.com"
PLATFORMS = {
    "youtube": dict(name="YouTube Shorts", creds=["youtube_client_id", "youtube_client_secret"], max_s=180, privacy=["private", "unlisted", "public"], limit="Until Google audits your API project, uploads are locked to private."),
    "instagram": dict(name="Instagram Reels", creds=["meta_app_id", "meta_app_secret"], max_s=900, privacy=["public"], limit="Needs a professional account linked to a Facebook Page. 100 API posts per day."),
    "facebook": dict(name="Facebook Reels", creds=["meta_app_id", "meta_app_secret"], max_s=90, privacy=["public", "draft"], limit="Pages only, not personal profiles. 3 to 90 seconds, 30 Reels per day."),
    "tiktok": dict(name="TikTok", creds=["tiktok_client_key", "tiktok_client_secret"], max_s=600, privacy=["SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE"], limit="Until TikTok audits your app, posts are visible only to you."),
    "export": dict(name="Export package", creds=[], max_s=99999, privacy=["file"], limit="Saves video, cover, captions, text and credits for manual upload."),
}
def http(**k): return httpx.Client(timeout=k.pop("timeout", 120), follow_redirects=False, **k)
class Rejected(Fatal): pass
def ok(r, what):
    if r.status_code < 400: return r
    try: e = r.json().get("error", {}); msg = e if isinstance(e, str) else e.get("error_user_msg") or e.get("message") or str(e)
    except ValueError: msg = r.text[:200]
    if r.status_code == 429 or "quota" in str(msg).lower() or "limit" in str(msg).lower() and r.status_code == 403: raise Paused(f"{what}: {msg}", now() + timedelta(hours=1))
    if r.status_code >= 500: raise RuntimeError(f"{what}: {r.status_code} {msg}")
    raise Rejected(f"{what}: {msg}")

# ---------- OAuth
def redirect(p): return f"{config.PUBLIC_URL}/api/oauth/{'meta' if p in ('instagram', 'facebook') else p}/callback"
def auth_url(p, user_id):
    c = PLATFORMS[p]["creds"]; cid = get_secret(c[0])
    if not cid or not get_secret(c[1]): raise ValueError("Add this platform's app credentials first")
    ver = secrets.token_urlsafe(48); st = fernet.encrypt(json.dumps(dict(p=p, u=user_id, v=ver)).encode()).decode(); ru = redirect(p); dig = hashlib.sha256(ver.encode())
    if p == "youtube": return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(client_id=cid, redirect_uri=ru, response_type="code", access_type="offline", prompt="consent", state=st, code_challenge=base64.urlsafe_b64encode(dig.digest()).rstrip(b"=").decode(), code_challenge_method="S256", scope=" ".join("https://www.googleapis.com/auth/" + x for x in ("youtube.upload", "youtube.readonly", "yt-analytics.readonly"))))
    if p == "tiktok": return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(dict(client_key=cid, redirect_uri=ru, response_type="code", state=st, code_challenge=dig.hexdigest(), code_challenge_method="S256", scope="user.info.basic,video.publish,video.list"))
    return f"https://www.facebook.com/{GV}/dialog/oauth?" + urlencode(dict(client_id=cid, redirect_uri=ru, response_type="code", state=st, scope="pages_show_list,pages_read_engagement,pages_manage_posts,read_insights,instagram_basic,instagram_content_publish,instagram_manage_insights"))
def finish(state, code, user_id):
    d = json.loads(fernet.decrypt(state.encode(), ttl=900)); p, ver = d["p"], d["v"]
    if d["u"] != user_id: raise ValueError("This sign-in was started by another user")
    c = [get_secret(x) for x in PLATFORMS[p]["creds"]]; ru = redirect(p); out = []
    with http() as h:
        if p == "youtube":
            t = ok(h.post("https://oauth2.googleapis.com/token", data=dict(code=code, client_id=c[0], client_secret=c[1], redirect_uri=ru, grant_type="authorization_code", code_verifier=ver)), "Google sign-in").json(); ch = ok(h.get(YT + "/youtube/v3/channels", params=dict(part="snippet", mine="true"), headers={"authorization": "Bearer " + t["access_token"]}), "YouTube channel").json().get("items")
            if not ch: raise ValueError("This Google account has no YouTube channel")
            out.append((p, ch[0]["id"], ch[0]["snippet"]["title"], dict(access=t["access_token"], refresh=t.get("refresh_token")), t["expires_in"], {}))
        elif p == "tiktok":
            t = ok(h.post(TT + "/v2/oauth/token/", data=dict(client_key=c[0], client_secret=c[1], code=code, grant_type="authorization_code", redirect_uri=ru, code_verifier=ver)), "TikTok sign-in").json()
            if "access_token" not in t: raise ValueError(t.get("error_description", "TikTok sign-in failed"))
            u = ok(h.get(TT + "/v2/user/info/", params={"fields": "open_id,display_name"}, headers={"authorization": "Bearer " + t["access_token"]}), "TikTok profile").json()["data"]["user"]; out.append((p, u["open_id"], u["display_name"], dict(access=t["access_token"], refresh=t["refresh_token"]), t["expires_in"], {}))
        else:
            t = ok(h.get(G + "/oauth/access_token", params=dict(client_id=c[0], client_secret=c[1], redirect_uri=ru, code=code)), "Meta sign-in").json()["access_token"]; t = ok(h.get(G + "/oauth/access_token", params=dict(grant_type="fb_exchange_token", client_id=c[0], client_secret=c[1], fb_exchange_token=t)), "Meta token").json()["access_token"]
            for pg in ok(h.get(G + "/me/accounts", params=dict(fields="id,name,access_token,instagram_business_account{id,username}", access_token=t)), "Pages").json()["data"]:
                out.append(("facebook", pg["id"], pg["name"], dict(access=pg["access_token"]), None, {}))
                if ig := pg.get("instagram_business_account"): out.append(("instagram", ig["id"], ig["username"], dict(access=pg["access_token"]), None, {}))
            if not out: raise ValueError("No Facebook Page was shared with this app")
    with session() as s:
        for pf, ext, name, tok, exp, meta in out:
            a = s.scalars(select(Account).where(Account.platform == pf, Account.external_id == ext)).first() or Account(platform=pf, external_id=ext)
            a.name, a.token, a.status, a.meta = name, encrypt(json.dumps(tok)), "connected", meta; a.expires_at = now() + timedelta(seconds=exp - 120) if exp else None; s.add(a)
    return [(x[0], x[2]) for x in out]
def access(acc_id):
    with session() as s: a = s.get(Account, acc_id)
    if not a: raise Fatal("The connected account was removed")
    t = json.loads(decrypt(a.token))
    if not a.expires_at or a.expires_at > now(): return a, t["access"]
    c = [get_secret(x) for x in PLATFORMS[a.platform]["creds"]]
    with http() as h:
        if a.platform == "youtube": r = h.post("https://oauth2.googleapis.com/token", data=dict(client_id=c[0], client_secret=c[1], refresh_token=t["refresh"], grant_type="refresh_token"))
        else: r = h.post(TT + "/v2/oauth/token/", data=dict(client_key=c[0], client_secret=c[1], refresh_token=t["refresh"], grant_type="refresh_token"))
    d = r.json() if r.status_code < 500 else {}
    if r.status_code >= 500: raise RuntimeError("Token refresh is temporarily unavailable")
    if "access_token" not in d:
        with session() as s: s.get(Account, a.id).status = "expired"
        raise Fatal("The account connection expired. Reconnect it in Integrations.")
    t.update(access=d["access_token"], refresh=d.get("refresh_token") or t.get("refresh"))
    with session() as s: b = s.get(Account, a.id); b.token = encrypt(json.dumps(t)); b.expires_at = now() + timedelta(seconds=d["expires_in"] - 120); b.status = "connected"
    return a, t["access"]

# ---------- uploads. `rem(**kw)` persists remote ids immediately so a retry resumes instead of posting twice.
def text_of(p): return "\n\n".join(x for x in (p.caption, " ".join("#" + h for h in p.hashtags)) if x)
def wait_for(fn, what, tries=80, gap=6):
    for _ in range(tries):
        if r := fn(): return r
        time.sleep(gap)
    raise Paused(f"{what} is still processing", now() + timedelta(minutes=5))
def youtube(p, path, thumb, a, tok, rem, prog):
    size = path.stat().st_size; H = {"authorization": "Bearer " + tok}
    with http(timeout=300) as h:
        url, vid, off = p.remote.get("upload_url"), p.remote.get("video_id"), 0
        if not vid and url:
            r = h.put(url, headers={**H, "content-range": f"bytes */{size}", "content-length": "0"})
            if r.status_code in (200, 201): vid = r.json()["id"]; rem(video_id=vid)
            elif r.status_code == 308: off = int(r.headers["range"].split("-")[1]) + 1 if "range" in r.headers else 0
            else: url = None
        if not vid:
            if not url:
                body = dict(snippet=dict(title=(p.title or "Untitled")[:100], description=text_of(p)[:4900], tags=p.hashtags[:15], categoryId=str(p.options.get("category", 27))), status=dict(privacyStatus=p.privacy, selfDeclaredMadeForKids=bool(p.options.get("made_for_kids")), containsSyntheticMedia=p.options.get("ai", True)))
                url = ok(h.post(YT + "/upload/youtube/v3/videos", params=dict(uploadType="resumable", part="snippet,status"), json=body, headers={**H, "x-upload-content-type": "video/mp4", "x-upload-content-length": str(size)}), "YouTube").headers["location"]; rem(upload_url=url)
            with open(path, "rb") as f:
                while off < size:
                    f.seek(off); b = f.read(8 << 20); r = h.put(url, content=b, headers={**H, "content-range": f"bytes {off}-{off+len(b)-1}/{size}"})
                    if r.status_code == 308: off = int(r.headers["range"].split("-")[1]) + 1 if "range" in r.headers else 0; prog(off / size, "Uploading to YouTube"); continue
                    vid = ok(r, "YouTube upload").json()["id"]; rem(video_id=vid); break
        st = ok(h.get(YT + "/youtube/v3/videos", params=dict(part="status", id=vid), headers=H), "YouTube status").json()["items"]
        if not st: raise Rejected("YouTube removed the upload")
        note = "" if st[0]["status"]["privacyStatus"] == p.privacy else f"YouTube set this video to {st[0]['status']['privacyStatus']}, not {p.privacy}. Unaudited API projects are locked to private."
        if thumb and thumb.stat().st_size < 2_000_000 and h.post(YT + "/upload/youtube/v3/thumbnails/set", params=dict(videoId=vid), content=thumb.read_bytes(), headers={**H, "content-type": "image/jpeg"}).status_code >= 400: note += " The custom cover was not accepted."
    return vid, f"https://youtube.com/shorts/{vid}", note.strip()
def instagram(p, path, thumb, a, tok, rem, prog):
    size = path.stat().st_size; H = {"authorization": "Bearer " + tok}
    with http(timeout=600) as h:
        cid = p.remote.get("container"); state = lambda: ok(h.get(f"{G}/{cid}", params=dict(fields="status_code,status"), headers=H), "Instagram status").json()
        if cid and state()["status_code"] in ("EXPIRED", "ERROR"): cid = None
        if not cid:
            cid = ok(h.post(f"{G}/{a.external_id}/media", json=dict(media_type="REELS", upload_type="resumable", caption=text_of(p)[:2200], share_to_feed=True, thumb_offset=int(p.options.get("cover_ms", 1200)), is_ai_generated=p.options.get("ai", True)), headers=H), "Instagram").json()["id"]; rem(container=cid, uploaded=False)
        if not p.remote.get("uploaded"):
            r = ok(h.post(f"https://rupload.facebook.com/ig-api-upload/{GV}/{cid}", content=path.read_bytes(), headers={"authorization": "OAuth " + tok, "offset": "0", "file_size": str(size)}), "Instagram upload").json()
            if not r.get("success"): raise RuntimeError("Instagram upload did not complete")
            rem(uploaded=True)
        def fin():
            s = state(); prog(.7, "Instagram is processing")
            if s["status_code"] in ("ERROR", "EXPIRED"): raise Rejected("Instagram could not process the video: " + s.get("status", ""))
            return s["status_code"] if s["status_code"] in ("FINISHED", "PUBLISHED") else None
        if wait_for(fin, "Instagram") == "PUBLISHED" and not p.remote.get("media_id"): return cid, "", "Instagram reports this Reel as already published."
        mid = p.remote.get("media_id") or ok(h.post(f"{G}/{a.external_id}/media_publish", json=dict(creation_id=cid), headers=H), "Instagram publish").json()["id"]; rem(media_id=mid)
        return mid, h.get(f"{G}/{mid}", params=dict(fields="permalink"), headers=H).json().get("permalink", ""), ""
def facebook(p, path, thumb, a, tok, rem, prog):
    size = path.stat().st_size; H = {"authorization": "OAuth " + tok}
    with http(timeout=600) as h:
        vid = p.remote.get("video_id")
        if not vid: vid = ok(h.post(f"{G}/{a.external_id}/video_reels", data=dict(upload_phase="start", access_token=tok)), "Facebook").json()["video_id"]; rem(video_id=vid, uploaded=False)
        if not p.remote.get("uploaded"): ok(h.post(f"https://rupload.facebook.com/video-upload/{GV}/{vid}", content=path.read_bytes(), headers={**H, "offset": "0", "file_size": str(size)}), "Facebook upload"); rem(uploaded=True)
        if not p.remote.get("finished"): ok(h.post(f"{G}/{a.external_id}/video_reels", data=dict(access_token=tok, video_id=vid, upload_phase="finish", video_state="DRAFT" if p.privacy == "draft" else "PUBLISHED", title=p.title[:250], description=text_of(p), is_ai_generated=str(bool(p.options.get("ai", True))).lower())), "Facebook publish"); rem(finished=True)
        def fin():
            s = ok(h.get(f"{G}/{vid}", params=dict(fields="status,permalink_url", access_token=tok)), "Facebook status").json(); st = s["status"]; prog(.8, "Facebook is processing")
            if st["video_status"] in ("error", "upload_failed", "expired"): raise Rejected("Facebook could not process the video")
            return s if st["video_status"] == "ready" and (p.privacy == "draft" or st.get("publishing_phase", {}).get("status") == "complete") else None
        s = wait_for(fin, "Facebook"); return vid, "https://facebook.com" + s.get("permalink_url", f"/reel/{vid}"), "Saved as a draft on the Page." if p.privacy == "draft" else ""
def tiktok(p, path, thumb, a, tok, rem, prog):
    size = path.stat().st_size; H = {"authorization": "Bearer " + tok, "content-type": "application/json; charset=UTF-8"}
    def call(h, u, b, w):
        d = ok(h.post(TT + u, json=b, headers=H), w).json()
        if d.get("error", {}).get("code", "ok") != "ok": raise Rejected(f"{w}: {d['error'].get('message') or d['error']['code']}")
        return d["data"]
    with http(timeout=300) as h:
        pid = p.remote.get("publish_id")
        if not pid or not p.remote.get("uploaded"):
            info = call(h, "/v2/post/publish/creator_info/query/", {}, "TikTok account")
            if p.privacy not in info["privacy_level_options"]: raise Rejected(f"TikTok does not allow {p.privacy} for this account. Allowed: {', '.join(info['privacy_level_options'])}")
            chunk = size if size <= 64_000_000 else 32_000_000; n = max(1, size // chunk)
            d = call(h, "/v2/post/publish/video/init/", dict(post_info=dict(title=text_of(p)[:2200], privacy_level=p.privacy, disable_comment=bool(p.options.get("disable_comment")) or info.get("comment_disabled", False), disable_duet=bool(p.options.get("disable_duet")) or info.get("duet_disabled", False), disable_stitch=bool(p.options.get("disable_stitch")) or info.get("stitch_disabled", False), video_cover_timestamp_ms=int(p.options.get("cover_ms", 1200)), is_aigc=p.options.get("ai", True)), source_info=dict(source="FILE_UPLOAD", video_size=size, chunk_size=chunk, total_chunk_count=n)), "TikTok"); pid = d["publish_id"]; rem(publish_id=pid, uploaded=False)
            with open(path, "rb") as f:
                for i in range(n): st = i * chunk; b = f.read(chunk if i < n - 1 else size - st); ok(h.put(d["upload_url"], content=b, headers={"content-type": "video/mp4", "content-range": f"bytes {st}-{st+len(b)-1}/{size}"}), "TikTok upload"); prog((i + 1) / n * .7, "Uploading to TikTok")
            rem(uploaded=True)
        def fin():
            d = call(h, "/v2/post/publish/status/fetch/", dict(publish_id=pid), "TikTok status"); prog(.85, "TikTok is processing")
            if d["status"] == "FAILED": raise Rejected("TikTok rejected the video: " + d.get("fail_reason", ""))
            return d if d["status"] == "PUBLISH_COMPLETE" else None
        d = wait_for(fin, "TikTok"); ids = d.get("publicaly_available_post_id") or []; return str(ids[0]) if ids else pid, "", "" if p.privacy == "PUBLIC_TO_EVERYONE" else "Visible only to the audience you chose."
def srt(tl):
    f = lambda t: f"{int(t//3600):02}:{int(t%3600//60):02}:{int(t%60):02},{int(t%1*1000):03}"; c = sorted((c for t in tl["tracks"] if t["type"] == "subtitle" for c in t["clips"]), key=lambda c: c["start"])
    return "\n".join(f"{i+1}\n{f(x['start'])} --> {f(x['start']+x['duration'])}\n{' '.join(w['w'] for w in x['words']) if x.get('words') else x.get('text', '')}\n" for i, x in enumerate(c))
def credits(pr):
    ids = {c["assetId"] for t in (pr.timeline or {}).get("tracks", []) for c in t["clips"] if c.get("assetId")}
    with session() as s: return [a.attribution + (f" {a.source_url}" if a.source_url else "") for i in ids if (a := s.get(Asset, i)) and a.attribution]
def export(p, path, thumb, a, tok, rem, prog):
    with session() as s: pr = s.get(Project, p.project_id)
    out = config.RENDERS / f"export-{p.id}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        z.write(path, "video.mp4"); thumb and z.write(thumb, "cover.jpg"); z.writestr("captions.srt", srt(pr.timeline or {"tracks": []})); z.writestr("post.txt", f"{p.title}\n\n{text_of(p)}\n\nCredits\n" + "\n".join(credits(pr)))
    return p.id, f"/api/posts/{p.id}/package", "Package ready. Nothing was posted online."
UP = dict(youtube=youtube, instagram=instagram, facebook=facebook, tiktok=tiktok, export=export)

def preflight(p):
    pl = PLATFORMS[p.platform]; out = []
    with session() as s: a = s.get(Asset, p.asset_id) if p.asset_id else None; ac = s.get(Account, p.account_id) if p.account_id else None
    if not a or not media.full(a).exists(): out.append("Export the video first")
    elif a.duration > pl["max_s"]: out.append(f"{pl['name']} allows up to {pl['max_s']} seconds")
    elif p.platform == "facebook" and (a.duration < 3 or a.height <= a.width): out.append("Facebook Reels must be vertical and at least 3 seconds")
    if p.platform != "export" and (not ac or ac.platform != p.platform): out.append("Connect an account")
    elif ac and ac.status != "connected": out.append("Reconnect the account")
    if p.privacy not in pl["privacy"]: out.append("Choose who can see it")
    if p.platform == "youtube" and not p.title.strip(): out.append("Add a title")
    return out
@handler("publish", lane="net", attempts=5)
def j_publish(ctx):
    pid = ctx.payload["post_id"]
    with session() as s:
        p = s.get(Post, pid)
        if not p or p.status not in ("scheduled", "publishing"): return {"skipped": True}
        p.status = "publishing"; p.error = ""
    if bad := preflight(p): raise Fatal("; ".join(bad))
    with session() as s: path = media.full(s.get(Asset, p.asset_id)); th = s.get(Asset, p.thumb_id) if p.thumb_id else None; thumb = media.full(th) if th else None
    def rem(**k):
        p.remote = {**p.remote, **k}
        with session() as s: s.get(Post, pid).remote = dict(p.remote)
    a, tok = (None, None) if p.platform == "export" else access(p.account_id)
    ext, url, note = UP[p.platform](p, path, thumb, a, tok, rem, lambda v, m: ctx.progress(v, m))
    with session() as s: q = s.get(Post, pid); q.status = "exported" if p.platform == "export" else "published"; q.published_at = now(); q.external_id = ext; q.url = url; q.error = note
    return {"id": ext, "url": url, "note": note}
def _failed(job, err):
    with session() as s:
        if p := s.get(Post, job.payload["post_id"]): p.status, p.error = "failed", err
FAILED["publish"] = _failed
def due():
    """Claim due posts and queue them in one transaction, so a restart cannot drop or double one."""
    with session() as s:
        for i in s.scalars(select(Post.id).where(Post.status == "scheduled", Post.scheduled_at <= now())).all():
            if s.execute(update(Post).where(Post.id == i, Post.status == "scheduled").values(status="publishing")).rowcount: enqueue("publish", {"post_id": i}, s.get(Post, i).project_id, 5, s=s)

# ---------- analytics
METRICS = ["views", "watch_minutes", "avg_view_seconds", "avg_view_pct", "likes", "comments", "shares", "saves", "followers_gained"]
@handler("metrics", lane="net", attempts=2)
def j_metrics(ctx):
    with session() as s: posts = s.scalars(select(Post).where(Post.status == "published")).all()
    n, errs = 0, []
    for p in posts:
        try:
            a, tok = access(p.account_id); d = {}; H = {"authorization": "Bearer " + tok}
            with http() as h:
                if p.platform == "youtube":
                    it = ok(h.get(YT + "/youtube/v3/videos", params=dict(part="statistics", id=p.external_id), headers=H), "YouTube").json()["items"]
                    if it: st = it[0]["statistics"]; d = {k: int(st[v]) for k, v in (("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount")) if v in st}
                    r = h.get("https://youtubeanalytics.googleapis.com/v2/reports", params=dict(ids="channel==MINE", startDate=f"{p.published_at:%Y-%m-%d}", endDate=f"{now():%Y-%m-%d}", metrics="estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,shares", filters=f"video=={p.external_id}"), headers=H)
                    if r.status_code == 200 and r.json().get("rows"): d.update(zip(["watch_minutes", "avg_view_seconds", "avg_view_pct", "followers_gained", "shares"], r.json()["rows"][0]))
                elif p.platform == "instagram":
                    for x in ok(h.get(f"{G}/{p.external_id}/insights", params=dict(metric="views,likes,comments,shares,saved,ig_reels_avg_watch_time,ig_reels_video_view_total_time"), headers=H), "Instagram").json()["data"]:
                        v = x["values"][0]["value"]; k = {"saved": "saves", "ig_reels_avg_watch_time": "avg_view_seconds", "ig_reels_video_view_total_time": "watch_minutes"}.get(x["name"], x["name"]); d[k] = v / 1000 if k == "avg_view_seconds" else v / 60000 if k == "watch_minutes" else v
                elif p.platform == "facebook":
                    for x in ok(h.get(f"{G}/{p.external_id}/video_insights", params=dict(metric="blue_reels_play_count,post_video_avg_time_watched", access_token=tok)), "Facebook").json()["data"]: v = x["values"][0]["value"]; d["views" if "play" in x["name"] else "avg_view_seconds"] = v if "play" in x["name"] else v / 1000
                elif p.platform == "tiktok" and p.external_id.isdigit():
                    v = ok(h.post(TT + "/v2/video/query/", params={"fields": "id,view_count,like_count,comment_count,share_count"}, json={"filters": {"video_ids": [p.external_id]}}, headers=H), "TikTok").json()["data"]["videos"]
                    if v: d = {k: v[0][q] for k, q in (("views", "view_count"), ("likes", "like_count"), ("comments", "comment_count"), ("shares", "share_count"))}
            if d:
                with session() as s: s.add(Metric(post_id=p.id, data=d, unavailable=[m for m in METRICS if m not in d])); n += 1
        except Paused: raise
        except Exception as e: errs.append(f"{p.platform}: {e}"[:200])
        ctx.progress(None, f"{n} posts updated")
    return {"updated": n, "errors": errs}
