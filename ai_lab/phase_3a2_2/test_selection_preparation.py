"""Narrow smoke checks for new preparation and runner paths, without campaign runs."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path
from uuid import uuid4

from annotation import Annotation
from compare import Variant, collect_rows
from evaluate_selection import FAMILIES, PAYLOAD, grid, recipe_components, selection_inputs, summarize_cases
from ai_service.retrieval.corpus import Approval, Document, Manifest, checksum, load_package, parse


def validate_candidates(corpus, drafts):
    manifest, documents = load_package(corpus)
    assert manifest.digest() == PAYLOAD and manifest.approval.state == "approved" and len(documents) == 83
    index = {(doc.meta.source, doc.meta.revision): doc for doc in documents}
    ids, counts = set(), {}
    for partition, families in FAMILIES.items():
        counts[partition] = Counter()
        assert not (drafts / f"H-{partition}.jsonl").read_text(encoding="utf8")
        for track in ("G", "S"):
            for line in (drafts / f"{track}-{partition}.jsonl").read_text(encoding="utf8").splitlines():
                row = Annotation.model_validate_json(line)
                assert row.id not in ids and row.family in families
                ids.add(row.id)
                assert row.origin == "template_generated" and row.reviewer is None
                for group in row.evidence_units:
                    for span in group:
                        doc = index[span.source, span.revision]
                        assert row.role in doc.meta.audience and doc.meta.family == row.family
                        assert doc.meta.lifecycle == "active" and doc.meta.valid_from <= datetime(2026, 12, 14, tzinfo=timezone.utc)
                        assert doc.meta.valid_until is None or doc.meta.valid_until > datetime(2026, 12, 14, tzinfo=timezone.utc)
                        assert "all" in doc.meta.channels or row.channel in doc.meta.channels
                        assert any(s.anchor == span.section and s.start <= span.start < span.end <= s.end for s in doc.sections)
                counts[partition][f"{track}:{row.language}"] += 1
        expected = 40 if partition == "development" else 30
        assert all(counts[partition][f"G:{lang}"] == expected for lang in ("fr", "ar", "darija-latn", "mix"))
        assert all(counts[partition][f"S:{lang}"] == 6 for lang in ("fr", "ar", "darija-latn", "mix"))
    try:
        selection_inputs(corpus, drafts)
    except ValueError as error:
        assert "annotation propriétaire non validée" in str(error)
    else:
        raise AssertionError("Un corpus approuvé ne vaut pas approbation des annotations.")
    assert len(grid("development", [], False)) == 8
    assert len(grid("validation", ["structural", "sliding"], False)) == 18
    assert len(grid("validation", ["structural", "sliding"], True)) == 4
    return {"payload": PAYLOAD, "approved": True, "documents": len(documents), "candidate_counts": counts,
            "candidate_ids": len(ids), "unreviewed_gate": "passed", "grids": [8, 18, 4]}


def live_smoke():
    publisher, engine, _, _, _ = recipe_components()
    collection = "technical-selection-smoke-" + uuid4().hex[:8]
    raw = ("## regle | Règle technique\n\nFICTIF-322-TEST retour de convenance sous 12 jours calendaires.\n\n"
           "## exception | Exception technique\n\nFICTIF-322-TEST si le paquet est ouvert le retour est exclu.\n").encode()
    doc = parse(Document(source="smoke-politique", revision="r1", family="smoke", lineage="smoke",
                         translation_group="smoke", authority="smoke", authoritative=True, language="fr", kind="returns",
                         audience=("admin",), channels=("all",), valid_from="2000-01-01T00:00:00Z", valid_until=None,
                         lifecycle="active", provenance="template_generated", original_sha256=checksum(raw),
                         canonical_sha256=checksum(raw), exceptions={"exception": "regle"}), raw)
    manifest = Manifest(collection=collection, version="r1", purpose="technical", schema_version=2,
                        documents=(doc.meta,), approval=Approval(state="draft"))
    manifest = manifest.model_copy(update={"approval": Approval(state="approved", reviewer="fixture technique automatique",
                                   reviewed_at=datetime.now(timezone.utc), payload_sha256=manifest.digest())})
    publisher.publish(manifest, (doc,))
    spans = [[{"source": doc.meta.source, "revision": doc.meta.revision, "section": section.anchor,
               "start": section.start, "end": section.end}] for section in doc.sections]
    row = Annotation(id="smoke-generated", group="smoke-generated", family="smoke", language="fr", role="admin",
                     channel="all", question="FICTIF-322-TEST retour de convenance sous 12 jours calendaires si le paquet est ouvert",
                     origin="template_generated", outcome="resolved", evidence_units=spans,
                     clause_exception_pairs=[[0, 1]])
    results = {}
    for mode in ("lexical", "dense", "hybrid"):
        observed = list(collect_rows(engine, Variant("structural", mode), manifest, [("G", row)]))
        summary = summarize_cases(observed)
        response = observed[0][2]
        assert response and not response["fallback"] and summary["budget_ok"]
        assert response["branch_counts"].keys() == ({"lexical", "dense"} if mode == "hybrid" else {mode})
        assert summary["metrics"]["G"]["recall@20"] is not None
        assert summary["metrics"]["G"]["recall@20"] > Fraction(0)
        results[mode] = {"branch_counts": response["branch_counts"], "budget_ok": True,
                         "covered_units": summary["cases"][0]["covered_units"], "summary_serializable": bool(json.dumps(summary, default=str))}
    return {"fixture": collection, "technical_only": True, "results": results, "scientific_runs": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path("/approved"))
    parser.add_argument("--drafts", type=Path, default=Path("/drafts"))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    print(json.dumps(live_smoke() if args.live else validate_candidates(args.corpus, args.drafts), ensure_ascii=False, indent=2))
