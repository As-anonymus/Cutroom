"""One interface for every language-model task, with routing, quota holds and fallbacks."""
import json, os, re, subprocess, threading, time
from datetime import datetime, timedelta, timezone
import httpx
from . import config
from .db import DEFAULTS, AICall, ProviderState, get_setting, now, session
from .jobs import Paused
from .security import get_secret

PAID = {"anthropic_api", "openai_compatible"}
LABEL = {"claude_cli": "Claude (your signed-in CLI)", "ollama": "Local model (Ollama)", "anthropic_api": "Claude API", "openai_compatible": "OpenAI-compatible endpoint"}
GPU = threading.RLock()  # 16 GB of unified memory: one large local model at a time

class Limited(Exception):
    def __init__(self, msg, until=None): super().__init__(msg); self.until = until
class Unavailable(Exception): pass
class NotSetUp(Unavailable): """Nothing was attempted, so it does not belong in the activity log."""
class BadOutput(Exception): pass

# ---------- quota state
def _state(s, name): 
    st = s.get(ProviderState, name)
    if not st: st = ProviderState(name=name, status="ok", windows={}, failures=0, reason=""); s.add(st)
    return st
def record_window(name, kind, utilization, resets_at, status=None):
    """Store what the provider officially reported and hold at the weekly threshold."""
    thr = get_setting("weekly_threshold")
    with session() as s:
        st = _state(s, name); w = dict(st.windows)
        w[kind] = {"utilization": utilization, "resets_at": resets_at.isoformat() if resets_at else None, "status": status, "seen_at": now().isoformat()}; st.windows = w
        if kind.startswith("seven_day") and utilization is not None and utilization >= thr:
            st.status, st.hold_until = "held", resets_at or now() + timedelta(hours=6)
            st.reason = f"Weekly usage is at {utilization:.0%}, past the {thr:.0%} reserve. Remaining capacity is kept for you."
def hold(name, reason, until=None):
    with session() as s:
        st = _state(s, name); st.failures += 1; st.status = "held"; st.reason = reason
        st.hold_until = until or now() + timedelta(seconds=min(3600, 60 * 2 ** (st.failures - 1)))
def ready(name):
    """After a hold's end time, let one call through as a probe. Only success clears the hold."""
    with session() as s:
        st = _state(s, name)
        if st.status == "ok": return True, None
        if st.hold_until and st.hold_until > now(): return False, st.hold_until
        st.status = "held"; st.hold_until = now() + timedelta(minutes=5); st.reason = "Checking whether the limit has reset"
        return True, None
def _ok(name):
    with session() as s:
        st = _state(s, name)
        if st.status == "held" and st.reason.startswith("Weekly usage is at"): return
        st.status, st.reason, st.hold_until, st.failures = "ok", "", None, 0

# ---------- adapters: (system, prompt, schema, cfg) -> (data, tokens_in, tokens_out, model)
def claude_path(cfg=None):
    p = (cfg or {}).get("path") or config.tool("claude")
    if not p:
        for c in ("~/.local/bin/claude", "~/.claude/local/claude"):
            if os.path.exists(os.path.expanduser(c)): return os.path.expanduser(c)
    return p
def _cli_env():
    # Use the login the person made with `claude auth login`; never inherit a parent session's credentials.
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
def claude_status(cfg=None):
    p = claude_path(cfg)
    if not p: return {"installed": False, "logged_in": False}
    try:
        d = json.loads(subprocess.run([p, "auth", "status"], capture_output=True, text=True, timeout=20, env=_cli_env()).stdout)
        return {"installed": True, "logged_in": bool(d.get("loggedIn")), "method": d.get("authMethod"), "plan": d.get("subscriptionType")}
    except Exception as e: return {"installed": True, "logged_in": False, "error": str(e)[:200]}
def _epoch(v): return datetime.fromtimestamp(v, timezone.utc) if v else None

def parse_cli(lines, name="claude_cli"):
    result = None
    for line in lines:
        try: m = json.loads(line)
        except ValueError: continue
        if m.get("type") == "rate_limit_event":
            r = m.get("rate_limit_info") or {}
            record_window(name, r.get("rateLimitType") or "unknown", r.get("utilization"), _epoch(r.get("resetsAt")), r.get("status"))
            if r.get("status") == "rejected": raise Limited("Claude usage limit reached", _epoch(r.get("resetsAt")))
        elif m.get("type") == "result": result = m
    if not result: raise Unavailable("Claude CLI returned no result")
    if result.get("is_error"):
        t = str(result.get("result") or result.get("errors") or "")
        if re.search(r"limit|429|overloaded", t, re.I):
            m = re.search(r"\|(\d{10})", t); raise Limited(t[:300], _epoch(int(m[1])) if m else None)
        raise Unavailable(t[:300] or "Claude CLI error")
    return result
def claude_cli(system, prompt, schema, cfg):
    p = claude_path(cfg)
    if not p: raise NotSetUp("Claude Code is not installed. Run: npm install -g @anthropic-ai/claude-code, then: claude auth login")
    cwd = config.TMP / "claude-empty"; cwd.mkdir(exist_ok=True)
    cmd = [p, "-p", "--output-format", "stream-json", "--verbose", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system, "--model", cfg.get("model") or "opus"]
    if schema: cmd += ["--json-schema", json.dumps(schema)]
    try: r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=600, env=_cli_env(), cwd=cwd)
    except subprocess.TimeoutExpired: raise Unavailable("Claude CLI timed out")
    if not r.stdout.strip(): raise Unavailable(r.stderr.strip()[:300] or "Claude CLI produced no output")
    res = parse_cli(r.stdout.splitlines()); u = res.get("usage") or {}
    if schema and res.get("structured_output") is None: raise BadOutput("Claude returned no structured output")
    return (res["structured_output"] if schema else res.get("result", "")), sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")), u.get("output_tokens", 0), cfg.get("model") or "opus"

def anthropic_api(system, prompt, schema, cfg):
    import anthropic
    key = get_secret("anthropic_api_key")
    model = cfg.get("model") or "claude-opus-5-6"
    oc = {"effort": "medium"}
    if schema: oc["format"] = {"type": "json_schema", "schema": schema}
    try:
        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        with client.beta.messages.stream(model=model, max_tokens=32000, system=system, output_config=oc, betas=["server-side-fallback-2026-07-01"], fallbacks="default", messages=[{"role": "user", "content": prompt}]) as st: m = st.get_final_message()
    except anthropic.AuthenticationError as e: raise Unavailable("The Claude API key was rejected") from e
    except anthropic.RateLimitError as e:
        ra = e.response.headers.get("retry-after"); raise Limited("Claude API rate limit", now() + timedelta(seconds=float(ra)) if ra else None) from e
    except anthropic.APIStatusError as e:
        if e.status_code >= 500: raise Limited(f"Claude API is unavailable ({e.status_code})") from e
        raise Unavailable(f"Claude API: {e.message}"[:300]) from e
    except (anthropic.APIConnectionError, anthropic.AnthropicError, TypeError) as e: raise Unavailable(f"Claude API: {e}"[:300]) from e
    if m.stop_reason not in ("end_turn", "stop_sequence"): raise BadOutput(f"Claude stopped early: {m.stop_reason}")
    text = "".join(b.text for b in m.content if b.type == "text")
    return (json.loads(text) if schema else text), m.usage.input_tokens, m.usage.output_tokens, m.model

def ollama(system, prompt, schema, cfg):
    model = cfg.get("model") or "qwen3.5:9b"
    body = {"model": model, "stream": False, "think": False, "keep_alive": "3m", "options": {"num_ctx": 12288, "temperature": .7, "num_predict": cfg.get("max_tokens", 6000)}, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if schema: body["format"] = schema
    with GPU:
        try: r = httpx.post(config.OLLAMA_URL + "/api/chat", json=body, timeout=900)
        except httpx.HTTPError as e: raise Unavailable("Ollama is not running. Start it with: ollama serve") from e
    if r.status_code == 404: raise Unavailable(f"Local model {model} is not downloaded. Run: ollama pull {model}")
    if r.status_code >= 400: raise Unavailable(f"Ollama: {r.text[:200]}")
    d = r.json(); t = d["message"]["content"]
    if d.get("done_reason") == "length": raise BadOutput("Local model ran out of output room")
    return (json.loads(t) if schema else t), d.get("prompt_eval_count", 0), d.get("eval_count", 0), model
def free_local_llm():
    """Give the memory back before an image model loads."""
    try:
        for m in httpx.get(config.OLLAMA_URL + "/api/ps", timeout=3).json().get("models", []): httpx.post(config.OLLAMA_URL + "/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=20)
    except httpx.HTTPError: pass

def openai_compatible(system, prompt, schema, cfg):
    if not cfg.get("base_url") or not cfg.get("model"): raise Unavailable("Set a base URL and model for this endpoint")
    body = {"model": cfg["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if schema: body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema, "strict": True}}
    try: r = httpx.post(cfg["base_url"].rstrip("/") + "/chat/completions", json=body, headers={"authorization": f"Bearer {get_secret('openai_compatible_key') or 'none'}"}, timeout=600)
    except httpx.HTTPError as e: raise Unavailable(f"Endpoint unreachable: {e}") from e
    if r.status_code == 429:
        ra = r.headers.get("retry-after", ""); raise Limited("Endpoint rate limit", now() + timedelta(seconds=int(ra)) if ra.isdigit() else None)
    if r.status_code >= 400: raise Unavailable(f"Endpoint error {r.status_code}: {r.text[:200]}")
    d = r.json(); t = d["choices"][0]["message"]["content"]; u = d.get("usage", {})
    return (json.loads(t) if schema else t), u.get("prompt_tokens", 0), u.get("completion_tokens", 0), cfg["model"]
ADAPTERS = {"claude_cli": claude_cli, "ollama": ollama, "anthropic_api": anthropic_api, "openai_compatible": openai_compatible}

# ---------- orchestration
def check(data, schema, path="$"):
    """Small validator for the schema subset we use; local models can drift."""
    t = schema.get("type")
    if t == "object":
        if not isinstance(data, dict): raise BadOutput(f"{path} is not an object")
        for k in schema.get("required", []):
            if k not in data: raise BadOutput(f"{path}.{k} is missing")
        for k, v in schema.get("properties", {}).items():
            if k in data: check(data[k], v, f"{path}.{k}")
    elif t == "array":
        if not isinstance(data, list): raise BadOutput(f"{path} is not a list")
        for i, x in enumerate(data): check(x, schema["items"], f"{path}[{i}]")
    elif t == "string" and not isinstance(data, str) or t in ("number", "integer") and (not isinstance(data, (int, float)) or isinstance(data, bool)) or t == "boolean" and not isinstance(data, bool): raise BadOutput(f"{path} should be {t}")
    if "enum" in schema and data not in schema["enum"]: raise BadOutput(f"{path}={data!r} is not an allowed value")

def route(op):
    r = get_setting("routes"); names = r.get(op) or r["default"]; prov = {**DEFAULTS["providers"], **get_setting("providers")}; paid = get_setting("allow_paid")
    return [(n, prov[n]) for n in names if n in ADAPTERS and prov.get(n, {}).get("enabled") and (paid or n not in PAID)]
ROOM = {"check": 2000, "facts": 2600, "query": 300} # tokens; when a small model rambles on a short task, stop it early and ask again
def unbounded(s):
    """Array limits keep a small local model from rambling. Hosted structured output does not accept them, so only Ollama gets them."""
    if isinstance(s, dict): return {k: unbounded(v) for k, v in s.items() if k not in ("minItems", "maxItems")}
    return [unbounded(x) for x in s] if isinstance(s, list) else s
def run(op, system, prompt, schema=None, project_id=None, validate=None):
    errors, waits = [], []
    for name, cfg in route(op):
        ok, until = ready(name)
        if not ok: waits.append(until); errors.append(f"{LABEL[name]}: waiting for its limit to reset"); continue
        extra = ""
        for attempt in range(3):
            t0 = time.time(); call = dict(provider=name, model=cfg.get("model", ""), op=op, project_id=project_id, request=(prompt + extra)[-12000:])
            try:
                data, ti, to, model = ADAPTERS[name](system, prompt + extra, schema, {**cfg, "max_tokens": ROOM.get(op, 6000)}) if name == "ollama" else ADAPTERS[name](system, prompt + extra, unbounded(schema), cfg)
                if schema: check(data, schema)
                if validate: validate(data)
            except Limited as e:
                _log(call, t0, False, str(e)); hold(name, str(e), e.until); errors.append(f"{LABEL[name]}: {e}")
                with session() as s: waits.append(_state(s, name).hold_until)
                break
            except (BadOutput, ValueError) as e:
                _log(call, t0, False, str(e)); errors.append(f"{LABEL[name]}: {e}"); extra = f"\n\nYour previous answer was rejected: {e}. Fix that and answer again."; continue
            except Unavailable as e:
                if not isinstance(e, NotSetUp): _log(call, t0, False, str(e))
                errors.append(f"{LABEL[name]}: {e}"); break
            _ok(name); _log({**call, "model": model}, t0, True, "", ti, to, data); return data, {"provider": name, "model": model}
    msg = "; ".join(dict.fromkeys(errors)) or "No AI provider is enabled"
    raise Paused("Waiting for an AI provider. " + msg, min([w for w in waits if w] or [now() + timedelta(minutes=10)]))
def _log(call, t0, ok, err, ti=0, to=0, data=None):
    with session() as s: s.add(AICall(**call, seconds=time.time() - t0, ok=ok, error=err, tokens_in=ti, tokens_out=to, response=json.dumps(data)[:20000] if data is not None else ""))
def models():
    try: return [m["name"] for m in httpx.get(config.OLLAMA_URL + "/api/tags", timeout=3).json()["models"]]
    except (httpx.HTTPError, KeyError, ValueError): return []
