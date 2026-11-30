from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import secrets
from uuid import UUID

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError, InvalidHashError
import jwt

from app.core.config import get_settings

password_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1, type=Type.ID)


def now() -> datetime:
    return datetime.now(timezone.utc)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return password_hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def dummy_hash() -> str:
    return hash_password(secrets.token_urlsafe(32))


def create_access_token(
    user_id: UUID, session_id: UUID, *, expires_at: datetime | None = None
) -> str:
    settings = get_settings()
    issued = now()
    return jwt.encode(
        {
            "sub": str(user_id),
            "sid": str(session_id),
            "iat": issued,
            "nbf": issued,
            "exp": expires_at or issued + timedelta(minutes=settings.access_token_minutes),
            "iss": "stockpilot-api",
            "aud": "stockpilot-web",
            "typ": "access",
        },
        settings.signing_key(),
        algorithm="HS256",
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        get_settings().signing_key(),
        algorithms=["HS256"],
        issuer="stockpilot-api",
        audience="stockpilot-web",
        options={"require": ["sub", "sid", "exp", "iat", "nbf", "iss", "aud", "typ"]},
    )
