"""Contrôle d'un manifeste v1 et de ses annotations JSONL, sans journaliser le contenu."""

import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import unicodedata


SPLITS = ("train", "validation", "calibration", "test")
LANGUAGES = {"fr", "ar", "ary-latn", "mixed", "und"}
KINDS = {"document", "order", "product", "event"}
PRIVATE = Path(__file__).resolve().parents[1] / "datasets" / "private"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def string(value):
    return isinstance(value, str) and bool(value.strip())


def annotation_lines(lines, text):
    require(isinstance(lines, list) and lines, "lignes annotées obligatoires")
    for line in lines:
        require(isinstance(line, dict), "ligne annotée invalide")
        span = line.get("span")
        require(isinstance(span, list) and len(span) == 2, "preuve textuelle requise")
        start, end = span
        require(type(start) is int and type(end) is int and 0 <= start < end <= len(text),
                "preuve textuelle invalide")
        state = line.get("status")
        require(state in ("resolved", "ambiguous", "not_in_catalog"), "statut de ligne invalide")
        if state == "resolved":
            require(all(string(line.get(key)) for key in ("sku", "packaging")), "SKU ou unité manquant")
            quantity(line.get("quantity"))
        else:
            require(all(line.get(key) is None for key in ("sku", "packaging")),
                    "SKU ou unité forcé pour une ligne non résolue")


def quantity(value):
    require(isinstance(value, str) and re.fullmatch(r"\d+(?:\.\d{1,6})?", value) is not None,
            "quantité décimale textuelle invalide")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("quantité décimale invalide") from None
    require(number > 0, "quantité strictement positive requise")


def timestamp(value):
    require(string(value), "date ISO 8601 manquante")
    try:
        date = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("date ISO 8601 invalide") from None
    require(date.utcoffset() is not None, "fuseau obligatoire")
    return date


def payload(record):
    data = record.get("data")
    require(isinstance(data, dict), "champ data vide ou invalide")
    kind = record["kind"]
    if kind in ("document", "order"):
        raw = data.get("text")
        require(string(raw), "texte ou transcription de référence obligatoire")
        if kind == "document":
            require(data.get("document_type") in ("invoice", "delivery_note", "product_list"),
                    "type de document invalide")
            require(type(data.get("page")) is int and data["page"] > 0, "page invalide")
        else:
            require(data.get("channel") in ("whatsapp_manual", "phone", "email", "counter", "other"),
                    "canal de commande invalide")
        annotation_lines(data.get("lines"), raw)
        return " ".join(unicodedata.normalize("NFKC", raw).casefold().split())
    if kind == "product":
        require(all(string(data.get(key)) for key in ("sku", "description")), "SKU ou description absent")
        aliases = data.get("aliases")
        require(isinstance(aliases, list) and all(string(item) for item in aliases), "alias invalides")
        packaging = data.get("packagings")
        require(isinstance(packaging, list) and packaging, "conditionnements manquants")
        names = set()
        for entry in packaging:
            require(isinstance(entry, dict) and string(entry.get("unit")), "conditionnement invalide")
            unit = entry["unit"].casefold()
            require(unit not in names, "conditionnement dupliqué")
            names.add(unit)
            quantity(entry.get("reference_factor"))
    if kind == "event":
        require(data.get("event_type") in ("order", "sale", "stockout", "return", "route"),
                "type d'événement invalide")
        require(string(data.get("location_ref")), "emplacement ou tournée manquant")
        occurred = timestamp(data.get("occurred_at"))
        recorded = timestamp(data.get("recorded_at"))
        require(occurred <= recorded, "événement enregistré avant sa survenue")
        if data["event_type"] != "route":
            require(all(string(data.get(key)) for key in ("sku", "packaging")), "SKU ou unité absent")
            quantity(data.get("quantity"))
        return occurred, recorded
    return None


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def local_file(root, name):
    require(string(name), "chemin de fichier obligatoire")
    relative = Path(name)
    require(not relative.anchor and ":" not in name and ".." not in relative.parts,
            "chemin de fichier hors dataset")
    path = (root / relative).resolve()
    require(path.is_relative_to(root) and path.is_file(), "fichier absent ou hors dataset")
    return path


def asset_hashes(assets, root):
    require(isinstance(assets, list), "liste d'artefacts invalide")
    formats = {
        "application/pdf": {".pdf"}, "image/jpeg": {".jpeg", ".jpg"},
        "image/png": {".png"}, "image/webp": {".webp"}, "text/plain": {".txt"},
    }
    for asset in assets:
        require(isinstance(asset, dict), "artefact invalide")
        path = local_file(root, asset.get("path"))
        require(path.suffix.lower() in formats.get(asset.get("media_type"), set()),
                "type d'artefact incohérent")
        digest = sha256(path)
        require(digest == asset.get("sha256"), "empreinte d'artefact incorrecte")
        yield digest


def validate(manifest_path):
    manifest_path = manifest_path.resolve()
    meta = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(isinstance(meta, dict) and type(meta.get("schema_version")) is int
            and meta["schema_version"] == 1, "version de schéma attendue : 1")
    require(all(string(meta.get(key)) for key in ("dataset_id", "version", "annotation_version",
                                                  "provenance", "purpose", "quality_review_ref")),
            "métadonnées de manifeste incomplètes")
    origin = meta.get("origin")
    require(origin in ("synthetic", "real"), "origine du dataset invalide")
    rights = meta.get("authorization")
    require(isinstance(rights, dict) and rights.get("external_sharing") is False,
            "partage externe interdit dans ce protocole")
    if origin == "real":
        require(manifest_path.is_relative_to(PRIVATE.resolve()), "manifeste réel hors du stockage privé")
        require(rights.get("status") == "approved" and string(rights.get("reference"))
                and meta.get("pseudonymized") is True, "autorisation ou pseudonymisation manquante")
        timestamp(meta.get("retention_until"))
    else:
        require(rights.get("status") == "synthetic_fixture", "statut synthétique attendu")

    root = manifest_path.parent
    rows = local_file(root, meta.get("records"))
    require(sha256(rows) == meta.get("records_sha256"), "empreinte JSONL incorrecte")
    groups = {}
    ids = set()
    counts = Counter()
    categories = Counter()
    intervals = {}
    with rows.open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                require(isinstance(row, dict), "enregistrement invalide")
                require(row.get("origin") == origin and row.get("kind") in KINDS
                        and row.get("language") in LANGUAGES, "catégorie, origine ou langue invalide")
                require(all(string(row.get(key)) for key in ("id", "source_ref", "group_id")),
                        "identifiant, groupe ou provenance manquant")
                split = row.get("split")
                require(split in SPLITS, "split invalide")
                require(row["id"] not in ids, "identifiant dupliqué")
                ids.add(row["id"])
                keys = row.get("leakage_keys")
                require(isinstance(keys, list) and all(string(key) for key in keys),
                        "clés de contrôle de fuite invalides")
                keys = [("group", row["group_id"]), ("source", row["source_ref"])] + [
                    ("related", key) for key in keys
                ]
                keys.extend(("asset", digest) for digest in asset_hashes(row.get("assets", []), root))
                data = payload(row)
                if isinstance(data, str):
                    keys.append(("text", hashlib.sha256(data.encode()).hexdigest()))
                if row["kind"] == "event":
                    occurred, recorded = data
                    first, last = intervals.get(split, (occurred, recorded))
                    intervals[split] = min(occurred, first), max(recorded, last)
                for key in keys:
                    require(groups.setdefault(key, split) == split, "fuite détectée entre deux splits")
                counts[split] += 1
                categories[row["kind"]] += 1
            except (ValueError, TypeError, KeyError) as error:
                reason = str(error) if type(error) is ValueError else "structure JSONL invalide"
                raise ValueError(f"Ligne {line_no} : {reason}") from None
    require(set(counts) == set(SPLITS), "les quatre splits doivent être représentés")
    chronology = [intervals[split] for split in SPLITS if split in intervals]
    require(all(earlier[1] < later[0] for earlier, later in zip(chronology, chronology[1:])),
            "chevauchement temporel de l'historique entre splits")
    return {"records": len(ids), "categories": dict(categories), "splits": dict(counts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(validate(args.manifest), indent=2))
    except (ValueError, OSError, TypeError) as error:
        reason = str(error) if type(error) is ValueError else "manifeste ou fichier illisible"
        parser.exit(1, reason + "\n")


if __name__ == "__main__":
    main()
