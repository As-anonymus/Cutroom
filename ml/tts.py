"""Kokoro-82M (Apache-2.0) narration with word timestamps."""
import re
from common import emit, main

def run(req):
    import numpy as np, soundfile as sf
    from kokoro import KPipeline
    voice, speed = req.get("voice", "af_heart"), float(req.get("speed", 1.0))
    lang = req.get("lang") or voice[0]
    pipe = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    lex = req.get("pronunciations") or {}
    items = req["items"]
    for i, it in enumerate(items):
        text = it["text"]
        for word, ipa in lex.items():
            # misaki inline phoneme syntax when written as /ipa/, otherwise a plain respelling
            rep = f"[{word}]({ipa})" if ipa.startswith("/") else ipa
            text = re.sub(rf"\b{re.escape(word)}\b", lambda m: rep, text, flags=re.I)
        audio, words, off, lead = [], [], 0.0, ""
        for r in pipe(text, voice=voice, speed=speed):
            a = r.audio.cpu().numpy() if r.audio is not None else np.zeros(0, "float32")
            for t in (r.tokens or []):
                if not t.text.strip(): continue
                if t.text in "$€£¥₹#(“‘": lead += t.text; continue  # spoken elsewhere or not at all, but it belongs in the caption
                if not re.search(r"\w", t.text):
                    if words and not words[-1]["w"].endswith(t.text): words[-1]["w"] += t.text
                    continue
                if t.start_ts is None or t.end_ts is None: continue
                tight = words and not words[-1].pop("_sp", True)
                if tight and t.text[0] in "'’-": words[-1]["w"] += t.text; words[-1]["e"] = off + t.end_ts; words[-1]["_sp"] = bool(t.whitespace); continue
                words.append({"w": lead + t.text, "s": off + t.start_ts, "e": off + t.end_ts, "_sp": bool(t.whitespace)}); lead = ""
            audio.append(a); off += len(a) / 24000
        for w in words: w.pop("_sp", None); w["s"] = round(float(w["s"]), 3); w["e"] = round(float(w["e"]), 3)
        full = np.concatenate(audio) if audio else np.zeros(2400, "float32")
        if len(full) < 2400: raise RuntimeError("no speech produced")
        sf.write(it["out"], full, 24000)
        emit("item", index=i, out=it["out"], duration=len(full) / 24000, words=words)
        emit("progress", value=(i + 1) / len(items), message=f"voice {i+1}/{len(items)}")

main(run)
