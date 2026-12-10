"""Compare the production documentary baseline and forced OCR on a frozen dataset."""

import argparse
import csv
import hashlib
import json
import math
import platform
import subprocess
import sys
import unicodedata
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter

import pypdfium2 as pdfium
from PIL import __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[2]
if (ROOT / "backend").is_dir():
    sys.path.insert(0, str(ROOT / "backend"))

from app.modules.documents.decode import pages
from app.modules.documents.engines import Tesseract
from app.modules.documents.extract import DECIMAL_KEYS, StructuredExtractor
from validate_dataset import validate

CRITICAL = {"number", "date", "total_excl_tax", "tax", "total_incl_tax", "reference", "quantity", "packaging", "unit_price", "amount"}
MEDIA = {"application/pdf": "PDF", "image/png": "PNG", "image/jpeg": "JPEG"}


def edit_distance(left, right):
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def equal(field, expected, predicted):
    if expected is None or predicted is None:
        return expected == predicted
    if field in DECIMAL_KEYS:
        return Decimal(expected) == Decimal(predicted)
    return normalized(expected) == normalized(predicted)


def align(expected, predicted, truth_pages, predicted_pages):
    """One-to-one. Prefer equal SKU on the same page, then similar descriptions there."""
    candidates = []
    for i, actual in enumerate(expected):
        for j, guess in enumerate(predicted):
            if not predicted_pages[j] or truth_pages[i] != predicted_pages[j]:
                continue
            a = normalized(actual["description"] or "").casefold()
            b = normalized(guess["description"] or "").casefold()
            similarity = 1 - edit_distance(a, b) / max(len(a), len(b), 1)
            sku = actual["reference"] == guess["reference"]
            if sku or similarity >= 0.8:
                candidates.append((not sku, -similarity, abs(i - j), i, j))
    aligned, used = {}, set()
    for _, _, _, i, j in sorted(candidates):
        if i not in aligned and j not in used:
            aligned[i] = j
            used.add(j)
    return aligned


def metrics(record, extraction, transcriptions):
    truth = record["data"]["business"]
    values = extraction.values().model_dump(mode="json")
    truth_pages = [line["page"] for line in record["data"]["lines"]]
    predicted_pages = [next((p.page for field in line.values() for p in field.evidence), None) for line in extraction.lines]
    aligned = align(truth["lines"], values["lines"], truth_pages, predicted_pages)
    counts = defaultdict(int)
    errors = []
    page_text = []
    for actual, predicted in zip(record["data"]["transcriptions"], transcriptions, strict=True):
        a, b = normalized(actual), normalized(predicted)
        page_text.append({"cer_edits": edit_distance(a, b), "cer_n": len(a),
                          "wer_edits": edit_distance(a.split(), b.split()), "wer_n": len(a.split())})
    for row in page_text:
        for key, value in row.items():
            counts[key] += value

    def fields(actual, predicted, row=None):
        for field, expect in actual.items():
            guess = predicted.get(field)
            correct = equal(field, expect, guess)
            if expect is not None:
                for label in ("field", field):
                    counts[f"{label}_n"] += 1
                    counts[f"{label}_correct"] += int(correct)
                counts["missing"] += int(guess is None)
            if field in CRITICAL and (expect is not None or guess is not None):
                counts["critical_n"] += 1
                counts["critical_wrong"] += int(guess is not None and not correct)
                counts["critical_missing"] += int(expect is not None and guess is None)
            if not correct:
                errors.append({"line": row, "field": field, "expected": expect, "predicted": guess})

    fields(truth["header"], values["header"])
    for index, line in enumerate(truth["lines"]):
        fields(line, values["lines"][aligned[index]] if index in aligned else {}, index + 1)
    for index in set(range(len(values["lines"]))) - set(aligned.values()):
        fields(dict.fromkeys(values["lines"][index]), values["lines"][index], f"extra:{index + 1}")
    counts.update(tp=len(aligned), fp=len(values["lines"]) - len(aligned), fn=len(truth["lines"]) - len(aligned))
    return dict(counts), errors, page_text


def run_case(record, manifest, mode, executable):
    root = manifest.parent
    asset = record["assets"][0]
    engine = Tesseract(executable, 40, preprocess=mode != "ocr_without_preprocessing")
    parser = StructuredExtractor()
    transcripts = []
    began = perf_counter()
    for page, seconds in pages(root / asset["path"], MEDIA[asset["media_type"]], 12, 18_000_000, engine, force_ocr=mode.startswith("ocr_")):
        parser.add(page, seconds)
        transcripts.append(page.transcription())
    elapsed = perf_counter() - began
    memory = {}
    if sys.platform.startswith("linux"):
        import resource

        memory = {"python_peak_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                  "child_peak_mib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024}
    scores, errors, page_scores = metrics(record, parser.result, transcripts)
    return {
        "id": record["id"], "language": record["language"], "format": record["data"]["format"], "quality": record["data"]["quality"],
        "document_type": record["data"]["document_type"], "variant": record["data"]["variant"],
        "line_count": len(record["data"]["lines"]), "mode": mode, "seconds": elapsed, **memory,
        "engine": "+".join(sorted({page.engine for page in parser.result.pages})),
        "pages": [{**item.model_dump(), **score, "predicted_text": transcript} for item, score, transcript in zip(parser.result.pages, page_scores, transcripts)],
        "counts": scores, "errors": errors,
    }


def divided(n, d):
    return round(n / d, 6) if d else None


def summarize(rows):
    counts = defaultdict(int)
    seconds = sorted(row["seconds"] for row in rows)
    page_seconds = sorted(page["seconds"] for row in rows for page in row["pages"])
    for row in rows:
        for key, value in row["counts"].items():
            counts[key] += value
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return {
        "documents": len(rows), "pages": len(page_seconds), "cer": divided(counts["cer_edits"], counts["cer_n"]),
        "wer": divided(counts["wer_edits"], counts["wer_n"]),
        "precision": divided(tp, tp + fp) if tp + fp else 0, "recall": divided(tp, tp + fn),
        "f1": divided(2 * tp, 2 * tp + fp + fn), "fields": divided(counts["field_correct"], counts["field_n"]),
        **{f"{field}_accuracy": divided(counts[f"{field}_correct"], counts[f"{field}_n"]) for field in ("reference", "quantity", "packaging", "amount", "unit_price", "discount", "total_excl_tax", "tax", "total_incl_tax", "number", "date", "supplier", "currency", "document_type", "description")},
        "missing_rate": divided(counts["missing"], counts["field_n"]), "critical_error_rate": divided(counts["critical_wrong"], counts["critical_n"]),
        "critical_failure_rate": divided(counts["critical_wrong"] + counts["critical_missing"], counts["critical_n"]),
        "median_seconds": median(seconds), "p95_seconds": seconds[math.ceil(.95 * len(seconds)) - 1],
        "median_page_seconds": median(page_seconds), "p95_page_seconds": page_seconds[math.ceil(.95 * len(page_seconds)) - 1],
        "python_peak_mib": max((row.get("python_peak_mib", 0) for row in rows), default=0) or None,
        "child_peak_mib": max((row.get("child_peak_mib", 0) for row in rows), default=0) or None,
        "counts": dict(counts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--split", choices=["train", "validation", "calibration", "test"], default="test")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--tesseract", default="tesseract")
    parser.add_argument("--case", nargs=2, metavar=("ID", "MODE"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    records = [json.loads(item) for item in (manifest.parent / "examples.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.case:
        record = next(record for record in records if record["id"] == args.case[0])
        print(json.dumps(run_case(record, manifest, args.case[1], args.tesseract)))
        return
    if not args.output:
        parser.error("--output requis")
    validate(manifest)
    args.output.mkdir(parents=True, exist_ok=True)
    cases = []
    for record in (item for item in records if item["split"] == args.split):
        modes = ["baseline"]
        if record["data"]["format"] in {"native", "hybrid"}:
            modes.append("ocr_forced")
        if args.split == "train" and record["data"]["format"] != "native":
            modes.append("ocr_without_preprocessing")
        for mode in modes:
            result = subprocess.run([sys.executable, __file__, str(manifest), "--case", record["id"], mode,
                                     "--tesseract", args.tesseract], capture_output=True, check=True, text=True, timeout=180)
            cases.append(json.loads(result.stdout))
    groups = defaultdict(list)
    for row in cases:
        for dimensions in ((), ("language",), ("format",), ("quality",), ("line_count",), ("engine",), ("document_type",), ("language", "format"), ("language", "engine")):
            groups[(row["mode"], *((key, str(row[key])) for key in dimensions))].append(row)
        if row["format"] in {"native", "hybrid"} and row["mode"] in {"baseline", "ocr_forced"}:
            groups[(row["mode"], ("comparison", "paired_native_or_hybrid"))].append(row)
    summary = [{"mode": group[0], "stratum": dict(group[1:]), **summarize(rows)} for group, rows in groups.items()]
    version = subprocess.check_output([args.tesseract, "--version"], text=True).splitlines()[0]
    languages = subprocess.check_output([args.tesseract, "--list-langs"], text=True).splitlines()
    folder = Path(languages[0].split('"')[1]) if '"' in languages[0] else None
    traineddata = {name: hashlib.sha256((folder / f"{name}.traineddata").read_bytes()).hexdigest()
                   for name in ("fra", "ara", "osd") if folder and (folder / f"{name}.traineddata").is_file()}
    report = {"split": args.split, "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
              "versions": {"python": platform.python_version(), "platform": platform.platform(), "pdfium": str(pdfium.PDFIUM_INFO),
                           "pypdfium2": str(pdfium.PYPDFIUM_INFO), "pillow": pillow_version, "ocr": version,
                           "traineddata_sha256": traineddata}, "summary": summary, "documents": cases}
    (args.output / f"{args.split}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (args.output / f"{args.split}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[key for key in summary[0] if key != "counts"])
        writer.writeheader()
        for row in summary:
            writer.writerow({**{key: value for key, value in row.items() if key != "counts"}, "stratum": json.dumps(row["stratum"])})
    print(f"{len(cases)} analyses · {args.output}")


if __name__ == "__main__":
    main()
