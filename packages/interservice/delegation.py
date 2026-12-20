"""Two deliberately distinct Ed25519 delegation profiles."""

from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import json
from pathlib import Path
from time import time
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key
import jwt


TYPE = "stockpilot-delegation+jwt"
ALGORITHM = "EdDSA"
TTL_SECONDS = 20
REQUIRED = ("iss", "aud", "sub", "sid", "jti", "iat", "nbf", "exp", "rid", "purpose", "scope", "body_sha256")


@dataclass(frozen=True)
class Profile:
    issuer: str
    audience: str
    purpose: str
    scope: str


ANSWER = Profile("stockpilot-business", "stockpilot-ai", "answer_request", "answers:request")
TOOL_READ = Profile("stockpilot-ai", "stockpilot-business-read", "tool_read", "tools:read")
EXTRACTIVE = Profile("stockpilot-business", "stockpilot-ai-extractive", "extractive_request", "answers:extractive")
CITATION_CHECK = Profile("stockpilot-business", "stockpilot-ai-citations", "citation_check", "documents:recheck")
CONVERSATION_ROUTE = Profile("stockpilot-business", "stockpilot-ai-intent", "conversation_route", "conversation:route")
CONVERSATION_GENERATE = Profile("stockpilot-business", "stockpilot-ai-generation", "conversation_generate", "conversation:generate")
CONVERSATION_CHECK = Profile("stockpilot-business", "stockpilot-ai-conversation-check", "conversation_check", "conversation:check")
AGENT = Profile("stockpilot-business", "stockpilot-ai-agent", "agent_request", "agent:read")


class InvalidToken(Exception):
    pass


class ForbiddenDelegation(Exception):
    pass


@dataclass(frozen=True)
class Delegation:
    subject: UUID
    session: UUID
    token_id: UUID
    expires_at: int


def fingerprint(body: dict) -> str:
    return sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                             allow_nan=False).encode()).hexdigest()


def load_signing_key(path: Path) -> Ed25519PrivateKey:
    key = load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Une clé privée Ed25519 est requise.")
    return key


def load_verification_key(path: Path) -> Ed25519PublicKey:
    key = load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Une clé publique Ed25519 est requise.")
    return key


def issue(key: Ed25519PrivateKey, profile: Profile, subject: UUID, session: UUID, request_id: UUID, body: dict) -> str:
    now = int(time())
    if subject.int == 0 or session.int == 0 or request_id.int == 0:
        raise ValueError("Identité ou requête invalide.")
    return jwt.encode({
        "iss": profile.issuer, "aud": profile.audience, "purpose": profile.purpose, "scope": profile.scope,
        "sub": str(subject), "sid": str(session), "rid": str(request_id), "jti": str(uuid4()),
        "iat": now, "nbf": now, "exp": now + TTL_SECONDS, "body_sha256": fingerprint(body),
    }, key, algorithm=ALGORITHM, headers={"typ": TYPE})


def verify(token: str, key: Ed25519PublicKey, profile: Profile, request_id: UUID, body: dict) -> Delegation:
    if not token or len(token) > 4096:
        raise InvalidToken()
    try:
        header = jwt.get_unverified_header(token)
        if header != {"typ": TYPE, "alg": ALGORITHM}:
            raise ValueError
        claims = jwt.decode(token, key, algorithms=[ALGORITHM], issuer=profile.issuer, audience=profile.audience,
                            options={"require": list(REQUIRED), "strict_aud": True})
        sid, sub, jti, rid = (UUID(claims[name]) for name in ("sid", "sub", "jti", "rid"))
        if not all(value.int for value in (sid, sub, jti, rid)):
            raise ValueError
        issued, start, expiry = (claims[name] for name in ("iat", "nbf", "exp"))
        if not all(type(value) is int for value in (issued, start, expiry)) or issued != start or not 0 < expiry - issued <= TTL_SECONDS:
            raise ValueError
    except (jwt.PyJWTError, ValueError, AttributeError, TypeError, OverflowError) as error:
        raise InvalidToken() from error
    binding = claims["body_sha256"]
    if (claims["purpose"] != profile.purpose or claims["scope"] != profile.scope or rid != request_id or
            not isinstance(binding, str) or not binding.isascii() or not compare_digest(binding, fingerprint(body))):
        raise ForbiddenDelegation()
    return Delegation(sub, sid, jti, expiry)
