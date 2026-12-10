"""Download and verify one locally selected experimental runtime or model family."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from urllib.request import Request, urlopen

LAB = Path(__file__).resolve().parents[1]
LOCK = LAB / "configs/phase_2a_2/models.json"


def verify(path: Path, size: int, sha256: str | None) -> str:
    if path.stat().st_size != size:
        raise ValueError(f"Taille inattendue pour {path.name}")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if sha256 and digest != sha256:
        raise ValueError(f"SHA-256 inattendu pour {path.name}")
    return digest


def fetch_file(url: str, path: Path, size: int, expected_hash: str | None) -> str:
    if path.is_file():
        return verify(path, size, expected_hash)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    with urlopen(Request(url, headers={"User-Agent": "StockPilot-Document-Lab"}), timeout=120) as reply, partial.open("wb") as output:
        consumed = 0
        while chunk := reply.read(1024 * 1024):
            consumed += len(chunk)
            if consumed > size:
                raise ValueError(f"Téléchargement au-delà de la taille publiée pour {path.name}")
            output.write(chunk)
    digest = verify(partial, size, expected_hash)
    partial.replace(path)
    return digest


def main():
    choices = json.loads(LOCK.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", choices=choices)
    parser.add_argument("--root", type=Path, default=LAB / "models" / "phase_2a_2")
    args = parser.parse_args()
    model = choices[args.candidate]
    root = args.root / args.candidate
    args.root.mkdir(parents=True, exist_ok=True)
    if not model.get("repositories"):
        artifacts = model.get("artifacts") or [[model["url"], model["size"], model["sha256"]]]
        for url, size, sha256 in artifacts:
            filename = url.rsplit("/", 1)[-1]
            print(f"Vérification de {filename} ({size:,} octets)", flush=True)
            print(fetch_file(url, root / filename, size, sha256), filename, flush=True)
        return
    size = sum(record[0] for item in model["repositories"] for record in item["files"].values())
    print(f"{args.candidate}: {size:,} octets pour la famille complète", flush=True)
    if shutil.disk_usage(args.root).free < size + 512 * 1024**2:
        raise RuntimeError("Espace local insuffisant pour le modèle et sa marge de travail.")
    versions = []
    for item in model["repositories"]:
        repo, revision = item["repo"], item["revision"]
        directory = root / repo.split("/")[-1]
        for name, (length, expected_hash) in item["files"].items():
            url = f"https://huggingface.co/{repo}/resolve/{revision}/{name}?download=true"
            print(f"Vérification de {repo}/{name} ({length:,} octets)", flush=True)
            digest = fetch_file(url, directory / name, length, expected_hash)
            versions.append({"repo": repo, "revision": revision, "file": name, "bytes": length, "sha256": digest})
    (root / "verified.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
