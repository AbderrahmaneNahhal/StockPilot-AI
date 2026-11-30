from io import BytesIO
import logging
from pathlib import Path
import re
import warnings
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.domain import audit, commit
from app.modules.auth.models import User
from app.modules.catalog.service import get_product

MAX_IMAGE_BYTES = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 20_000_000
logger = logging.getLogger("stockpilot.images")


def image_path(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}\.jpg", key):
        raise HTTPException(404, "Image introuvable.")
    return get_settings().media_root.resolve() / key


def sanitize_image(data: bytes) -> bytes:
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image limitée à 5 Mo.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as probe:
                if probe.format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(415, "Formats autorisés : JPEG, PNG et WebP.")
                probe.verify()
            with Image.open(BytesIO(data)) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((2000, 2000))
                output = BytesIO()
                image.save(output, format="JPEG", quality=88)
                return output.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise HTTPException(415, "Fichier image invalide ou dimensions excessives.") from None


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
