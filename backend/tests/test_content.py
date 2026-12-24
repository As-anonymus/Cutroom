from app import assemble, content
def script(*b): return {"beats": [dict(role=r, narration=n) for r, n in b]}
def test_lint_catches_slop(): 
    i = content.lint(script(("setup", "In today's fast-paced world, let's dive in and unlock the secrets of success.")), 40); assert any("stock phrase" in x for x in i) and any("Too short" in x for x in i) and any("hook" in x for x in i)
def test_caption_pages_cover_every_word_in_order():
    w = [dict(w=f"w{i}" + ("." if i % 7 == 6 else ""), s=i * .3, e=i * .3 + .25) for i in range(40)]; c = assemble.caption_clips(w, 2, "bold", 12.1)
    assert [x["w"] for p in c for x in p["words"]] == [x["w"] for x in w]; assert all(b["start"] >= a["start"] + a["duration"] - .002 for a, b in zip(c, c[1:]))
def test_echoes_of_one_event_are_discounted():
    from app import research
    g = lambda t, sc: (sc, None, False, {"items": [research.item(t, "Wikipedia", "u", 1)]})
    out = [x[3]["items"][0]["title"] for x in research.spread([g("Ada Lovelace", 80), g("Byron Lovelace", 70), g("Lovelace (film)", 69), g("Solar storm", 60)])]
    assert out[:2] == ["Ada Lovelace", "Solar storm"]
def test_fetcher_refuses_private_addresses():
    import pytest
    from app import research
    for u in ("http://127.0.0.1:8787/api/health", "http://localhost/", "http://169.254.169.254/latest", "http://10.0.0.1/", "http://[::1]/"):
        with pytest.raises(PermissionError): research.get(u)
def test_wikipedia_refusal_stops_requests(monkeypatch):
    import pytest, httpx
    from app import research
    n = []; tr = httpx.MockTransport(lambda r: (n.append(r.headers["user-agent"]), httpx.Response(403))[1]); C = httpx.Client
    monkeypatch.setattr(research.httpx, "Client", lambda **k: C(transport=tr, headers=k["headers"]))
    with pytest.raises(httpx.HTTPStatusError): research.get("https://en.wikipedia.org/w/api.php")
    with pytest.raises(research.Refused): research.get("https://wikimedia.org/api/x")
    assert len(n) == 1 and "Mozilla" not in n[0]
def test_claims_need_a_real_quote():
    r = {"sources": [{"title": "Carrington", "text": "The storm of September 1859 caused fires in telegraph stations."}]}; C = lambda claim, quote, s=True: dict(claim=claim, quote=quote, supported=s, note="")
    v = content.verify([C("Stations caught fire in 1859", "caused fires in telegraph stations"), C("Made up", "operators cheered loudly"), C("40 stations burned", "fires in telegraph stations"), C("They unplugged batteries", "operators unplugged their batteries", False)], r, "Angle: operators unplugged their batteries.")
    assert [x["supported"] for x in v] == [True, False, False, False] and [x["from_brief"] for x in v] == [False, False, False, True]
def test_setting_leads_every_image_prompt():
    from app import content
    t = content.image_prompt({"image_prompt": "Wires against the sky."}, {"setting": "Boston, 1859, wooden poles.", "style": "35mm film", "palette": "amber"})
    assert t == "Boston, 1859, wooden poles. Wires against the sky. 35mm film. Palette: amber. No text."
    assert content.image_prompt({"image_prompt": "A cat"}, {"style": "x", "palette": "y"}).startswith("A cat.")
def test_images_survive_a_crash_halfway(monkeypatch, tmp_path):
    import pytest
    from PIL import Image
    from app import ai, generate, media
    def fake(script, req, on=None, timeout=0, on_item=None):
        Image.new("RGB", (64, 64), "red").save(req["items"][0]["out"]); on_item({"index": 0}); raise RuntimeError("out of memory")
    monkeypatch.setattr(media, "ml", fake); monkeypatch.setattr(ai, "free_local_llm", lambda: None); monkeypatch.setattr(generate.platform, "system", lambda: "Darwin"); monkeypatch.setattr(generate.platform, "machine", lambda: "arm64")
    got = []
    with pytest.raises(RuntimeError): generate.images([{"prompt": "a"}, {"prompt": "b"}], "9:16", done=lambda k, i: got.append((k, i)))
    assert len(got) == 1 and got[0][0] == 0 and got[0][1]
