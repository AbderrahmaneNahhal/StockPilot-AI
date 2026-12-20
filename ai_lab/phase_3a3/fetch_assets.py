"""Explicitly fetch or verify the two locked public GGUF files in the ignored cache."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import subprocess


def valid(path, model):
    if not path.is_file() or path.stat().st_size != model["bytes"]:
        return False
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest() == model["sha256"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="Download missing public files only.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    lock = json.loads((root / "ai_lab/configs/phase_3a3/model-lock.json").read_text(encoding="utf8"))
    directory = root / ".cache/phase3a3/models"
    directory.mkdir(parents=True, exist_ok=True)
    for model in lock["models"]:
        target = directory / model["file"]
        if not valid(target, model):
            if target.exists() or not args.download:
                raise SystemExit(f"Absent ou empreinte différente : {target.name}")
            temporary = target.with_suffix(".gguf.part")
            url = f"https://huggingface.co/{model['repository']}/resolve/{model['revision']}/{model['file']}"
            subprocess.run(["curl.exe", "--location", "--fail", "--retry", "2", "--connect-timeout", "20",
                            "--output", str(temporary), url], check=True)
            if not valid(temporary, model):
                raise SystemExit(f"Empreinte invalide : {temporary.name}")
            temporary.replace(target)
        print(f"{model['id']}: {model['bytes']} octets, SHA-256 conforme")


if __name__ == "__main__":
    main()
