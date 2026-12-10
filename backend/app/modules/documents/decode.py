"""Entry point for the bounded document subprocess and the evaluation lab."""

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from time import perf_counter

from app.modules.documents.engines import (
    OcrEngine, Tesseract, TextPage, native_tokens, open_image, open_pdf, render_pdf, usable,
)
from app.modules.documents.extract import StructuredExtractor
from app.modules.documents.process import ProcessingError

ERRORS = {
    "OCR_FAILED": "Le moteur OCR n’a pas pu analyser cette pièce.",
    "OCR_TIMEOUT": "Le moteur OCR a dépassé le délai autorisé pour une page.",
    "TIMEOUT": "Le traitement a dépassé le délai autorisé pour le document.",
    "INVALID_FILE": "Le document est illisible ou son intégrité est altérée.",
    "LIMITS": "Le document dépasse les limites de résolution ou de pages.",
    "INTERRUPTED": "Le traitement a été interrompu avant sa publication.",
    "PROCESS_FAILED": "Le processus documentaire s’est terminé de façon inattendue.",
    "ACCESS_REVOKED": "Le compte à l’origine du document ne dispose plus des droits requis.",
}


def pages(path: Path, kind: str, max_pages: int, max_pixels: int, ocr: OcrEngine, *, force_ocr: bool = False) -> Iterator[tuple[TextPage, float]]:
    if kind != "PDF":
        started = perf_counter()
        yield ocr.recognize(open_image(path, kind, max_pixels), 1), perf_counter() - started
        return
    with open_pdf(path, max_pages, max_pixels) as pdf:
        for index in range(len(pdf)):
            started = perf_counter()
            with closing(pdf[index]) as page, closing(render_pdf(page, max_pixels)) as bitmap:
                image = bitmap.to_pil().convert("RGB")
                tokens = [] if force_ocr else native_tokens(page, bitmap)
            result = TextPage(index + 1, "pdfium", tokens, image) if usable(tokens) else ocr.recognize(image, index + 1)
            yield result, perf_counter() - started


def publish(path: Path, value: str) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def sync_directory(path: Path) -> None:
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def decode(args: argparse.Namespace) -> None:
    if args.action == "probe":
        if args.kind == "PDF":
            with open_pdf(args.source, args.max_pages, args.max_pixels) as pdf:
                count = len(pdf)
        else:
            open_image(args.source, args.kind, args.max_pixels)
            count = 1
        publish(args.output, str(count))
        return
    with args.source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != args.sha256:
            raise ProcessingError("INVALID_FILE")
    extractor = StructuredExtractor()
    engine = Tesseract(args.tesseract, args.ocr_timeout)
    for page, elapsed in pages(args.source, args.kind, args.max_pages, args.max_pixels, engine):
        with (args.output / f"page-{page.page}.png").open("xb") as stream:
            page.image.save(stream, format="PNG")
            stream.flush()
            os.fsync(stream.fileno())
        extractor.add(page, elapsed)
        publish(args.output / "progress.json", str(page.page))
    publish(args.output / "result.json", extractor.result.model_dump_json())
    sync_directory(args.output)
    sync_directory(args.output.parent)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["probe", "process"])
    parser.add_argument("source", type=Path)
    parser.add_argument("kind", choices=["PDF", "PNG", "JPEG"])
    parser.add_argument("output", type=Path)
    parser.add_argument("max_pages", type=int)
    parser.add_argument("max_pixels", type=int)
    parser.add_argument("sha256", nargs="?")
    parser.add_argument("tesseract", nargs="?", default="tesseract")
    parser.add_argument("ocr_timeout", nargs="?", type=int, default=40)
    args = parser.parse_args()
    if os.name == "posix":
        import resource

        address_space = (400 if args.action == "probe" else 850) * 1024 ** 2
        resource.setrlimit(resource.RLIMIT_AS, (address_space, address_space))
        resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024 ** 2, 32 * 1024 ** 2))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        decode(args)
    except Exception as error:
        code = error.code if isinstance(error, ProcessingError) else "INVALID_FILE"
        if args.action == "process":
            publish(args.output / "error.json", json.dumps(code))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
