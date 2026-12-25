"""Download a model into the shared Hugging Face cache, where the other workers look for it."""
import threading
from pathlib import Path
from common import emit, main

def size(d): return sum(f.stat().st_size for f in d.rglob("*") if f.is_file() and not f.is_symlink()) if d.exists() else 0
def run(req):
    from fnmatch import fnmatch
    from huggingface_hub import HfApi, constants, snapshot_download
    want = req.get("files"); total = sum(f.size or 0 for f in HfApi().model_info(req["repo"], files_metadata=True).siblings if not want or any(fnmatch(f.rfilename, w) for w in want)) or 1
    cache = Path(constants.HF_HUB_CACHE); start = size(cache); stop = threading.Event()
    def watch():
        while not stop.wait(1.5): got = max(0, size(cache) - start); emit("progress", value=min(.99, got / total), message=f"Downloading {got / 1e9:.1f} of {total / 1e9:.1f} GB")
    threading.Thread(target=watch, daemon=True).start()
    try: emit("item", path=snapshot_download(req["repo"], allow_patterns=want))
    finally: stop.set()

main(run)
