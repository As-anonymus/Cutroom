import os, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("CUTROOM_DATA", ROOT / "data")).resolve()
MEDIA, RENDERS, TMP, THUMBS = DATA / "media", DATA / "renders", DATA / "tmp", DATA / "thumbs"
for _d in (DATA, MEDIA, RENDERS, TMP, THUMBS): _d.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA/'cutroom.db'}")
PUBLIC_URL = os.environ.get("CUTROOM_PUBLIC_URL", "http://localhost:8787")
ML_PY = Path(os.environ.get("CUTROOM_ML_PYTHON", ROOT / "ml/.venv/bin/python"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MAX_UPLOAD = int(os.environ.get("CUTROOM_MAX_UPLOAD_MB", 2048)) * 1024 * 1024
UA = "CutroomStudio/1.0 (self-hosted content research tool)"
# Homebrew is not on PATH when started from launchd or some IDEs.
os.environ["PATH"] = os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"

def tool(name): return shutil.which(name)

def child_env():
    """Helper processes watch this id and exit when the worker does."""
    return {**os.environ, "CUTROOM_PARENT": str(os.getpid())}
