"""Verify location, provenance and digest before reading local PyTorch checkpoints."""

from hashlib import file_digest
import json
from pathlib import Path

from adaptation_data import LAB, RUNS, save_json

ROOT = LAB.parent
LOCAL_RECORDS = ROOT / ".cache/catalog-adaptation/trusted-checkpoints"
HISTORICAL = ROOT / "docs/phase_2c_results/comparaison.json"


def local_record(path):
    try:
        relative = path.relative_to(ROOT)
    except ValueError:
        return None
    if path.is_relative_to(RUNS) or path.is_relative_to(ROOT / ".cache"):
        return LOCAL_RECORDS / relative.with_suffix(relative.suffix + ".json")
    return None


def remember_local_checkpoint(path):
    """Called only after successful atomic writes by the local training process."""
    canonical = Path(path).resolve()
    record = local_record(canonical)
    if record is None:
        return
    with canonical.open("rb") as stream:
        fingerprint = file_digest(stream, "sha256").hexdigest()
    save_json(record, {"sha256": fingerprint, "origin": "stockpilot-local-training"})


def expected_fingerprint(path):
    if path.parent.parent == RUNS and path.name == "best.pt" and HISTORICAL.is_file():
        reference = json.loads(HISTORICAL.read_bytes())
        for candidate in reference["selection"]["candidates"]:
            if path.parent.name == candidate["run"]:
                return candidate["checkpoint_sha256"]
    record = local_record(path)
    if record and record.is_file():
        metadata = json.loads(record.read_bytes())
        if metadata.get("origin") == "stockpilot-local-training":
            return metadata.get("sha256")
    return None


def load_authorized_checkpoint(path, load):
    path = Path(path).resolve()
    expected = expected_fingerprint(path)
    if not expected or len(expected) != 64:
        raise ValueError("Checkpoint absent du registre de provenance approuvé.")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Empreinte du checkpoint différente de celle autorisée.")
        stream.seek(0)
        return load(stream, weights_only=True, map_location="cpu")
