"""Operator entry point for the approved 3A.2.2 selection campaign only."""

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
from itertools import islice
import json
from math import ceil
from pathlib import Path
import sys

from annotation import checked_rows
from compare import Variant, collect, development, hits, measure, select, validation
from ai_service.retrieval.corpus import load_package


PAYLOAD = "153e1adf579d9c8abf463e0c390e3a5070617441be25fd47401abc6fa75ead78"
FAMILIES = {"development": {"crayons", "chemises", "cahiers"},
            "validation": {"classeurs", "stylos", "agrafes"}}
TARGETS = {"development": {"H": 80, "G": 160}, "validation": {"H": 60, "G": 120}}
WARMUP = 10


def selection_inputs(corpus, annotations):
    manifest, docs = load_package(corpus)
    if manifest.digest() != PAYLOAD or manifest.approval.state != "approved":
        raise ValueError("Approbation propriétaire du Draft-2 exact requise.")
    reference = datetime(2026, 12, 14, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    def active(meta, instant):
        return meta.lifecycle == "active" and meta.valid_from <= instant and (meta.valid_until is None or instant < meta.valid_until)
    if any(active(doc.meta, reference) != active(doc.meta, now) for doc in docs):
        raise ValueError("L'éligibilité temporelle a changé depuis le référentiel.")
    metadata = {(doc.meta.source, doc.meta.revision): doc.meta for doc in docs}
    hashes, counts, ids, groups = {}, {}, set(), {}
    for partition, families in FAMILIES.items():
        for track in ("H", "G", "S"):
            name = f"{track}-{partition}.jsonl"
            path = annotations / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Fichier de sélection absent ou non autorisé : {name}")
            hashes[name] = sha256(path.read_bytes()).hexdigest()
        counts[partition] = Counter()
        for track, row in checked_rows(annotations, partition, manifest, docs):
            if row.family not in families or row.id in ids:
                raise ValueError(f"Partition ou identité incohérente : {row.id}")
            if groups.setdefault(row.group, partition) != partition:
                raise ValueError(f"Groupe partagé entre partitions : {row.group}")
            if track == "G" and row.origin == "human_authored":
                raise ValueError(f"Provenance G incohérente : {row.id}")
            for group in row.evidence_units:
                for span in group:
                    meta = metadata[span.source, span.revision]
                    if row.role == "client" or not active(meta, reference) or not ({row.channel, "all"} & set(meta.channels)):
                        raise ValueError(f"Preuve inaccessible pour {row.id}.")
            ids.add(row.id)
            counts[partition][track] += 1
        target = TARGETS[partition]
        if not 0 < counts[partition]["H"] <= target["H"] or counts[partition]["G"] != target["G"]:
            raise ValueError(f"Effectifs H/G à vérifier : {partition}")
    if sum(count["S"] for count in counts.values()) != 48:
        raise ValueError("Les 48 scénarios S de sélection doivent être recensés.")
    return manifest, docs, hashes, counts


def grid(partition, strategies, witnesses):
    if partition == "development":
        if strategies or witnesses:
            raise ValueError("La grille développement est fixe.")
        return development()
    hybrids = validation(strategies)
    if witnesses:
        return tuple(v for v in development() if v.strategy in strategies)
    return hybrids


def recipe_components():
    """Used only by commands inside the isolated qualify container."""
    sys.path.insert(0, "/recipe")
    from recipe import AI_DATABASE, AI_ROLE, CREDS, connect_as
    from ai_service.retrieval.encoder import E5, IDENTITY
    from ai_service.retrieval.ledger import Revocations
    from ai_service.retrieval.service import Retrieval
    from ai_service.retrieval.store import Publisher, Store
    from packages.interservice.delegation import fingerprint

    client = E5("http://encoder:9079", timeout=4)
    connections = lambda: connect_as(AI_DATABASE, "stockpilot_ai_indexer", "indexer")
    store = Store(host="postgres", dbname=AI_DATABASE, user=AI_ROLE,
                  password=(CREDS / "ai_db").read_text().strip(),
                  options="-c statement_timeout=650 -c search_path=pg_catalog", connect_timeout=2)
    ledger = Revocations(Path("/ledger"), "stockpilot-phase3a22-technical")
    return Publisher(connections, client), Retrieval(store, client, ledger, technical_only=False), connections, IDENTITY, fingerprint


def run_variant(args, variant, manifest, docs, hashes):
    _, engine, connections, identity, fingerprint = recipe_components()
    digest = fingerprint({"manifest": manifest.model_dump(mode="json"), "encoder": identity, "projection": "3a22-v1"})
    with connections() as db:
        active = db.execute("SELECT e.digest FROM ai_retrieval.active a JOIN ai_retrieval.editions e USING (collection, version) WHERE a.collection=%s AND a.version=%s", (manifest.collection, manifest.version)).fetchone()
    if active != (digest,):
        raise ValueError("Édition approuvée non active dans la recette.")
    def cases():
        return collect(engine, variant, args.partition, args.annotations, manifest, docs)
    # Same fixed prefix, excluded from all reported statistics.
    for _ in islice(cases(), WARMUP):
        pass
    observed = list(cases())
    if hashes != selection_inputs(args.corpus, args.annotations)[2]:
        raise ValueError("Annotations modifiées pendant la mesure.")
    result = {"payload": PAYLOAD, "annotations": hashes, "partition": args.partition,
              "variant": asdict(variant), "warmup": WARMUP, **summarize_cases(observed)}
    # Preserve exact fractions for subsequent comparison and report generation.
    with args.output.open("x", encoding="utf8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2, default=str)


def summarize_cases(observed):
    """Summarize actual retrieval results, also exercised on a technical fixture."""
    metrics = {track: measure((row, response) for source, row, response, _ in observed if source == track)
               for track in ("H", "G", "S")}
    metrics["H+G"] = measure((row, response) for track, row, response, _ in observed if track in {"H", "G"})
    latencies = sorted(ms for _, row, _, ms in observed if row.role != "client")
    budget_ok = all(not response or (len(response["passages"]) <= 6 and response["tokens"] <= 1400
                    and all(n <= 20 for n in response["branch_counts"].values())) for _, _, response, _ in observed)
    return {"metrics": metrics,
              "p95_ms": latencies[ceil(.95 * len(latencies)) - 1] if latencies else None, "budget_ok": budget_ok,
              "cases": [{"track": track, "id": row.id, "group": row.group, "language": row.language,
                         "latency_ms": ms, "response": response,
                         "covered_units": sorted(hits(row, response["passages"]) if response and not response["fallback"] else [])}
                        for track, row, response, ms in observed]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path("/approved"))
    parser.add_argument("--annotations", type=Path, default=Path("/annotations"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("publish")
    for name in ("plan", "run", "select"):
        command = commands.add_parser(name)
        command.add_argument("partition", choices=tuple(FAMILIES))
        command.add_argument("--strategies", nargs="+", default=[])
        command.add_argument("--witnesses", action="store_true")
        if name == "run":
            command.add_argument("--index", type=int, required=True)
            command.add_argument("--output", type=Path, required=True)
        elif name == "select":
            command.add_argument("--reviewed", type=Path, required=True)
    args = parser.parse_args()
    if args.command in {"plan", "run", "select"}:
        variants = grid(args.partition, args.strategies, args.witnesses)
    if args.command == "plan":
        print(json.dumps([{"index": i, **asdict(v)} for i, v in enumerate(variants)], indent=2))
        return
    manifest, docs, hashes, counts = selection_inputs(args.corpus, args.annotations)
    if args.command == "check":
        print(json.dumps({"payload": manifest.digest(), "hashes": hashes, "counts": counts}, indent=2))
    elif args.command == "publish":
        publisher, _, _, _, _ = recipe_components()
        print(json.dumps({"published": publisher.publish(manifest, docs, technical_only=False)}))
    elif args.command == "run":
        if not 0 <= args.index < len(variants) or args.output.exists():
            raise ValueError("Indice invalide ou résultat déjà existant.")
        run_variant(args, variants[args.index], manifest, docs, hashes)
    else:
        if args.witnesses:
            raise ValueError("Les témoins ne participent pas à la sélection hybride.")
        reviewed = json.loads(args.reviewed.read_text(encoding="utf8"))
        if len(reviewed) != len(variants):
            raise ValueError("Grille incomplète.")
        observations = []
        for entry, variant in zip(reviewed, variants):
            raw = (args.reviewed.parent / entry["result"]).read_bytes()
            if sha256(raw).hexdigest() != entry["sha256"]:
                raise ValueError("Empreinte de résultat non concordante.")
            result = json.loads(raw)
            if (result["variant"] != asdict(variant) or result["payload"] != PAYLOAD
                    or result["annotations"] != hashes or result["partition"] != args.partition
                    or type(entry["critical"]) is not bool or type(entry["budget_ok"]) is not bool
                    or not entry["reviewer"] or not entry["evidence"] or entry["peak_ram"] <= 0):
                raise ValueError("Résultat, télémétrie ou revue A/S incomplets.")
            metrics = result["metrics"]["H+G"]
            observations.append({"variant": Variant(**result["variant"]), "critical": entry["critical"],
                                 "budget_ok": result["budget_ok"] and entry["budget_ok"],
                                 "p95_ms": result["p95_ms"], "peak_ram": entry["peak_ram"],
                                 **{key: Fraction(metrics[key]) if metrics[key] is not None else None
                                    for key in ("completeness", "coretrieval", "noise")}})
        chosen = select(observations, args.partition)
        print(json.dumps(asdict(chosen) if isinstance(chosen, Variant) else chosen))


if __name__ == "__main__":
    main()
