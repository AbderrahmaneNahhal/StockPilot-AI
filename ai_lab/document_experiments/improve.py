import csv
import io
import math
import re
import unicodedata
from contextlib import closing
from time import perf_counter

from PIL import Image, ImageOps

from app.modules.documents.engines import (
    MAX_TOKENS, Tesseract, TextPage, Token, bounded_box, envelope,
    open_image, open_pdf, render_pdf, token_groups, usable,
)
from app.modules.documents.extract import StructuredExtractor, field_value, table_header
from app.modules.documents.schemas import Evidence

ASCII_WORD = re.compile(r"[A-Za-z0-9_+./,%:-]+", re.ASCII)
PRESENTATION = re.compile(r"[\ufb50-\ufdff\ufe70-\ufeff]+")


def order_word(parts: list[Token]) -> Token:
    text = "".join(piece.text for piece in parts)
    if ASCII_WORD.fullmatch(text):
        # PDFium's Unicode order can reflect the bidi paragraph instead of the
        # Latin run. Ascending device x keeps the glyphs actually printed.
        heights = [piece.box[3] - piece.box[1] for piece in parts]
        bottom = [piece.box[3] for piece in parts]
        if max(bottom) - min(bottom) <= max(heights) * 0.7:
            text = "".join(part.text for part in sorted(parts, key=lambda part: part.box[0]))
    elif PRESENTATION.search(text):
        text = unicodedata.normalize("NFKC", PRESENTATION.sub(lambda run: run[0][::-1], text))
    return Token(text, envelope(parts))


def positioned_native(page, bitmap):
    from pypdfium2 import raw

    with closing(page.get_textpage()) as textpage:
        if textpage.count_chars() > 18000:
            return []
        converter = bitmap.get_posconv(page)
        tokens: list[Token] = []
        word: list[Token] = []
        for index in range(textpage.count_chars()):
            char = chr(raw.FPDFText_GetUnicode(textpage, index))
            if not char.isprintable() or char.isspace():
                if word:
                    tokens.append(order_word(word))
                    word = []
                continue
            left, bottom, right, top = textpage.get_charbox(index)
            x1, y1 = converter.to_bitmap(left, bottom)
            x2, y2 = converter.to_bitmap(right, top)
            box = bounded_box(x1, y1, x2, y2, bitmap.width, bitmap.height)
            if box[0] < box[2] and box[1] < box[3]:
                word.append(Token(char, box))
        if word:
            tokens.append(order_word(word))
        return tokens[:MAX_TOKENS]


def perspective_coefficients(source, target):
    """Solve Pillow's inverse projective transform with partial pivoting."""
    matrix = []
    for (x, y), (u, v) in zip(target, source, strict=True):
        matrix.extend(([x, y, 1, 0, 0, 0, -x * u, -y * u, u],
                       [0, 0, 0, x, y, 1, -x * v, -y * v, v]))
    for column in range(8):
        pivot = max(range(column, 8), key=lambda row: abs(matrix[row][column]))
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        if abs(matrix[column][column]) < 1e-9:
            raise ValueError("Quadrilatère dégénéré")
        matrix[column] = [value / matrix[column][column] for value in matrix[column]]
        for row in range(8):
            if row != column:
                factor = matrix[row][column]
                matrix[row] = [value - factor * basis for value, basis in zip(matrix[row], matrix[column], strict=True)]
    return tuple(row[-1] for row in matrix)


def rectify_photo(image: Image.Image) -> Image.Image:
    thumb = ImageOps.grayscale(image)
    thumb.thumbnail((320, 420))
    w, h = thumb.size
    if min(w, h) < 160:
        return image
    pixels = thumb.load()
    # Row bounds of the bright sheet, excluding stray isolated highlights.
    bounds = []
    for y in range(h):
        bright = [x for x in range(w) if pixels[x, y] >= 228]
        if len(bright) >= w * 0.37:
            bounds.append((bright[1], bright[-2], y))
    if len(bounds) < h * 0.68:
        return image
    left, right = [(x, y) for x, _, y in bounds], [(x, y) for _, x, y in bounds]
    tl, tr = min(left, key=lambda p: sum(p)), max(right, key=lambda p: p[0] - p[1])
    bl, br = min(left, key=lambda p: p[0] - p[1]), max(right, key=lambda p: sum(p))
    # Modest, fully framed quadrilaterals only. A missing border never licenses
    # recreating the unseen area of a clipped document.
    if min(tl[0], bl[0], tl[1], tr[1], w - 1 - max(tr[0], br[0]), h - 1 - max(bl[1], br[1])) < 2:
        return image
    if max(abs(tl[0] - bl[0]), abs(tr[0] - br[0]), abs(tl[1] - tr[1]), abs(bl[1] - br[1])) < min(w, h) * 0.025:
        return image
    result = [(x * image.width / w, y * image.height / h) for x, y in [tl, tr, br, bl]]
    widths = [math.dist(result[0], result[1]), math.dist(result[2], result[3])]
    heights = [math.dist(result[0], result[3]), math.dist(result[1], result[2])]
    width, height = round(sum(widths) / 2), round(sum(heights) / 2)
    if not (0.55 < width / max(height, 1) < 1.45 and min(widths) > 0.65 * max(widths)
            and min(heights) > 0.65 * max(heights)):
        return image
    coefficients = perspective_coefficients(result, [(0, 0), (width, 0), (width, height), (0, height)])
    return image.transform((width, height), Image.Transform.PERSPECTIVE, coefficients, Image.Resampling.BICUBIC)


def improved_pages(path, kind, ocr, *, perspective=True):
    if kind != "PDF":
        started = perf_counter()
        image = open_image(path, kind, 18_000_000)
        if perspective and kind == "JPEG":
            image = rectify_photo(image)
        yield ocr.recognize(image, 1), perf_counter() - started
        return
    with open_pdf(path, 12, 18_000_000) as document:
        for index in range(len(document)):
            started = perf_counter()
            with closing(document[index]) as pdf, closing(render_pdf(pdf, 18_000_000)) as bitmap:
                image = bitmap.to_pil().convert("RGB")
                tokens = positioned_native(pdf, bitmap)
            page = TextPage(index + 1, "pdfium", tokens, image) if usable(tokens) else ocr.recognize(image, index + 1)
            yield page, perf_counter() - started


def recover_quantities(parser: StructuredExtractor, page: TextPage, ocr: Tesseract, start_index: int) -> int:
    columns = next((columns for row in page.rows() if (columns := table_header(token_groups(row)))), [])
    centers = [x for _, x in columns]
    count = 0
    if page.engine != "tesseract" or "quantity" not in dict(columns):
        return count
    center = dict(columns)["quantity"]
    index = centers.index(center)
    if index == 0 or index + 1 == len(centers):
        return count
    # Only interior columns with both neighbors provide reliable cell bounds.
    left, right = (center + centers[index - 1]) / 2, (center + centers[index + 1]) / 2
    for line in parser.result.lines[start_index:start_index + 24]:
        if line["quantity"].state != "MISSING" or line["reference"].state != "FOUND":
            continue
        anchor = line["reference"].evidence[0].box
        middle = (anchor[1] + anchor[3]) / 2
        half = max(.008, (anchor[3] - anchor[1]) * 0.92)
        top, bottom = max(0, middle - half), min(1, middle + half)
        bounds = (round(left * page.image.width), round(top * page.image.height),
                  round(right * page.image.width), round(bottom * page.image.height))
        crop = ImageOps.grayscale(page.image.crop(bounds))
        if min(crop.size) < 8 or crop.histogram()[:160].count(0) == 160:
            continue
        crop = ImageOps.expand(ImageOps.autocontrast(crop).resize((crop.width * 2, crop.height * 2)), 10, fill=255)
        result = ocr.run(crop, "-l", "fra+ara", "--psm", "7", "tsv", timeout=5)
        words = [row for row in csv.DictReader(io.StringIO(result), delimiter="\t", quoting=csv.QUOTE_NONE)
                 if row["level"] == "5" and row["text"].strip()]
        if len(words) != 1 or float(words[0]["conf"]) < 65:
            continue
        text = words[0]["text"].strip()
        proof = Evidence(page=page.page, text=text, box=(left, top, right, bottom), engine="tesseract", confidence=float(words[0]["conf"]))
        suggestion = field_value("quantity", text, proof)
        if suggestion.value is not None and re.fullmatch(r"[1-9]\d{0,8}(?:\.\d{1,6})?", suggestion.value):
            line["quantity"] = suggestion
            count += 1
    return count
