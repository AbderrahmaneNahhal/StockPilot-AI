"""Boundary for future read-only tool endpoints. No tool is registered here."""

from collections.abc import Callable
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.auth.permissions import active_session_user, require
from packages.interservice.delegation import Delegation, ForbiddenDelegation, TOOL_READ, verify


READ_PERMISSIONS = {"catalog.packaging.read": "catalog.read", "stock.available.read": "stocks.read"}


def authorize_tool_read(session: Session, token: str, key: Ed25519PublicKey, request_id: UUID, body: dict,
                        consume_once: Callable[[Delegation], bool]) -> User:
    actor = verify(token, key, TOOL_READ, request_id, body)
    capability = body.get("capability")
    permission = READ_PERMISSIONS.get(capability) if isinstance(capability, str) else None
    if permission is None or not consume_once(actor):
        raise ForbiddenDelegation()
    # A future endpoint must additionally authorize the concrete product/location.
    return require(permission)(active_session_user(session, actor.subject, actor.session))
