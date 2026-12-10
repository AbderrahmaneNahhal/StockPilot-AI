"""Publish auditable compact metrics. Raw model replies stay in the ignored results directory."""

import argparse
import csv
import json
from pathlib import Path


def export(files, output):
    runs, summary, documents = [], [], []
    for path in files:
        result = json.loads(path.read_text(encoding="utf-8-sig"))
        name = path.stem
        runs.append({"campaign": name, **result["run"]})
        for row in result["summary"]:
            examples = [item for item in result["documents"] if item["mode"] == row["mode"]
                        and all(str(item[key]) == value for key, value in row["stratum"].items())]
            video = [item["video_used_mib"] for item in examples if item.get("video_used_mib") is not None]
            summary.append({"campaign": name, "device": result["run"]["device"], **row,
                            "video_peak_mib_sampled": max(video) if video else None})
        for row in result["documents"]:
            fields = {"header": row["extraction"]["header"], "lines": row["extraction"]["lines"]}
            evidence = [value for group in [fields["header"], *fields["lines"]] for item in group.values() for value in item["evidence"]]
            details = row["details"]
            documents.append({"campaign": name, **{key: value for key, value in row.items()
                              if key not in {"transcriptions", "extraction", "details"}},
                              "evidence_example": evidence[0] if evidence else None,
                              "details": {key: value for key, value in details.items() if key != "traces" and key != "conflicts"},
                              "conflict_count": sum(item["kind"] == "conflict" for item in details.get("conflicts", [])),
                              "conflict_example": next((item for item in details.get("conflicts", []) if item["kind"] == "conflict"), None)})
    output.mkdir(parents=True, exist_ok=True)
    (output / "comparaison.json").write_text(json.dumps({"runs": runs, "summary": summary, "documents": documents},
                                                        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (output / "comparaison.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[name for name in summary[0] if name != "counts"])
        writer.writeheader()
        writer.writerows({**{name: value for name, value in row.items() if name != "counts"}, "stratum": json.dumps(row["stratum"])} for row in summary)
    with (output / "documents.csv").open("w", newline="", encoding="utf-8") as stream:
        names = ("campaign", "id", "mode", "language", "format", "quality", "line_count", "engine", "seconds",
                 "critical_wrong", "critical_missing", "field_n", "field_correct", "line_complete", "lines_expected",
                 "joint_correct", "joint_expected", "invented", "predicted", "with_evidence", "correct_evidence", "invalid_pages",
                 "triggered", "conflict_count", "fallback")
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        for row in documents:
            values = {**row, **row["counts"], **row["details"]}
            writer.writerow({key: values.get(key) for key in names})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    export(args.files, args.output)


if __name__ == "__main__":
    main()
