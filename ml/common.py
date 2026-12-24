"""Line protocol for model workers: one JSON request on stdin, JSON events on stdout.
Library chatter is diverted to stderr so stdout stays machine readable."""
import json, os, sys

_out = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)

def emit(event, **kw):
    _out.write(json.dumps({"event": event, **kw}) + "\n"); _out.flush()

def main(fn):
    req = json.loads(sys.stdin.read())
    try:
        fn(req); emit("done")
    except Exception as e:  # reported to the parent, which decides on retry
        import traceback; traceback.print_exc()
        emit("error", message=f"{type(e).__name__}: {e}"); sys.exit(1)
