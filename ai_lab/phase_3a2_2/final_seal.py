"""Owner-side sealing. Scientific selection code has no dependency on this module."""

import hashlib
import json
from os import urandom
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = b"StockPilot/3A22/final/v1/"
TRACKS = {"H", "G"}


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def seal(track: str, plaintext: bytes, owner_key: bytes, destination: Path):
    """The human custodian keeps the AES-256 key outside the workspace."""
    if track not in TRACKS or len(owner_key) != 32 or not plaintext:
        raise ValueError("Scellement invalide.")
    nonce = urandom(12)
    raw = nonce + AESGCM(owner_key).encrypt(nonce, plaintext, PREFIX + track.encode())
    with destination.open("xb") as file:
        file.write(raw)
    return checksum(raw)


def open_for_final_qualification(track, sealed, owner_key, public_key, receipt, signature, candidate_config):
    """Call only in the owner-approved joint retrieval and pipeline qualification."""
    if track not in TRACKS or len(owner_key) != 32:
        raise ValueError("Ouverture invalide.")
    key = load_pem_public_key(public_key)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Clé de gel non autorisée.")
    key.verify(signature, receipt)
    approved = json.loads(receipt)
    if (approved["purpose"] != "joint-final-qualification-3a23"
            or approved["configuration_sha256"] != checksum(candidate_config)
            or approved["sealed_sha256"][track] != checksum(sealed)):
        raise ValueError("Le reçu signé ne couvre pas cette configuration et ce lot.")
    return AESGCM(owner_key).decrypt(sealed[:12], sealed[12:], PREFIX + track.encode())
