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
    def __init__(self, origin: str, timeout: float, concurrency: int, *, max_timeout: float = 5):
        url = urlsplit(origin)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None or
                url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("Origine du service IA invalide.")
        if not 0 < timeout <= max_timeout <= 15 or not 1 <= concurrency <= 8:
            raise ValueError("Budget du client IA hors limites.")
        self.origin = origin.rstrip("/")
        self.url = self.origin + ANSWER_PATH
        self.timeout = timeout
        self.slots = BoundedSemaphore(concurrency)
        self.pool = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="answer-http")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def send(self, request: Request, response_type=AnswerResponse):
        with self.opener.open(request, timeout=self.timeout) as response:
            payload = response.read(MAX_REPLY_BYTES + 1)
        if len(payload) > MAX_REPLY_BYTES:
            raise ValueError("Réponse IA trop volumineuse.")
        return response_type.model_validate_json(payload)

    def exchange(self, outbound, response_type=None, *, agent_errors=False):
        if not self.slots.acquire(blocking=False):
            return None, "overloaded"
        try:
            args = (outbound,) if response_type is None else (outbound, response_type)
            pending = self.pool.submit(self.send, *args)
        except (RuntimeError, ValueError):
            self.slots.release()
            return None, "service_unavailable"
        # A caller timeout does not imply that DNS or transport stopped.
        pending.add_done_callback(lambda _: self.slots.release())
        try:
            return pending.result(timeout=self.timeout), None
        except TimeoutError:
            return None, "timeout"
        except HTTPError as error:
            with error:
                if agent_errors and error.code in (401, 403, 409):
                    return None, str(error.code)
                return None, "overloaded" if error.code == 429 else "service_unavailable"
        except URLError as error:
            return None, "timeout" if isinstance(error.reason, TimeoutError) else "service_unavailable"
        except (HTTPException, OSError):
            return None, "service_unavailable"
        except (ValidationError, ValueError):
            return None, "invalid_response"


class HttpAnswerService:
    def __init__(self, transport: AnswerTransport, key: Ed25519PrivateKey, subject: UUID, session: UUID):
        self.transport = transport
        self.key = key
        self.subject = subject
        self.session = session

    def answer(self, request: AnswerRequest) -> AnswerResponse:
        def degraded(code):
            return AnswerResponse(request_id=request.request_id, status="degraded", fixture=True, reason=Reason(code=code))

        try:
            token = issue(self.key, ANSWER, self.subject, self.session, request.request_id, request.model_dump(mode="json"))
            outbound = Request(self.transport.url, data=request.model_dump_json().encode(), headers={
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
                "X-Request-ID": str(request.request_id),
            }, method="POST")
        except (RuntimeError, ValueError):
            return degraded("service_unavailable")
        result, error = self.transport.exchange(outbound)
        if error:
            return degraded(error)
        if result.request_id != request.request_id or not result.fixture:
            return degraded("invalid_response")
        return result
