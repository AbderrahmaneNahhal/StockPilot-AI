"""Génère uniquement des fichiers FICTIFS ; aucun accès à PostgreSQL."""

from pathlib import Path
import argparse
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.modules.transfers.files import COLUMNS, write_file, template_rows


def main():
    parser = argparse.ArgumentParser(description="Fichiers fictifs de recette combinée 1B / 1C")
    parser.add_argument("--output", type=Path, default=root / ".cache/phase1c-fixtures")
    args = parser.parse_args()
    destination = args.output.resolve()
    if not destination.is_relative_to(root):
        raise SystemExit("Destination refusée : utiliser un dossier du projet.")
    destination.mkdir(parents=True, exist_ok=True)
    for format in ("csv", "xlsx"):
        for kind in ("products", "customers", "suppliers"):
            rows = template_rows(kind, 2 if kind == "products" else 1)
            if kind == "products":
                for i, row in enumerate(rows, 1):
                    row[0] = f"DEMO-STOCK-{i:03d}"
                    row[1] = f"[FICTIF] Produit de recette stock {i}"
            (destination / f"{kind}-fictif.{format}").write_bytes(
                write_file(COLUMNS[kind], rows, format)
            )
        rows = [
            [
                "DEMO-STOCK-001",
                "DEP-FICTIF-1",
                "Boîte",
                "1000",
                "SALEABLE",
                "Comptage initial FICTIF dépôt 1",
            ],
            [
                "DEMO-STOCK-001",
                "DEP-FICTIF-2",
                "Carton",
                "15",
                "SALEABLE",
                "Comptage initial FICTIF dépôt 2",
            ],
            [
                "DEMO-STOCK-002",
                "DEP-FICTIF-1",
                "Boîte",
                "50",
                "SALEABLE",
                "Comptage initial FICTIF produit 2",
            ],
        ]
        (destination / f"stock-initial-fictif.{format}").write_bytes(
            write_file(COLUMNS["initial_stock"], rows, format)
        )
    print("8 fichiers CSV/Excel FICTIFS créés. Aucune donnée métier ni base modifiée.")


if __name__ == "__main__":
    main()
