"""Radar falso para probar sin tormenta: python tools/demo.py [viene|lejos|nada]"""

import pathlib
import sys
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from custom_components.radar_granizo import radar  # noqa: E402
from tests.simulator import publish  # noqa: E402

home = radar.to_km(-34.6177, -68.3301)
opts = {"viene": {}, "lejos": {"start": (60, -70)}, "nada": {"peak": 0}}[(sys.argv + ["viene"])[1]]
files = publish(datetime.now(UTC).replace(second=0, microsecond=0), home, **opts)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = files.get(self.path.lstrip("/"))
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", 9100), Handler).serve_forever()
