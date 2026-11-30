import base64
from html import escape
from io import BytesIO

from PIL import Image
import barcode
from barcode.writer import ImageWriter
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.catalog.models import Barcode
from app.modules.catalog.schemas import LabelInput

THERMAL_SIZES = {"THERMAL_80X45": (80, 45), "THERMAL_100X50": (100, 50)}
PADDING_MM = 3


def barcode_png(value: str) -> bytes:
    stream = BytesIO()
    # 0,23 mm par module ; zones de silence de 3 mm (plus de 10 modules).
    barcode.get("code128", value, writer=ImageWriter()).write(
        stream,
        {
            "module_width": 0.23,
            "module_height": 12.0,
            "quiet_zone": 3.0,
            "write_text": False,
            "dpi": 300,
        },
    )
    return stream.getvalue()


def paginate_a4(labels: list[tuple[str, bool]]) -> list[list[str]]:
    # Cinq rangées : deux étiquettes 80×45 ou une large 190×45 par rangée.
    pages: list[list[str]] = []
    page: list[str] = []
    slots = 0
    for html, wide in labels:
        span = 2 if wide else 1
        needed = span + (1 if wide and slots % 2 else 0)
        if slots + needed > 10:
            pages.append(page)
            page, slots = [], 0
            needed = span
        page.append(html)
        slots += needed
    if page:
        pages.append(page)
    return pages


def render_labels(session: Session, data: LabelInput, actor: User) -> str:
    codes = list(session.scalars(select(Barcode).where(Barcode.id.in_(data.barcode_ids))).all())
    by_id = {code.id: code for code in codes}
    if len(codes) != len(set(data.barcode_ids)):
        raise HTTPException(404, "Un des codes-barres est introuvable.")
    thermal = THERMAL_SIZES.get(data.layout)
    labels: list[tuple[str, bool]] = []
    # Respecter l'ordre demandé, y compris les occurrences répétées.
    for code_id in data.barcode_ids:
        code = by_id[code_id]
        product = code.packaging.product
        if actor.role == "SALES_AGENT" and (not product.is_active or not code.packaging.is_active):
            raise HTTPException(404, "Étiquette indisponible.")
        png = barcode_png(code.value)
        with Image.open(BytesIO(png)) as image:
            width_mm = image.width / 300 * 25.4
        label_width = thermal[0] if thermal else (190 if width_mm > 74 else 80)
        if width_mm > label_width - 2 * PADDING_MM:
            raise HTTPException(
                422,
                f"Code trop large pour une étiquette de {label_width} mm. "
                "Choisissez un support plus large ou A4 ; aucune réduction du code n’est appliquée.",
            )
        wide = not thermal and label_width == 190
        encoded = base64.b64encode(png).decode("ascii")
        label = (
            f'<article class="label {"wide" if wide else "standard"}">'
            f"<strong>{escape(product.name)}</strong>"
            f"<p>{escape(product.sku)} · {escape(code.packaging.name)}</p>"
            f'<img style="width:{width_mm:.3f}mm" src="data:image/png;base64,{encoded}" '
            'alt="Code-barres"/>'
            f"<code>{escape(code.value)}</code>"
            f'<small>{"Code interne · non GS1" if code.kind == "INTERNAL" else "Identifiant fabricant"}</small>'
            "</article>"
        )
        labels.extend([(label, wide)] * data.copies)
    if thermal:
        width, height = thermal
        page_css = (
            f"@page{{size:{width}mm {height}mm;margin:0}}"
            f"body,.sheet,.label{{width:{width}mm}}"
            f".sheet,.label{{height:{height}mm}}"
        )
        pages = [[html] for html, _ in labels]
    else:
        page_css = """
@page{size:A4 portrait;margin:10mm}
body{width:190mm}.sheet{width:190mm;height:276mm;display:grid;
grid-template-columns:repeat(2,1fr);grid-auto-rows:45mm;gap:3mm;align-content:start}
.label{width:80mm;height:45mm;justify-self:center}.label.wide{width:190mm;grid-column:1/-1}
"""
        pages = paginate_a4(labels)
    css = """
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:white;color:black}
.sheet{break-after:page;page-break-after:always}.sheet:last-child{break-after:auto;page-break-after:auto}
.label{padding:3mm;outline:1px dashed #aaa;break-inside:avoid;page-break-inside:avoid;
overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
strong{font-size:10pt;line-height:1.2;max-width:100%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
p{font-size:8pt;line-height:1.2;margin:1mm 0;max-width:100%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
img{height:auto;max-width:none;flex-shrink:0;image-rendering:pixelated}
code{font-family:monospace;font-size:7pt;line-height:1.2;white-space:nowrap}
small{font-size:7pt;line-height:1.2;margin-top:1mm}
@media screen{.sheet{margin-bottom:8mm;outline:1px solid #ddd}}
@media print{.label,.sheet{outline:none}}
"""
    body = "".join('<section class="sheet">' + "".join(page) + "</section>" for page in pages)
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        "<title>Étiquettes StockPilot AI</title><style>"
        + css
        + page_css
        + '</style></head><body data-layout="'
        + data.layout
        + '">'
        + body
        + "</body></html>"
    )
