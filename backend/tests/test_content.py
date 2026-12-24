from app import assemble, content
def script(*b): return {"beats": [dict(role=r, narration=n) for r, n in b]}
def test_lint_catches_slop(): 
    i = content.lint(script(("setup", "In today's fast-paced world, let's dive in and unlock the secrets of success.")), 40); assert any("stock phrase" in x for x in i) and any("Too short" in x for x in i) and any("hook" in x for x in i)
def test_caption_pages_cover_every_word_in_order():
    w = [dict(w=f"w{i}" + ("." if i % 7 == 6 else ""), s=i * .3, e=i * .3 + .25) for i in range(40)]; c = assemble.caption_clips(w, 2, "bold", 12.1)
    assert [x["w"] for p in c for x in p["words"]] == [x["w"] for x in w]; assert all(b["start"] >= a["start"] + a["duration"] - .002 for a, b in zip(c, c[1:]))
