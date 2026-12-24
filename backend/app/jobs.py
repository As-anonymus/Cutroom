"""Persistent queue. State lives in the database, so jobs survive crashes and restarts."""
import logging, os, random, threading, time, traceback
from datetime import timedelta
from sqlalchemy import select, update
from .db import Job, now, session

log = logging.getLogger("jobs")
LANES = {"pipeline": 2, "gpu": 1, "render": 1, "net": 3}
LEASE = 90
HANDLERS = {}

class Paused(Exception):
    """A dependency is unavailable. Park the job until `until`; this is not a failed attempt."""
    def __init__(self, msg, until): super().__init__(msg); self.until = until
class Fatal(Exception): """Retrying cannot help."""
class Cancelled(Exception): pass

def handler(type, lane="net", attempts=4):
    def deco(fn): HANDLERS[type] = (fn, lane, attempts); return fn
    return deco

def enqueue(type, payload=None, project_id=None, priority=0, run_after=None, s=None, dedupe=False):
    _, lane, att = HANDLERS[type]
    def go(s):
        if dedupe:
            q = select(Job).where(Job.type == type, Job.project_id == project_id, Job.status.in_(["queued", "running", "paused"]))
            for j in s.scalars(q):
                if dict(j.payload) == (payload or {}): return j.id
        j = Job(type=type, lane=lane, payload=payload or {}, project_id=project_id, priority=priority, max_attempts=att, run_after=run_after or now()); s.add(j); s.flush(); return j.id
    if s: return go(s)
    with session() as s: return go(s)

class Ctx:
    def __init__(self, job): self.id, self.payload, self.project_id, self._t = job.id, dict(job.payload), job.project_id, 0
    def progress(self, v=None, msg=None, force=False):
        if not force and time.time() - self._t < .4: return
        self._t = time.time(); vals = {"lease_until": now() + timedelta(seconds=LEASE), "updated_at": now()}
        if v is not None: vals["progress"] = max(0, min(1, v))
        if msg is not None: vals["message"] = msg
        with session() as s:
            if not s.execute(update(Job).where(Job.id == self.id, Job.status == "running").values(**vals)).rowcount: raise Cancelled()

def claim(lane, worker):
    with session() as s:
        t = now()
        cand = s.scalars(select(Job.id).where(Job.lane == lane, Job.status.in_(["queued", "paused"]), Job.run_after <= t).order_by(Job.priority.desc(), Job.created_at).limit(5)).all()
        for i in cand:
            n = s.execute(update(Job).where(Job.id == i, Job.status.in_(["queued", "paused"])).values(status="running", worker=worker, attempts=Job.attempts + 1, lease_until=t + timedelta(seconds=LEASE), error="", updated_at=t)).rowcount
            if n: s.commit(); return s.get(Job, i)

def reap():
    """Requeue work whose worker died."""
    with session() as s:
        for j in s.scalars(select(Job).where(Job.status == "running", Job.lease_until < now())):
            if j.attempts >= j.max_attempts: j.status, j.error = "failed", "The worker stopped repeatedly while running this job."
            else: j.status, j.message, j.run_after = "queued", "Recovered after an interruption", now()

def run_job(job):
    ctx = Ctx(job); stop = threading.Event()
    def beat():
        while not stop.wait(LEASE / 4):
            with session() as s: s.execute(update(Job).where(Job.id == job.id, Job.status == "running").values(lease_until=now() + timedelta(seconds=LEASE)))
    threading.Thread(target=beat, daemon=True).start()
    vals = {}
    try:
        res = HANDLERS[job.type][0](ctx); vals = dict(status="succeeded", result=res or {}, progress=1, error="")
    except Paused as e: vals = dict(status="paused", message=str(e), run_after=e.until, attempts=max(0, job.attempts - 1))
    except Cancelled: vals = None
    except Fatal as e: vals = dict(status="failed", error=str(e))
    except Exception as e:
        log.error("job %s %s failed\n%s", job.type, job.id, traceback.format_exc())
        msg = f"{type(e).__name__}: {e}"[:1500]
        if job.attempts >= job.max_attempts: vals = dict(status="failed", error=msg)
        else:
            d = min(1800, 8 * 3 ** (job.attempts - 1)) * random.uniform(.8, 1.2)
            vals = dict(status="queued", error=msg, message=f"Retry {job.attempts} of {job.max_attempts-1} in {int(d)}s", run_after=now() + timedelta(seconds=d))
    finally: stop.set()
    if vals:
        with session() as s: s.execute(update(Job).where(Job.id == job.id, Job.status == "running").values(**vals, updated_at=now(), lease_until=None))
        if vals["status"] == "failed" and (cb := FAILED.get(job.type)): cb(job, vals["error"])
FAILED = {}

def serve(stop: threading.Event, ticks=()):
    name = f"{os.uname().nodename[:20]}-{os.getpid()}"
    def loop(lane):
        while not stop.is_set():
            try: j = claim(lane, name)
            except Exception: log.exception("claim"); j = None
            if j: run_job(j)
            else: stop.wait(.7)
    for lane, n in LANES.items():
        for _ in range(n): threading.Thread(target=loop, args=(lane,), daemon=True).start()
    while not stop.is_set():
        for fn in (reap, *ticks):
            try: fn()
            except Exception: log.exception("tick %s", fn.__name__)
        stop.wait(5)
