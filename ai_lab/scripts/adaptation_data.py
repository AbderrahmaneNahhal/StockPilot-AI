"""Read a single, explicitly selected split of the frozen Phase 2C corpus."""

from hashlib import sha256
import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
CORPUS = LAB / "datasets/synthetic/catalog-adaptation-v1"
PROTOCOL_PATH = LAB / "configs/phase_2c/protocol.json"
PROTOCOL = json.loads(PROTOCOL_PATH.read_bytes())
RUNS = LAB / "results/phase_2c"


def checked_read(path, digest):
    content = path.read_bytes()
    if sha256(content).hexdigest() != digest:
        raise ValueError(f"Empreinte invalide pour {path.name}.")
    return content


def read_split(name, root=CORPUS):
    content = (root / "manifest.json").read_bytes()
    manifest = json.loads(content)
    if manifest["dataset"] != "stockpilot-catalog-adaptation-v1" or manifest["origin"] != "synthetic":
        raise ValueError("Le corpus synthétique E3 est requis.")
    split = manifest["splits"][name]
    rows = [json.loads(line) for line in checked_read(root / f"{name}.jsonl", split["sha256"]).splitlines()]
    if len(rows) != split["records"] or len({row["id"] for row in rows}) != len(rows):
        raise ValueError(f"Comptage incorrect pour {name}.")
    catalogue = json.loads(checked_read(root / "catalogue.json", manifest["catalogue_sha256"]))
    visible_ids = set(split["index_product_ids"])
    catalogue["products"] = [row for row in catalogue["products"] if row["id"] in visible_ids]
    catalogue["references"] = [row for row in catalogue["references"] if row["product_id"] in visible_ids]
    for row in rows:
        product = row["expected"]["product_id"]
        negatives = set(row["negative_near"]) | set(row["negative_easy"])
        if (product is not None and product not in visible_ids) or product in negatives or negatives - visible_ids:
            raise ValueError(f"Identifiant supervisé incohérent pour {row['id']}.")
    return catalogue, rows, sha256(content).hexdigest()


def passage(product, *, attributes=True):
    if not attributes:
        return product["name"]
    details = ", ".join(f"{key} {value}" for key, value in product["attributes"].items())
    return f"{product['name']}. {product['description']}. Marque {product['brand']}. {details}. Conditionnements {', '.join(product['packs'])}."


def save_json(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    temp.replace(path)
