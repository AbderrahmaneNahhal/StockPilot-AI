"""Generate fictional documents and ground truth from independent source data."""

import argparse
import hashlib
import io
import json
import re
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from arabic_reshaper import reshape
from bidi.algorithm import get_display
from PIL import Image, ImageFilter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1] / "datasets" / "synthetic" / "documents-v1"
WIDTH, HEIGHT = 595, 842
MEDIA = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
FR = {
    "invoice": "FACTURE", "delivery": "BON DE LIVRAISON", "fiction": "DOCUMENT SYNTHÉTIQUE",
    "supplier": "Fournisseur", "number": "Numéro", "date": "Date", "currency": "Devise",
    "reference": "Réf", "description": "Désignation", "quantity": "Quantité", "packaging": "Unité",
    "unit_price": "Prix", "discount": "Remise", "amount": "Montant",
    "total_excl_tax": "Total HT", "tax": "TVA", "total_incl_tax": "Total TTC",
}
AR = {
    "invoice": "فاتورة", "delivery": "سند التسليم", "fiction": "وثيقة اصطناعية",
    "supplier": "المورد", "number": "رقم الوثيقة", "date": "التاريخ", "currency": "العملة",
    "reference": "المرجع", "description": "البيان", "quantity": "الكمية", "packaging": "الوحدة",
    "unit_price": "السعر", "discount": "الخصم", "amount": "المبلغ",
    "total_excl_tax": "المجموع دون الضريبة", "tax": "الضريبة", "total_incl_tax": "المجموع مع الضريبة",
}
PRODUCTS = (
    ("FICT-A104", "Cahier quadrillé", "دفتر مربعات", "BOX", "Boîte", "علبة", "25.00"),
    ("FICT-B205", "Crayon graphite", "قلم رصاص", "CARTON", "Carton", "كرتون", "18.50"),
    ("FICT-C306", "Papier couleur", "ورق ملون", "REAM", "Rame", "رزمة ورق", "33.50"),
    ("FICT-D407", "Gomme blanche", "ممحاة بيضاء", "PIECE", "Pièce", "قطعة", "4.00"),
    ("FICT-E508", "Feutre bleu", "قلم أزرق", "PACK", "Paquet", "حزمة", "12.50"),
    ("FICT-F609", "Chemise rigide", "ملف صلب", "BOX", "Boîte", "علبة", "15.00"),
)


@dataclass(frozen=True)
class Spec:
    id: str
    language: str
    format: str
    quality: str
    layout: str
    lines: int
    delivery: bool = False
    pages: int = 1
    variant: str = "normal"


SPECS = [
    Spec("dev-fr-native", "fr", "native", "clean", "atelier", 3),
    Spec("dev-fr-scan", "fr", "scanned", "clean", "atelier", 2),
    Spec("dev-ar-scan", "ar", "scanned", "clean", "atelier", 3),
    Spec("dev-mix-photo", "mixed", "photo", "medium", "atelier", 3),
    Spec("dev-fr-hybride", "fr", "hybrid", "clean", "atelier", 4, pages=2),
    Spec("dev-fr-photo-penombre", "fr", "photo", "hard", "atelier", 4, variant="arithmetic"),
    Spec("dev-validation-fr", "fr", "image", "clean", "orbite", 3),
    Spec("dev-calibration-ar", "ar", "scanned", "medium", "quartz", 2, delivery=True),
    Spec("test-fr-native", "fr", "native", "clean", "horizon", 4),
    Spec("test-fr-scan", "fr", "scanned", "medium", "prisme", 6, pages=2),
    Spec("test-fr-photo", "fr", "photo", "hard", "prisme", 4, variant="arithmetic"),
    Spec("test-fr-bl", "fr", "image", "clean", "horizon", 2, delivery=True),
    Spec("test-ar-native", "ar", "native", "clean", "horizon", 3),
    Spec("test-ar-scan", "ar", "scanned", "clean", "prisme", 4),
    Spec("test-ar-photo", "ar", "photo", "hard", "prisme", 5, variant="ambiguous"),
    Spec("test-ar-bl", "ar", "scanned", "medium", "horizon", 3, delivery=True),
    Spec("test-mix-native", "mixed", "native", "clean", "horizon", 3, variant="missing"),
    Spec("test-mix-scan", "mixed", "scanned", "medium", "prisme", 5),
    Spec("test-mix-photo", "mixed", "photo", "hard", "horizon", 3),
    Spec("test-mix-bl", "mixed", "native", "clean", "prisme", 4, delivery=True),
]


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def write_json(path: Path, value) -> None:
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def rtl(text: str) -> bool:
    return bool(re.search(r"[\u0620-\u064a]", text))


def fictional_data(spec: Spec, index: int):
    label = AR if spec.language == "ar" else FR
    header = {"document_type": "DELIVERY_NOTE" if spec.delivery else "INVOICE",
              "supplier": "مورد خيالي " + ("الأفق" if spec.layout == "horizon" else "المنار") if spec.language == "ar"
              else "Papeterie fictive " + spec.layout.capitalize(), "number": f"FICT-{index:04d}", "date": f"2026-11-{index:02d}",
              "currency": None if spec.delivery else "MAD", "total_excl_tax": None, "tax": None, "total_incl_tax": None}
    fields = {key: value for key, value in header.items() if value is not None}
    fields["document_type"] = label["delivery" if spec.delivery else "invoice"]
    lines = []
    display = []
    for offset, (ref, desc, arabic, unit, unit_fr, unit_ar, price) in enumerate(PRODUCTS[:spec.lines]):
        qty = Decimal((index + offset * 3) % 12 + 2)
        discount = Decimal(10 if offset == 1 else 0)
        amount = qty * Decimal(price) * (1 - discount / 100)
        use_ar = spec.language == "ar" or (spec.language == "mixed" and offset % 2 == 0)
        raw = {"reference": ref, "description": arabic if use_ar else desc, "quantity": str(qty),
               "packaging": unit_ar if use_ar else unit_fr, "unit_price": price.replace(".", ","),
               "discount": f"{discount}%", "amount": f"{amount:.2f}".replace(".", ",")}
        if use_ar and unit == "REAM":
            raw["packaging"], unit = "حزمة", "PACK"
        line = {"reference": ref, "description": raw["description"], "quantity": str(qty), "packaging": unit,
                "unit_price": price, "discount": str(discount), "amount": f"{amount:.2f}"}
        if spec.variant == "ambiguous" and offset == 1:
            raw["quantity"], raw["packaging"] = "?", "علبة / كرتون"
            line["quantity"], line["packaging"] = None, None
        if spec.variant == "missing" and offset == 0:
            raw["unit_price"], line["unit_price"] = "–", None
        if spec.delivery:
            for key in ("unit_price", "discount", "amount"):
                del raw[key]
                line[key] = None
        display.append(raw)
        lines.append(line)
    if not spec.delivery:
        subtotal = sum(Decimal(line["amount"]) for line in lines)
        tax = (subtotal * Decimal("0.20")).quantize(Decimal("0.01"))
        total = subtotal + tax + (5 if spec.variant == "arithmetic" else 0)
        for key, value in zip(("total_excl_tax", "tax", "total_incl_tax"), (subtotal, tax, total)):
            header[key] = f"{value:.2f}"
            fields[key] = header[key].replace(".", ",")
    return header, fields, lines, display


def text(canvas: Canvas, x: float, y: float, string: str, size: int, align: str = "left") -> None:
    canvas.setFont("Fixture", size)
    method = {"left": canvas.drawString, "center": canvas.drawCentredString, "right": canvas.drawRightString}[align]
    # Store explicit presentation forms, laid out left-to-right in the PDF drawing stream.
    visible = get_display(reshape(string), base_dir="R") if rtl(string) else string
    method(x, HEIGHT - y, visible)


def label_row(canvas: Canvas, y: float, label: str, value: str, ar: bool, x: int) -> str:
    if ar:
        text(canvas, x + 461, y, label, 13, "right")
        text(canvas, x + 341, y, ":", 13, "right")
        text(canvas, x + 326, y, value, 13, "right")
        return f"{value} : {label}"
    text(canvas, x, y, f"{label} : {value}", 13)
    return f"{label} : {value}"


def layout_page(spec: Spec, fields: dict, items: list[dict], last: bool):
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(WIDTH, HEIGHT), invariant=1)
    labels = AR if spec.language == "ar" else FR
    ar = spec.language == "ar"
    x = {"atelier": 42, "horizon": 54, "prisme": 32, "orbite": 38, "quartz": 56}[spec.layout]
    navy = {"atelier": "#15365a", "horizon": "#3b235b", "prisme": "#125045", "orbite": "#574023", "quartz": "#293864"}[spec.layout]
    dark_header = spec.layout == "prisme"
    canvas.setFillColor(HexColor(navy if dark_header else "#e7edf3"))
    canvas.rect(0, HEIGHT - 95, WIDTH, 95, fill=1, stroke=0)
    canvas.setFillColor(HexColor("#ffffff" if dark_header else navy))
    text(canvas, WIDTH - x if ar else x, 43, fields["document_type"], 25, "right" if ar else "left")
    text(canvas, WIDTH - x if ar else x, 72, labels["fiction"], 11, "right" if ar else "left")
    canvas.setFillColor(HexColor("#19293c"))
    transcript = [fields["document_type"], labels["fiction"]]
    keys = ["supplier", "number", "date", "currency"] if spec.layout != "prisme" else ["number", "date", "supplier", "currency"]
    for i, name in enumerate(key for key in keys if key in fields):
        transcript.append(label_row(canvas, 133 + i * 25, labels[name], fields[name], ar, x))

    column_names = list(items[0])
    if spec.layout == "prisme":
        column_names[0:2] = reversed(column_names[0:2])
    if ar:
        column_names.reverse()
    anchors = ([74, 215, 345, 488] if spec.delivery else [65, 170, 265, 337, 413, 478, 548])
    if spec.layout == "prisme" and not ar:
        anchors = [96, 210, 276, 345, 414, 483, 550] if not spec.delivery else [125, 263, 365, 500]
    if ar and not spec.delivery:
        anchors = [49, 119, 188, 258, 321, 414, 529]
    top = 270 if spec.layout != "prisme" else 297
    canvas.setFillColor(HexColor("#e7edf3"))
    canvas.rect(24, HEIGHT - top - 12, 550, 27, fill=1, stroke=0)
    canvas.setFillColor(HexColor(navy))
    for key, anchor in zip(column_names, anchors):
        text(canvas, anchor, top + 2, labels[key], 11, "center")
    transcript.append(" ".join(labels[key] for key in column_names))
    line_spans = []
    for index, line in enumerate(items):
        height = top + 36 + index * 31
        canvas.setStrokeColor(HexColor("#d6dfe8"))
        canvas.line(24, HEIGHT-height-9, 574, HEIGHT-height-9)
        canvas.setFillColor(HexColor("#182739"))
        for key, anchor in zip(column_names, anchors):
            text(canvas, anchor, height, line[key], 11, "center")
        line_spans.append(len(transcript))
        transcript.append(" ".join(line[key] for key in column_names))
    if last and not spec.delivery:
        for index, key in enumerate(("total_excl_tax", "tax", "total_incl_tax")):
            transcript.append(label_row(canvas, top + 74 + len(items) * 31 + index * 25, labels[key], fields[key], ar, x + (0 if ar else 295)))
    canvas.showPage()
    canvas.save()
    return buffer.getvalue(), transcript, line_spans


def raster(pdf: bytes, spec: Spec) -> Image.Image:
    scale = {"clean": 2.45, "medium": 1.85, "hard": 1.45}[spec.quality]
    with pdfium.PdfDocument(pdf) as doc, closing(doc[0]) as page, closing(page.render(scale=scale)) as bitmap:
        image = bitmap.to_pil().convert("RGB")
    if spec.quality == "medium":
        image = image.filter(ImageFilter.GaussianBlur(0.45))
    elif spec.quality == "hard":
        image = image.transform(image.size, Image.Transform.PERSPECTIVE, (1, 0.02, -15, 0.01, 1, -8, 0.00009, -0.000025), Image.Resampling.BICUBIC, fillcolor="#d1c9ba")
        image = image.rotate(4 if spec.language != "ar" else -6, Image.Resampling.BICUBIC, expand=True, fillcolor="#c4baab")
        image = image.filter(ImageFilter.GaussianBlur(0.9))
    return image


def scan_page(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(WIDTH, HEIGHT), invariant=1)
    canvas.drawImage(ImageReader(image), 0, 0, WIDTH, HEIGHT)
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def save_fixture_pdf(pdf, path: Path, document_id: str) -> None:
    buffer = io.BytesIO()
    pdf.save(buffer)
    data = buffer.getvalue()
    # PDFium adds the save time and a generated trailer ID. Equal-length
    # substitutions preserve cross-reference offsets in these synthetic PDFs.
    stable_id = digest(document_id.encode())[:32].upper().encode()
    data = re.sub(rb"(?<=/CreationDate\(D:)\d{14}", b"20261101000000", data, count=1)
    data = re.sub(rb"/ID\[<[0-9A-F]{32}><[0-9A-F]{32}>\]", b"/ID[<" + stable_id + b"><" + stable_id + b">]", data, count=1)
    path.write_bytes(data)


def make_asset(root: Path, spec: Spec, index: int):
    header, fields, lines, display = fictional_data(spec, index)
    transcripts, annotations, assets = [], [], []
    suffix = {"photo": "jpg", "image": "png"}.get(spec.format, "pdf")
    filename = f"fictif-{spec.id}.{suffix}"
    path = root / filename
    with pdfium.PdfDocument.new() as result:
        for page in range(spec.pages):
            start = page * len(lines) // spec.pages
            end = (page + 1) * len(lines) // spec.pages
            native, text_rows, spans = layout_page(spec, fields, display[start:end], page + 1 == spec.pages)
            page_offset = sum(len(item) + 1 for item in transcripts)
            for idx, row in enumerate(spans, start):
                first = page_offset + sum(len(item) + 1 for item in text_rows[:row])
                truth = lines[idx]
                annotated = {"page": page + 1, "span": [first, first + len(text_rows[row])], "status": "resolved"}
                if not truth["packaging"] or not truth["quantity"]:
                    annotated["status"] = "ambiguous"
                else:
                    annotated.update(sku=truth["reference"], quantity=truth["quantity"], packaging=truth["packaging"])
                annotations.append(annotated)
            transcripts.append("\n".join(text_rows))
            if suffix != "pdf":
                image = raster(native, spec)
                options = {"quality": 47 if spec.quality == "hard" else 83, "optimize": True} if suffix == "jpg" else {"optimize": True}
                image.save(path, **options)
                continue
            if spec.format == "scanned" or (spec.format == "hybrid" and page > 0):
                native = scan_page(raster(native, spec))
            with pdfium.PdfDocument(native) as source:
                result.import_pages(source)
        if suffix == "pdf":
            save_fixture_pdf(result, path, spec.id)
    assets.append({"path": filename, "media_type": MEDIA[suffix], "sha256": digest(path.read_bytes())})
    return {
        "id": spec.id, "kind": "document", "language": spec.language,
        "split": {"orbite": "validation", "quartz": "calibration", "horizon": "test", "prisme": "test"}.get(spec.layout, "train"),
        "origin": "synthetic", "source_ref": f"fictif:document:{spec.id}", "group_id": f"fictif:lot:{spec.id}",
        "leakage_keys": [f"fictif:gabarit:{spec.layout}"], "assets": assets,
        "data": {"document_type": "delivery_note" if spec.delivery else "invoice", "page": 1,
                 "text": "\n".join(transcripts), "lines": annotations, "transcriptions": transcripts,
                 "format": spec.format, "quality": spec.quality, "layout": spec.layout, "variant": spec.variant,
                 "business": {"header": header, "lines": lines}},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--font", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(TTFont("Fixture", args.font))
    records = [make_asset(args.output, spec, i) for i, spec in enumerate(SPECS, 1)]
    data = ("\n".join(json.dumps(record, ensure_ascii=False, separators=(",", ":")) for record in records) + "\n").encode()
    (args.output / "examples.jsonl").write_bytes(data)
    write_json(args.output / "manifest.json", {
        "schema_version": 1, "dataset_id": "stockpilot-phase2a1-documents", "version": "1.0.0", "annotation_version": "1.0.0",
        "origin": "synthetic", "purpose": "Évaluation E1 du pipeline documentaire local",
        "provenance": "Scénarios fictifs rendus depuis les annotations structurées de generate_documents.py",
        "authorization": {"status": "synthetic_fixture", "external_sharing": False}, "pseudonymized": False,
        "quality_review_ref": "docs/PHASE_2A_1_REPORT.md", "records": "examples.jsonl", "records_sha256": digest(data),
        "font": {"file": args.font.name, "sha256": digest(args.font.read_bytes())},
    })
    print(f"{len(records)} pièces fictives sous {args.output}")


if __name__ == "__main__":
    main()
