"""Validate corpus manifests and prepare owner annotations without opening final tests."""

import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from ai_service.retrieval.corpus import Key, Language, Role, load_package
from packages.contracts.v1 import Contract


class Span(Contract):
    source: Key
    revision: Key
    section: Key
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def nonempty(self):
        if self.end <= self.start:
            raise ValueError("Intervalle annoté vide.")
        return self


class Annotation(Contract):
    id: Key
    group: Key
    family: Key
    language: Language
    role: Role
    channel: Key
    question: str = Field(min_length=1, max_length=1000)
    origin: Literal["human_authored", "ai_assisted", "template_generated"]
    outcome: Literal["resolved", "clarify", "abstain"]
    evidence_units: tuple[tuple[Span, ...], ...] = Field(default=(), max_length=24)
    clause_exception_pairs: tuple[tuple[int, int], ...] = Field(default=(), max_length=48)
    expected_business_facts: tuple[str, ...] = Field(default=(), max_length=16)
    discriminator: str | None = None
    reviewer: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_units(self):
        if any(not group for group in self.evidence_units):
            raise ValueError("Chacune des unités doit avoir une preuve candidate.")
        if any(left == right or min(left, right) < 0 or max(left, right) >= len(self.evidence_units)
               for left, right in self.clause_exception_pairs):
            raise ValueError("Couple clause-exception incohérent.")
        if self.outcome == "clarify" and not self.discriminator:
            raise ValueError("Discriminant manquant.")
        return self


def checked_rows(approved_dir, partition, manifest, documents):
    if partition not in {"development", "validation"}:
        raise ValueError("Accès aux partitions de sélection uniquement.")
    if manifest.purpose != "experiment" or manifest.approval.state != "approved":
        raise ValueError("Le corpus exact doit être validé par le propriétaire.")
    index = {(doc.meta.source, doc.meta.revision): doc for doc in documents}
    for track in ("H", "G", "S"):
        name = f"{track}-{partition}.jsonl"
        path = approved_dir / name
        if path.is_symlink():
            raise ValueError("Un fichier de sélection ne peut pas être un lien.")
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf8").splitlines():
            row = Annotation.model_validate_json(line)
            if not row.reviewer or track == "H" and row.origin != "human_authored":
                raise ValueError("Provenance ou annotation propriétaire non validée.")
            for group in row.evidence_units:
                for span in group:
                    doc = index[(span.source, span.revision)]
                    if doc.meta.family != row.family or row.role not in doc.meta.audience:
                        raise ValueError("Preuve hors de la famille ou du périmètre attendus.")
                    if not any(s.anchor == span.section and s.start <= span.start < span.end <= s.end for s in doc.sections):
                        raise ValueError("Ancre ou offsets invalides.")
            yield track, row


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("schema")
    check = commands.add_parser("validate-corpus")
    check.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "schema":
        print(json.dumps(Annotation.model_json_schema(), indent=2))
    else:
        manifest, documents = load_package(args.directory)
        print(json.dumps({"collection":manifest.collection,"version":manifest.version,
                          "payload_sha256":manifest.digest(),"documents":len(documents),
                          "approval":manifest.approval.state}))


if __name__ == "__main__":
    main()
