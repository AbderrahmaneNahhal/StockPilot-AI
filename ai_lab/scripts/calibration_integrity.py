"""Check split provenance and seal synthetic fixture manifests before Phase 2D."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

SPLITS = {"development", "calibration", "confirmation"}


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def validate(rows):
    count = dict.fromkeys(sorted(SPLITS), 0)
    assignments = {"group": {}, "origin": {}, "text": {}, "original_sha256": {}}
    seen = set()
    inverted = defaultdict(set)
    prior = []
    for row in rows:
        split = row.get("split")
        if split not in SPLITS or not row.get("id") or row["id"] in seen:
            raise ValueError("Identifiant ou partition invalide.")
        seen.add(row["id"])
        count[split] += 1
        clean = normalized(row["text"])
        if not clean or not re.fullmatch(r"[0-9a-f]{64}", row.get("original_sha256", "")):
            raise ValueError("Texte ou empreinte brute invalide.")
        for field, values in assignments.items():
            key = clean if field == "text" else row.get(field)
            if not key or values.setdefault(key, split) != split:
                raise ValueError(f"Preuve de séparation manquante pour {field}.")
        shingles = {clean[i:i + 5] for i in range(max(1, len(clean) - 4))}
        possible = set().union(*(inverted[gram] for gram in shingles))
        for index in possible:
            other, other_split = prior[index]
            if other_split != split and len(shingles & other) / len(shingles | other) >= .85:
                raise ValueError("Textes quasi identiques entre partitions.")
        for gram in shingles:
            inverted[gram].add(len(prior))
        prior.append((shingles, split))
    if not all(count.values()):
        raise ValueError("Les trois partitions doivent être représentées.")
    return count


def build(path):
    content = path.read_bytes()
    rows = [json.loads(line) for line in content.splitlines()]
    if not all(row.get("synthetic_fixture") is True for row in rows):
        raise ValueError("Ce mode de qualification n’accepte que des fixtures fictives.")
    return {"schema": 1, "purpose": "synthetic-methodology-only", "sha256": sha256(content).hexdigest(),
            "records": validate(rows), "deduplication": "NFKC, normalized text, character-shingle Jaccard >= .85"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = build(args.fixture)
    if args.verify:
        if json.loads(args.manifest.read_bytes()) != result:
            raise SystemExit("Empreinte ou partition différente du manifeste gelé.")
    else:
        with args.manifest.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
