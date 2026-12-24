"""Schedules: discovery, end-to-end pipelines, due posts and metrics refresh."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select, update
from . import publish, research
from .db import Asset, Automation, Job, Post, Project, Setting, Topic, get_setting, now, session, set_setting
from .jobs import Fatal, enqueue, handler

def next_run(sch, after=None):
    """Next occurrence in the user's own timezone, so 9:00 stays 9:00 across clock changes."""
    tz = ZoneInfo(sch.get("tz") or "UTC"); a = (after or now()).astimezone(tz); hh, mm = map(int, sch.get("time", "09:00").split(":")); days = sch.get("days") or list(range(7))
    for i in range(9):
        d = (a + timedelta(days=i)).date(); t = datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
        if t > a and d.weekday() in days: return t
def tick():
    publish.due(); t = now()
    with session() as s:
        for a in s.scalars(select(Automation).where(Automation.enabled, Automation.next_run <= t)).all():
            if s.execute(update(Automation).where(Automation.id == a.id, Automation.next_run == a.next_run).values(next_run=next_run(a.schedule), last_run=t)).rowcount: enqueue("automation", {"automation_id": a.id}, s=s)
    r = get_setting("research")
    _every("last_research", r["interval_hours"] * 3600 if r["enabled"] else 0, "research", {})
    with session() as s: any_pub = s.scalars(select(Post.id).where(Post.status == "published").limit(1)).first()
    _every("last_metrics", 6 * 3600 if any_pub else 0, "metrics", {})
def _every(key, secs, job, payload):
    if not secs: return
    last = get_setting(key)
    if not last or datetime.fromisoformat(last) < now() - timedelta(seconds=secs): set_setting(key, now().isoformat()); enqueue(job, payload, dedupe=True)

@handler("automation", lane="pipeline", attempts=3)
def run(ctx):
    with session() as s:
        a = s.get(Automation, ctx.payload["automation_id"])
        if not a: raise Fatal("This automation was deleted")
        c = dict(a.config); recent = s.scalars(select(Topic.id).where(Topic.researched_at > now() - timedelta(hours=8)).limit(1)).first()
    if not recent: ctx.progress(.05, "Looking for topics", True); research.research(ctx)
    pick = None
    with session() as s:
        used = {t for t in s.scalars(select(Project.topic_id).where(Project.topic_id.is_not(None)))}
        cand = [t for t in s.scalars(select(Topic).where(Topic.researched_at > now() - timedelta(hours=36), Topic.status != "dismissed").order_by(Topic.score.desc()).limit(60)) if t.id not in used and t.insight and not t.insight["avoid"] and t.score >= c.get("min_score", 30) and t.insight["saturation"] != "high"]
        a = s.get(Automation, ctx.payload["automation_id"])
        if not cand: a.last_result = "No topic cleared the bar this time."; return {"skipped": a.last_result}
        t = max(cand, key=lambda t: t.score * .5 + t.insight["fit"] * .5); f = t.insight
        p = Project(title=t.title, topic_id=t.id, brand_id=c.get("brand_id"), campaign=c.get("campaign", ""), prompt=f"{t.title}. Angle: {f['angle']}", options={"format": f["format"], "duration": 40, "aspect": "9:16", **c.get("options", {}), "approve_storyboard": False}); s.add(p); s.flush(); t.status = "used"; a.last_result = f"Making: {t.title}"
        enqueue("pipeline", {"automation_id": a.id}, p.id, s=s); return {"project_id": p.id}

def gate(p):
    """Reasons a project may not publish without a person looking at it."""
    sf = get_setting("safety"); out = []; text = " ".join(b["narration"] for b in (p.script or {}).get("beats", [])) + " " + str(p.meta or "")
    if not (p.qc or {}).get("ok"): out.append("Quality checks did not pass")
    ck = (p.script or {}).get("check") or {}
    if ck.get("policy_risk") != "none": out.append("Policy review: " + (ck.get("policy_note") or "not cleared"))
    if sf["require_sources"]:
        if not (p.research or {}).get("sources"): out.append("No sources were found")
        if n := sum(not c["supported"] for c in ck.get("claims", [])): out.append(f"{n} claim(s) are not supported by the sources")
    for w in sf["blocked_terms"]:
        if w and re.search(rf"\b{re.escape(w)}\b", text, re.I): out.append(f'Contains the blocked term "{w}"')
    ids = {c["assetId"] for t in (p.timeline or {}).get("tracks", []) for c in t["clips"] if c.get("assetId")}
    with session() as s:
        for i in ids:
            a = s.get(Asset, i)
            if not a or not a.license or a.license.startswith(("See", "Not")): out.append(f"Licence not confirmed for {a.name if a else 'a missing file'}")
    return out
def finish(pid, aid):
    with session() as s:
        p, a = s.get(Project, pid), s.get(Automation, aid)
        if not a or s.scalars(select(Post.id).where(Post.project_id == pid)).first(): return
        why = gate(p); auto = a.mode == "auto" and not why; when = now() + timedelta(minutes=float(a.config.get("delay_minutes", 60)))
        for x in a.config.get("targets", []) or [{"platform": "export"}]:
            m = (p.meta or {}).get(x["platform"], {}) or (p.meta or {}).get("youtube", {}); po = Post(project_id=pid, platform=x["platform"], account_id=x.get("account_id"), asset_id=p.render_id, thumb_id=p.thumb_id, title=m.get("title", p.title), caption=m.get("caption") or m.get("description", ""), hashtags=m.get("hashtags", []), privacy=x.get("privacy") or publish.PLATFORMS[x["platform"]]["privacy"][0], options={"ai": True})
            bad = publish.preflight(po); po.status = "scheduled" if auto and not bad else "draft"; po.scheduled_at = when; po.error = "; ".join(why + bad) if a.mode == "auto" else ""; s.add(po)
        a.last_result = f"{p.title}: " + ("scheduled" if auto else "waiting for your approval" + (". " + "; ".join(why) if why else "")); p.status = "ready" if auto else "review"
