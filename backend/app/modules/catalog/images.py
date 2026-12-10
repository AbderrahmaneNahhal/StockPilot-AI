import logging
from pathlib import Path
import re
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.domain import audit, commit
from app.modules.auth.models import User
from app.modules.catalog.service import get_product
from app.modules.catalog.media_decode import MAX_IMAGE_BYTES
from app.modules.documents.process import start, stop

DECODE_SLOTS = BoundedSemaphore(2)
logger = logging.getLogger("stockpilot.images")


def image_path(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}\.jpg", key):
        raise HTTPException(404, "Image introuvable.")
    return get_settings().media_root.resolve() / key


def sanitize_image(data: bytes) -> bytes:
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image limitée à 5 Mo.")
    if not DECODE_SLOTS.acquire(blocking=False):
        raise HTTPException(503, "Vérification d’image occupée.", headers={"Retry-After": "2"})
    try:
        with TemporaryDirectory(prefix="stockpilot-image-") as directory:
            source, result = Path(directory) / "input", Path(directory) / "output.jpg"
            source.write_bytes(data)
            process = start(source, result, module="app.modules.catalog.media_decode")
            try:
                process.wait(timeout=5)
            except TimeoutExpired:
                stop(process)
                raise HTTPException(415, "Le décodage d’image a dépassé le délai autorisé.") from None
            if process.returncode or not result.is_file() or result.stat().st_size > MAX_IMAGE_BYTES:
                raise HTTPException(415, "Fichier image invalide ou dimensions excessives.")
            return result.read_bytes()
    finally:
        DECODE_SLOTS.release()


def remove_file(key: str | None) -> None:
    if key:
        try:
            image_path(key).unlink(missing_ok=True)
        except OSError:
            logger.warning("image_cleanup_deferred")


def replace_image(session: Session, product_id: UUID, upload: UploadFile, actor: User):
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    sanitized = sanitize_image(data)
    product = get_product(session, product_id, actor, lock=True)
    old_key = product.image_key
    key = uuid4().hex + ".jpg"
    destination = image_path(key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(sanitized)
    try:
        product.image_key = key
        audit(
            session,
            actor.id,
            "product",
            product.id,
            "image_replace",
            {"replaced": old_key is not None},
        )
        commit(session)
    except Exception:
        remove_file(key)
        raise
    remove_file(old_key)
    return product
