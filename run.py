"""Build the static site into dist/ and serve it at http://localhost:8000, exactly as GitHub Pages will."""
import functools
import http.server
import sys
import threading
import webbrowser
from pathlib import Path

from scripts.build_static import build

PORT = 8000
DIST = Path(__file__).resolve().parent / "dist"

if __name__ == "__main__":
    n = build(DIST)
    print(f"Built {n} data files into {DIST.name}/. Serving http://localhost:{PORT} (Ctrl+C to stop)")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=DIST)
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
