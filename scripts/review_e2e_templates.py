"""Analyse en lecture seule des fichiers fictifs ; projection HTML de leurs dimensions."""

from pathlib import Path
import argparse
import hashlib
from html import escape
import json
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / ".cache/e2e"):
        raise SystemExit("Dossier de résultats E2E requis.")
    report = []
    for file in sorted((ROOT / ".cache/phase1c-fixtures").glob("*.xlsx")):
        original = hashlib.sha256(file.read_bytes()).hexdigest()
        book = load_workbook(file, read_only=False, data_only=False)
        item = {"file": file.name, "sheets": []}
        for sheet in book:
            headers = [str(c.value or "") for c in sheet[1]]
            cells = []
            for row in sheet:
                for cell in row:
                    if cell.data_type == "f":
                        raise ValueError("Formule inattendue dans un modèle fictif.")
                    if headers[cell.column - 1].endswith("JSON") and cell.row > 1 and cell.value:
                        value = json.loads(cell.value)
                        cells.append(
                            {
                                "cell": cell.coordinate,
                                "header": headers[cell.column - 1],
                                "characters": len(cell.value),
                                "valid_json": True,
                                "width": sheet.column_dimensions[cell.column_letter].width,
                                "height": sheet.row_dimensions[cell.row].height,
                                "wrap": bool(cell.alignment.wrap_text),
                            }
                        )
            identifier_columns = [
                i + 1
                for i, h in enumerate(headers)
                if h
                in {
                    "SKU",
                    "Code",
                    "Code emplacement",
                    "Conditionnement",
                    "Téléphone",
                    "WhatsApp",
                    "ICE",
                    "Identifiant fiscal",
                }
            ]
            identifiers_text = all(
                c.data_type == "s"
                for col in identifier_columns
                for row in sheet.iter_rows(min_row=2, min_col=col, max_col=col)
                for c in row
                if c.value is not None
            )
            item["sheets"].append(
                {
                    "name": sheet.title,
                    "rows": sheet.max_row,
                    "columns": sheet.max_column,
                    "freeze_panes": sheet.freeze_panes,
                    "auto_filter": sheet.auto_filter.ref,
                    "json_cells": cells,
                    "identifier_cells_text": identifiers_text,
                }
            )
            columns = (
                list(range(7, 10))
                if file.name == "products-fictif.xlsx" and sheet.title == "Données"
                else list(range(1, min(sheet.max_column, 6) + 1))
            )
            html = [
                '<!doctype html><meta charset="utf-8"><style>body{font:14px Arial;color:#172d26;padding:20px}table{table-layout:fixed;border-collapse:collapse}td{padding:0;border:1px solid #aaa;vertical-align:top}td>div{padding:2px 4px;box-sizing:border-box;overflow:hidden;white-space:pre-wrap;overflow-wrap:anywhere}h1{font-size:19px}.note{max-width:1000px}</style><h1>'
                + escape(file.name + " · " + sheet.title)
                + '</h1><p class="note">Projection de contrôle des valeurs et dimensions enregistrées, sans moteur Excel natif. Aucun fichier Excel modifié. Une hauteur automatique doit être vérifiée dans Excel.</p><table><colgroup>'
            ]
            html.extend(
                '<col style="width:'
                + str(round(sheet.column_dimensions[sheet.cell(1, c).column_letter].width * 7 + 5))
                + 'px">'
                for c in columns
            )
            html.append("</colgroup>")
            for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 5)):
                html.append("<tr>")
                for col in columns:
                    cell = row[col - 1]
                    height = (
                        sheet.row_dimensions[cell.row].height
                        or sheet.sheet_format.defaultRowHeight
                        or 15
                    )
                    bgcolor = "#173f35" if cell.row == 1 and sheet.title == "Données" else "#fff"
                    color = "#fff" if bgcolor != "#fff" else "#172d26"
                    html.append(
                        '<td><div style="height:'
                        + str(height * 96 / 72)
                        + "px;background:"
                        + bgcolor
                        + ";color:"
                        + color
                        + ";font-size:"
                        + str(cell.font.sz or 11)
                        + 'pt">'
                        + escape(str(cell.value or ""))
                        + "</div></td>"
                    )
                html.append("</tr>")
            html.append("</table>")
            (
                out
                / (
                    file.stem
                    + "-"
                    + ("data" if sheet.title == "Données" else "instructions")
                    + ".html"
                )
            ).write_text("".join(html), encoding="utf-8")
        book.close()
        item["unchanged"] = original == hashlib.sha256(file.read_bytes()).hexdigest()
        report.append(item)
    (out / "excel-review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("4 modèles Excel analysés sans modification ; JSON valides, formules absentes.")


if __name__ == "__main__":
    main()
