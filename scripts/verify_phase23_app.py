"""Sonde locale, lancée dans le backend pendant le gel PostgreSQL."""

import asyncio
import hashlib
import json
import logging
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.permissions import current_user
from app.modules.auth.security import create_access_token
from app.modules.catalog.models import Product


async def get(app, path, *, query=b"", token=None):
    result = {"status": 0, "body": bytearray()}
    request = asyncio.Queue()
    request.put_nowait({"type": "http.request", "body": b"", "more_body": False})
    headers = [(b"host", b"localhost")]
    if token:
        headers.append((b"authorization", b"Bearer " + token.encode("ascii")))

    async def send(message):
        if message["type"] == "http.response.start":
            result["status"] = message["status"]
        elif message["type"] == "http.response.body":
            result["body"].extend(message.get("body", b""))

    await app(
        {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
            "method": "GET", "http_version": "1.1", "scheme": "http",
            "path": "/api/v1" + path, "query_string": query, "headers": headers,
            "root_path": "", "client": ("127.0.0.1", 1), "server": ("localhost", 80),
        },
        request.get, send,
    )
    return result["status"], bytes(result["body"])


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


async def verify():
    app = create_app()
    logging.disable(logging.CRITICAL)
    with Session(get_engine()) as session:
        require(session.scalar(text("SHOW transaction_read_only")) == "on", "Gel SQL absent")
        admin = session.scalar(select(User).where(User.role == "ADMIN", User.is_active).limit(1))
        references = session.execute(
            select(Product.id, Product.image_key).where(Product.image_key.is_not(None))
        ).all()
    require(admin is not None, "Compte administrateur actif absent")
    for token in (None, "invalid-token", create_access_token(uuid4(), uuid4())):
        status, _ = await get(app, "/auth/me", token=token)
        require(status == 401, "La garde d'authentification accepte une session invalide")

    # Cette instance ASGI privée n'écoute sur aucun port. Le compte restauré
    # sert uniquement à exercer les dépendances et lectures métier sans connexion HTTP.
    app.dependency_overrides[current_user] = lambda: admin
    result = {}
    for path in ("/products", "/categories", "/brands", "/customers", "/suppliers", "/stock/balances"):
        status, body = await get(app, path)
        require(status == 200, f"Lecture applicative impossible : {path}")
        result[path] = len(json.loads(body)["items"])
    for sort in ("name", "name_desc", "sku", "sku_desc"):
        status, body = await get(app, "/products", query=f"sort={sort}&page_size=1".encode())
        require(status == 200 and len(json.loads(body)["items"]) <= 1, "Tri ou pagination indisponible")
    status, body = await get(app, "/stock/reconcile")
    require(status == 200 and json.loads(body)["consistent"], "Rapprochement par API en échec")
    for product, key in references:
        status, body = await get(app, f"/products/{product}/image")
        with (get_settings().media_root / key).open("rb") as stream:
            expected = hashlib.file_digest(stream, "sha256").digest()
        require(status == 200 and hashlib.sha256(body).digest() == expected, "Image produit non conforme")
    print(json.dumps({
        "lecture_seule": True, "refus_authentification": 3, "lectures": result,
        "tris": 4, "images": len(references), "rapprochement": "cohérent",
    }))


if __name__ == "__main__":
    asyncio.run(verify())
