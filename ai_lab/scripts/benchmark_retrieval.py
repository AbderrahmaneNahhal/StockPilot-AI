"""Evaluate locked encoders against the lexical baseline using isolated PostgreSQL."""

import argparse
from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from sqlalchemy import create_engine, text, update
from sqlalchemy.orm import Session

from benchmark_catalog_matching import metrics, numeric_equal
from matching_fixtures import CORPUS as BASELINE_CORPUS, isolated_url, load_manifest, seed
from app.modules.catalog.hybrid_rank import merge_candidates
from app.modules.catalog.match_repository import PostgresCandidates, load_candidates
from app.modules.catalog.match_text import designation
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.models import Product
from app.modules.catalog.order_text import parse_message
from app.modules.catalog.vector_search import Space, VectorStore
from app.modules.catalog.vector_sources import image_sources, text_sources

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parent
CORPUS = LAB / "datasets/synthetic/catalog-retrieval-v1"
PROTOCOL_PATH = LAB / "configs/phase_2b/protocol.json"
PROTOCOL = json.loads(PROTOCOL_PATH.read_bytes())
STRATEGIES = {"name": ("name",), "enriched": ("enriched",), "aliases": ("enriched", "alias"), "combined": ("combined",)}


def read_corpus(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if manifest["id"] != "stockpilot-catalog-retrieval-v1" or manifest["origin"] != "synthetic":
        raise ValueError("Corpus synthétique E2 requis.")
    records = {}
    for name in ("catalogue.json", "queries.json", "visual.json"):
        content = (folder / name).read_bytes()
        if sha256(content).hexdigest() != manifest["assets"][name]:
            raise ValueError(f"Empreinte invalide pour {name}.")
        records[name] = json.loads(content)
    images = records["visual.json"]
    for image in images:
        path = (folder / image["path"]).resolve()
        if not path.is_relative_to(folder.resolve()) or sha256(path.read_bytes()).hexdigest() != image["sha256"]:
            raise ValueError("Image synthétique invalide.")
    refs = {image["sha256"] for image in images if image["role"] == "reference"}
    if any(image["sha256"] in refs for image in images if image["role"] == "query"):
        raise ValueError("Une image de référence figure dans les requêtes.")
    catalogue, queries = records["catalogue.json"], records["queries.json"]
    split_keys = defaultdict(set)
    for row in queries:
        split_keys[designation(row["description"]).normalized].add(row["split"])
    aliases = {designation(row["original"]).normalized for row in catalogue["aliases"]}
    if any(len(splits) > 1 or ("test" in splits and key in aliases) for key, splits in split_keys.items()):
        raise ValueError("Une formulation est partagée entre splits ou entre test et alias indexés.")
    return catalogue, queries, images


def index_catalog(store, space, products, source_reader, encode, batch=8):
    start = perf_counter()
    plans = {product: source_reader(product) for product in products}
    todo = []
    for product, sources in plans.items():
        existing = store.state(product, space)
        todo.extend((product, source) for source in sources if existing.get(source.key, (None,))[0] != source.fingerprint)
    encoded = defaultdict(dict)
    started_encoding = perf_counter()
    for index in range(0, len(todo), batch):
        group = todo[index:index + batch]
        vectors = encode([source.content for _, source in group])
        for (product, source), vector in zip(group, vectors, strict=True):
            encoded[product][source.key] = vector
    elapsed_encoding = perf_counter() - started_encoding
    for product, planned in plans.items():
        if not store.publish(product, space, planned, encoded[product], lambda: source_reader(product)):
            raise ValueError("Catalogue modifié pendant la génération. Relancer le lot.")
    return {"products": len(products), "sources": sum(map(len, plans.values())), "encoded": len(todo),
            "encode_ms": elapsed_encoding * 1000, "duration_ms": (perf_counter() - start) * 1000, "batch": batch}


def match_input(row):
    description = row["description"] or ""
    qty, pack = row["quantity"], row["packaging"]
    if row["origin"] == "message":
        lines = parse_message(description)
        if len(lines) != 1:
            raise ValueError("La campagne E2 attend un seul article par message.")
        draft = lines[0]
        description, qty, pack = draft.description, str(draft.quantity) if draft.quantity else None, draft.packaging
    supplier = UUID(row["supplier_id"]) if row.get("supplier_id") else None
    return MatchInput(description, row.get("reference"), pack, supplier), qty


def measure(row, result, mode, duration_ms, qty=None, *, encoding_ms=0, search_ms=0):
    expected = row["expected"]
    known = expected["product_id"]
    candidates = [str(item["product_id"]) for item in result["candidates"] if not item.get("conflicts")]
    rank = candidates.index(known) + 1 if known in candidates else None
    proposed = str(result["proposed_product_id"]) if result["proposed_product_id"] else None
    match_candidate = next((item for item in result["candidates"] if str(item["product_id"]) == proposed), None)
    pack = match_candidate.get("packaging") if match_candidate else None
    return {**row, "mode": mode, "match": result, "rank": rank, "latency_ms": duration_ms,
            "encoding_ms": encoding_ms, "search_ms": search_ms,
            "incorrect_proposal": bool(proposed and proposed != known),
            "joint_correct": bool(known and proposed == known and numeric_equal(expected["quantity"], qty) and
                                  ((pack or {}).get("unit") == expected["packaging"]))}


def text_campaign(session, catalogue, queries, encoder, name, tag):
    seed(session, catalogue)
    for item in catalogue["products"]:
        if item.get("description"):
            session.execute(update(Product).where(Product.id == UUID(item["id"])).values(description=item["description"]))
    lexical = PostgresCandidates(session)
    store = VectorStore(session)
    index, resources = {}, {}
    space = None
    if encoder:
        config = encoder.metadata
        space = Space(config["repo"], config["revision"], config["dimensions"], "text-rgb-v1-fp32")
        product_ids = [UUID(item["id"]) for item in catalogue["products"]]
        source_reader = lambda product: text_sources(session, product)
        encode = lambda texts: encoder.text(texts, query=False)
        index = index_catalog(store, space, product_ids, source_reader, encode)
        index["replay"] = index_catalog(store, space, product_ids, source_reader, encode)
        index["vector_bytes"] = session.scalar(text("SELECT sum(pg_column_size(embedding)) FROM product_embeddings WHERE space_key=:space"), {"space": space.key})
        index["space"] = asdict(space)
    output = []
    for source in queries:
        row = {**source, "corpus": tag}
        line, quantity = match_input(row)
        began = perf_counter()
        baseline = match(line, lexical)
        lexical_ms = (perf_counter() - began) * 1000
        if encoder is None:
            output.append(measure(row, baseline, "lexical", lexical_ms, quantity))
            continue
        began = perf_counter()
        values = encoder.text([line.description], query=True)[0] if line.description else None
        encoded = (perf_counter() - began) * 1000
        brands = lexical.brands(line.description)

        def hydrate(ids):
            return load_candidates(session, ids)

        for variant, kinds in STRATEGIES.items():
            began = perf_counter()
            matches = store.search(space, values, kinds=kinds, supplier_id=line.supplier_id) if values else []
            queried = (perf_counter() - began) * 1000
            tracks = {"dense": matches}
            candidate_modes = (False, True) if variant == "aliases" else (False,)
            for hybrid in candidate_modes:
                began = perf_counter()
                result = merge_candidates(line, baseline, tracks, hydrate, brands, use_lexical=hybrid, k=PROTOCOL["rrf_k"])
                elapsed = (perf_counter() - began) * 1000
                elapsed += encoded + queried + lexical_ms
                output.append(measure(row, result, f"{name}-{'hybrid' if hybrid else variant}", elapsed, quantity,
                                      encoding_ms=encoded, search_ms=queried))
    if encoder:
        first = product_ids[0]
        session.execute(update(Product).where(Product.id == first).values(description=Product.description + " Contrôle de synchronisation fictif."))
        index["incremental"] = index_catalog(store, space, [first], source_reader, encode)
        resources = encoder.resources()
    return output, {"corpus": tag, "index": index, "resources": resources}


def visual_campaign(session, catalogue, queries, images, encoder, folder, split):
    seed(session, catalogue)
    product_ids = [UUID(item["id"]) for item in catalogue["products"]]
    references = {UUID(image["product_id"]): (folder / image["path"]).read_bytes() for image in images if image["role"] == "reference"}
    store, lexical = VectorStore(session), PostgresCandidates(session)
    metadata = encoder.metadata
    space = Space(metadata["repo"], metadata["revision"], metadata["dimensions"], "text-rgb-v1-fp32")
    image_index = index_catalog(store, space, product_ids, lambda key: image_sources(session, key, references.get), encoder.images)
    # Keep both modalities in the same snapshot when publishing the second source.
    captions = {UUID(item["id"]): item["name"] + ". " + item["description"] for item in catalogue["products"]}
    from app.modules.catalog.vector_search import Source

    def visual_sources(key):
        return image_sources(session, key, references.get) + [Source("name", "name", "text", captions[key])]

    text_index = index_catalog(store, space, product_ids, visual_sources, lambda values: encoder.text(values, query=False))
    query_for = {row["expected"]["product_id"]: row for row in reversed(queries) if row["split"] == split and row["origin"] == "annotation"}
    output = []
    blank = {"state": "UNKNOWN", "candidates": [], "proposed_product_id": None, "alerts": []}

    def hydrate(ids):
        return load_candidates(session, ids)

    for item in images:
        if item["split"] != split:
            continue
        expected = {"state": "IDENTIFIED", "product_id": item["product_id"], "quantity": None, "packaging": None}
        row = {"id": item["path"], "split": split, "language": "und", "origin": "synthetic_image", "expected": expected,
               "corpus": "challenge", "variant": item["variant"]}
        now = perf_counter()
        vector = encoder.images([folder / item["path"]])[0]
        encoded = (perf_counter() - now) * 1000
        image_hits = []
        for kind in ("image", "name"):
            now = perf_counter()
            hits = store.search(space, vector, kinds=(kind,))
            queried = (perf_counter() - now) * 1000
            if kind == "image":
                image_hits = hits
            result = merge_candidates(MatchInput(), blank, {"vision": hits}, hydrate, set(), use_lexical=False)
            output.append(measure(row, result, "image-to-image" if kind == "image" else "image-to-text", encoded + queried,
                                  encoding_ms=encoded, search_ms=queried))
        if item["product_id"] in query_for:
            query = query_for[item["product_id"]]
            line, qty = match_input(query)
            now = perf_counter()
            baseline = match(line, lexical)
            result = merge_candidates(line, baseline, {"vision": image_hits}, hydrate, lexical.brands(line.description))
            related = {**row, "description": query["description"], "language": query["language"], "expected": query["expected"]}
            output.append(measure(related, result, "lexical-image-fusion", (perf_counter() - now) * 1000 + encoded, qty,
                                  encoding_ms=encoded))
            began = perf_counter()
            text_vector = encoder.text([line.description], query=True)[0]
            encode_text_ms = (perf_counter() - began) * 1000
            began = perf_counter()
            text_hits = store.search(space, text_vector, kinds=("image",))
            search_text_ms = (perf_counter() - began) * 1000
            combined = merge_candidates(line, baseline, {"vision": image_hits, "text_image": text_hits}, hydrate,
                                        lexical.brands(line.description))
            output.append(measure(related, combined, "text-image-rrf", (perf_counter() - now) * 1000 + encoded, qty,
                                  encoding_ms=encoded + encode_text_ms, search_ms=search_text_ms))
    for row in queries:
        if row["split"] != split or row["origin"] != "annotation" or row["expected"]["product_id"] not in {str(key) for key in references}:
            continue
        now = perf_counter()
        vector = encoder.text([row["description"]], query=True)[0]
        encoded = (perf_counter() - now) * 1000
        now = perf_counter()
        hits = store.search(space, vector, kinds=("image",))
        queried = (perf_counter() - now) * 1000
        response = merge_candidates(MatchInput(), blank, {"vision": hits}, hydrate, set(), use_lexical=False)
        output.append(measure({**row, "corpus": "challenge"}, response, "text-to-image", encoded + queried,
                              encoding_ms=encoded, search_ms=queried))
    return output, {"index": image_index, "captions": text_index, "space": asdict(space), "resources": encoder.resources()}


def regression():
    _, catalogue, _ = load_manifest(BASELINE_CORPUS)
    source = json.loads((ROOT / "docs/phase_2a_3_results/matching.json").read_bytes())
    queries = []
    for row in source["rows"]:
        if row["mode"] != "full" or row["origin"] not in {"gold", "ocr", "message"}:
            continue
        desc = row["input"].get("description")
        queries.append({"id": f"{row['id']}:{row['line']}", "origin": "ocr_real" if row["origin"] == "ocr" else "regression_" + row["origin"],
                        "language": row["language"], "split": "test", "supplier_id": row["supplier_id"],
                        "generalization": None, "expected": row["expected"], "description": desc,
                        "reference": row["input"].get("reference"), "quantity": row["input"].get("quantity"), "packaging": row["input"].get("packaging")})
    return catalogue, queries


def interval(rate, n):
    if not n:
        return None
    z = 1.96
    denom = 1 + z * z / n
    middle = rate + z * z / (2 * n)
    radius = z * sqrt(rate * (1 - rate) / n + z * z / (4 * n * n))
    return [max(0, (middle - radius) / denom), min(1, (middle + radius) / denom)]


def summarize(rows):
    output = []
    for key in sorted({(row["corpus"], row["split"], row["mode"]) for row in rows}):
        selected = [row for row in rows if (row["corpus"], row["split"], row["mode"]) == key]
        strata = {("all", "all"): selected}
        for field in ("language", "origin", "generalization"):
            for row in selected:
                if row.get(field):
                    strata.setdefault((field, row[field]), []).append(row)
        for (field, value), group in strata.items():
            result = metrics(group)
            output.append({"corpus": key[0], "split": key[1], "mode": key[2], "stratum": field, "value": value, **result,
                           "top1_wilson95": interval(result["top1"], result["identified_expected"]),
                           "encode_median_ms": median(row["encoding_ms"] for row in group), "search_median_ms": median(row["search_ms"] for row in group)})
    return output


def write(output, result):
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, default=str, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("lexical", "e5", "bge", "siglip"))
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--split", choices=("train", "test"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--with-regression", action="store_true")
    args = parser.parse_args()
    catalogue, queries, images = read_corpus(CORPUS)
    encoder = None
    if args.model != "lexical":
        from retrieval_encoders import Encoder

        encoder = Encoder(args.model, args.device)
    db = create_engine(isolated_url("stockpilot_documents_regression_test"), hide_parameters=True)
    with Session(db) as session:
        if args.model == "siglip":
            rows, run = visual_campaign(session, catalogue, queries, images, encoder, CORPUS, args.split)
        else:
            rows, run = text_campaign(session, catalogue, [row for row in queries if row["split"] == args.split], encoder, args.model, "challenge")
    runs = [run]
    if args.with_regression and args.model != "siglip":
        with Session(db) as session:
            previous_catalogue, previous_queries = regression()
            extra, details = text_campaign(session, previous_catalogue, previous_queries, encoder, args.model, "regression")
            rows.extend(extra)
            runs.append(details)
    result = {"model": args.model, "protocol_sha256": sha256(PROTOCOL_PATH.read_bytes()).hexdigest(),
              "manifest_sha256": sha256((CORPUS / "manifest.json").read_bytes()).hexdigest(), "runs": runs, "summary": summarize(rows), "rows": rows}
    write(args.output, result)
    print(args.model, args.split, len(rows), args.output.name, flush=True)


if __name__ == "__main__":
    main()
