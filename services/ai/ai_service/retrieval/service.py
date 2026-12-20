"""Retrieval-only interface for a Business-signed request, without answer generation."""

from time import time
from typing import Literal
from uuid import UUID

from pydantic import Field

from packages.contracts.v1 import Contract
from packages.interservice.delegation import Profile
from ai_service.retrieval.authority import DocumentaryAuthority, is_reference
from ai_service.retrieval.chunking import Strategy
from ai_service.retrieval.corpus import Key, NORMATIVE_KINDS, Role, sections_from_canonical
from ai_service.retrieval.encoder import EncoderUnavailable
from ai_service.retrieval.ranking import construct, fuse

RETRIEVAL = Profile("stockpilot-business", "stockpilot-ai-retrieval", "document_retrieval", "documents:retrieve")


class Lookup(Contract):
    request_id: UUID
    collection: Key
    role: Role
    family: Key
    channel: Key = "all"
    query: str = Field(min_length=1, max_length=1000)
    strategy: Strategy
    mode: Literal["lexical", "dense", "hybrid"]
    k: Literal[10, 30, 60] = 60
    reservation: Literal["none", "limited", "adaptive"] = "none"


class RetrievalForbidden(Exception):
    pass


class Retrieval:
    def __init__(self, store, encoder, ledger, *, technical_only=True):
        self.store = store
        self.encoder = encoder
        self.ledger = ledger
        self.technical_only = technical_only

    def run(self, context, lookup, *, before_return=None, include_edition=False):
        if context.role == "client" or self.technical_only and not context.collection.startswith("technical-"):
            raise RetrievalForbidden()
        with self.ledger.read() as starting:
            if context.session in starting.sessions or time() >= context.expires_at:
                raise RetrievalForbidden()
        embedding, fallback = None, None
        if lookup.mode != "lexical":
            try:
                if self.encoder.count(lookup.query, "query") > 512:
                    raise ValueError("Question hors budget E5.")
                embedding = self.encoder.embed([lookup.query], "query")[0]
            except EncoderUnavailable:
                fallback = "e5_unavailable"
        denied = {key.split("/", 1)[1] for key in starting.documents if key.startswith(context.collection + "/")}
        branches = {}
        if lookup.mode != "dense" or fallback:
            branches["lexical"] = self.store.rank(context, denied, lookup.strategy, lookup.query)
        if embedding is not None:
            branches["dense"] = self.store.rank(context, denied, lookup.strategy, lookup.query, embedding=embedding)
        if before_return:
            before_return()
        with self.ledger.read() as current:
            if current.serial != starting.serial or context.session in current.sessions or time() >= context.expires_at:
                raise RetrievalForbidden()
            rows = [row for branch in branches.values() for row in branch]
            # An edition switch between branch queries must not mix versions.
            if len({row["version"] for row in rows}) > 1:
                raise RetrievalForbidden()
            valid, eligible = self.store.recheck(context, denied, rows)
            if len(valid) != len({row["id"] for row in rows}) or time() >= context.expires_at:
                raise RetrievalForbidden()
            selected, tokens, champions = construct(branches, lookup.k, lookup.reservation)
            ranked, _ = fuse(branches, lookup.k)
            redundant = len(rows) - len(ranked)
            authority = DocumentaryAuthority(eligible)
            leaders = {name: citation(branch[0], authority, include_excerpt=False) for name, branch in branches.items() if branch}
            result = {"request_id": str(lookup.request_id), "fixture": True, "fallback": fallback,
                    "branch_counts": {name: len(branch) for name, branch in branches.items()},
                    "champions": champions, "champion_evidence": leaders, "fusion_redundant_fragments": redundant,
                    "fusion_redundant_tokens": sum(row["tokens"] for row in rows) - sum(row["tokens"] for row in ranked),
                    "normative_status": authority.status(selected),
                    "tokens": tokens, "passages": [citation(row, authority) for row in selected],
                    "ranked": [citation(row, authority, include_excerpt=False) for row in ranked[:20]]}
            if include_edition:
                result["edition"] = selected[0]["version"] if selected else None
            return result

    def verify_policy(self, context, passages):
        """Revalidate full, applicable normative clauses immediately before restitution."""
        if context.role == "client" or self.technical_only and not context.collection.startswith("technical-"):
            raise RetrievalForbidden()
        with self.ledger.read() as current:
            if context.session in current.sessions or time() >= context.expires_at:
                raise RetrievalForbidden()
            denied = {key.split("/", 1)[1] for key in current.documents if key.startswith(context.collection + "/")}
            rows = self.store.policy_rows(context, denied, {p.fragment_id for p in passages})
            authority = DocumentaryAuthority({row["key"]: row["meta"] for row in rows})
            if len(authority.policies) > 1:
                return "conflicting_policies"
            if len(authority.policies) != 1 or not passages:
                return "document_unavailable"
            policy_key, meta = next(iter(authority.policies.items()))
            # External normative annexes are not silently omitted by the inline-clause baseline.
            if any(is_reference(row["meta"]) and row["meta"]["kind"] == "exception" for row in rows):
                return "document_unavailable"
            policy = next(row for row in rows if row["key"] == policy_key)
            sections = {section.anchor: section for section in sections_from_canonical(policy["canonical"], meta["exceptions"])}
            if "exception" in sections and "exception" not in meta["exceptions"]:
                return "document_unavailable"
            required = {"regle", "preuve", "etat", "canal"} | set(meta["exceptions"]) | set(meta["exceptions"].values())
            if "defaut" in sections:
                required.add("defaut")
            if not required <= sections.keys() or {p.section for p in passages} != required or len(passages) != len(required):
                return "document_unavailable"
            indexed = {row["id"]: row for row in rows if row["id"] and row["key"] == policy_key}
            for passage in passages:
                row, section = indexed.get(passage.fragment_id), sections[passage.section]
                if (row is None or row["version"] != passage.edition or meta["source"] != passage.source_id
                        or meta["revision"] != passage.revision or row["anchor"] != passage.section
                        or (row["start_offset"], row["end_offset"], row["excerpt"]) != (passage.start, passage.end, passage.excerpt)
                        or (section.start, section.end) != (passage.start, passage.end)):
                    return "document_unavailable"
            if time() >= context.expires_at:
                raise RetrievalForbidden()
            return None


def citation(row, authority, *, include_excerpt=True):
    meta = row["meta"]
    authoritative = is_reference(meta)
    if meta["kind"] not in NORMATIVE_KINDS:
        evidence_role = "informative"
    elif not authoritative:
        evidence_role = "translation"
    else:
        evidence_role = "policy_reference" if meta["kind"] == "returns" else "exception_reference"
    result = {
        "evidence_id": row["id"], "source": meta["source"], "revision": meta["revision"],
        "authority": meta["authority"], "authoritative": authoritative, "kind": meta["kind"],
        "evidence_role": evidence_role, "normative_reference": authority.link(meta),
        "section": row["anchor"], "start": row["start_offset"], "end": row["end_offset"],
        "language": meta["language"], "tokens": row["tokens"],
        "exception_of": meta["exceptions"].get(row["anchor"]),
    }
    if include_excerpt:
        result["excerpt"] = row["excerpt"]
    return result
