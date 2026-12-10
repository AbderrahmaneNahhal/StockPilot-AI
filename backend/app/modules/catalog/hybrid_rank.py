"""Fuse separately ranked sources while keeping lexical safety decisions."""

from collections import defaultdict

from app.modules.catalog.match_text import designation
from app.modules.catalog.matching import IDENTIFIERS, rank_candidate


class EncoderUnavailable(RuntimeError):
    pass


class EncoderSaturated(EncoderUnavailable):
    pass


def reciprocal_ranks(channels, k=60):
    scores = defaultdict(float)
    evidence = defaultdict(dict)
    for label, hits in channels.items():
        for rank, hit in enumerate(hits, 1):
            product = hit["product_id"]
            if label not in evidence[product]:
                scores[product] += 1 / (k + rank)
                evidence[product][label] = {key: value for key, value in hit.items() if key != "product_id"}
                evidence[product][label]["rank"] = rank
    return scores, evidence


def merge_candidates(line, baseline, channels, lookup, brands, *, use_lexical=True, k=60, depth=8, rerank=None):
    old = {item["product_id"]: item for item in baseline["candidates"]}
    explicit = {key for key, item in old.items() if IDENTIFIERS.intersection(item["sources"])}
    if use_lexical:
        channels = {"lexical": [{"product_id": item["product_id"], "score": item["score"]} for item in old.values()], **channels}
    scores, evidence = reciprocal_ranks(channels, k)
    extra = {row.id: row for row in lookup(set(scores) - old.keys())}
    parsed = designation(line.description)
    candidates = []
    for key in scores.keys() | explicit:
        item = old.get(key)
        if item is None:
            if key not in extra:
                continue
            item = rank_candidate(extra[key], line, parsed, brands)
        candidates.append({**item, "rrf": scores[key], "retrieval": evidence[key]})
    candidates.sort(key=lambda row: (row["product_id"] not in explicit, bool(row["conflicts"]), -row["rrf"], row["sku"]))
    if rerank is not None:
        eligible = [row for row in candidates if row["product_id"] not in explicit and not row["conflicts"]][:5]
        pair_scores = rerank(eligible) if eligible else []
        if len(pair_scores) != len(eligible):
            raise ValueError("Un score par paire est requis.")
        by_id = {row["product_id"]: score for row, score in zip(eligible, pair_scores, strict=True)}
        for row in eligible:
            row["rerank_score"] = by_id[row["product_id"]]
        candidates.sort(key=lambda row: (row["product_id"] not in explicit, bool(row["conflicts"]),
                                        row["product_id"] not in by_id, -by_id.get(row["product_id"], 0), -row["rrf"], row["sku"]))
    visible = candidates[:depth]
    selected = baseline.get("proposed_product_id")
    if use_lexical and selected in old and all(item["product_id"] != selected for item in visible):
        visible = [*visible[:depth - 1], {**old[selected], "rrf": scores[selected], "retrieval": evidence[selected]}]
    return {**baseline, "candidates": visible, "fallback": None}


def with_lexical_fallback(baseline, attempt):
    try:
        return attempt()
    except TimeoutError:
        return {**baseline, "fallback": "timeout"}
    except EncoderSaturated:
        return {**baseline, "fallback": "saturated"}
    except EncoderUnavailable:
        return {**baseline, "fallback": "encoder_unavailable"}
