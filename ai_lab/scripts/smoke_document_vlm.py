"""Smoke test a single published checkpoint on an approved synthetic dev page."""

import argparse
import json
from contextlib import closing
from pathlib import Path
from time import perf_counter

from app.modules.documents.engines import open_pdf, render_pdf
from ai_lab.document_experiments.llama import LlamaServer, MODEL_FILES
from ai_lab.document_experiments.structured import QWEN_PROMPT, ReadPage, parse_response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", choices=MODEL_FILES)
    parser.add_argument("source", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--gpu-layers", type=int, default=0)
    parser.add_argument("--table-only", action="store_true")
    args = parser.parse_args()
    if args.source.name not in {"fictif-dev-ar-scan.pdf", "fictif-dev-fr-scan.pdf"}:
        parser.error("Choisir un des PDF de développement autorisés pour le smoke test.")
    with open_pdf(args.source, 12, 18_000_000) as pdf, closing(pdf[0]) as page, closing(render_pdf(page, 18_000_000)) as rendered:
        image = rendered.to_pil().convert("RGB")
    with LlamaServer(args.candidate, args.models, args.runtime, 4, 100, gpu_layers=args.gpu_layers) as model:
        started = perf_counter()
        if args.candidate == "paddle-vl":
            table_image = image.crop((0, round(image.height * .30), image.width, round(image.height * .49)))
            if args.table_only:
                reply, finish, usage = model.predict(table_image, "Table Recognition:", max_tokens=340)
                table = reply
            else:
                reply, finish, usage = model.predict(image, "OCR:", max_tokens=640)
                table, _, _ = model.predict(table_image, "Table Recognition:", max_tokens=340)
        else:
            reply, finish, usage = model.predict(image, QWEN_PROMPT, schema=ReadPage.model_json_schema(), max_tokens=1100)
            parse_response(reply)
            table = None
        print(json.dumps({"model": args.candidate, "device": model.effective_device(), "load_seconds": model.load_seconds, "inference_seconds": perf_counter() - started,
                          "peak_rss_mib": model.peak_rss_mib(), "finish": finish, "usage": usage,
                          "output": reply, "table": table}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
