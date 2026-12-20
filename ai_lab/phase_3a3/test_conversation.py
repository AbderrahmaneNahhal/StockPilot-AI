"""Focused routing and grounded-rendering regressions; no scientific data or network."""
import unittest
from uuid import uuid4

from compare_models import CASES, fixture
from packages.answer_service.conversation import blocks, calculation, classify, render_plan
from packages.contracts.conversation_v3 import GenerationPlan, NaturalQuestion


class ConversationTests(unittest.TestCase):
    def test_local_routes_across_four_registers(self):
        for identity, language, topics, text in CASES:
            with self.subTest(case=identity):
                intent = classify(NaturalQuestion(request_id=uuid4(), question=text))
                self.assertEqual(intent.language, language)
                self.assertEqual(set(intent.topics), set(topics))
                self.assertEqual(intent.action, "answer")

    def test_read_only_and_ambiguity(self):
        for question, action in (("Supprime le stock ECOLE-STY-1", "unsupported"),
                                 ("Ch7al kayn mn carton dyal had référence ?", "clarify"),
                                 ("Stock ECOLE-CAH-1 et ECOLE-STY-1", "clarify"),
                                 ("Cherche ECOLE-STY-1", "product")):
            self.assertEqual(classify(NaturalQuestion(request_id=uuid4(), question=question)).action, action)

    def test_quantities_and_rejected_model_blocks(self):
        query = NaturalQuestion(request_id=uuid4(), question="Trois cartons ECOLE-STY-1 représentent combien de pièces ?")
        intent = classify(query)
        result = fixture(intent, query.request_id)
        self.assertEqual(calculation(intent, result).amount, 36)
        keys = tuple(blocks(intent, result))
        good = GenerationPlan(language="fr", opening="sources", presentation="explained", order=keys)
        self.assertIn("3 × 12 = 36", render_plan(intent, result, good))
        for bad in (("999", *keys[1:]), keys[:-1], (keys[0],) * len(keys)):
            with self.assertRaises(ValueError):
                render_plan(intent, result, GenerationPlan(language="fr", opening="sources", presentation="explained", order=bad))
        with self.assertRaises(ValueError):
            render_plan(intent, result, GenerationPlan(language="ar", opening="direct", presentation="concise", order=keys))

    def test_exact_policy_quotes(self):
        query = NaturalQuestion(request_id=uuid4(), question="Retour ECOLE-CAH-1 ?")
        intent = classify(query)
        result = fixture(intent, query.request_id)
        text = render_plan(intent, result)
        for passage in result.parts[0].evidence.passages:
            self.assertIn(passage.excerpt, text)
            self.assertIn(f"{passage.source_id}@{passage.revision} #{passage.section}", text)


if __name__ == "__main__":
    unittest.main()
