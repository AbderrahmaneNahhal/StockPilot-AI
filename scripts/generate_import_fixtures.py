"""Génère seulement des fichiers synthétiques ; aucune connexion à PostgreSQL."""

from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.modules.transfers.files import COLUMNS, template_rows, write_file


def generate(target, volume=False):
    target.mkdir(parents=True, exist_ok=True)
    rows = template_rows("products", 30)
    examples = {
        "valide-30": rows,
        "doublons": [rows[0], rows[0]],
        "existante": [rows[0]],
        "zeroes-accents": [deepcopy(rows[0])],
    }
    examples["zeroes-accents"][0][1] = "[FICTIF] Équerre école — démonstration"
    examples["zeroes-accents"][0][7] = json.dumps(
        [
            {
                "name": "Boîte",
                "unit": "BOX",
                "factor": "1",
                "is_reference": True,
                "manufacturer_barcodes": [{"value": "000000012345", "format": "CODE128"}],
            }
        ],
        ensure_ascii=False,
    )
    invalid_barcode = deepcopy(rows[0])
    invalid_barcode[7] = json.dumps(
        [
            {
                "name": "Boîte",
                "unit": "BOX",
                "factor": "1",
                "is_reference": True,
                "manufacturer_barcodes": [{"value": "4006381333932", "format": "EAN13"}],
            }
        ]
    )
    examples["code-invalide"] = [invalid_barcode]
    invalid_factor = deepcopy(rows[0])
    invalid_factor[7] = '[{"name":"Boîte","unit":"BOX","factor":"0","is_reference":true}]'
    examples["facteur-invalide"] = [invalid_factor]
    missing = deepcopy(rows[0])
    missing[0] = ""
    missing[1] = ""
    examples["champs-manquants"] = [missing]
    if volume:
        examples["volume-4001"] = template_rows("products", 4001)
    for name, data in examples.items():
        (target / (name + ".csv")).write_bytes(write_file(COLUMNS["products"], data, "csv"))
    for kind in COLUMNS:
        (target / (f"modele-{kind}.xlsx")).write_bytes(
            write_file(COLUMNS[kind], template_rows(kind, 3), "xlsx")
        )
    print(f"Fichiers FICTIFS générés dans {target}. Aucun accès à la base.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/import-fixtures")
    parser.add_argument("--volume", action="store_true")
    args = parser.parse_args()
    generate(args.output, args.volume)
