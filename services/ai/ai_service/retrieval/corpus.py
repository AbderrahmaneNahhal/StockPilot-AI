"""Bounded document packages and exact canonical evidence anchors."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from typing import Annotated, Literal
from unicodedata import category, decimal, normalize

from pydantic import AwareDatetime, Field, model_validator

from packages.contracts.v1 import Contract
from packages.interservice.delegation import fingerprint

Key = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Role = Literal["admin", "stock", "commercial", "client"]
Language = Literal["fr", "ar", "darija-latn", "mix"]
ANCHOR = re.compile(r"^## ([a-z0-9][a-z0-9-]{0,47}) \| ([^\n]{1,140})$", re.MULTILINE)
NORMATIVE_KINDS = frozenset({"returns", "exception"})


def has_normative_authority(kind, authoritative):
    return kind in NORMATIVE_KINDS and authoritative


class PolicyReference(Contract):
    source: Key
    revision: Key


class Document(Contract):
    source: Key
    revision: Key
    family: Key
    lineage: Key
    translation_group: Key
    authority: Key
    authoritative: bool
    language: Language
    kind: Literal["returns", "exception", "faq", "notice", "catalog"]
    audience: tuple[Role, ...] = Field(min_length=1, max_length=4)
    channels: tuple[Key, ...] = Field(min_length=1, max_length=8)
    valid_from: AwareDatetime
    valid_until: AwareDatetime | None = None
    lifecycle: Literal["active", "superseded", "revoked"]
    provenance: Literal["template_generated", "ai_assisted", "human_authored"]
    original_sha256: Digest
    canonical_sha256: Digest
    exceptions: dict[Key, Key] = Field(default_factory=dict, max_length=64)
    policy_ref: PolicyReference | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def key(self):
        return f"{self.source}@{self.revision}"

    @model_validator(mode="after")
    def check_intervals(self):
        if self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("Intervalle d’application invalide.")
        if len(set(self.audience)) != len(self.audience) or len(set(self.channels)) != len(self.channels):
            raise ValueError("Périmètre dupliqué.")
        return self


class Approval(Contract):
    state: Literal["draft", "approved"]
    reviewer: str | None = Field(default=None, min_length=1, max_length=100)
    reviewed_at: AwareDatetime | None = None
    payload_sha256: Digest | None = None


class Manifest(Contract):
    schema_version: Literal[1, 2] = 1
    collection: Key
    version: Key
    purpose: Literal["technical", "experiment"]
    approval: Approval
    documents: tuple[Document, ...] = Field(min_length=1, max_length=256)

    def digest(self):
        return fingerprint(self.model_dump(mode="json", exclude={"approval"}))

    @model_validator(mode="after")
    def check_package(self):
        if (self.purpose == "technical") != self.collection.startswith("technical-"):
            raise ValueError("Namespace de collection invalide.")
        if self.approval.state == "approved" and (
            not self.approval.reviewer or self.approval.reviewed_at is None or self.approval.payload_sha256 != self.digest()
        ):
            raise ValueError("Approbation absente ou non liée au manifeste.")
        if len({doc.key for doc in self.documents}) != len(self.documents):
            raise ValueError("Révision dupliquée.")
        index = {(doc.source, doc.revision): doc for doc in self.documents}
        groups = {}
        for doc in self.documents:
            groups.setdefault((doc.family, doc.lineage, doc.translation_group, doc.revision), []).append(doc)
            if doc.policy_ref:
                if self.schema_version != 2 or doc.kind == "returns":
                    raise ValueError("Renvoi de politique incompatible avec le document ou le schéma.")
                target = index.get((doc.policy_ref.source, doc.policy_ref.revision))
                if (not target or target.kind != "returns" or not target.authoritative
                        or (target.family, target.lineage) != (doc.family, doc.lineage)):
                    raise ValueError("Le renvoi doit viser la référence de politique exacte de la même lignée.")
        for docs in groups.values():
            normative = {doc.kind in NORMATIVE_KINDS for doc in docs}
            if len(normative) != 1 or self.schema_version == 2 and len({doc.kind for doc in docs}) != 1:
                raise ValueError("Catégories incohérentes dans un groupe de traductions.")
            expected = int(self.schema_version == 1 or True in normative)
            if sum(doc.authoritative for doc in docs) != expected or len({doc.language for doc in docs}) != len(docs):
                raise ValueError("Autorité ou traduction ambiguë.")
            if len({(doc.authority, doc.audience, doc.channels, doc.valid_from, doc.valid_until, doc.lifecycle, doc.policy_ref)
                    for doc in docs}) != 1:
                raise ValueError("Périmètres divergents dans un groupe de traductions.")
        return self


@dataclass(frozen=True)
class Section:
    anchor: str
    title: str
    start: int
    end: int


@dataclass(frozen=True)
class Parsed:
    meta: Document
    original: bytes
    canonical: str
    sections: tuple[Section, ...]


def read_bounded(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Fichier documentaire inadmissible.")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("Taille documentaire hors limite.")
    return raw


def checksum(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def canonicalize(raw: bytes) -> str:
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > 24000 or any(category(c) in {"Cc", "Cf"} and c not in "\n\t" for c in text):
        raise ValueError("Texte canonique hors limites ou caractère de contrôle interdit.")
    return text


def parse(meta: Document, raw: bytes) -> Parsed:
    canonical = canonicalize(raw)
    if checksum(raw) != meta.original_sha256 or checksum(canonical.encode()) != meta.canonical_sha256:
        raise ValueError("Empreinte de document invalide.")
    return Parsed(meta, raw, canonical, sections_from_canonical(canonical, meta.exceptions))


def sections_from_canonical(canonical: str, exceptions):
    headings = list(ANCHOR.finditer(canonical))
    if not 1 <= len(headings) <= 64 or canonical[:headings[0].start()].strip():
        raise ValueError("Structure de document invalide.")
    sections = []
    for index, heading in enumerate(headings):
        start = heading.end()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(canonical)
        content = canonical[start:end]
        if not content.strip():
            raise ValueError("Ancre vide.")
        sections.append(Section(heading[1], heading[2], start + len(content) - len(content.lstrip()),
                                start + len(content.rstrip())))
    anchors = {section.anchor for section in sections}
    if len(anchors) != len(sections) or any(source == target or source not in anchors or target not in anchors
                                             for source, target in exceptions.items()):
        raise ValueError("Ancre ou lien d’exception invalide.")
    return tuple(sections)


def load_package(directory: Path):
    manifest = Manifest.model_validate_json(read_bounded(directory / "manifest.json", 1024 * 1024))
    documents = tuple(parse(meta, read_bounded(directory / (meta.key + ".md"), 65536))
                      for meta in manifest.documents)
    return manifest, documents


def lexical(text: str) -> str:
    result = []
    for char in normalize("NFC", text).lower():
        if category(char).startswith("M") and 0x0600 <= ord(char) <= 0x08FF:
            continue
        numeral = decimal(char, None)
        result.append(str(numeral) if numeral is not None else char)
    return " ".join("".join(result).split())
