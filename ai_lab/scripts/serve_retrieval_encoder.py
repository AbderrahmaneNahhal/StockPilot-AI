"""Internal recipe service for the screened E5 CPU model."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import BoundedSemaphore

from retrieval_encoders import Encoder


def serve():
    encoder = Encoder("e5", "cpu", threads=1)
    encoder.text(["cahier quadrillé A4 de 96 pages", "دفتر مربعات ٩٦ صفحة"], query=True)
    active = BoundedSemaphore(4)
    identity = {key: encoder.metadata[key] for key in ("repo", "revision", "dimensions")}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def reply(self, status, body):
            data = json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, identity) if self.path == "/health" else self.reply(404, {})

        def do_POST(self):
            if self.path != "/encode":
                self.reply(404, {})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 65536:
                    raise ValueError
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    raise ValueError
                values, query = payload.get("values"), payload.get("query")
                if not isinstance(query, bool) or not isinstance(values, list) or not 1 <= len(values) <= 8:
                    raise ValueError
                if not all(isinstance(value, str) and 0 < len(value) <= 2000 for value in values):
                    raise ValueError
            except (ValueError, UnicodeError):
                self.reply(400, {})
                return
            if not active.acquire(blocking=False):
                self.reply(429, {})
                return
            try:
                vectors = encoder.text(values, query=query)
            except (ValueError, RuntimeError):
                self.reply(503, {})
            else:
                self.reply(200, {**identity, "vectors": vectors})
            finally:
                active.release()

        def log_message(self, _format, *_args):
            # The request body and product designations are private.
            return

    ThreadingHTTPServer(("0.0.0.0", 9079), Handler).serve_forever()


if __name__ == "__main__":
    serve()
