from io import BytesIO
from pathlib import Path

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select, text

from app.core.config import get_settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.catalog.images import sanitize_image
from app.modules.documents.models import Document, DocumentWorkerHealth
from app.modules.documents.service import add_document


def test_documents_are_absent_from_business_profile(monkeypatch):
    monkeypatch.setattr(get_settings(), "documents_mode", "disabled")
    with TestClient(create_app()) as api:
        assert api.get("/api/v1/capabilities").json() == {"documents": "disabled"}
        assert api.get("/api/v1/documents").status_code == 404


def test_pause_and_expired_heartbeat_reject_admission_without_enqueuing(api_client, db, auth_headers, monkeypatch):
    headers = auth_headers()
    count = db.scalar(select(func.count()).select_from(Document))
    monkeypatch.setattr(get_settings(), "documents_mode", "paused")
    assert api_client.get("/api/v1/documents", headers=headers).status_code == 200
    rejected = api_client.post("/api/v1/documents", headers=headers, files={"file": ("fixture.pdf", b"%PDF-")})
    assert rejected.status_code == 503 and rejected.headers["retry-after"] == "5"
    monkeypatch.setattr(get_settings(), "documents_mode", "enabled")
    db.execute(DocumentWorkerHealth.__table__.update().values(seen_at=func.now() - text("INTERVAL '30 seconds'")))
    db.commit()
    assert api_client.get("/api/v1/capabilities").json() == {"documents": "worker_unavailable"}
    rejected = api_client.post("/api/v1/documents", headers=headers, files={"file": ("fixture.pdf", b"%PDF-")})
    assert rejected.status_code == 503
    assert db.scalar(select(func.count()).select_from(Document)) == count


def test_isolated_decoder_preserves_orientation_and_strips_exif():
    original = BytesIO()
    image = Image.new("RGB", (40, 20), "blue")
    exif = image.getexif()
    exif[274] = 6
    exif[270] = "Appareil fictif"
    image.save(original, "JPEG", exif=exif)
    with Image.open(BytesIO(sanitize_image(original.getvalue()))) as result:
        assert result.size == (20, 40)
        assert 270 not in result.getexif() and 274 not in result.getexif()


def test_failed_commit_preserves_unreferenced_file_for_reconciliation(db, auth_headers, tmp_path, monkeypatch):
    auth_headers()
    user = db.scalar(select(User).where(User.role == "ADMIN"))
    monkeypatch.setattr(get_settings(), "document_root", tmp_path)
    fixture = Path(__file__).resolve().parents[2] / "ai_lab/datasets/synthetic/documents-v1/fictif-dev-fr-native.pdf"
    original = fixture.read_bytes()

    def interrupted_commit():
        raise RuntimeError("Interruption fictive avant commit")

    with monkeypatch.context() as writer:
        writer.setattr(db, "commit", interrupted_commit)
        with pytest.raises(RuntimeError, match="fictive"):
            add_document(db, user, UploadFile(BytesIO(original), filename=fixture.name))
    db.rollback()

    files = list(tmp_path.glob("*/original"))
    assert len(files) == 1 and files[0].read_bytes() == original
    assert db.scalar(select(func.count()).select_from(Document)) == 0
