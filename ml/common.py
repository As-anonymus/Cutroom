"""Line protocol for model workers: one JSON request on stdin, JSON events on stdout.
Library chatter is diverted to stderr so stdout stays machine readable."""
import json, os, sys, threading, time

_out = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)

def emit(event, **kw):
    _out.write(json.dumps({"event": event, **kw}) + "\n"); _out.flush()

def follow_parent():
    """Exit when the studio worker dies. A leftover process would hold several GB while the retry loads a second copy."""
    pid = int(os.environ.get("CUTROOM_PARENT") or 0)
    def watch():
        while True:
            try: os.kill(pid, 0)
            except ProcessLookupError: os._exit(1)
            time.sleep(1)
    if pid: threading.Thread(target=watch, daemon=True).start()

def main(fn):
    follow_parent()
    req = json.loads(sys.stdin.read())
    try:
        fn(req); emit("done")
    except Exception as e:  # reported to the parent, which decides on retry
        import traceback; traceback.print_exc()
        emit("error", message=f"{type(e).__name__}: {e}"); sys.exit(1)
