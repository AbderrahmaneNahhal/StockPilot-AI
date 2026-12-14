from threading import Event
import unittest
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from contract_cases import cases, check_contract
from packages.answer_service.fixture import FixtureAnswerService
from packages.answer_service.http import AnswerTransport, HttpAnswerService
from packages.contracts.v1 import AnswerResponse, Progress


class AnswerTests(unittest.TestCase):
    def test_fixture_contract(self):
        self.assertEqual(len(check_contract(FixtureAnswerService(), cases())), 4)

    def test_pending_contract_requires_a_live_job(self):
        request_id, job_id = uuid4(), uuid4()
        state = AnswerResponse(request_id=request_id, fixture=False, status="pending",
                               progress=Progress(job_id=job_id, stage="generating", percent=40))
        self.assertEqual(AnswerResponse.model_validate_json(state.model_dump_json()), state)
        with self.assertRaises(ValidationError):
            AnswerResponse(request_id=request_id, fixture=False, status="pending")
        with self.assertRaises(ValidationError):
            AnswerResponse(request_id=request_id, fixture=False, status="answered", answer="sans preuve")

    def test_timeout_keeps_slot_until_underlying_work_finishes(self):
        transport = AnswerTransport("http://ai:8000", timeout=.03, concurrency=1)
        started, released = Event(), Event()

        def slow(_):
            started.set()
            assert released.wait(3)

        transport.send = slow
        service = HttpAnswerService(transport, Ed25519PrivateKey.generate(), uuid4(), uuid4())
        request = next(cases())[1]
        try:
            self.assertEqual(service.answer(request).reason.code, "timeout")
            self.assertTrue(started.is_set())
            self.assertEqual(service.answer(request).reason.code, "overloaded")
        finally:
            released.set()
            transport.pool.shutdown(wait=True, cancel_futures=True)
        self.assertTrue(transport.slots.acquire(blocking=False))

    def test_invalid_http_origin_is_rejected(self):
        for url in ("file:///tmp/example", "http://user:pass@ai:8000", "http://ai:8000/a?b=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                AnswerTransport(url, timeout=1, concurrency=1)


if __name__ == "__main__":
    unittest.main()
