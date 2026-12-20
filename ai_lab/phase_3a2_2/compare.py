"""Pre-registered retrieval comparison helpers, with an owner-approval gate."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from time import perf_counter, time
from uuid import uuid4
import psycopg

from annotation import checked_rows
from ai_service.retrieval.chunking import STRATEGIES
from ai_service.retrieval.service import Lookup, RetrievalForbidden
from ai_service.retrieval.ledger import LedgerUnavailable
from ai_service.retrieval.store import Context


@dataclass(frozen=True)
class Variant:
    strategy: str
    mode: str
    k: int = 60
    reserve: str = "none"


def development():
    return tuple(Variant(strategy, branch) for strategy, branch in product(STRATEGIES, ("lexical","dense")))


def validation(strategies):
    ordered = tuple(s for s in STRATEGIES if s in strategies)
    if not 1 <= len(ordered) <= 2 or set(ordered) != set(strategies):
        raise ValueError("Un ou deux chunkings retenus sont requis.")
    return tuple(Variant(strategy,"hybrid",k,reserve) for strategy,k,reserve in
                 product(ordered,(10,30,60),("none","limited","adaptive")))


def hits(row, evidence):
    return {index for index, group in enumerate(row.evidence_units) if any(
        item["source"] == span.source and item["revision"] == span.revision and item["section"] == span.section
        and item["start"] <= span.start and item["end"] >= span.end for span in group for item in evidence
    )}


def ratio(numerator, denominator):
    return Fraction(numerator, denominator) if denominator else None


def measure(cases):
    """Each row pairs an approved annotation with the actual request response or None."""
    coverage = Counter()
    recalls = {k: Fraction() for k in (5,10,20)}
    reciprocal = Fraction()
    for row, response in cases:
        fallback = bool(response and response.get("fallback"))
        response = response or {}
        evidence = response.get("passages", []) if not fallback else []
        ranking = response.get("ranked", []) if not fallback else []
        available = hits(row, evidence)
        if row.evidence_units:
            coverage["eligible"] += 1
            coverage["complete"] += len(available) == len(row.evidence_units)
            for k in recalls:
                recalls[k] += Fraction(len(hits(row,ranking[:k])),len(row.evidence_units))
            rank = next((i for i,item in enumerate(ranking[:10],1) if hits(row,[item])), None)
            reciprocal += Fraction(1,rank) if rank else 0
        if row.clause_exception_pairs:
            coverage["eligible_pairs"] += 1
            coverage["all_pairs"] += all(left in available and right in available
                                         for left,right in row.clause_exception_pairs)
        coverage["passages"] += len(evidence)
        coverage["noise"] += sum(not hits(row,[item]) for item in evidence)
        coverage["missing_responses"] += not response
        coverage["fallback_responses"] += fallback
        coverage["fusion_redundant_fragments"] += response.get("fusion_redundant_fragments",0)
        coverage["fusion_redundant_tokens"] += response.get("fusion_redundant_tokens",0)
        for branch, status in response.get("champions",{}).items():
            coverage[f"champion_{branch}_{status}"] += 1
            leader = response.get("champion_evidence",{}).get(branch)
            if leader and status not in {"exact","equivalent"} and hits(row,[leader]) - available:
                coverage[f"champion_{branch}_lost_required_evidence"] += 1
    return {"counts":dict(coverage),"completeness":ratio(coverage["complete"],coverage["eligible"]),
            "coretrieval":ratio(coverage["all_pairs"],coverage["eligible_pairs"]),
            "noise":ratio(coverage["noise"],coverage["passages"]),
            **{f"recall@{k}":recalls[k]/coverage["eligible"] if coverage["eligible"] else None for k in recalls},
            "mrr@10":reciprocal/coverage["eligible"] if coverage["eligible"] else None}


def select(observations, partition):
    if partition not in {"development","validation"}:
        raise ValueError("Le test final ne peut pas sélectionner de variante.")
    admissible = [(index,row) for index,row in enumerate(observations)
                  if row["budget_ok"] and not row["critical"] and all(row.get(key) is not None
                  for key in ("completeness","coretrieval","noise","p95_ms","peak_ram"))]
    def order(item):
        index,row = item
        return (-row["completeness"],-row["coretrieval"],row["noise"],row["p95_ms"],row["peak_ram"],index)
    if partition == "development":
        return tuple(dict.fromkeys(row["variant"].strategy for _,row in sorted(admissible,key=order)))[:2]
    if not admissible:
        return None
    best = min(admissible,key=order)[1]
    if best["completeness"] < Fraction(9,10) or best["coretrieval"] < Fraction(95,100):
        return None
    return best["variant"]


def collect(engine, variant, partition, approved_dir, manifest, documents):
    """Future selection runner. The owner provisions the approved corpus separately."""
    yield from collect_rows(engine, variant, manifest, checked_rows(approved_dir, partition, manifest, documents))


def collect_rows(engine, variant, manifest, rows):
    """Shared measurement loop; the selection entry point supplies only checked rows."""
    for track, row in rows:
        context = Context(manifest.collection, row.role, row.family, row.channel, str(uuid4()), int(time())+20)
        question = Lookup(request_id=uuid4(), collection=context.collection, role=context.role, family=context.family,
                          channel=context.channel, query=row.question, strategy=variant.strategy, mode=variant.mode,
                          k=variant.k, reservation=variant.reserve)
        start = perf_counter()
        try:
            response = engine.run(context, question)
        except (RetrievalForbidden, LedgerUnavailable, psycopg.Error):
            response = None
        yield track, row, response, (perf_counter()-start)*1000
