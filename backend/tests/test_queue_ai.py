import json, subprocess, sys, os, time
from datetime import timedelta
import pytest
from app import ai, jobs
from app.db import AICall, Job, ProviderState, get_setting, now, session, set_setting
from app.jobs import Fatal, Paused, claim, enqueue, handler, reap, run_job
def J(i):
    with session() as s: return s.get(Job, i)
def due(i):
    with session() as s: s.get(Job, i).run_after = now()

def test_job_retries_then_fails():
    @handler("t", attempts=2)
    def f(ctx): raise RuntimeError("flaky")
    i = enqueue("t"); run_job(claim("net", "w")); assert J(i).status == "queued" and J(i).run_after > now() and "flaky" in J(i).error
    assert claim("net", "w") is None  # backoff respected
    due(i); run_job(claim("net", "w")); assert J(i).status == "failed"
def test_fatal_does_not_retry():
    @handler("t")
    def f(ctx): raise Fatal("no")
    i = enqueue("t"); run_job(claim("net", "w")); assert J(i).status == "failed" and J(i).error == "no"
def test_pause_waits_and_costs_no_attempt():
    calls = []
    @handler("t", attempts=1)
    def f(ctx):
        calls.append(1)
        if len(calls) < 4: raise Paused("limit", now() + timedelta(hours=1))
    i = enqueue("t")
    for _ in range(3):
        run_job(claim("net", "w")); assert J(i).status == "paused" and claim("net", "w") is None; due(i)
    run_job(claim("net", "w")); assert J(i).status == "succeeded"
def test_two_workers_cannot_claim_one_job():
    handler("t")(lambda c: None); enqueue("t"); assert claim("net", "a") and claim("net", "b") is None
def test_cancel_wins_over_late_result():
    @handler("t")
    def f(ctx):
        with session() as s: s.get(Job, ctx.id).status = "cancelled"
        ctx.progress(.5, force=True)
    i = enqueue("t"); run_job(claim("net", "w")); assert J(i).status == "cancelled"
def test_killed_worker_is_recovered():
    """A real process dies mid-job; its lease lapses and the job runs again elsewhere."""
    runs = []
    handler("t")(lambda c: runs.append(1)); i = enqueue("t")
    code = "import os\nfrom app import jobs\njobs.handler('t')(lambda c: None)\nassert jobs.claim('net','dead')\nos._exit(9)"
    assert subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(os.path.dirname(__file__)), env={**os.environ, "PYTHONPATH": "."}).returncode == 9
    assert J(i).status == "running"; reap(); assert J(i).status == "running"  # lease still valid
    with session() as s: s.get(Job, i).lease_until = now() - timedelta(seconds=1)
    reap(); run_job(claim("net", "w")); assert J(i).status == "succeeded" and runs == [1]

S = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}
@pytest.fixture
def two(monkeypatch):
    log = []; beh = {"claude_cli": lambda: {"a": "c"}, "ollama": lambda: {"a": "o"}}
    for n in beh: monkeypatch.setitem(ai.ADAPTERS, n, lambda sy, p, sc, cfg, n=n: (log.append((n, p)), (beh[n](), 1, 1, n))[1])
    return log, beh
def boom(e):
    def f(): raise e
    return f
def test_limit_falls_back_then_holds(two):
    log, beh = two; reset = now() + timedelta(hours=3); beh["claude_cli"] = boom(ai.Limited("limit", reset))
    assert ai.run("script", "s", "p", S)[0] == {"a": "o"}; ai.run("script", "s", "p", S)
    assert [n for n, _ in log] == ["claude_cli", "ollama", "ollama"]  # held provider is not called again
    with session() as s: assert s.get(ProviderState, "claude_cli").hold_until == reset
def test_everything_limited_pauses_until_first_reset(two):
    _, beh = two; a, b = now() + timedelta(hours=3), now() + timedelta(hours=1); beh["claude_cli"] = boom(ai.Limited("x", a)); beh["ollama"] = boom(ai.Limited("y", b))
    with pytest.raises(Paused) as e: ai.run("script", "s", "p", S)
    assert e.value.until == b
def test_bad_output_is_corrected(two):
    log, beh = two; n = iter([{"b": 1}, {"a": "ok"}]); beh["claude_cli"] = lambda: next(n)
    assert ai.run("x", "s", "p", S)[0] == {"a": "ok"}; assert "rejected" in log[1][1]
def ev(u, at, st="allowed"): return [json.dumps({"type": "rate_limit_event", "rate_limit_info": {"rateLimitType": "seven_day", "utilization": u, "resetsAt": int(at.timestamp()), "status": st}}), json.dumps({"type": "result", "result": "hi"})]
def test_weekly_reserve_holds_and_reset_is_verified(two):
    _, beh = two; reset = now() + timedelta(days=2); use = {"u": .91}
    def call(): ai.parse_cli(ev(use["u"], reset)); return {"a": "c"}
    beh["claude_cli"] = call; assert ai.run("x", "s", "p", S)[1]["provider"] == "claude_cli"
    assert ai.run("x", "s", "p", S)[1]["provider"] == "ollama"
    def lapse():
        with session() as s: s.get(ProviderState, "claude_cli").hold_until = now() - timedelta(seconds=1)
    lapse(); ai.run("x", "s", "p", S)  # one probe goes through; provider still reports 91%
    assert not ai.ready("claude_cli")[0]
    lapse(); use["u"] = .02; ai.run("x", "s", "p", S); assert ai.ready("claude_cli") == (True, None)
def test_rejected_event_raises_limit():
    with pytest.raises(ai.Limited): ai.parse_cli(ev(1.0, now() + timedelta(hours=1), "rejected"))
def test_paid_providers_need_permission():
    set_setting("routes", {"default": ["anthropic_api", "ollama"]}); set_setting("providers", {**get_setting("providers"), "anthropic_api": {"enabled": True, "model": "claude-opus-5-6"}})
    assert [n for n, _ in ai.route("x")] == ["ollama"]; set_setting("allow_paid", True); assert ai.route("x")[0][0] == "anthropic_api"
def test_cli_does_not_inherit_session_credentials(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "x"); monkeypatch.setenv("ANTHROPIC_API_KEY", "y"); assert not [k for k in ai._cli_env() if k.startswith(("CLAUDE", "ANTHROPIC"))]

def test_a_scan_runs_from_the_queue_and_saves_topics(monkeypatch):
    from app import research
    from app.db import Job, Topic, session
    from app.jobs import claim, enqueue, run_job
    item = dict(source="Feed", title="Rare comet returns tonight", url="https://example.com/a", metric="1", desc="", strength=.8, growth=None, basis="", category="Science")
    for f in ("s_trends", "s_wiki", "s_hn", "s_youtube", "s_reddit"): monkeypatch.setattr(research, f, lambda geo: [])
    monkeypatch.setattr(research, "s_feed", lambda u: [item])
    with session() as s: enqueue("research", {"insights": False}, s=s)
    run_job(claim("net", "w"))
    with session() as s: j = s.query(Job).one(); assert j.status == "succeeded", j.error; assert s.query(Topic).one().title == item["title"]

def test_short_tasks_get_a_short_limit_on_the_local_model(monkeypatch):
    from app import ai, content
    got = []
    def fake(system, prompt, schema, cfg): got.append((cfg["max_tokens"], schema["properties"]["claims"]["maxItems"])); return dict(claims=[], policy_risk="none", policy_note=""), 1, 1, "m"
    monkeypatch.setitem(ai.ADAPTERS, "ollama", fake); monkeypatch.setattr(ai, "route", lambda op: [("ollama", {})])
    ai.run("check", "s", "p", content.CHECK); assert got == [(2000, 14)]
