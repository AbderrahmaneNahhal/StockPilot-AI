"""Run only the deterministic Phase 2A.2 extractor on the new PDFs."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from app.modules.documents.engines import Tesseract
from benchmark_documents_v2 import classic


def run(original, destination):
    data = original.read_bytes()
    manifest = json.loads(data)
    if manifest["dataset"] != "stockpilot-commercial-matching-v1":
        raise ValueError("Cette extraction est réservée aux nouvelles pièces synthétiques.")
    rows = {}
    engine = Tesseract("tesseract", timeout=40)
    for case in manifest["documents"]:
        path = original.parent / Path(case["path"]).name
        if sha256(path.read_bytes()).hexdigest() != case["sha256"]:
            raise ValueError(f"Empreinte différente pour {case['id']}.")
        output = classic(path, "PDF", "deterministic", engine)
        centers = []
        for line in output.extraction.lines:
            boxes = [proof.box for field in line.values() for proof in field.evidence if proof.box]
            centers.append(median((box[1] + box[3]) / 2 for box in boxes) if boxes else None)
        rows[case["id"]] = {"values": output.extraction.values().model_dump(mode="json"),
                            "seconds": output.seconds, "line_pages": output.line_pages, "line_centers_y": centers}
        print(f"{case['id']} · {len(output.line_pages)} lignes · {output.seconds:.2f} s", flush=True)
    destination.write_text(json.dumps({"manifest_sha256": sha256(data).hexdigest(), "documents": rows},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.manifest, args.output)
