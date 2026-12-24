"""faster-whisper (MIT) word-level transcription for auto captions."""
from common import emit, main

def run(req):
    from faster_whisper import WhisperModel
    m = WhisperModel(req.get("model", "base"), device="cpu", compute_type="int8")
    segs, info = m.transcribe(req["path"], word_timestamps=True, vad_filter=True, language=req.get("language"))
    words = []
    for s in segs:
        words += [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)} for w in s.words]
        emit("progress", value=min(0.99, s.end / max(info.duration, .1)), message="transcribing")
    emit("item", words=words, language=info.language)

main(run)
