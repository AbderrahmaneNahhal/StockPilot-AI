"""Bounded llama.cpp client. Only the AI control service calls the private origin."""

import json
from threading import BoundedSemaphore
from time import monotonic
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from packages.answer_service.http import NoRedirect


class ModelError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class LlamaClient:
    def __init__(self, origin, *, timeout=10, model="stockpilot-local"):
        url = urlsplit(str(origin))
        if url.scheme != "http" or not url.hostname or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError("Origine LLM privée invalide.")
        if not 0 < timeout <= 45:
            raise ValueError("Délai LLM hors limite.")
        self.url = str(origin).rstrip("/") + "/v1/chat/completions"
        self.timeout, self.model = timeout, model
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.slot = BoundedSemaphore(1)
        self.cooldown = 0.0

    def complete(self, system, content, contract, *, schema=None, max_tokens=128):
        if monotonic() < self.cooldown or not self.slot.acquire(blocking=False):
            raise ModelError("unavailable")
        try:
            body = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                    "temperature": 0, "seed": 32301, "max_tokens": max_tokens, "stream": False,
                    "response_format": {"type": "json_schema", "schema": schema or contract.model_json_schema()}}
            raw = json.dumps(body, ensure_ascii=False).encode()
            if len(raw) > 24000:
                raise ModelError("invalid")
            request = Request(self.url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
            started = monotonic()
            try:
                with self.opener.open(request, timeout=self.timeout) as response:
                    output = response.read(32769)
            except (URLError, OSError) as exc:
                timed_out = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
                if timed_out:
                    self.cooldown = monotonic() + 10
                raise ModelError("timeout" if timed_out else "unavailable") from None
            if len(output) > 32768:
                raise ModelError("invalid")
            try:
                payload = json.loads(output)
                choice, = payload["choices"]
                if choice["finish_reason"] != "stop":
                    raise ValueError("Truncated structured completion")
                parsed = contract.model_validate_json(choice["message"]["content"])
            except (KeyError, TypeError, ValueError):
                raise ModelError("invalid") from None
            return parsed, {"elapsed_ms": round((monotonic() - started) * 1000, 2),
                            "usage": payload.get("usage", {}), "timings": payload.get("timings", {})}
        finally:
            self.slot.release()
