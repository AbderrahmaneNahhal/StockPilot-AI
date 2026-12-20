"""Owner-side preparation only. Never call from the selection or recipe runner."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from prepare_selection import (FINAL_FAMILIES, PAYLOAD, SEED, Oracle, blank_h, digest,
                               generate_g, json_write, jsonl_write, review_sheet)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved", required=True, type=Path)
    parser.add_argument("--owner-directory", required=True, type=Path)
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[2]
    output = args.owner_directory.resolve()
    if output == workspace or output.is_relative_to(workspace):
        raise ValueError("Le dossier final doit être détenu par le propriétaire hors workspace.")
    manifest = json.loads((args.approved / "manifest.json").read_bytes())
    if digest(manifest) != PAYLOAD or manifest["approval"]["state"] != "approved":
        raise ValueError("Approbation du corpus exact requise.")
    for document in manifest["documents"]:
        if document["family"] in FINAL_FAMILIES:
            raw = (args.approved / f"{document['source']}@{document['revision']}.md").read_bytes()
            if sha256(raw).hexdigest() != document["original_sha256"]:
                raise ValueError("Source finale altérée.")
    oracle = Oracle(args.approved, manifest, FINAL_FAMILIES)
    rows, records = generate_g(oracle, FINAL_FAMILIES, "sealed-test-owner")
    if len(rows) != 200 or any(row["reviewer"] is not None for row in rows):
        raise ValueError("Effectif ou provenance incorrects.")
    output.mkdir(parents=True, exist_ok=False)
    jsonl_write(output / "G-owner-candidates.jsonl", rows)
    jsonl_write(output / "G-owner-oracles.jsonl", records)
    review_sheet(output / "G-owner-relecture.csv", rows, records)
    blank_h(output / "H-owner-fiches-vierges.csv", FINAL_FAMILIES, 100, "sealed-test-owner")
    json_write(output / "owner-preparation.json", {"state": "unreviewed_owner_only", "seed": SEED,
               "payload_sha256": PAYLOAD, "G_candidates": 200, "H_blank_slots": 100,
               "hashes": {path.name: sha256(path.read_bytes()).hexdigest() for path in sorted(output.iterdir())}})
    print("Dossier propriétaire préparé : 200 candidats G, 100 fiches H vierges.")


if __name__ == "__main__":
    main()
