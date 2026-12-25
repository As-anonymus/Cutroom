import json, re, subprocess
import pytest
from app import ai, assemble, config, media, stories
from app.db import Asset, Project, session

def test_plan_lines_are_read_and_repaired():
    d = stories.read_plan(dict(mood="calm", cast=["Little Mia | girl | child | brown | long | black | yellow | purple | yes | none | cape", "ganesha | ganesha", "Bolt | robot | teal"], scenes=[
        "1. Forest | night | little mia shiver walk left ; ganesha fall talk left ; ghost run run right | none | none | wide | wind | cut | none", "woods | night | bolt smiles jumping right | lamp | sparks | wide | none | zoom | The way home at last"]), 2)
    a, b = d["scenes"]; mia, g = a["actors"]
    assert d["cast"][0] == dict(id="little_mia", kind="person", age="child", skin="brown", hair="long", hair_color="black", color="yellow", color2="purple", dress=True, hat="none", extra="cape") and d["cast"][2]["color"] == "teal"
    assert (mia["who"], mia["action"], mia["then"], mia["spot"]) == ("little_mia", "scared", "walk", "left") and a["text_overlay"] == "" and a["sfx"] == "wind"
    assert g["action"] == "sit" and g["spot"] != "left" and len(a["actors"]) == 2 # gods are not shown falling, two never share a spot, strangers are dropped
    assert b["place"] == "forest" and b["actors"][0]["action"] == "wave" and b["actors"][0]["then"] == "jump" and b["shot"] != "wide" and b["text_overlay"] == "The way home at"
def test_a_character_missing_from_the_cast_is_added():
    d = stories.read_plan(dict(mood="calm", cast=["buzzy | robot | adult | gray | none"], scenes=["forest | night | rabbit sad talk center | none | hearts | medium | pop | lost way"]), 1)
    assert [(c["id"], c["kind"], c["color"]) for c in d["cast"]] == [("buzzy", "robot", "gray"), ("rabbit", "rabbit", "none")] and d["scenes"][0]["text_overlay"] == "lost way" and d["scenes"][0]["transition"] == "cut"
def test_plan_without_actors_or_scenes_is_sent_back():
    for bad in (dict(cast=["mia | person"], scenes=["town | day | nobody walk walk left"]), dict(cast=["mia | person"], scenes=[]), dict(cast=[], scenes=["town | day | mia walk walk left"])):
        with pytest.raises(ai.BadOutput): stories.read_plan(dict(mood="calm", **bad), 1)
def test_every_catalog_entry_is_drawn_by_the_engine():
    src = (config.ROOT / "scenes3d/play.js").read_text()
    for group in ("actions", "props", "effects", "shots", "places"):
        for x in stories.CAT[group]:
            if x in ("none", "idle", "town"): continue # defaults
            assert re.search(rf"\b{x}\b", src), f"{group}: {x}"
def test_original_story_skips_research(monkeypatch):
    monkeypatch.setattr(assemble.research, "gather", lambda *a: pytest.fail("looked something up"))
    with session() as s: p = Project(title="t", prompt="p", options={"visuals": "3d", "tale": "original"}); s.add(p); s.flush(); pid = p.id
    assemble.st_research(pid, assemble.load(pid), None, {}, None, ""); assert assemble.load(pid)["research"]["sources"] == []
def test_story_clip_plays_at_full_speed_for_the_whole_scene():
    v = dict(id="v", kind="audio", duration=2.0, words=[], model="Kokoro"); L = assemble.scene_len(dict(role="hook"), 0, 1, 2.0)
    p = dict(options={"visuals": "3d"}, storyboard=dict(kind="3d", music_id="m", mood="calm", scenes=[dict(id="s1", n=1, role="hook", voice_id="v", asset_id="a", camera="wide", transition="cut", sfx="none", text_overlay="")]), script=dict(title="t"), title="t")
    c = next(t for t in assemble.build(p, dict(v=v, a=dict(id="a", kind="video", duration=L, width=1080, height=1920, model=stories.MODEL)))["tracks"] if t["type"] == "video")["clips"]
    assert len(c) == 1 and c[0]["speed"] == 1 and abs(c[0]["duration"] - L) < .001 and "grain" not in c[0]["color"]
def test_missing_browser_is_explained(monkeypatch, tmp_path):
    src = (config.ROOT / "scenes3d/render.mjs").read_text(); fake = config.ROOT / "scenes3d/.test-render.mjs"
    fake.write_text(re.sub(r"const CHROME = \[.*?\]", "const CHROME = ['/nope']", src, flags=re.S)); j = tmp_path / "j.json"; j.write_text(json.dumps(dict(story="play", w=64, h=64, fps=30, scenes=[dict(dur=1, words=[], out=str(tmp_path / "a.mp4"))])))
    try: r = subprocess.run(["node", str(fake), str(j)], capture_output=True, text=True, timeout=30)
    finally: fake.unlink()
    assert r.returncode == 1 and "need Google Chrome" in r.stdout
def test_array_limits_only_reach_the_local_model():
    s = stories.stage(7); assert s["properties"]["scenes"]["maxItems"] == 7 and "maxItems" not in json.dumps(ai.unbounded(s)) and ai.unbounded(s)["properties"]["cast"]["items"] == {"type": "string"}
def test_new_narration_animates_a_story_again():
    from fastapi.testclient import TestClient
    from app.api import app
    from app.db import Job
    c = TestClient(app, headers={"x-cutroom": "1"}); c.post("/api/setup", json=dict(email="a@b.co", password="long-enough-pw", name="A")); ids = {}
    for v in ("3d", "images"):
        with session() as s: p = Project(title="t", prompt="p", options={"visuals": v}, storyboard=dict(scenes=[dict(id="s1", voice_id="v", asset_id="a")])); s.add(p); s.flush(); ids[v] = p.id
        assert c.post(f"/api/projects/{ids[v]}/run", json=dict(action="voice")).status_code == 200
    with session() as s: redo = {j.project_id: j.payload["redo"] for j in s.query(Job)}; clip = {v: s.get(Project, i).storyboard["scenes"][0]["asset_id"] for v, i in ids.items()}
    assert "visuals" in redo[ids["3d"]] and clip["3d"] is None and "visuals" not in redo[ids["images"]] and clip["images"] == "a"
def test_a_true_subject_is_researched_checked_and_rewritten(monkeypatch):
    A = assemble; sent = []; bad = dict(claim="It is made of cheese", supported=False, from_brief=False)
    monkeypatch.setattr(A.research, "gather", lambda *a: [dict(title="ISS", url="u", publisher="w", text="It orbits Earth.")])
    monkeypatch.setattr(A.content, "fact_check", lambda p, sc, r: dict(claims=[bad] if sc["title"] == "draft" else [], policy_risk="none", policy_note=""))
    monkeypatch.setattr(A.stories, "write", lambda p, b, r, notes="", prior="": sent.append(notes) or dict(title="better", beats=[dict(narration="x")], quality=dict(score=100, issues=[])))
    with session() as s: p = Project(title="ISS", prompt="ISS", options={"visuals": "3d", "tale": "fact"}, script=dict(title="draft", beats=[dict(narration="x")], quality=dict(score=100, issues=[]))); s.add(p); s.flush(); pid = p.id
    A.st_research(pid, A.load(pid), None, {}, None, ""); assert A.load(pid)["research"]["sources"]
    A.st_check(pid, A.load(pid), None, {}, lambda *a: None, ""); assert A.load(pid)["script"]["title"] == "better" and "cheese" in sent[0]
def test_true_facts_without_a_source_stop_with_a_reason(monkeypatch):
    monkeypatch.setattr(assemble.research, "gather", lambda *a: [])
    with session() as s: p = Project(title="ISS", prompt="ISS", options={"visuals": "3d", "tale": "fact"}); s.add(p); s.flush(); pid = p.id
    with pytest.raises(assemble.Fatal, match="Paste a link"): assemble.st_research(pid, assemble.load(pid), None, {}, None, "")
    assert "research" not in assemble.load(pid)["steps"] # so Continue looks again
def test_staging_shows_the_subject_and_only_fights_in_a_fight():
    sc = [dict(prop="none", actors=[dict(who="a", action="cheer", then="fight")]) for _ in range(4)]
    out = stories.direct(sc, [dict(narration=x) for x in ("It circles Earth.", "They fought the demon.", "Up high.", "Home.")], "International Space Station")
    assert [s["prop"] for s in out] == ["station", "none", "none", "station"] and [s["actors"][0]["then"] for s in out] == ["talk", "fight", "talk", "talk"]
