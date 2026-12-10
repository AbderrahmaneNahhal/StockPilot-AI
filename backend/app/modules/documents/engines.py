import csv
import io
import math
import re
import subprocess
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Protocol

from PIL import Image, ImageOps

from app.modules.documents.process import ProcessingError
from app.modules.documents.schemas import Box, Engine

MAX_TOKENS = 2500
MAX_DIMENSION = 12000
OCR_SIDE = 2300


@dataclass(frozen=True)
class Token:
    text: str
    box: Box
    confidence: float | None = None


def envelope(tokens: list[Token]) -> Box:
    return (
        min(token.box[0] for token in tokens), min(token.box[1] for token in tokens),
        max(token.box[2] for token in tokens), max(token.box[3] for token in tokens),
    )


def token_text(tokens: list[Token]) -> str:
    # PDF/OCR tokens have logical characters but are placed in visual order.
    # Reverse contiguous RTL words only, preserving the order of LTR columns.
    output = []
    rtl = []
    for token in tokens:
        if re.search(r"[\u0620-\u064a]", token.text):
            rtl.append(token.text)
        else:
            output.extend(reversed(rtl))
            rtl.clear()
            output.append(token.text)
    return " ".join([*output, *reversed(rtl)])


def token_groups(tokens: list[Token]) -> list[list[Token]]:
    groups: list[list[Token]] = [[]]
    for token in tokens:
        if token.text == "|":
            groups.append([])
            continue
        if groups[-1] and token.box[0] - groups[-1][-1].box[2] > max(0.02, (token.box[3] - token.box[1]) * 0.95):
            groups.append([])
        groups[-1].append(token)
    return groups


@dataclass
class TextPage:
    page: int
    engine: Engine
    tokens: list[Token]
    image: Image.Image

    def rows(self) -> list[list[Token]]:
        rows: list[list[Token]] = []
        baselines: list[float] = []
        # Bottom alignment handles mixed type sizes and Arabic ascenders.
        for token in sorted(self.tokens, key=lambda item: item.box[3]):
            top, bottom = token.box[1], token.box[3]
            tolerance = max(0.005, (bottom - top) * 0.63)
            if rows and bottom - baselines[-1] <= tolerance:
                rows[-1].append(token)
            else:
                rows.append([token])
                baselines.append(bottom)
        return [sorted(row, key=lambda item: item.box[0]) for row in rows]

    def transcription(self) -> str:
        return "\n".join(" ".join(token_text(group) for group in token_groups(row) if group) for row in self.rows())


class OcrEngine(Protocol):
    def recognize(self, image: Image.Image, page: int) -> TextPage: ...


def check_image_size(width: int, height: int, max_pixels: int) -> None:
    if not (0 < width <= MAX_DIMENSION and 0 < height <= MAX_DIMENSION and width * height <= max_pixels):
        raise ProcessingError("LIMITS")


def open_image(path: Path, kind: str, max_pixels: int) -> Image.Image:
    with Image.open(path, formats=[kind]) as source:
        check_image_size(*source.size, max_pixels)
        if getattr(source, "n_frames", 1) != 1:
            raise ProcessingError("INVALID_FILE")
        source.verify()
    with Image.open(path, formats=[kind]) as source:
        source.load()
        image = ImageOps.exif_transpose(source).convert("RGBA")
        image.thumbnail((OCR_SIDE, OCR_SIDE))
        white = Image.new("RGB", image.size, "white")
        white.paste(image, mask=image.getchannel("A"))
        return white


def open_pdf(path: Path, max_pages: int, max_pixels: int):
    import pypdfium2 as pdfium
    from pypdfium2 import raw

    pdf = pdfium.PdfDocument(path, autoclose=True)
    try:
        if not 1 <= len(pdf) <= max_pages:
            raise ProcessingError("LIMITS")
        if raw.FPDF_GetSecurityHandlerRevision(pdf) != -1:
            raise ProcessingError("INVALID_FILE")
        for index in range(len(pdf)):
            width, height = pdf.get_page_size(index)
            if not all(math.isfinite(value) and 0 < value <= MAX_DIMENSION for value in (width, height)):
                raise ProcessingError("LIMITS")
            # Bound page geometry at 144 DPI before any raster allocation.
            check_image_size(math.ceil(width * 2), math.ceil(height * 2), max_pixels)
        return pdf
    except BaseException:
        pdf.close()
        raise


def render_pdf(page, max_pixels: int):
    width, height = page.get_size()
    side = min(OCR_SIDE, math.isqrt(max_pixels))
    return page.render(scale=min(2.5, side / max(width, height)), may_draw_forms=False)


def bounded_box(x1: float, y1: float, x2: float, y2: float, width: int, height: int) -> Box:
    return (
        round(max(0, min(1, min(x1, x2) / width)), 5),
        round(max(0, min(1, min(y1, y2) / height)), 5),
        round(max(0, min(1, max(x1, x2) / width)), 5),
        round(max(0, min(1, max(y1, y2) / height)), 5),
    )


def native_tokens(page, bitmap) -> list[Token]:
    from pypdfium2 import raw

    with closing(page.get_textpage()) as textpage:
        if textpage.count_chars() > 18000:
            return []
        converter = bitmap.get_posconv(page)
        pieces = []
        tokens = []
        def word(parts: list[Token]) -> Token:
            string = "".join(piece.text for piece in parts)
            if re.search(r"[\ufb50-\ufdff\ufe70-\ufeff]", string):
                string = re.sub(r"[\ufb50-\ufdff\ufe70-\ufeff]+", lambda run: run[0][::-1], string)
                string = unicodedata.normalize("NFKC", string)
            return Token(string, envelope(parts))

        for index in range(textpage.count_chars()):
            char = chr(raw.FPDFText_GetUnicode(textpage, index))
            if char.isprintable() and not char.isspace():
                left, bottom, right, top = textpage.get_charbox(index)
                x1, y1 = converter.to_bitmap(left, bottom)
                x2, y2 = converter.to_bitmap(right, top)
                box = bounded_box(x1, y1, x2, y2, bitmap.width, bitmap.height)
                if box[0] < box[2] and box[1] < box[3]:
                    pieces.append(Token(char, box))
            elif pieces:
                tokens.append(word(pieces))
                pieces = []
        if pieces:
            tokens.append(word(pieces))
        return tokens[:MAX_TOKENS]


def usable(tokens: list[Token]) -> bool:
    text = "".join(token.text for token in tokens)
    return (
        len(text) >= 30 and len(tokens) >= 5
        and sum(char.isalnum() for char in text) / len(text) >= 0.55
        and sum(char == "\ufffd" or "\ue000" <= char <= "\uf8ff" for char in text) / len(text) <= 0.05
    )


class Tesseract:
    def __init__(self, executable: str, timeout: int, preprocess: bool = True):
        self.executable = executable
        self.timeout = timeout
        self.preprocess = preprocess

    def run(self, image: Image.Image, *args: str, timeout: int) -> str:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", dpi=(240, 240))
        try:
            reply = subprocess.run(
                [self.executable, "stdin", "stdout", *args], input=buffer.getvalue(),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, check=True,
            )
        except subprocess.TimeoutExpired:
            raise ProcessingError("OCR_TIMEOUT") from None
        except (OSError, subprocess.CalledProcessError):
            raise ProcessingError("OCR_FAILED") from None
        return reply.stdout.decode("utf-8", errors="replace")

    def recognize(self, image: Image.Image, page: int) -> TextPage:
        gray = ImageOps.grayscale(image)
        if self.preprocess:
            gray = ImageOps.autocontrast(gray, cutoff=0.5)
            angle = deskew_angle(gray)
            if angle:
                gray = gray.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
                image = image.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor="white")
        tokens = self.tokens(gray)
        if self.preprocess and (not tokens or median(token.confidence for token in tokens) < 55):
            try:
                orientation = self.run(gray, "-l", "osd", "--psm", "0", timeout=min(4, self.timeout))
            except ProcessingError:
                orientation = ""  # OSD commonly abstains on sparse documents.
            angle = re.search(r"^Rotate: (90|180|270)$", orientation, re.MULTILINE)
            confidence = re.search(r"^Orientation confidence: ([\d.]+)$", orientation, re.MULTILINE)
            if angle and confidence and float(confidence[1]) >= 5:
                candidate = self.tokens(gray.rotate(-int(angle[1]), expand=True))
                if candidate and (not tokens or median(t.confidence for t in candidate) > median(t.confidence for t in tokens)):
                    image = image.rotate(-int(angle[1]), expand=True)
                    tokens = candidate
        return TextPage(page, "tesseract", tokens, image)

    def tokens(self, image: Image.Image) -> list[Token]:
        # Sparse mode preserves individual cells. The baseline reassembles rows by geometry.
        tsv = self.run(image, "-l", "fra+ara", "--psm", "11", "tsv", timeout=self.timeout)
        tokens = []
        for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
            value = (row.get("text") or "").strip()
            if row.get("level") != "5" or not value:
                continue
            left, top, width, height = (int(row[key]) for key in ("left", "top", "width", "height"))
            confidence = float(row["conf"])
            if confidence >= 0:
                tokens.append(Token(value[:250], bounded_box(left, top, left + width, top + height, *image.size), confidence))
            if len(tokens) >= MAX_TOKENS:
                break
        return tokens


def deskew_angle(image: Image.Image) -> int:
    """Estimate small rotations by the strength of horizontal text rows."""
    thumbnail = image.copy()
    thumbnail.thumbnail((590, 720))
    width, height = thumbnail.size
    if width < 200 or height < 200:
        return 0
    center = thumbnail.crop((width // 8, height // 7, width * 7 // 8, height * 6 // 7))
    ink = center.point(lambda value: 255 if value < 125 else 0)

    def strength(angle: int) -> int:
        rotated = ink.rotate(angle, Image.Resampling.BILINEAR)
        profile = list(rotated.resize((1, rotated.height), Image.Resampling.BOX).getdata())
        return sum((b - a) ** 2 for a, b in zip(profile, profile[1:]))

    original = strength(0)
    score, angle = max((strength(angle), angle) for angle in (-8, -6, -4, -2, 2, 4, 6, 8))
    return angle if score > max(original * 1.18, 400) else 0
