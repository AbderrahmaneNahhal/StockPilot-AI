"""Bounded HTTP client to the independent, pinned E5 inference plane."""

from functools import lru_cache
import json
import math
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from packages.answer_service.http import NoRedirect

IDENTITY = {
    "repo": "intfloat/multilingual-e5-small",
    "revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "dimensions": 384,
    "tokenizer_sha256": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


class EncoderUnavailable(Exception):
    pass


class E5:
    def __init__(self, origin, timeout=1.5):
        url = urlsplit(origin)
        if url.scheme != "http" or not url.hostname or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError("Origine E5 privée invalide.")
        self.origin = origin.rstrip("/")
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(self, path, values, mode):
        outbound = Request(self.origin + path, data=json.dumps({"values": values, "mode": mode},
                                                               ensure_ascii=False).encode(),
                           headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self.opener.open(outbound, timeout=self.timeout) as response:
                raw = response.read(1048577)
            if len(raw) > 1048576:
                raise ValueError
            result = json.loads(raw)
            if any(result[key] != value for key, value in IDENTITY.items()):
                raise ValueError
            return result
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise EncoderUnavailable() from error

    def offsets(self, text):
        data = self.call("/tokens", [text], "raw").get("offsets", [])
        if len(data) != 1 or any(not 0 <= a < b <= len(text) for a, b in data[0]):
            raise EncoderUnavailable()
        return tuple(map(tuple, data[0]))

    @lru_cache(maxsize=256)
    def count(self, text, mode="passage"):
        counts = self.call("/tokens", [text], mode).get("counts", [])
        if len(counts) != 1 or type(counts[0]) is not int or counts[0] < 2:
            raise EncoderUnavailable()
        return counts[0]

    def embed(self, texts, mode):
        vectors = []
        for offset in range(0, len(texts), 8):
            batch = texts[offset:offset + 8]
            result = self.call("/encode", batch, mode).get("vectors", [])
            if len(result) != len(batch):
                raise EncoderUnavailable()
            for row in result:
                if (len(row) != 384 or any(type(x) not in (float, int) or not math.isfinite(x) for x in row)
                        or not math.isclose(math.sqrt(sum(x*x for x in row)), 1, abs_tol=.002)):
                    raise EncoderUnavailable()
            vectors.extend(result)
        return vectors
