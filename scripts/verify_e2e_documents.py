"""Décodage logiciel des images générées ; aucune validation d'imprimante/douchette."""

import argparse
import csv
import json
from pathlib import Path
import re
from PIL import Image
import zxingcpp
from openpyxl import load_workbook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    root = args.results
    summary = json.loads((root / "scenarios.json").read_text(encoding="utf-8"))
    expected = summary["observations"]["codes"]
    decoded = {}
    for unit, suffix in [("Boîte", "boite"), ("Carton", "carton")]:
        codes = zxingcpp.read_barcodes(Image.open(root / ("code-" + suffix + ".png")))
        assert any(c.text == expected[unit] for c in codes), "Code 128 généré non décodable."
        decoded[suffix] = {"decoded": True, "matches_expected": True}
    documents = []
    for file in root.glob("*.pdf"):
        raw = file.read_bytes()
        assert raw.startswith(b"%PDF-")
        boxes = re.findall(
            rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", raw
        )
        assert boxes, "Dimensions PDF introuvables."
        sizes = [
            {
                "width_mm": round(float(b[2]) * 25.4 / 72, 2),
                "height_mm": round(float(b[3]) * 25.4 / 72, 2),
            }
            for b in boxes
        ]
        if "THERMAL" in file.name:
            assert all(abs(s["width_mm"] - 80) < 1 and abs(s["height_mm"] - 45) < 1 for s in sizes)
        else:
            assert all(
                abs(s["width_mm"] - 210) < 1 and abs(s["height_mm"] - 297) < 1 for s in sizes
            )
        documents.append(
            {"file": file.name, "bytes": len(raw), "pages": len(sizes), "dimensions": sizes}
        )
    exports = []
    for filename in summary["observations"]["downloads"]:
        file = root / filename
        if file.suffix == ".csv":
            with file.open(encoding="utf-8-sig", newline="") as source:
                rows = list(csv.reader(source, delimiter=";"))
        else:
            book = load_workbook(file, read_only=True, data_only=False)
            sheet = book["Données"]
            rows = []
            for row in sheet:
                assert all(c.data_type != "f" for c in row), "Formule présente dans un export."
                rows.append(["" if c.value is None else str(c.value) for c in row])
            book.close()
        assert len(rows) > 1, "Export sans données."
        values = [dict(zip(rows[0], r)) for r in rows[1:]]
        if filename.startswith("stocks-") or filename.startswith("movements-"):
            assert all(
                r["Emplacement"] == "[FICTIF] Dépôt 1" for r in values
            ), "Filtre emplacement ignoré."
        if filename.startswith("global-"):
            expected = {"DEMO-STOCK-001": 1309, "DEMO-STOCK-002": 50}
            assert {r["SKU"]: float(r["Physique"]) for r in values} == expected
        if filename.startswith("inventories-"):
            expected = {
                x["reference"]
                for x in summary["observations"]["final"]["inventories"]
                if x["code"] == "DEP-FICTIF-1"
            }
            # Les inventaires de contrôle de droits sont créés après l’export de l’étape23.
            assert {r["Inventaire"] for r in values}.issubset(expected)
            assert len(values) == 2
        exports.append(
            {"file": filename, "rows": len(values), "filters_verified": True, "formulas": False}
        )
    result = {
        "software_decode": decoded,
        "pdf_documents": documents,
        "exports": exports,
        "physical_printing_validated": False,
        "physical_scanner_validated": False,
    }
    (root / "documents-review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
