"""Private document inference using the locally verified E5-small CPU assets."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
from pathlib import Path
from threading import BoundedSemaphore

import torch

from retrieval_encoders import Encoder
from fetch_retrieval_models import ASSETS, REGISTRY


def serve():
    metadata = REGISTRY["e5"]
    locked = json.loads(Path("/documents-config/protocol-lock.json").read_text())["checkpoint"]
    for name, (size, expected) in metadata["files"].items():
        with (ASSETS / "e5" / name).open("rb") as file:
            if file.seek(0, 2) != size:
                raise ValueError("E5 asset size mismatch.")
            file.seek(0)
            digest = hashlib.file_digest(file, "sha256").hexdigest()
            if digest != locked["asset_sha256"][name]:
                raise ValueError("E5 locked asset digest mismatch.")
            file.seek(0)
            historical = digest if len(expected) == 64 else hashlib.sha1(f"blob {size}\0".encode() + file.read()).hexdigest()
            if historical != expected:
                raise ValueError("E5 asset digest mismatch.")
    encoder = Encoder("e5", "cpu", threads=1)
    identity = {key: metadata[key] for key in ("repo", "revision", "dimensions")}
    identity["tokenizer_sha256"] = metadata["files"]["tokenizer.json"][1]
    available = BoundedSemaphore(2)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def reply(self, status, body):
            data = json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            return

        def do_GET(self):
            self.reply(200, identity) if self.path == "/health" else self.reply(404, {})

        def do_POST(self):
            if self.path not in {"/tokens", "/encode"}:
                self.reply(404, {})
                return
            if not available.acquire(blocking=False):
                self.reply(429, {})
                return
            try:
                limit = int(self.headers.get("Content-Length", "0"))
                if not 0 < limit <= 256000:
                    raise ValueError
                request = json.loads(self.rfile.read(limit))
                values, mode = request["values"], request["mode"]
                if mode not in {"raw", "query", "passage"} or not isinstance(values, list) or not 1 <= len(values) <= 8:
                    raise ValueError
                if not all(isinstance(v, str) and 0 < len(v) <= 24000 for v in values):
                    raise ValueError
                prefix = "" if mode == "raw" else mode + ": "
                sequences = [prefix + value for value in values]
                tokenizer = encoder.tokenizer
                if self.path == "/tokens":
                    batch = tokenizer(sequences, return_offsets_mapping=True, truncation=False)
                    result = {"counts": [len(row) for row in batch["input_ids"]]}
                    if mode == "raw":
                        result["offsets"] = [[pair for pair in row if pair[1] > pair[0]] for row in batch["offset_mapping"]]
                else:
                    if mode == "raw" or any(len(row) > 512 for row in tokenizer(sequences)["input_ids"]):
                        raise ValueError
                    batch = tokenizer(sequences, padding=True, truncation=False, return_tensors="pt")
                    with torch.inference_mode():
                        hidden = encoder.model(**batch).last_hidden_state
                        mask = batch.attention_mask[..., None]
                        vectors = encoder.features((hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1))
                    result = {"vectors": vectors}
                self.reply(200, {**identity, **result})
            except (KeyError, TypeError, ValueError, UnicodeError, OSError):
                self.reply(400, {})
            except RuntimeError:
                self.reply(503, {})
            finally:
                available.release()

    ThreadingHTTPServer(("0.0.0.0", 9079), Handler).serve_forever()


if __name__ == "__main__":
    serve()
