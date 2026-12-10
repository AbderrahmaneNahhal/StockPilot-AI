"""Run a bounded PP-OCRv5 smoke test on a development fixture."""

import argparse
import json
import resource
from pathlib import Path
from time import perf_counter

from app.modules.documents.decode import pages
from app.modules.documents.extract import StructuredExtractor
from ai_lab.document_experiments.contracts import laboratory_result
from ai_lab.document_experiments.ppocr import PPOCR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("models", type=Path)
    args = parser.parse_args()
    if args.source.name != "fictif-dev-ar-scan.pdf":
        parser.error("Le smoke test attend le PDF de développement arabe.")
    started = perf_counter()
    model = PPOCR(args.models, threads=2)
    loaded = perf_counter() - started
    extraction = StructuredExtractor()
    transcription = []
    for page, seconds in pages(args.source, "PDF", 12, 18_000_000, model, force_ocr=True):
        extraction.add(page, seconds)
        transcription.append(page.transcription())
    if not any(transcription):
        raise RuntimeError("Aucun texte prédit par PP-OCRv5.")
    print(json.dumps({"load_seconds": loaded, "total_seconds": perf_counter() - started,
                      "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                      "transcription": transcription, "extraction": laboratory_result(extraction.result, {1: "ppocr"}).model_dump()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
