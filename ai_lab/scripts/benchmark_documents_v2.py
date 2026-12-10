"""Reproducible paired document extraction campaigns on verified synthetic data."""

import argparse
import csv
import hashlib
import json
import platform
import resource
import subprocess
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

from evaluate_documents import MEDIA, equal
from validate_dataset import validate

from app.modules.documents.decode import pages
from app.modules.documents.engines import Tesseract
from app.modules.documents.extract import StructuredExtractor
from app.modules.documents.process import ProcessingError
from app.modules.documents.schemas import HeaderValues
from ai_lab.document_experiments.contracts import LabExtraction, LabPageInfo, laboratory_result
from ai_lab.document_experiments.fusion import align_results, second_pass
from ai_lab.document_experiments.improve import improved_pages, recover_quantities
from ai_lab.document_experiments.llama import InferenceError, LlamaServer
from ai_lab.document_experiments.multimodal import multimodal_page
from ai_lab.document_experiments.ppocr import PPOCR
from ai_lab.document_experiments.provenance import verify_cell
from ai_lab.document_experiments.scoring import aggregate, score
from ai_lab.document_experiments.structured import empty_group, follow_source, merge_header

CLASSIC = ("baseline", "geometry", "geometry-tables", "deterministic")


class VideoMemory:
    def __init__(self, enabled):
        self.start_used = self.peak = None
        self.stop = Event()
        self.thread = None
        if enabled:
            self.start_used = self.peak = self.sample()
            self.thread = Thread(target=self.watch, daemon=True)
            self.thread.start()

    @staticmethod
    def sample():
        reply = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True, timeout=3)
        return int(reply.splitlines()[0])

    def watch(self):
        while not self.stop.wait(.35):
            try:
                self.peak = max(self.peak, self.sample())
            except (OSError, ValueError, subprocess.SubprocessError):
                return

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=4)


@dataclass
class Observation:
    extraction: LabExtraction
    line_pages: list[int] = field(default_factory=list)
    transcripts: list[str] | None = None
    seconds: float = 0
    pages: list = field(default_factory=list, repr=False)
    details: dict = field(default_factory=dict)


def document_source(record, manifest):
    asset = record["assets"][0]
    return manifest.parent / asset["path"], MEDIA[asset["media_type"]]


def classic(path, kind, mode, ocr, *, ppocr=None):
    started = perf_counter()
    parse = StructuredExtractor()
    found, text, positions, labels = [], [], [], {}
    touched = recovered = 0
    if mode == "baseline" or ppocr:
        source = pages(path, kind, 12, 18_000_000, ppocr or ocr, force_ocr=bool(ppocr))
    else:
        source = improved_pages(path, kind, ocr, perspective=mode == "deterministic")
    for page, seconds in source:
        began = perf_counter()
        old = len(parse.result.lines)
        parse.add(page, seconds)
        if mode in {"geometry-tables", "deterministic"}:
            try:
                recovered += recover_quantities(parse, page, ocr, old)
            except ProcessingError:
                touched += 1
        parse.result.pages[-1].seconds += perf_counter() - began
        positions.extend([page.page] * (len(parse.result.lines) - old))
        if ppocr:
            labels[page.page] = "ppocr"
        text.append(page.transcription())
        found.append(page)
    return Observation(laboratory_result(parse.result, labels), positions, text,
                       perf_counter() - started, found, {"recovered_quantities": recovered, "roi_failures": touched})


def attach_evidence(extraction, positions, source, model):
    for name, candidate in extraction.header.items():
        original = source.extraction.header[name]
        if candidate.value is not None and equal(name, candidate.value, original.value):
            extraction.header[name] = follow_source(candidate, original, model)
    for old, new in align_results(source.extraction, extraction, source.line_pages, positions).items():
        initial_line = source.extraction.lines[old]
        anchor = next((proof for key in ("reference", "description") for proof in initial_line[key].evidence if proof.box), None)
        page = next((page for page in source.pages if anchor and page.page == anchor.page), None)
        for name, candidate in extraction.lines[new].items():
            original = initial_line[name]
            if candidate.value is not None and equal(name, candidate.value, original.value):
                extraction.lines[new][name] = follow_source(candidate, original, model)
            elif page is not None and original.state == "MISSING" and candidate.value is not None:
                extraction.lines[new][name] = verify_cell(page, anchor, name, candidate)


def inferred(source, server, table_only):
    started = perf_counter()
    header, lines, infos, transcripts, positions, traces = empty_group(HeaderValues.model_fields), [], [], [], [], []
    invalid = 0
    failures = []
    for page in source.pages:
        began = perf_counter()
        try:
            result, transcript, trace, info = multimodal_page(server, page, table_only=table_only)
        except InferenceError as error:
            result, transcript, trace = None, None, {"error": str(error).split(":", 1)[0]}
            failures.append(trace["error"])
            info = LabPageInfo(page=page.page, engine=server.model, width=page.image.width, height=page.image.height,
                               seconds=perf_counter()-began)
        traces.append(trace)
        infos.append(info)
        transcripts.append(transcript)
        if result is None:
            invalid += 1
        else:
            values, items = result
            merge_header(header, values)
            lines.extend(items)
            positions.extend([page.page] * len(items))
    extraction = LabExtraction(header=header, lines=lines, pages=infos)
    attach_evidence(extraction, positions, source, server.model)
    text = transcripts if transcripts and any(item is not None for item in transcripts) else None
    if text is not None:
        text = [item or "" for item in text]
    return Observation(extraction, positions, text, perf_counter() - started, details={
        "traces": traces, "invalid_pages": invalid, "inference_pages": len(infos), "failures": failures,
    })


def fused(first: Observation, second: Observation):
    def request():
        if second.details.get("invalid_pages"):
            raise InferenceError(next(iter(second.details.get("failures", [])), "INVALID_MODEL_OUTPUT"))
        return second.extraction, second.line_pages

    result, conflicts, reasons, fallback = second_pass(first.extraction, first.line_pages, request)
    if reasons:
        duration = {page.page: page.seconds for page in second.extraction.pages}
        result = result.model_copy(update={"pages": [page.model_copy(update={
            "seconds": page.seconds + duration.get(page.page, 0),
        }) for page in first.extraction.pages]})
    return Observation(result, first.line_pages, first.transcripts,
                       first.seconds + (second.seconds if reasons else 0), details={
                           "triggered": int(bool(reasons)), "trigger_opportunities": 1,
                           "reasons": reasons, "conflicts": conflicts, "fallback": fallback,
                       })


def memory_peak():
    path = Path("/sys/fs/cgroup/memory.peak")
    return int(path.read_text()) / 1024**2 if path.is_file() else None


def output_row(record, mode, observation, load, model_rss, video):
    data = record["data"]
    obs = observation
    counts, errors, page_text = score(record, obs.extraction, obs.line_pages, obs.transcripts)
    counts.update({key: obs.details[key] for key in ("invalid_pages", "inference_pages", "triggered", "trigger_opportunities")
                   if key in obs.details})
    return {
        "id": record["id"], "mode": mode, "language": record["language"], "format": data["format"],
        "quality": data["quality"], "line_count": len(data["lines"]), "variant": data["variant"],
        "engine": "+".join(sorted({page.engine for page in obs.extraction.pages})), "seconds": obs.seconds,
        "model_load_seconds": load, "model_peak_rss_mib": model_rss, "video_used_mib": video.peak,
        "video_baseline_mib": video.start_used, "container_peak_mib": memory_peak(),
        "python_peak_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "child_peak_mib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024,
        "pages": [{**page.model_dump(), **item} for page, item in zip(obs.extraction.pages, page_text, strict=True)],
        "counts": counts, "errors": errors, "details": obs.details, "extraction": obs.extraction.model_dump(),
        "transcriptions": obs.transcripts,
    }


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_results(out, options, rows):
    dims = ((), ("language",), ("format",), ("quality",), ("engine",), ("line_count",), ("language", "format"))
    groups = defaultdict(list)
    for row in rows:
        for dimension in dims:
            groups[(row["mode"], *((label, str(row[label])) for label in dimension))].append(row)
    summary = [{"mode": group[0], "stratum": dict(group[1:]), **aggregate(items)} for group, items in groups.items()]
    target = out.with_suffix(".json")
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps({"run": options, "summary": summary, "documents": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)
    with out.with_suffix(".csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[name for name in summary[0] if name != "counts"])
        writer.writeheader()
        writer.writerows({**{name: value for name, value in row.items() if name != "counts"}, "stratum": json.dumps(row["stratum"])} for row in summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--split", choices=["train", "test"], required=True)
    cli.add_argument("--stage", choices=["classic", "ppocr", "paddle-vl", "qwen-vl"], required=True)
    cli.add_argument("--model-path", type=Path)
    cli.add_argument("--llama-runtime", type=Path)
    cli.add_argument("--threads", type=int, choices=range(1, 9), default=4)
    cli.add_argument("--timeout", type=int, default=75, choices=range(15, 181), metavar="SECONDS")
    cli.add_argument("--ids", nargs="+")
    cli.add_argument("--gpu-layers", type=int, default=0)
    cli.add_argument("--table-only", action="store_true")
    cli.add_argument("--protocol", type=Path, required=True)
    args = cli.parse_args()
    validate(args.manifest)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest["origin"] != "synthetic" or manifest["dataset_id"] not in {"stockpilot-phase2a1-documents", "stockpilot-phase2a2-challenge"}:
        cli.error("Seuls les deux corpus documentaires synthétiques sont autorisés.")
    protocol = json.loads(args.protocol.read_text(encoding="utf-8"))
    if manifest["dataset_id"] == protocol["held_out"]["dataset"] and digest(args.manifest) != protocol["held_out"]["manifest_sha256"]:
        cli.error("L’empreinte du manifeste final diffère du protocole gelé.")
    if args.split == "train" and manifest["dataset_id"] != "stockpilot-phase2a1-documents":
        cli.error("Configurer les moteurs uniquement sur les six pièces de développement historiques.")
    if args.stage != "classic" and (not args.model_path or not (args.model_path / "verified.json").is_file()):
        cli.error("Modèle et liste locale des empreintes requis.")
    if args.stage in {"paddle-vl", "qwen-vl"} and not args.llama_runtime:
        cli.error("Runtime llama.cpp requis.")
    records = [json.loads(line) for line in (args.manifest.parent / manifest["records"]).read_text(encoding="utf-8").splitlines()]
    records = [item for item in records if item["split"] == args.split and (not args.ids or item["id"] in args.ids)]
    if not records or args.ids and set(args.ids) != {item["id"] for item in records}:
        cli.error("Sélection absente ou hors du split autorisé.")
    load = None
    video = VideoMemory(bool(args.gpu_layers))
    with ExitStack() as resources:
        resources.callback(video.close)
        server, ppocr = None, None
        if args.stage == "ppocr":
            began = perf_counter()
            ppocr = PPOCR(args.model_path, args.threads)
            load = perf_counter() - began
        elif args.stage != "classic":
            server = resources.enter_context(LlamaServer(args.stage, args.model_path, args.llama_runtime, args.threads,
                                                         args.timeout, gpu_layers=args.gpu_layers))
            load = server.load_seconds
        options = {"manifest_sha256": digest(args.manifest), "dataset": manifest["dataset_id"], "split": args.split,
                   "stage": args.stage, "platform": platform.platform(), "python": platform.python_version(),
                   "device": server.effective_device() if server else "cpu", "threads": args.threads, "timeout": args.timeout,
                   "table_only": args.table_only, "ids": [item["id"] for item in records],
                   "cost": {"currency": None, "value": None, "reason": "local; energie non mesuree"},
                   "paddle_runtime": ("PaddlePaddle 3.2.0 / PaddleOCR 3.3.1" if ppocr else None),
                   "vision_runtime": ("llama.cpp b13070" if server else None),
                   "weights": json.loads((args.model_path / "verified.json").read_text(encoding="utf-8")) if args.model_path else [],
                   "protocol_sha256": digest(args.protocol), "benchmark_sha256": digest(Path(__file__)),
                   "code_sha256": {path.name: digest(path) for path in sorted(Path('/app/ai_lab/document_experiments').glob('*.py'))}}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        ocr = Tesseract("tesseract", 40)
        rows = []
        for record in records:
            path, kind = document_source(record, args.manifest)
            if server:
                first = classic(path, kind, "deterministic", ocr)
                candidate = inferred(first, server, args.table_only)
                outcome = [(args.stage, candidate), ("hybrid-" + args.stage, fused(first, candidate))]
            elif ppocr:
                guess = classic(path, kind, "ppocr", ocr, ppocr=ppocr)
                first = classic(path, kind, "deterministic", ocr)
                outcome = [("ppocr", guess), ("hybrid-ppocr", fused(first, guess))]
            else:
                modes = CLASSIC if args.split == "train" else ("baseline", "deterministic")
                outcome = [(mode, classic(path, kind, mode, ocr)) for mode in modes]
            for mode, observation in outcome:
                rows.append(output_row(record, mode, observation, load, server.peak_rss_mib() if server else None, video))
            write_results(args.output, options, rows)
            print(f"{record['id']}: {', '.join(f'{mode}={item.seconds:.2f}s' for mode, item in outcome)}", flush=True)


if __name__ == "__main__":
    main()
