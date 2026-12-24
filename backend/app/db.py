import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, create_engine, event
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.types import TypeDecorator
from . import config

def now(): return datetime.now(timezone.utc)
def uid(): return uuid.uuid4().hex[:16]

class UTC(TypeDecorator):
    """SQLite drops tzinfo; always hand back aware UTC datetimes."""
    impl = DateTime(timezone=True); cache_ok = True
    def process_bind_param(self, v, d): return v.astimezone(timezone.utc) if v and v.tzinfo else v
    def process_result_value(self, v, d): return v.replace(tzinfo=timezone.utc) if v and not v.tzinfo else v

class Base(DeclarativeBase):
    def dict(self, *skip):
        out = {}
        for c in self.__table__.columns:
            if c.name in skip or isinstance(c.type, LargeBinary): continue
            v = getattr(self, c.name); out[c.name] = v.isoformat() if isinstance(v, datetime) else v
        return out

def pk(): return mapped_column(String(32), primary_key=True, default=uid)
def ts(**k): return mapped_column(UTC, **k)
def js(d=dict): return mapped_column(MutableDict.as_mutable(JSON) if d is dict else JSON, default=d)

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk(); email: Mapped[str] = mapped_column(String(255), unique=True); name: Mapped[str] = mapped_column(String(120), default="")
    pw_hash: Mapped[str] = mapped_column(String(255)); role: Mapped[str] = mapped_column(String(16), default="editor"); created_at: Mapped[datetime] = ts(default=now)
class Login(Base):
    __tablename__ = "logins"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True); user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE")); expires_at: Mapped[datetime] = ts()
class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True); value: Mapped[dict | list | str | None] = mapped_column(JSON)
class Secret(Base):
    __tablename__ = "secrets"
    key: Mapped[str] = mapped_column(String(80), primary_key=True); enc: Mapped[bytes] = mapped_column(LargeBinary); updated_at: Mapped[datetime] = ts(default=now, onupdate=now)
class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[str] = pk(); name: Mapped[str] = mapped_column(String(120)); data: Mapped[dict] = js(); created_at: Mapped[datetime] = ts(default=now)
class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[str] = pk(); title: Mapped[str] = mapped_column(String(400)); slug: Mapped[str] = mapped_column(String(200), index=True); category: Mapped[str] = mapped_column(String(60), default="General")
    score: Mapped[float] = mapped_column(Float, default=0, index=True); growth: Mapped[float | None] = mapped_column(Float, nullable=True); growth_basis: Mapped[str] = mapped_column(String(200), default="")
    signals: Mapped[dict] = js(); sources: Mapped[list] = js(list); insight: Mapped[dict | None] = mapped_column(JSON, nullable=True); status: Mapped[str] = mapped_column(String(16), default="new")
    first_seen: Mapped[datetime] = ts(default=now); researched_at: Mapped[datetime] = ts(default=now, index=True)
class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = pk(); title: Mapped[str] = mapped_column(String(300)); status: Mapped[str] = mapped_column(String(24), default="draft"); prompt: Mapped[str] = mapped_column(Text, default="")
    topic_id: Mapped[str | None] = mapped_column(String(32), nullable=True); brand_id: Mapped[str | None] = mapped_column(String(32), nullable=True); campaign: Mapped[str] = mapped_column(String(120), default="")
    options: Mapped[dict] = js(); research: Mapped[dict | None] = mapped_column(JSON, nullable=True); script: Mapped[dict | None] = mapped_column(JSON, nullable=True); storyboard: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    timeline: Mapped[dict | None] = mapped_column(JSON, nullable=True); timeline_rev: Mapped[int] = mapped_column(Integer, default=0); meta: Mapped[dict | None] = mapped_column(JSON, nullable=True); qc: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    steps: Mapped[dict] = js(); render_id: Mapped[str | None] = mapped_column(String(32), nullable=True); thumb_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = ts(default=now); updated_at: Mapped[datetime] = ts(default=now, onupdate=now)
class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[str] = pk(); kind: Mapped[str] = mapped_column(String(16), index=True); role: Mapped[str] = mapped_column(String(24), default=""); name: Mapped[str] = mapped_column(String(300)); path: Mapped[str] = mapped_column(String(600)); mime: Mapped[str] = mapped_column(String(80), default="")
    size: Mapped[int] = mapped_column(Integer, default=0); width: Mapped[int] = mapped_column(Integer, default=0); height: Mapped[int] = mapped_column(Integer, default=0); duration: Mapped[float] = mapped_column(Float, default=0); has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(40), default="upload"); model: Mapped[str] = mapped_column(String(120), default=""); location: Mapped[str] = mapped_column(String(12), default="local"); license: Mapped[str] = mapped_column(String(160), default=""); attribution: Mapped[str] = mapped_column(Text, default=""); source_url: Mapped[str] = mapped_column(Text, default="")
    prompt: Mapped[str] = mapped_column(Text, default=""); project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True); peaks: Mapped[list | None] = mapped_column(JSON, nullable=True); words: Mapped[list | None] = mapped_column(JSON, nullable=True); favorite: Mapped[bool] = mapped_column(Boolean, default=False); created_at: Mapped[datetime] = ts(default=now, index=True)
class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = pk(); type: Mapped[str] = mapped_column(String(40)); lane: Mapped[str] = mapped_column(String(16), default="cpu"); status: Mapped[str] = mapped_column(String(16), default="queued", index=True); priority: Mapped[int] = mapped_column(Integer, default=0)
    payload: Mapped[dict] = js(); result: Mapped[dict | None] = mapped_column(JSON, nullable=True); progress: Mapped[float] = mapped_column(Float, default=0); message: Mapped[str] = mapped_column(Text, default=""); error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0); max_attempts: Mapped[int] = mapped_column(Integer, default=4); run_after: Mapped[datetime] = ts(default=now); lease_until: Mapped[datetime | None] = ts(nullable=True); worker: Mapped[str] = mapped_column(String(40), default="")
    project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True); created_at: Mapped[datetime] = ts(default=now); updated_at: Mapped[datetime] = ts(default=now, onupdate=now)
class AICall(Base):
    __tablename__ = "ai_calls"
    id: Mapped[str] = pk(); provider: Mapped[str] = mapped_column(String(40)); model: Mapped[str] = mapped_column(String(80)); op: Mapped[str] = mapped_column(String(40)); project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0); tokens_out: Mapped[int] = mapped_column(Integer, default=0); seconds: Mapped[float] = mapped_column(Float, default=0); ok: Mapped[bool] = mapped_column(Boolean, default=True); error: Mapped[str] = mapped_column(Text, default="")
    request: Mapped[str] = mapped_column(Text, default=""); response: Mapped[str] = mapped_column(Text, default=""); created_at: Mapped[datetime] = ts(default=now, index=True)
class ProviderState(Base):
    __tablename__ = "provider_state"
    name: Mapped[str] = mapped_column(String(40), primary_key=True); status: Mapped[str] = mapped_column(String(16), default="ok"); reason: Mapped[str] = mapped_column(Text, default=""); hold_until: Mapped[datetime | None] = ts(nullable=True); windows: Mapped[dict] = js(); failures: Mapped[int] = mapped_column(Integer, default=0); updated_at: Mapped[datetime] = ts(default=now, onupdate=now)
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = pk(); platform: Mapped[str] = mapped_column(String(20)); external_id: Mapped[str] = mapped_column(String(120)); name: Mapped[str] = mapped_column(String(200)); token: Mapped[bytes] = mapped_column(LargeBinary); expires_at: Mapped[datetime | None] = ts(nullable=True); meta: Mapped[dict] = js(); status: Mapped[str] = mapped_column(String(16), default="connected"); created_at: Mapped[datetime] = ts(default=now)
class Post(Base):
    __tablename__ = "posts"
    id: Mapped[str] = pk(); project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True); platform: Mapped[str] = mapped_column(String(20)); account_id: Mapped[str | None] = mapped_column(String(32), nullable=True); asset_id: Mapped[str | None] = mapped_column(String(32), nullable=True); thumb_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(300), default=""); caption: Mapped[str] = mapped_column(Text, default=""); hashtags: Mapped[list] = js(list); privacy: Mapped[str] = mapped_column(String(24), default="private"); options: Mapped[dict] = js()
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True); scheduled_at: Mapped[datetime | None] = ts(nullable=True); published_at: Mapped[datetime | None] = ts(nullable=True); external_id: Mapped[str] = mapped_column(String(200), default=""); url: Mapped[str] = mapped_column(Text, default=""); error: Mapped[str] = mapped_column(Text, default=""); remote: Mapped[dict] = js(); created_at: Mapped[datetime] = ts(default=now)
class Metric(Base):
    __tablename__ = "metrics"
    id: Mapped[str] = pk(); post_id: Mapped[str] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True); data: Mapped[dict] = js(); unavailable: Mapped[list] = js(list); created_at: Mapped[datetime] = ts(default=now)
class Automation(Base):
    __tablename__ = "automations"
    id: Mapped[str] = pk(); name: Mapped[str] = mapped_column(String(120)); enabled: Mapped[bool] = mapped_column(Boolean, default=False); mode: Mapped[str] = mapped_column(String(12), default="approval"); schedule: Mapped[dict] = js(); config: Mapped[dict] = js(); last_run: Mapped[datetime | None] = ts(nullable=True); next_run: Mapped[datetime | None] = ts(nullable=True); last_result: Mapped[str] = mapped_column(Text, default=""); created_at: Mapped[datetime] = ts(default=now)
class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True); actor: Mapped[str] = mapped_column(String(255)); action: Mapped[str] = mapped_column(String(80)); detail: Mapped[str] = mapped_column(Text, default=""); created_at: Mapped[datetime] = ts(default=now)

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True, connect_args={"timeout": 30, "check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {})
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _pragma(c, _):
        for p in ("journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON", "busy_timeout=30000"): c.execute(f"PRAGMA {p}")
Maker = sessionmaker(engine, expire_on_commit=False)

@contextmanager
def session():
    s = Maker()
    try: yield s; s.commit()
    except BaseException: s.rollback(); raise
    finally: s.close()

DEFAULTS = {
    "allow_paid": False,
    "providers": {"claude_cli": {"enabled": True, "model": "opus", "path": ""}, "ollama": {"enabled": True, "model": "qwen3.5:9b"},
                  "anthropic_api": {"enabled": False, "model": "claude-opus-5-6"}, "openai_compatible": {"enabled": False, "model": "", "base_url": ""}},
    "routes": {"default": ["claude_cli", "ollama"]},
    "weekly_threshold": 0.90,
    "generation": {"image": "flux_local", "video": "none", "voice": "am_michael", "voice_speed": 1.05, "image_steps": 4},
    "research": {"interval_hours": 6, "enabled": False, "geo": "US", "feeds": [
        "https://feeds.arstechnica.com/arstechnica/index", "https://www.theverge.com/rss/index.xml", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "https://feeds.bbci.co.uk/news/technology/rss.xml", "https://www.quantamagazine.org/feed/", "https://www.sciencedaily.com/rss/top/science.xml", "https://feeds.npr.org/1019/rss.xml"]},
    "safety": {"blocked_terms": [], "require_sources": True, "require_ai_disclosure": True, "allow_sharealike": False},
}
def get_setting(key):
    with session() as s:
        r = s.get(Setting, key); d = DEFAULTS.get(key)
        if not r: return d
        return {**d, **r.value} if isinstance(d, dict) and isinstance(r.value, dict) else r.value
def set_setting(key, value):
    with session() as s: s.merge(Setting(key=key, value=value))
