import hashlib, os, secrets, threading, time
from collections import defaultdict, deque
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from . import config
from .db import Audit, Login, Secret, User, now, session

_ph = PasswordHasher()
def _key():
    if k := os.environ.get("CUTROOM_SECRET_KEY"): return k.encode()
    p = config.DATA / "secret.key"
    try:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f: f.write(Fernet.generate_key())
    except FileExistsError: pass
    for _ in range(50):
        if b := p.read_bytes(): return b
        time.sleep(.02)
    raise RuntimeError("secret.key is empty")
fernet = Fernet(_key())
def encrypt(t: str) -> bytes: return fernet.encrypt(t.encode())
def decrypt(b: bytes) -> str: return fernet.decrypt(b).decode()
def set_secret(k, v):
    with session() as s:
        if v: s.merge(Secret(key=k, enc=encrypt(v), updated_at=now()))
        elif r := s.get(Secret, k): s.delete(r)
def get_secret(k):
    if v := os.environ.get(k.upper()): return v
    with session() as s: r = s.get(Secret, k); return decrypt(r.enc) if r else None

def hash_pw(p): return _ph.hash(p)
_DUMMY = _ph.hash("not-a-real-password")
def check_pw(h, p):
    try: return _ph.verify(h or _DUMMY, p) and bool(h)
    except (VerifyMismatchError, InvalidHashError): return False
def _h(t): return hashlib.sha256(t.encode()).hexdigest()
def new_login(s, user):
    t = secrets.token_urlsafe(32); s.add(Login(token_hash=_h(t), user_id=user.id, expires_at=now() + timedelta(days=30))); return t
def user_for(token):
    if not token: return None
    with session() as s:
        l = s.get(Login, _h(token))
        return s.get(User, l.user_id) if l and l.expires_at > now() else None
def end_login(token):
    with session() as s:
        if token and (l := s.get(Login, _h(token))): s.delete(l)

def current(req: Request) -> User:
    u = user_for(req.cookies.get("cutroom"))
    if not u: raise HTTPException(401, "Sign in to continue")
    # Cookie auth plus a header browsers will not send cross-site without CORS approval.
    if req.method not in ("GET", "HEAD") and req.headers.get("x-cutroom") != "1": raise HTTPException(403, "Missing request header")
    return u
def owner(req: Request) -> User:
    u = current(req)
    if u.role != "owner": raise HTTPException(403, "Only the workspace owner can do this")
    return u

class Limiter:
    def __init__(self): self.h = defaultdict(deque); self.l = threading.Lock()
    def hit(self, key, n, per):
        with self.l:
            q, t = self.h[key], time.monotonic()
            while q and q[0] < t - per: q.popleft()
            if len(q) >= n: raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
            q.append(t)
limiter = Limiter()
def audit(actor, action, detail=""):
    with session() as s: s.add(Audit(actor=actor, action=action, detail=str(detail)[:2000]))
