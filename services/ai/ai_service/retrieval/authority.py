"""Safe documentary provenance for the private evidence envelope."""

from ai_service.retrieval.corpus import NORMATIVE_KINDS, has_normative_authority


def is_reference(meta):
    return has_normative_authority(meta["kind"], meta["authoritative"])


def translation_group(meta):
    return tuple(meta[key] for key in ("family", "lineage", "translation_group", "revision", "kind"))


class DocumentaryAuthority:
    def __init__(self, eligible):
        self.eligible = eligible
        self.policies = {key: meta for key, meta in eligible.items() if is_reference(meta) and meta["kind"] == "returns"}

    def status(self, selected):
        if len(self.policies) > 1:
            # Doc retrieval cannot decide which concurrent policy governs a particular case.
            return "requires_clarification"
        return "policy_candidate" if any(row["doc_key"] in self.policies for row in selected) else "unavailable"

    def link(self, meta):
        target = meta.get("policy_ref")
        if target:
            key = f"{target['source']}@{target['revision']}"
            candidate = self.policies.get(key)
            if candidate and (candidate["family"], candidate["lineage"]) == (meta["family"], meta["lineage"]):
                return reference(candidate)
            return None
        if meta["kind"] in NORMATIVE_KINDS and not is_reference(meta):
            candidates = [candidate for candidate in self.eligible.values() if is_reference(candidate)
                          and translation_group(candidate) == translation_group(meta)]
            if len(candidates) == 1:
                return reference(candidates[0])
        return None


def reference(meta):
    return {"source": meta["source"], "revision": meta["revision"]}
