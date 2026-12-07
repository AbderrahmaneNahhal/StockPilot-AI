import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB / "scripts"))
from validate_dataset import validate


class DatasetTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.fixture = Path(directory.name) / "synthetic"
        shutil.copytree(LAB / "datasets" / "synthetic", self.fixture)
        self.manifest = self.fixture / "manifest.json"
        self.meta = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.records = self.fixture / self.meta["records"]
        self.rows = [json.loads(line) for line in self.records.read_text(encoding="utf-8").splitlines()]

    def save(self):
        content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.rows).encode()
        self.records.write_bytes(content)
        self.meta["records_sha256"] = hashlib.sha256(content).hexdigest()
        self.manifest.write_text(json.dumps(self.meta), encoding="utf-8")

    def test_fixture_covers_categories_and_splits(self):
        summary = validate(self.manifest)
        self.assertEqual(summary["records"], 8)
        self.assertEqual(set(summary["categories"]), {"order", "document", "product", "event"})
        self.assertEqual(set(summary["splits"]), {"train", "validation", "calibration", "test"})

    def test_rejects_changed_manifest_data(self):
        self.records.write_bytes(self.records.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "empreinte JSONL"):
            validate(self.manifest)

    def test_rejects_changed_attachment(self):
        (self.fixture / "document-fictif.txt").write_text("modifie", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empreinte d'artefact"):
            validate(self.manifest)

    def test_rejects_cross_split_group(self):
        self.rows[2]["group_id"] = self.rows[1]["group_id"]
        self.save()
        with self.assertRaisesRegex(ValueError, "fuite"):
            validate(self.manifest)

    def test_rejects_duplicated_command_text_across_splits(self):
        self.rows[4]["data"] = self.rows[1]["data"]
        self.save()
        with self.assertRaisesRegex(ValueError, "fuite"):
            validate(self.manifest)

    def test_rejects_event_leak_through_late_reporting(self):
        self.rows[6]["data"]["recorded_at"] = "2026-04-15T18:00:00+01:00"
        self.save()
        with self.assertRaisesRegex(ValueError, "chevauchement temporel"):
            validate(self.manifest)

    def test_rejects_forced_sku_for_unclear_line(self):
        self.rows[1]["data"]["lines"][0]["sku"] = "FICT-TROP-SUR"
        self.save()
        with self.assertRaisesRegex(ValueError, "forcé"):
            validate(self.manifest)

    def test_rejects_paths_outside_dataset(self):
        self.rows[0]["assets"][0]["path"] = "../outside.txt"
        self.save()
        with self.assertRaisesRegex(ValueError, "hors dataset"):
            validate(self.manifest)

    def test_rejects_real_dataset_outside_private_storage(self):
        self.meta["origin"] = "real"
        self.save()
        with self.assertRaisesRegex(ValueError, "stockage privé"):
            validate(self.manifest)
