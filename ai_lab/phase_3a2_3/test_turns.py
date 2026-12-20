"""Targeted expiration and binding tests, executed in the Business recipe image."""
from datetime import datetime, timedelta, timezone
import unittest
from uuid import uuid4

from fastapi import HTTPException

from app.modules.ai_gateway.rag_routes import Turns
from packages.contracts.answers_v2 import Clarification, Question
from packages.contracts.tools_v1 import Resolve


class TurnTests(unittest.TestCase):
    def question(self, *, turn=None, location=None, topics=("stock",)):
        rid = uuid4()
        return Question(request_id=rid, question="Stock fixture", topics=topics,
                        lookup=Resolve(request_id=rid, reference="FICTIF"), location_id=location, turn_id=turn)

    def test_expired_turn(self):
        turns = Turns()
        sub, sid = uuid4(), uuid4()
        binding = Clarification(turn_id=uuid4(), expires_at=datetime.now(timezone.utc)-timedelta(seconds=1), discriminator="location")
        turns.remember(binding, sub, sid, "epoch", self.question())
        with self.assertRaises(HTTPException) as rejected:
            turns.consume(self.question(turn=binding.turn_id, location=uuid4()), sub, sid, "epoch")
        self.assertEqual(rejected.exception.status_code, 409)

    def test_epoch_and_topic_binding(self):
        turns = Turns()
        sub, sid = uuid4(), uuid4()
        binding = Clarification(turn_id=uuid4(), expires_at=datetime.now(timezone.utc)+timedelta(seconds=30), discriminator="location")
        turns.remember(binding, sub, sid, "epoch", self.question())
        for epoch, topics in (("changed", ("stock",)), ("epoch", ("returns",))):
            with self.assertRaises(HTTPException):
                turns.consume(self.question(turn=binding.turn_id, location=uuid4(), topics=topics), sub, sid, epoch)
        self.assertIsNone(turns.consume(self.question(turn=binding.turn_id, location=uuid4()), sub, sid, "epoch"))


if __name__ == "__main__":
    unittest.main()
