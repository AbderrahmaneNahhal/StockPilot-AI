"""Typed JWS grants and sender-constrained call proofs for tools.v1."""

from base64 import urlsafe_b64encode
from hashlib import sha256
from hmac import compare_digest
from time import time
from typing import Annotated, Literal
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pydantic import Field, StrictInt, ValidationError

from packages.contracts.tools_v1 import Capability, TOOL_PATH
from packages.contracts.v1 import Contract
from packages.interservice.delegation import ALGORITHM, TTL_SECONDS, Delegation, ForbiddenDelegation, InvalidToken, fingerprint

GRANT_TYPE = "stockpilot-tool-grant+jwt"
PROOF_TYPE = "stockpilot-tool-proof+jwt"
PROOF_SECONDS = 5
Budget = Annotated[StrictInt, Field(ge=1, le=12)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def b64_digest(raw: bytes) -> str:
    return urlsafe_b64encode(sha256(raw).digest()).rstrip(b"=").decode("ascii")


def key_thumbprint(key) -> str:
    public = key.public_bytes(Encoding.Raw, PublicFormat.Raw)
    x = urlsafe_b64encode(public).rstrip(b"=").decode("ascii")
    return b64_digest(f'{{"crv":"Ed25519","kty":"OKP","x":"{x}"}}'.encode("ascii"))


class Timed(Contract):
    jti: UUID
    rid: UUID
    parent: UUID
    iat: StrictInt
    nbf: StrictInt
    exp: StrictInt


class Grant(Timed):
    iss: Literal["stockpilot-business"] = "stockpilot-business"
    aud: Literal["business-tools"] = "business-tools"
    sub: UUID
    sid: UUID
    epoch: Digest
    cnf: dict[Literal["jkt"], str]
    capabilities: tuple[Capability, ...] = Field(min_length=1, max_length=3)
    budget: Budget


class Proof(Timed):
    iss: Literal["stockpilot-ai"] = "stockpilot-ai"
    aud: Literal["business-tools:call"] = "business-tools:call"
    grant: UUID
    ath: str
    htm: Literal["POST"] = "POST"
    htu: Literal["/internal/v1/tools/read"] = TOOL_PATH
    body_sha256: Digest


def encode(claims, key, typ):
    return jwt.encode(claims.model_dump(mode="json"), key, algorithm=ALGORITHM, headers={"typ": typ})


def decode(token, key, typ, model, issuer, audience, ttl):
    if not token or len(token) > 4096:
        raise InvalidToken()
    try:
        if jwt.get_unverified_header(token) != {"typ": typ, "alg": ALGORITHM}:
            raise ValueError
        decoded = jwt.decode(token, key, algorithms=[ALGORITHM], issuer=issuer, audience=audience,
                             options={"require": list(model.model_fields), "strict_aud": True})
        claims = model.model_validate(decoded)
        if claims.iat != claims.nbf or not 0 < claims.exp - claims.iat <= ttl:
            raise ValueError
        if any(value.int == 0 for value in vars(claims).values() if isinstance(value, UUID)):
            raise ValueError
        return claims
    except (jwt.PyJWTError, ValidationError, ValueError, TypeError, OverflowError) as error:
        raise InvalidToken() from error


def issue_grant(key, ai_public, parent: Delegation, request_id, epoch, capabilities, budget=6):
    now = int(time())
    claims = Grant(jti=uuid4(), rid=request_id, parent=parent.token_id, iat=now, nbf=now,
                   exp=min(parent.expires_at, now + TTL_SECONDS), sub=parent.subject, sid=parent.session,
                   cnf={"jkt": key_thumbprint(ai_public)}, epoch=epoch, capabilities=capabilities, budget=budget)
    if claims.exp <= now:
        raise ForbiddenDelegation()
    return encode(claims, key, GRANT_TYPE)


def verify_grant(token, business_public, ai_public):
    grant = decode(token, business_public, GRANT_TYPE, Grant, "stockpilot-business", "business-tools", TTL_SECONDS)
    if grant.cnf != {"jkt": key_thumbprint(ai_public)} or len(set(grant.capabilities)) != len(grant.capabilities):
        raise ForbiddenDelegation()
    return grant


def sign_call(ai_private, token, grant, body):
    now = int(time())
    proof = Proof(jti=uuid4(), rid=grant.rid, parent=grant.parent, iat=now, nbf=now,
                  exp=min(grant.exp, now + PROOF_SECONDS), grant=grant.jti, ath=b64_digest(token.encode("ascii")),
                  body_sha256=fingerprint(body))
    if proof.exp <= now:
        raise ForbiddenDelegation()
    return encode(proof, ai_private, PROOF_TYPE)


def verify_call(token, proof_token, business_public, ai_public, request_id, body):
    grant = verify_grant(token, business_public, ai_public)
    proof = decode(proof_token, ai_public, PROOF_TYPE, Proof, "stockpilot-ai", "business-tools:call", PROOF_SECONDS)
    if (proof.grant != grant.jti or proof.rid != grant.rid or grant.rid != request_id or proof.parent != grant.parent
            or proof.exp > grant.exp or proof.iat < grant.iat or not proof.ath.isascii()
            or not compare_digest(proof.ath, b64_digest(token.encode("ascii")))
            or not compare_digest(proof.body_sha256, fingerprint(body))):
        raise ForbiddenDelegation()
    return grant, proof
