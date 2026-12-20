"""Targeted checks. All writes go to a temporary technical test directory."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from review_selection import CACHE, ReviewStore


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.store = ReviewStore(CACHE / "approved-draft2", CACHE / "selection-drafts",
                                 root / "progress.json", root / "exports")

    def test_existing_candidates_and_blank_h(self):
        counts = Counter(item["track"] for item in self.store.items.values())
        self.assertEqual(counts, {"G": 280, "S": 48, "H": 140})
        for identity, item in self.store.items.items():
            if item["track"] == "H":
                self.assertEqual(item["original"]["question"], "")
                self.assertEqual(item["original"]["origin"], "")
                self.assertIsNone(item["original"]["reviewer"])
            else:
                self.store.check_row(identity, item["original"], complete=True)
        self.assertEqual(self.store.state["reviews"], {})
        self.assertTrue(any("Politiques concurrentes" in warning for identity, item in self.store.items.items()
                            for warning in self.store.warnings(identity, item["original"])))
        self.assertTrue(all(meta["family"] not in {"blocs-notes", "ramettes", "marqueurs"}
                            for meta in self.store.metadata.values()))

    def test_blank_h_and_batch_without_attestation_are_refused(self):
        h = next(i for i, item in self.store.items.items() if item["track"] == "H")
        g = next(i for i, item in self.store.items.items() if item["track"] == "G")
        with self.assertRaises(ValueError):
            self.store.update({"id": h, "row": self.store.current(h)["row"], "status": "approved"})
        with self.assertRaises(ValueError):
            self.store.batch({"ids": [g], "reviewer": "", "attested": False})
        self.assertEqual(self.store.state["reviews"], {})
        self.assertFalse(self.store.progress.exists())

    def test_offsets_and_permissions(self):
        identity = next(i for i, item in self.store.items.items() if item["track"] == "G" and item["original"]["evidence_units"])
        row = self.store.current(identity)["row"]
        invalid = deepcopy(row)
        invalid["evidence_units"][0][0]["start"] = -1
        with self.assertRaises(ValueError):
            self.store.check_row(identity, invalid, complete=True)
        row["role"] = "client"
        with self.assertRaises(ValueError):
            self.store.check_row(identity, row, complete=True)

    def test_draft_persistence_and_empty_export(self):
        identity = next(i for i, item in self.store.items.items() if item["track"] == "G")
        row = self.store.current(identity)["row"]
        self.store.update({"id": identity, "row": row, "status": "correction", "note": "Contrôle technique temporaire"})
        reopened = ReviewStore(CACHE / "approved-draft2", CACHE / "selection-drafts", self.store.progress, self.store.exports)
        self.assertEqual(reopened.current(identity)["status"], "correction")
        result = reopened.export()
        self.assertFalse(result["selection_counts_met"])
        target = Path(result["directory"])
        self.assertEqual(len(list(target.glob("*.jsonl"))), 6)
        self.assertTrue(all(not file.read_bytes() for file in target.glob("*.jsonl")))
        data = json.loads((target / "review-export.json").read_text(encoding="utf8"))
        self.assertEqual(len(data["review_journal"]), 1)
        self.assertIsNone(data["review_journal"][0]["row"]["reviewer"])

    def test_batch_transaction_with_mocked_persistence(self):
        # Exercise the transaction without storing pretend approval or H content.
        candidates = [key for key, item in self.store.items.items() if item["track"] == "G"][:2]
        with patch.object(self.store, "persist") as persist, patch.object(self.store, "check_attestation", return_value="fixture technique"):
            self.store.batch({"ids": candidates})
            updates = persist.call_args.args[0]
            self.assertEqual(set(updates), set(candidates))
            self.assertTrue(all(record["status"] == "approved" for record in updates.values()))
        self.assertFalse(self.store.progress.exists())
        # Technical mock records exercise real export serialization only in the temporary directory.
        original_current = self.store.current
        with patch.object(self.store, "current", side_effect=lambda identity: deepcopy(updates[identity]) if identity in updates else original_current(identity)):
            result = self.store.export()
        target = Path(result["directory"])
        rows = [json.loads(line) for path in target.glob("G-*.jsonl") for line in path.read_text(encoding="utf8").splitlines()]
        self.assertEqual({row["id"] for row in rows}, set(candidates))
        self.assertTrue(all(row["origin"] == "template_generated" for row in rows))
        self.assertTrue(all(not path.read_bytes() for path in target.glob("H-*.jsonl")))


if __name__ == "__main__":
    unittest.main()
