"""Business ownership of authority, grant consumption, and current permissions."""

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.auth.permissions import PERMISSIONS, active_session_user
from packages.contracts.tools_v1 import Discover, Resolve
from packages.interservice.delegation import fingerprint

PERMISSION = {
    "catalog.resolve.read": "catalog.read",
    "catalog.packaging.read": "catalog.read",
    "stock.available.read": "stocks.read",
}

CONSUME = text("""
    INSERT INTO rag_security.tool_uses (grant_id, expires_at, nonces)
    SELECT :id, to_timestamp(:expires), ARRAY[CAST(:nonce AS uuid)]
    WHERE to_timestamp(:expires) > clock_timestamp() AND to_timestamp(:proof_expires) > clock_timestamp()
    ON CONFLICT (grant_id) DO UPDATE
        SET nonces = array_append(tool_uses.nonces, CAST(:nonce AS uuid))
        WHERE tool_uses.expires_at > clock_timestamp()
          AND to_timestamp(:proof_expires) > clock_timestamp()
          AND cardinality(tool_uses.nonces) < :budget
          AND NOT CAST(:nonce AS uuid) = ANY(tool_uses.nonces)
    RETURNING grant_id
""")


def authorization_epoch(actor):
    return fingerprint({"role": actor.role, "active": actor.is_active, "version": actor.updated_at.isoformat(),
                        "permissions": sorted(PERMISSIONS[actor.role]), "policy": "tools.v1"})


def permitted(actor):
    return tuple(capability for capability, permission in PERMISSION.items() if permission in PERMISSIONS[actor.role])


def authorize(session, subject, session_id, epoch, capabilities, data):
    actor = active_session_user(session, subject, session_id)
    if authorization_epoch(actor) != epoch:
        raise HTTPException(403, "authorization_changed")
    allowed = set(capabilities).intersection(permitted(actor))
    required = {"catalog.resolve.read"} if isinstance(data, Resolve) else {"catalog.packaging.read", "stock.available.read"}
    if isinstance(data, Discover):
        required = {cap for enabled, cap in ((data.packaging, "catalog.packaging.read"), (data.stock, "stock.available.read")) if enabled}
        if not required.issubset(allowed):
            raise HTTPException(403, "tool_forbidden")
    if not allowed.intersection(required) or "catalog.read" not in PERMISSIONS[actor.role]:
        raise HTTPException(403, "tool_forbidden")
    return actor, allowed


def consume(session, grant, proof):
    if session.scalar(CONSUME, {"id": grant.jti, "nonce": proof.jti, "expires": grant.exp,
                                "proof_expires": proof.exp, "budget": grant.budget}) is None:
        raise HTTPException(409, "call_rejected")
