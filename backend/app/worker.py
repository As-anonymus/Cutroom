import logging, signal, threading
from . import assemble, automation, firstrun, generate, publish, research  # registers handlers
from .jobs import serve
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"); logging.getLogger("httpx").setLevel(logging.WARNING)
if __name__ == "__main__":
    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM): signal.signal(s, lambda *_: stop.set())
    logging.info("worker ready"); serve(stop, [automation.tick])
