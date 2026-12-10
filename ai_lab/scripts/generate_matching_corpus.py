"""Build the frozen, entirely fictional catalogue matching evaluation."""

import argparse
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from generate_document_challenge import Piece, page_pdf
from generate_documents import AR, FR, digest, raster, save_fixture_pdf, scan_page, write_json
import pypdfium2 as pdfium
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

TARGET = Path(__file__).resolve().parents[1] / "datasets/synthetic/catalog-matching-v1"
PRODUCTS = (
    ("N96G", "Cahier grands carreaux 96 pages A4", "Alméa", "CARTON BOX PIECE"),
    ("N96P", "Cahier petits carreaux 96 pages A4", "Alméa", "BOX PIECE"),
    ("N48G", "Cahier grands carreaux 48 pages A4", "Alméa", "CARTON PIECE"),
    ("N96A", "Cahier grands carreaux 96 pages A5", "Alméa", "CARTON BOX"),
    ("N96B", "Cahier grands carreaux 96 pages A4", "Rivola", "CARTON BOX PIECE"),
    ("SBL", "Stylo bille bleu Alméa", "Alméa", "BOX CARTON"),
    ("SNR", "Stylo bille noir Alméa", "Alméa", "BOX"),
    ("SRG", "Stylo bille rouge Rivola", "Rivola", "BOX PACK"),
    ("P80", "Papier blanc A4 210x297 mm 80g", "Alméa", "REAM CARTON"),
    ("P82", "Papier blanc A5 148x210 mm 80g", "Alméa", "REAM"),
    ("EQ20", "Équerre transparente 20 cm Rivola", "Rivola", "PIECE PACK"),
    ("G2", "Gomme bicolore Alméa", "Alméa", "BOX PACK"),
)
SUPPLIERS = {"atelier": "Atelier Témoin", "maison": "Maison Repère"}
# Données de référence fournisseur déclarées indépendamment des lignes de développement.
ALIASES = (
    ("N96P", "Atlas réglure fine", "atelier"), ("N48G", "Atlas réglure fine", "maison"),
    ("N96G", "Registre Orion 96", None), ("N96B", "Registre Orion 96", None),
    ("SBL", "قلم موجة أزرق", None), ("SNR", "Stylo Obsidienne", None),
)

# description, référence, unité, vérité produit ou état, quantité
PIECES = (
    ("dev-fr-native", "fr", "native", "train", "atelier", (
        ("Cah. grands carreaux 96p A4 Alméa", "QA23-N96G", "BOX", "N96G", 2),
        ("Stylo noir Alm éa", "QA23-SNR", "BOX", "SNR", 4),
        ("Cahier réglure quadrillée", None, "PIECE", "AMBIGUOUS", 3),
        ("Gomme bicolre Alméa", None, "PACK", "G2", 5),
    )),
    ("dev-ar-scan", "ar", "scanned", "train", "maison", (
        ("كراس مربعات صغيرة A4 ٩٦ صفحة", None, "BOX", "N96P", 2),
        ("قلم جاف أسود", None, "BOX", "SNR", 3),
        ("آلة موسيقية", None, "BOX", "UNKNOWN", 1),
        ("أوراق غير معروفة", "ZZ-8888", "PACK", "CONTRADICTORY", 4),
    )),
    ("test-fr-native", "fr", "native", "test", "atelier", (
        ("Cahier 96p grands carreaux A4 Alméa", None, "CARTON", "N96G", 3),
        ("Atlas réglure fine", None, "BOX", "N96P", 2),
        ("Stylo bille bleu", "QA23-CODE-SBL", "BOX", "SBL", 4),
        ("Cahier quadrillé A4", None, "PIECE", "AMBIGUOUS", 6),
        ("Compas métallique aimanté", "ABSENT-881", "PIECE", "UNKNOWN", 1),
        ("Stylo Obsidienne", None, "BOX", "SNR", 1),
        ("Bloc quadrillé 96p A4 Rivola", "QA23-N96B", "BOX", "N96B", 2),
        ("Équerre transparente 20 cm Rivola", None, "PIECE", "EQ20", 2),
    )),
    ("test-fr-scan", "fr", "scanned", "test", "maison", (
        ("Atlas réglure fine", None, "CARTON", "N48G", 5),
        ("Registre Orion 96", None, "BOX", "AMBIGUOUS", 4),
        ("Cahier grands carreaux A4 48 pages", "QA23-N96G", "CARTON", "CONTRADICTORY", 4),
        ("Papier blanc A4 21x29,7 cm", None, "REAM", "P80", 2),
        ("Papier blanc A5", None, "CARTON", "CONTRADICTORY", 4),
        ("Gomme bicolore Almèa", None, "PACK", "G2", 1),
        ("Agrafeuse triangulaire métal", None, "BOX", "UNKNOWN", 3),
    )),
    ("test-ar-native", "ar", "native", "test", "atelier", (
        ("دفتر مربعات صغيرة ٩٦ صفحة A4", "QA23-CODE-N96P", "BOX", "N96P", 2),
        ("دفتر مربعات", None, "PIECE", "AMBIGUOUS", 4),
        ("قلم موجة أزرق", None, "BOX", "SBL", 4),
        ("قلم أحمر", "QA23-SRF-RED", "PACK", "SRG", 3),
        ("قلم أزرق", "QA23-SNR", "BOX", "CONTRADICTORY", 1),
        ("حقيبة مدرسية بنية", None, "PIECE", "UNKNOWN", 2),
        ("ورق أبيض A5", None, "REAM", "P82", 2),
    )),
    ("test-ar-scan", "ar", "scanned", "test", "maison", (
        ("دفتر مربعات كبيرة ٩٦ صفحة A5", None, "CARTON", "N96A", 3),
        ("دفتر مربعات كبيرة ٤٨ صفحة A4", None, "CARTON", "N48G", 2),
        ("أقلام زرقاء", None, "BOX", "SBL", 5),
        ("أقلام سوداء", None, "CARTON", "CONTRADICTORY", 2),
        ("مقص بنفسجي", "ZZ-AR-01", "BOX", "UNKNOWN", 1),
        ("دفتر مربعات كبيرة ٩٦ صفحة A4", None, "PIECE", "AMBIGUOUS", 4),
    )),
    ("test-darija-native", "darija", "native", "test", "atelier", (
        ("Daftar moraba3at kbir 96 saf7a A5", None, "CARTON", "N96A", 4),
        ("Daftar mouraba3at sghir 96p A4", None, "BOX", "N96P", 3),
        ("Stilo zreq", None, "BOX", "SBL", 2),
        ("Stilo k7el", None, "CARTON", "CONTRADICTORY", 1),
        ("Daftar moraba3at 96 saf7a", None, "BOX", "AMBIGUOUS", 6),
        ("Trousse mzerka", None, "BOX", "UNKNOWN", 2),
    )),
    ("test-mixed-scan", "mixed", "scanned", "test", "atelier", (
        ("Cahier مربعات 96p A4 Rivola grands", None, "CARTON", "N96B", 3),
        ("Stylo أزرق Alméa", "QA23-CODE-SBL", "PIECE", "CONTRADICTORY", 3),
        ("Wra9 blanc A4 210x297 mm", None, "REAM", "P80", 4),
        ("Cahier مربعات A4", None, "BOX", "AMBIGUOUS", 2),
        ("Craie دائرية fluo", None, "PIECE", "UNKNOWN", 2),
        ("Stylo أحمر Rivola", "QA23-YY01", "PACK", "CONTRADICTORY", 1),
    )),
)
UNITS = {"BOX": ("Boîte", "علبة"), "CARTON": ("Carton", "كرتون"), "PIECE": ("Pièce", "قطعة"),
         "PACK": ("Paquet", "حزمة"), "REAM": ("Rame", "رزمة ورق")}
ORDERS = (
    ("fr", "Bonjour, je veux 3 cartons de cahiers 96 pages et 2 boîtes de stylos bleus.",
     [("AMBIGUOUS", 3, "CARTON"), ("SBL", 2, "BOX")]),
    ("darija", "Bghit 3 karton cahier 96p o 2 boitat stylo bleu.",
     [("AMBIGUOUS", 3, "CARTON"), ("SBL", 2, "BOX")]),
    ("ar", "بغيت ٣ كراتن دفتر مربعات و٢ علب أقلام زرقاء.",
     [("AMBIGUOUS", 3, "CARTON"), ("SBL", 2, "BOX")]),
    ("fr", "Stylo noir; 3 boîtes de compas souples; 2 cartons de stylo noir",
     [("SNR", None, None), ("UNKNOWN", 3, "BOX"), ("CONTRADICTORY", 2, "CARTON")]),
    ("mixed", "٢ علب stylo أزرق; Cahier مربعات 96p", [("SBL", 2, "BOX"), ("AMBIGUOUS", None, None)]),
)


def uid(label):
    return str(uuid5(NAMESPACE_URL, "stockpilot-phase2a3-synthetic/" + label))


def truth(label, amount, unit):
    return {"product_id": uid(label) if label not in {"UNKNOWN", "AMBIGUOUS", "CONTRADICTORY"} else None,
            "state": label if label in {"UNKNOWN", "AMBIGUOUS", "CONTRADICTORY"} else "IDENTIFIED",
            "quantity": str(amount) if amount is not None else None, "packaging": unit}


def generate(target, font):
    if any(target.resolve().is_relative_to(TARGET.parent / name) for name in ("documents-v1", "documents-v2")):
        raise ValueError("Les corpus historiques restent séparés.")
    target.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(TTFont("Fixture", str(font)))
    catalogue = {"products": [{"id": uid(key), "key": key, "sku": f"QA23-{key}", "name": name,
                               "brand": brand, "packs": units.split()} for key, name, brand, units in PRODUCTS],
                 "suppliers": [{"id": uid(key), "key": key, "name": name} for key, name in SUPPLIERS.items()],
                 "aliases": [{"product_id": uid(key), "original": original, "supplier_id": uid(supplier) if supplier else None}
                             for key, original, supplier in ALIASES],
                 "references": [{"product_id": uid("SRG"), "supplier_id": uid("atelier"), "reference": "QA23-SRF-RED", "unit": "PACK"}],
                 "barcodes": [{"product_id": uid("SBL"), "value": "QA23-CODE-SBL", "unit": "BOX"},
                              {"product_id": uid("N96P"), "value": "QA23-CODE-N96P", "unit": "BOX"}]}
    write_json(target / "catalogue.json", catalogue)
    docs = []
    for index, (name, language, file_format, split, supplier, rows) in enumerate(PIECES, start=1):
        ar = language == "ar"
        labels = AR if ar else FR
        supplier_label = SUPPLIERS[supplier]
        header = {"document_type": labels["delivery"], "number": f"QA-230{index}", "date": "08/12/2026",
                  "supplier": supplier_label, "currency": None}
        values = [{"reference": ref, "description": desc, "quantity": str(quantity), "packaging": UNITS[unit][ar],
                   "unit_price": None, "discount": None, "amount": None} for desc, ref, unit, _, quantity in rows]
        if name == "test-ar-scan":
            for row in values:
                row["quantity"] = row["quantity"].translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        piece = Piece("ar" if ar else "fr", file_format, "quadrille", "medium", len(rows), delivery=True)
        data, _, _ = page_pdf(piece, labels, header, values, True)
        if file_format == "scanned":
            data = scan_page(raster(data, piece))
        path = target / f"{name}.pdf"
        with pdfium.PdfDocument(data) as document:
            save_fixture_pdf(document, path, name)
        docs.append({"id": name, "path": path.name, "sha256": digest(path.read_bytes()), "language": language,
                     "format": file_format, "split": split, "supplier_id": uid(supplier), "supplier": supplier_label,
                     "lines": [{"input": {"description": desc, "reference": ref, "packaging": unit, "quantity": str(qty)},
                                "expected": truth(key, qty, unit)} for desc, ref, unit, key, qty in rows]})
    orders = [{"id": f"message-{index}", "language": language, "text": message,
               "expected": [truth(*row) for row in rows]} for index, (language, message, rows) in enumerate(ORDERS, 1)]
    write_json(target / "orders.json", orders)
    write_json(target / "manifest.json", {"dataset": "stockpilot-commercial-matching-v1", "version": "1.0.0",
               "font_sha256": digest(font.read_bytes()), "catalogue_sha256": digest((target / "catalogue.json").read_bytes()),
               "orders_sha256": digest((target / "orders.json").read_bytes()), "documents": docs})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--font", type=Path, required=True)
    cli.add_argument("--output", type=Path, default=TARGET)
    args = cli.parse_args()
    generate(args.output, args.font)
