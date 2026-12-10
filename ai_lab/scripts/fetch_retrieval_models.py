"""Resolve only locked public model assets. No corpus is sent by this tool."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from time import time_ns
from urllib.request import Request, urlopen

LAB = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((LAB / "configs/phase_2b/models.json").read_bytes())
ASSETS = LAB / "models/phase_2b"


def verify(path, size, fingerprint):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        if len(fingerprint) == 64:
            return hashlib.file_digest(stream, "sha256").hexdigest() == fingerprint
        digest = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
        digest.update(stream.read())
        return digest.hexdigest() == fingerprint


def download(url, destination, size, fingerprint):
    if verify(destination, size, fingerprint):
        return
    part = destination.with_suffix(destination.suffix + ".partial")
    offset = part.stat().st_size if part.exists() else 0
    if offset >= size:
        offset = 0
    request = Request(url + f"?download=true&stockpilot={time_ns()}",
                      headers={"Range": f"bytes={offset}-"} if offset else {})
    with urlopen(request, timeout=60) as response:
        mode = "ab" if offset and response.status == 206 else "wb"
        with part.open(mode) as stream:
            while block := response.read(1024 * 1024):
                stream.write(block)
                if stream.tell() > size:
                    raise ValueError(f"Taille supérieure au verrou pour {destination.name}")
    if not verify(part, size, fingerprint):
        raise ValueError(f"Empreinte ou taille différente pour {destination.name}")
    part.replace(destination)


def fetch(name):
    config = REGISTRY[name]
    target = ASSETS / name
    target.mkdir(parents=True, exist_ok=True)
    total = sum(size for size, _ in config["files"].values())
    missing = sum(size for file, (size, _) in config["files"].items() if not (target / file).is_file())
    if shutil.disk_usage(target).free < missing + 256 * 1024**2:
        raise RuntimeError("Espace insuffisant dans le laboratoire pour ce modèle.")
    print(f"{config['repo']} @ {config['revision']} · {total:,} octets · {config['license']}", flush=True)
    for filename, (size, checksum) in config["files"].items():
        download(f"https://huggingface.co/{config['repo']}/resolve/{config['revision']}/{filename}", target / filename, size, checksum)
        print(filename, "vérifié", flush=True)
    (target / "verified.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", choices=tuple(REGISTRY), nargs="+")
    for model in parser.parse_args().models:
        fetch(model)
