import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import HTTPException, UploadFile
from subprocess import TimeoutExpired

from app.core.config import get_settings
from app.modules.documents.process import start, stop

MEDIA = {"PDF": "application/pdf", "PNG": "image/png", "JPEG": "image/jpeg"}
EXTENSIONS = {"PDF": {".pdf"}, "PNG": {".png"}, "JPEG": {".jpg", ".jpeg"}}
PRIVATE_HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
PROBE_SLOTS = BoundedSemaphore(2)


def document_directory(document_id: UUID) -> Path:
    return get_settings().document_root / str(document_id)


def original(document_id: UUID) -> Path:
    return document_directory(document_id) / "original"


def attempt_directory(document_id: UUID, attempt_id: UUID) -> Path:
    return document_directory(document_id) / str(attempt_id)


def client_filename(value: str | None) -> str:
    name = (value or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", name).strip()
    if not name or len(name) > 200:
        raise HTTPException(422, "Nom de fichier invalide.")
    return name


def stage_upload(upload: UploadFile, directory: Path) -> tuple[Path, str, int, str, str, int]:
    settings = get_settings()
    name = client_filename(upload.filename)
    path = directory / "upload"
    digest = hashlib.sha256()
    size = 0
    with path.open("xb") as stream:
        while chunk := upload.file.read(65536):
            size += len(chunk)
            if size > settings.document_max_bytes:
                raise HTTPException(413, "Le fichier dépasse la taille autorisée.")
            digest.update(chunk)
            stream.write(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    with path.open("rb") as stream:
        signature = stream.read(8)
    signatures = {b"%PDF-": "PDF", b"\x89PNG\r\n\x1a\n": "PNG", b"\xff\xd8\xff": "JPEG"}
    kind = next((kind for prefix, kind in signatures.items() if signature.startswith(prefix)), None)
    if (
        not kind or Path(name).suffix.lower() not in EXTENSIONS[kind]
        or upload.content_type not in {None, "application/octet-stream", MEDIA[kind]}
    ):
        raise HTTPException(415, "Le contenu, l’extension et le type doivent correspondre à un PDF, PNG ou JPEG.")

    if not PROBE_SLOTS.acquire(blocking=False):
        raise HTTPException(503, "La vérification documentaire est occupée. Réessayez.", headers={"Retry-After": "2"})
    try:
        result = directory / "probe.json"
        process = start("probe", path.resolve(), kind, result.resolve(), settings.document_max_pages, settings.document_max_pixels)
        try:
            process.wait(timeout=settings.document_probe_timeout_seconds)
        except TimeoutExpired:
            stop(process)
            raise HTTPException(422, "La vérification du fichier a dépassé le temps autorisé.") from None
        if process.returncode:
            raise HTTPException(422, "Fichier illisible, protégé, ou au-delà des limites de pages ou de résolution.")
        pages = int(result.read_text(encoding="ascii"))
    finally:
        PROBE_SLOTS.release()
    return path, name, size, digest.hexdigest(), MEDIA[kind], pages


def upload_directory() -> TemporaryDirectory:
    root = get_settings().document_root
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return TemporaryDirectory(prefix="upload-", dir=root)
