"""Technical failure tests without a database, model or scientific dataset."""
from contextlib import contextmanager
from datetime import datetime, timezone
from time import time
from unittest import TestCase, main
from uuid import uuid4

import psycopg

from ai_service.rag import extract
from ai_service.retrieval.ledger import Denials
from packages.contracts.rag_v2 import DocumentScope, ProductBinding, ScopedQuestion
from packages.contracts.tools_v1 import FactEvidence, OfferResult, Packaging, Resolution, Resolve, VisibleOption
from packages.interservice.delegation import Delegation


class UnavailableRetrieval:
    @property
    def ledger(self):
        return self

    @contextmanager
    def read(self):
        yield Denials(0, frozenset(), frozenset())

    def run(self, *_args, **_kwargs):
        raise psycopg.OperationalError("technical fixture outage")


class PipelineErrors(TestCase):
    def test_outage_is_degraded_for_document_only(self):
        rid, product = uuid4(), uuid4()
        scope = DocumentScope(collection="technical-test", role="admin", bindings=(ProductBinding(product_id=product, family="fixture"),))
        question = ScopedQuestion(request_id=rid, question="Retour fixture", topics=("returns",), lookup=Resolve(request_id=rid, reference="FICTIF"), scope=scope)
        parent = Delegation(uuid4(), uuid4(), uuid4(), int(time())+19)
        result = extract(question, lambda _: Resolution(status="unique", options=(VisibleOption(id=product, label="Fictif"),)), parent, UnavailableRetrieval())
        self.assertEqual(result.status, "degraded")
        self.assertEqual(result.parts[0].status, "failed")
        self.assertFalse(result.parts[0].evidence.passages)

    def test_outage_preserves_authorized_packaging_fact_in_partial(self):
        rid, product, pack, snapshot = uuid4(), uuid4(), uuid4(), uuid4()
        scope = DocumentScope(collection="technical-test", role="admin", bindings=(ProductBinding(product_id=product, family="fixture"),))
        question = ScopedQuestion(request_id=rid, question="Conditionnement et retour fixture", topics=("packaging", "returns"),
                                  lookup=Resolve(request_id=rid, reference="FICTIF"), scope=scope, packaging_id=pack)
        observed = datetime.now(timezone.utc)
        fact = FactEvidence(evidence_id=uuid4(), snapshot_id=snapshot, revision="1", observed_at=observed, amount=12, unit="pièce")
        offer = OfferResult(snapshot_id=snapshot, observed_at=observed, packaging_status="available", stock_status="unavailable",
                            packaging=Packaging(packaging_id=pack, unit="CARTON", units_per_pack=fact))
        def call(data):
            return Resolution(status="unique", options=(VisibleOption(id=product, label="Fictif"),)) if isinstance(data, Resolve) else offer
        result = extract(question, call, Delegation(uuid4(), uuid4(), uuid4(), int(time())+19), UnavailableRetrieval())
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.parts[0].evidence.facts, (fact,))
        self.assertEqual(result.parts[1].status, "failed")
        self.assertFalse(result.parts[1].text)


if __name__ == "__main__":
    main()
