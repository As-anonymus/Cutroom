import pytest
from app import firstrun as F

def test_a_new_computer_is_told_what_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "HUB", tmp_path); monkeypatch.setattr(F.ai, "models", lambda: [])
    s = F.status(); assert not s["ready"] and not any(m["ok"] for m in s["models"]) and {m["id"] for m in s["models"] if m["needed"]} == {"writer", "voice"}
    d = tmp_path / "models--hexgrad--Kokoro-82M/snapshots/abc"; d.mkdir(parents=True); (d / "config.json").touch(); assert not F.have("voice") # a half-finished download does not count
    (d / "kokoro-v1_0.pth").touch(); assert not F.have("voice"); (d / "voices").mkdir(); (d / "voices/af_heart.pt").touch(); assert F.have("voice")
def test_a_model_in_parts_is_ready_only_when_every_part_is(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "HUB", tmp_path); d = tmp_path / "models--Runpod--FLUX.2-klein-4B-mflux-4bit/snapshots/abc"
    for k in ("transformer", "text_encoder", "vae"): (d / k).mkdir(parents=True)
    (d / "README.md").touch(); assert not F.have("images")
    (d / "vae/0.safetensors").touch(); (d / "text_encoder/0.safetensors").touch(); (d / "transformer/0.safetensors").touch(); (d / "transformer/model.safetensors.index.json").write_text('{"weight_map": {"a": "0.safetensors", "b": "1.safetensors"}}')
    assert not F.have("images"); (d / "transformer/1.safetensors").touch(); assert F.have("images")
class Ctx:
    payload = {"model": "writer"}; seen = []
    def progress(self, v, m=None, force=False): self.seen.append(v)
def test_the_writing_model_is_pulled_with_progress_and_errors_are_passed_on(monkeypatch):
    lines, got = ['{"status":"pulling","total":100,"completed":40}', '{"status":"success"}'], []
    class R:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def iter_lines(self): got.append(1); return iter(lines)
    monkeypatch.setattr(F.httpx, "stream", lambda *a, **k: R()); monkeypatch.setattr(F.ai, "models", lambda: ["qwen3.5:9b"] if got else [])
    c = Ctx(); assert F.fetch(c) == {"model": "writer"} and .4 in c.seen
    got.clear(); lines[:] = ['{"error":"no space"}']; monkeypatch.setattr(F.ai, "models", lambda: [])
    with pytest.raises(RuntimeError, match="no space"): F.fetch(c)
def test_job_updates_name_the_model_but_not_other_payloads():
    from app.api import job_out
    from app.db import Job
    assert job_out(Job(type="fetch_model", payload={"model": "voice"}))["model"] == "voice"
    o = job_out(Job(type="gen_voice", payload={"text": "private", "model": "x"})); assert "payload" not in o and "model" not in o
