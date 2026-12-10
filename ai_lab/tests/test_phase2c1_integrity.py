from hashlib import sha256
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from calibration_integrity import build, validate
import checkpoint_trust


def cases():
    return [{"id": f"X{i}", "group": f"G{i}", "origin": f"SRC{i}", "split": split, "text": value,
             "original_sha256": sha256(value.encode()).hexdigest(), "synthetic_fixture": True}
            for i, (split, value) in enumerate((
                ("development", "Crayon bleu 10 unités"), ("calibration", "Papier blanc A4"),
                ("confirmation", "Colle blanche 2 flacons")), 1)]


@pytest.mark.parametrize("field", ["group", "origin", "original_sha256", "text"])
def test_split_integrity_rejects_shared_evidence(field):
    rows = cases()
    rows[1][field] = rows[0][field]
    with pytest.raises(ValueError, match=field):
        validate(rows)


def test_freeze_has_distinct_partitions_and_detects_changed_file(tmp_path):
    rows = cases()
    fixture = tmp_path / "synthetic.jsonl"
    fixture.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    original = build(fixture)
    assert original["records"] == {"development": 1, "calibration": 1, "confirmation": 1}
    fixture.write_bytes(fixture.read_bytes() + b"\n")
    assert build(fixture)["sha256"] != original["sha256"]


def test_checkpoint_rejects_unapproved_and_changed_content_before_loading(tmp_path, monkeypatch):
    def loader(_stream, **_kwargs):
        pytest.fail("Un artefact non autorisé a été désérialisé.")

    fixture = tmp_path / "fictitious.pt"
    fixture.write_bytes(b"fictitious content")
    with pytest.raises(ValueError, match="provenance"):
        checkpoint_trust.load_authorized_checkpoint(fixture, loader)
    monkeypatch.setattr(checkpoint_trust, "expected_fingerprint", lambda _: sha256(b"approved sample").hexdigest())
    with pytest.raises(ValueError, match="Empreinte"):
        checkpoint_trust.load_authorized_checkpoint(fixture, loader)
