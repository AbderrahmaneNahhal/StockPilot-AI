"""Paired Phase 2C evaluation, with independently labelled component oracles."""

import argparse
from dataclasses import replace
from hashlib import file_digest, sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session

from adaptation_data import LAB, passage, read_split, save_json
from benchmark_catalog_matching import metrics, numeric_equal
from benchmark_retrieval import index_catalog, interval
from matching_fixtures import CORPUS as PREVIOUS_CORPUS, isolated_url, load_manifest, seed
from app.modules.catalog.hybrid_rank import merge_candidates
from app.modules.catalog.match_repository import PostgresCandidates, load_candidates
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.models import Product
from app.modules.catalog.vector_search import Source, Space, VectorStore

from adaptation_attributes import FieldExtraction, baseline_fields, improved_fields, normalized_designation


def view(row, answer, fields, mode, duration, raw_hits=None, oracle=None):
    expected = row["expected"]
    known = expected["product_id"]
    proposed = str(answer["proposed_product_id"]) if answer["proposed_product_id"] else None
    visible = [str(record["product_id"]) for record in answer["candidates"] if not record.get("conflicts")]
    closest = [str(record["product_id"]) for record in raw_hits] if raw_hits is not None else visible
    rank = closest.index(known) + 1 if known in closest else None
    product = next((record for record in answer["candidates"] if str(record["product_id"]) == proposed), None)
    unit = (product.get("packaging") or {}).get("unit") if product else None
    qty_ok = numeric_equal(fields.quantity, expected["quantity"])
    pack_ok = fields.packaging == expected["packaging"]
    joint = bool(known and proposed == known and qty_ok and expected["quantity"] is not None and
                 bool(expected["packaging"]) and expected["packaging"] == unit)
    if oracle == "all":
        joint = bool(known and expected["quantity"] and expected["packaging"])
    if oracle in {"ranking", "decision"}:
        joint = bool(known and proposed == known and qty_ok and pack_ok and expected["quantity"] and expected["packaging"])
    correct_attrs = sum(fields.attributes.get(key) == value for key, value in expected["attributes"].items())
    omitted = set(row["negative_near"]) - set(closest)
    hard_win = bool(rank is not None and all(index + 1 > rank for index, key in enumerate(closest) if key in row["negative_near"]))
    return {"id": row["id"], "language": row["language"], "origin": row["origin"], "cohort": row.get("cohort"), "edge": row.get("edge"),
            "mode": mode, "expected": expected, "observed": {"quantity": fields.quantity, "packaging": fields.packaging,
                "attributes": fields.attributes, "quantity_span": fields.quantity_span, "packaging_span": fields.packaging_span},
            "match": answer, "rank": rank, "ranked_ids": closest[:8], "quantity_exact": qty_ok, "package_exact": pack_ok,
            "attributes_exact": correct_attrs, "attributes_expected": len(expected["attributes"]),
            "joint_correct": joint, "complete_expected": bool(known and expected["quantity"] and expected["packaging"]),
            "proposal_exact": bool(known and proposed == known), "incorrect_proposal": bool(proposed and proposed != known),
            "hard_trial": bool(row["negative_near"]), "hard_win": hard_win if raw_hits is None or not omitted else False,
            "latency_ms": duration}


def line_for(row, fields, *, normalize=False):
    supplier = UUID(row["supplier_id"]) if row.get("supplier_id") else None
    desc = row["description"] or ""
    packaging = row.get("observed_packaging") if row["origin"] == "ocr_real" else fields.packaging
    return MatchInput(normalized_designation(desc) if normalize else desc, row.get("reference"), packaging, supplier)


def source_fields(row):
    if row["origin"] == "ocr_real":
        # Real OCR inputs already arrive in separate fields. The original
        # rasterization and extraction remain fixed for this regression.
        from app.modules.catalog.match_text import packaging_unit

        return FieldExtraction(row.get("observed_quantity"), packaging_unit(row.get("observed_packaging")), {})
    return baseline_fields(row["text"], row["description"])


def lexical_oracles(row, baseline, improved, result, lexical):
    expected = row["expected"]
    correct = UUID(expected["product_id"]) if expected["product_id"] else None
    oracle_fields = replace(baseline, quantity=expected["quantity"], packaging=expected["packaging"])
    answers = []
    fixed = match(replace(line_for(row, oracle_fields), packaging=oracle_fields.packaging), lexical)
    answers.append(view(row, fixed, oracle_fields, "oracle-fields", 0.))
    always_ranked = ({"product_id": correct, "conflicts": []},) if correct else ()
    answers.append(view(row, {**result, "candidates": list(always_ranked), "proposed_product_id": correct},
                        improved, "oracle-ranking", 0., oracle="ranking"))
    answers.append(view(row, {**result, "candidates": list(always_ranked), "proposed_product_id": correct},
                        replace(oracle_fields, attributes=expected["attributes"]), "oracle-all", 0., oracle="all"))
    return answers


def digest_checkpoint(path):
    with path.open("rb") as stream:
        return file_digest(stream, sha256).hexdigest()


def get_encoder(args, dataset_digest):
    if args.model == "lexical":
        return None, None
    from retrieval_encoders import Encoder

    if args.model != "adapted":
        encoder = Encoder(args.model, args.device)
        return encoder, Space(encoder.metadata["repo"], encoder.metadata["revision"], encoder.metadata["dimensions"], "e3-enriched-v1-fp32")
    from train_catalog_encoder import checkpoint_encoder

    encoder, metadata = checkpoint_encoder(args.checkpoint, args.device)
    if dataset_digest and metadata["dataset"] != dataset_digest:
        raise ValueError("Le checkpoint ne correspond pas au manifeste de cette campagne.")
    return encoder, Space("stockpilot/commercial-e5", digest_checkpoint(args.checkpoint), 384, "e3-enriched-v1-fp32")


def campaign(session, catalogue, rows, args, encoder, space, heads):
    seed(session, catalogue)
    products = {UUID(item["id"]): item for item in catalogue["products"]}
    for identifier, item in products.items():
        session.execute(update(Product).where(Product.id == identifier).values(description=item["description"]))
    lexical = PostgresCandidates(session)
    store = VectorStore(session)
    if heads:
        from train_catalog_heads import make_extractor, match_features

        choose_quantity = make_extractor(heads["quantity"])
    index = None
    if encoder:
        name_only = args.with_ablation and args.model == "adapted"

        def sources(identifier):
            item = products[identifier]
            full = [Source("enriched", "enriched", "text", passage(item))]
            return full + [Source("name", "name", "text", passage(item, attributes=False))] if name_only else full

        index = index_catalog(store, space, list(products), sources, lambda items: encoder.text(items, query=False), batch=8)
        index["replay"] = index_catalog(store, space, list(products), sources, lambda items: encoder.text(items, query=False), batch=8)

    def load(ids):
        return load_candidates(session, ids)

    answers = []
    for row in rows:
        start = perf_counter()
        baseline = source_fields(row)
        line = line_for(row, baseline)
        lexical_result = match(line, lexical)
        spent = (perf_counter() - start) * 1000
        improved = improved_fields(row["text"], row["description"]) if row["origin"] != "ocr_real" else baseline
        if encoder is None:
            answers.append(view(row, lexical_result, baseline, "lexical", spent))
            improved_result = match(line_for(row, improved, normalize=True), lexical)
            answers.append(view(row, improved_result, improved, "lexical-extraction-rules", (perf_counter() - start) * 1000))
            if heads and row["origin"] != "ocr_real":
                learned_fields = improved_fields(row["text"], row["description"], choose_quantity)
                answers.append(view(row, match(line_for(row, learned_fields, normalize=True), lexical), learned_fields, "lexical-extraction-supervised", (perf_counter() - start) * 1000))
            answers.extend(lexical_oracles(row, baseline, improved, lexical_result, lexical))
            continue

        start = perf_counter()
        vector = encoder.text([line.description], query=True)[0] if line.description else None
        encoded = (perf_counter() - start) * 1000
        hits = store.search(space, vector, kinds=("enriched",), supplier_id=line.supplier_id, limit=min(50, len(products))) if vector else []
        brands = lexical.brands(line.description)
        scores = {item["product_id"]: item["similarity"] for item in hits}
        answers.append(view(row, lexical_result, baseline, args.label + "-dense", (perf_counter() - start) * 1000 + spent, raw_hits=hits))
        channels = {"dense": hits[:8]}
        hybrid = merge_candidates(line, lexical_result, channels, load, brands)
        result = view(row, hybrid, baseline, args.label + "-hybrid", (perf_counter() - start) * 1000 + spent)
        result["encode_ms"] = encoded
        answers.append(result)
        if args.with_ablation:
            retrieval_ms = (perf_counter() - start) * 1000
            start_hybrid = perf_counter()
            attr_fields = replace(baseline, attributes=improved.attributes)
            attr_line = line_for(row, attr_fields, normalize=True)
            attr_match = match(attr_line, lexical)
            with_attrs = merge_candidates(attr_line, attr_match, channels, load, lexical.brands(attr_line.description))
            answers.append(view(row, with_attrs, attr_fields, args.label + "-hybrid-attributes", (perf_counter() - start_hybrid) * 1000 + retrieval_ms))
            start_hybrid = perf_counter()
            changed_line = line_for(row, improved)
            unit_fields = replace(improved, attributes=baseline.attributes)
            rules_only = merge_candidates(changed_line, match(changed_line, lexical), channels, load, brands)
            answers.append(view(row, rules_only, unit_fields, args.label + "-hybrid-quantity-unit", (perf_counter() - start_hybrid) * 1000 + retrieval_ms))
            start_hybrid = perf_counter()
            better_line = line_for(row, improved, normalize=True)
            better = merge_candidates(better_line, match(better_line, lexical), channels, load, lexical.brands(better_line.description))
            answers.append(view(row, better, improved, args.label + "-hybrid-extraction", (perf_counter() - start_hybrid) * 1000 + retrieval_ms))
            if name_only:
                start_names = perf_counter()
                names = store.search(space, vector, kinds=("name",), supplier_id=line.supplier_id, limit=min(50, len(products))) if vector else []
                answers.append(view(row, lexical_result, baseline, args.label + "-name-only",
                                    (perf_counter() - start_names) * 1000 + encoded + spent, raw_hits=names))
            if row["origin"] != "ocr_real" and heads:
                start_hybrid = perf_counter()
                learned = improved_fields(row["text"], row["description"], choose_quantity)
                better_line = line_for(row, learned, normalize=True)
                improved_answer = merge_candidates(better_line, match(better_line, lexical), channels, load, lexical.brands(better_line.description))
                answers.append(view(row, improved_answer, learned, args.label + "-hybrid-supervised-extraction", (perf_counter() - start_hybrid) * 1000 + retrieval_ms))
        if args.model == "e5" and heads:
            start_rank = perf_counter()

            def rerank(candidates):
                weight = heads["ranker"]["weights"]
                return [sum(a * b for a, b in zip(weight, match_features(row, products[item["product_id"]], scores.get(item["product_id"], 0.), baseline), strict=True))
                        for item in candidates]

            reranked = merge_candidates(line, lexical_result, channels, load, brands, rerank=rerank)
            answers.append(view(row, reranked, baseline, "e5-hybrid-reranked", (perf_counter() - start_rank) * 1000 + encoded + spent))
            wanted = row["expected"]["product_id"]
            retrieved = next((item for item in hybrid["candidates"][:5] if str(item["product_id"]) == wanted and not item["conflicts"]), None)
            answers.append(view(row, {**hybrid, "proposed_product_id": retrieved["product_id"] if retrieved else None},
                                baseline, "oracle-decision-with-top5", 0., oracle="decision"))
            if args.with_ablation and row["origin"] != "ocr_real":
                gold = row["expected"]["attributes"]

                def gold_rerank(candidates):
                    scores = []
                    for item in candidates:
                        actual = products[item["product_id"]]["attributes"]
                        scores.append(sum(1 if actual[key] == value else -1 for key, value in gold.items() if key in actual))
                    return scores

                attributed = merge_candidates(line, lexical_result, channels, load, brands, rerank=gold_rerank)
                answers.append(view(row, attributed, replace(baseline, attributes=gold), "oracle-attributes-with-top5", 0.))
    return answers, index


def summary(rows):
    results = []
    for mode in sorted({row["mode"] for row in rows}):
        items = [row for row in rows if row["mode"] == mode]
        groups = {("all", "all"): items}
        for row in items:
            for key in ("origin", "language", "cohort", "edge"):
                if row.get(key):
                    groups.setdefault((key, row[key]), []).append(row)
        for (stratum, name), group in groups.items():
            basic = metrics(group)
            n = len(group)
            eligible = [row for row in group if row["complete_expected"]]
            hard = [row for row in group if row["hard_trial"]]
            attrs = sum(row["attributes_expected"] for row in group)
            unknown = [row for row in group if row["expected"]["state"] == "UNKNOWN"]
            results.append({"mode": mode, "stratum": stratum, "value": name, **basic,
                            "wilson_top1": interval(basic["top1"], basic["identified_expected"]),
                            "qty_accuracy": sum(row["quantity_exact"] for row in group) / n,
                            "pack_accuracy": sum(row["package_exact"] for row in group) / n,
                            "attribute_accuracy": sum(row["attributes_exact"] for row in group) / attrs if attrs else None,
                            "attributes_expected": attrs, "complete_expected": len(eligible),
                            "joint_when_complete": sum(row["joint_correct"] for row in eligible) / len(eligible) if eligible else None,
                            "proposed_product_accuracy": sum(row["proposal_exact"] for row in group) / basic["identified_expected"] if basic["identified_expected"] else None,
                            "unknown_false_proposals": sum(row["incorrect_proposal"] for row in unknown),
                            "hard_trials": len(hard), "hard_accuracy": sum(row["hard_win"] for row in hard) / len(hard) if hard else None,
                            "encode_median_ms": median(row["encode_ms"] for row in group) if all("encode_ms" in row for row in group) else None})
    return results


def historic_rows():
    _, catalogue, _ = load_manifest(PREVIOUS_CORPUS)
    previous = json.loads((LAB.parent / "docs/phase_2a_3_results/matching.json").read_bytes())
    products = catalogue["products"]
    for item in products:
        item["attributes"] = {}
        item["description"] = item["name"]
    rows = []
    for row in previous["rows"]:
        if row["origin"] != "ocr" or row["mode"] != "full":
            continue
        incoming = row["input"]
        rows.append({"id": f"{row['id']}:{row['line']}", "description": incoming.get("description") or "", "text": "",
                     "reference": incoming.get("reference"), "supplier_id": row["supplier_id"], "language": row["language"],
                     "origin": "ocr_real", "expected": {**row["expected"], "attributes": {}}, "negative_near": [],
                     "observed_quantity": incoming.get("quantity"), "observed_packaging": incoming.get("packaging")})
    return catalogue, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("lexical", "e5", "bge", "adapted"), required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--heads", type=Path)
    parser.add_argument("--with-ablation", action="store_true")
    parser.add_argument("--ocr-regression", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.model == "adapted") != bool(args.checkpoint):
        parser.error("Le checkpoint est requis pour le modèle adapté uniquement.")
    catalogue, rows, digest = read_split("test") if not args.ocr_regression else (*historic_rows(), None)
    heads = json.loads(args.heads.read_bytes()) if args.heads else None
    if heads and digest and digest != heads["dataset"]:
        raise ValueError("Les têtes ne correspondent pas au même manifeste.")
    encoder, space = get_encoder(args, digest)
    db = create_engine(isolated_url("stockpilot_documents_regression_test"), hide_parameters=True)
    with Session(db) as session:
        answers, index = campaign(session, catalogue, rows, args, encoder, space, heads)
    save_json(args.output, {"dataset": digest, "space": space.key if space else None, "model": args.label,
              "resources": encoder.resources() if encoder else {}, "index": index, "summary": summary(answers), "rows": answers})
    print(args.label, len(answers), args.output.name, flush=True)
