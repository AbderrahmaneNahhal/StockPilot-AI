"""Deadline-bounded HTTP implementation of the shared answer port."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from threading import BoundedSemaphore
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from packages.contracts.v1 import AnswerRequest, AnswerResponse, Reason
from packages.interservice.delegation import ANSWER, issue


ANSWER_PATH = "/internal/v1/rag/answers"
MAX_REPLY_BYTES = 65536


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class AnswerTransport:
    def __init__(self, origin: str, timeout: float, concurrency: int):
        url = urlsplit(origin)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None or
                url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("Origine du service IA invalide.")
        if not 0 < timeout <= 5 or not 1 <= concurrency <= 8:
            raise ValueError("Budget du client IA hors limites.")
        self.url = origin.rstrip("/") + ANSWER_PATH
        self.timeout = timeout
        self.slots = BoundedSemaphore(concurrency)
        self.pool = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="answer-http")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def send(self, request: Request) -> AnswerResponse:
        with self.opener.open(request, timeout=self.timeout) as response:
            payload = response.read(MAX_REPLY_BYTES + 1)
        if len(payload) > MAX_REPLY_BYTES:
            raise ValueError("Réponse IA trop volumineuse.")
        return AnswerResponse.model_validate_json(payload)


class HttpAnswerService:
    def __init__(self, transport: AnswerTransport, key: Ed25519PrivateKey, subject: UUID, session: UUID):
        self.transport = transport
        self.key = key
        self.subject = subject
        self.session = session

    def answer(self, request: AnswerRequest) -> AnswerResponse:
        def degraded(code):
            return AnswerResponse(request_id=request.request_id, status="degraded", fixture=True, reason=Reason(code=code))

        if not self.transport.slots.acquire(blocking=False):
            return degraded("overloaded")
        try:
            token = issue(self.key, ANSWER, self.subject, self.session, request.request_id, request.model_dump(mode="json"))
            outbound = Request(self.transport.url, data=request.model_dump_json().encode(), headers={
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
                "X-Request-ID": str(request.request_id),
            }, method="POST")
            pending = self.transport.pool.submit(self.transport.send, outbound)
        except (RuntimeError, ValueError):
            self.transport.slots.release()
            return degraded("service_unavailable")
        # A caller timeout does not imply that DNS, transport or inference stopped.
        pending.add_done_callback(lambda _: self.transport.slots.release())
        try:
            result = pending.result(timeout=self.transport.timeout)
        except TimeoutError:
            return degraded("timeout")
        except HTTPError as error:
            with error:
                return degraded("overloaded" if error.code == 429 else "service_unavailable")
        except URLError as error:
            return degraded("timeout" if isinstance(error.reason, TimeoutError) else "service_unavailable")
        except (HTTPException, OSError):
            return degraded("service_unavailable")
        except (ValidationError, ValueError):
            return degraded("invalid_response")
        if result.request_id != request.request_id or not result.fixture:
            return degraded("invalid_response")
        return result
