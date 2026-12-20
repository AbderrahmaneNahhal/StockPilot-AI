"""Apply only the reviewed wording and manifest changes to the existing Draft-2."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[2]
RELATIVE = Path("ai_lab/datasets/synthetic/phase-3a22-draft-2")
OUTPUT = ROOT / RELATIVE
EVIDENCE = ROOT / "docs/phase_3a2_2_corpus_final"
BEFORE = "8d783f64b39220ddad0cfc7bbad842c1419cc3bc1248a1e7024ed4d35630f8aa"
DELAY = re.compile(r"Men nhar li tsellmti fih lproduit, 3ndek (\d+) youm bach tlb retour 3adi\. Kat7seb 7ta nhar l3otla\.")

EDITS = {
    "cahiers-retours-darija-latn": (
        "Jib ticket wla numéro dyal retrait li mrebout b nafs sster dyal chra.",
        "Jib ticket wla numéro dyal retrait li fih nafs la ligne dyal l’achat.",
        "Expression usuelle pour la même ligne d’achat sur le justificatif.",
    ),
    "cahiers-retours-mix": (
        "Ticket ou numéro de retrait, khas yban nafs sster dyal chra.",
        "Ticket ou numéro de retrait, khas tban la même ligne d’achat.",
        "Même précision de preuve dans le registre mixte.",
    ),
    "classeurs-retours-darija-latn": (
        "Reçu fih format w sa3a dyal classeur, wla copie dyal nafs sster.",
        "Reçu fih format w capacité dyal classeur, wla copie dyal la même ligne.",
        "Terme usuel pour la capacité et précision sur la ligne du duplicata.",
    ),
    "marqueurs-retours-darija-latn": (
        "Coffret dyal borne w coffre dyal web",
        "Coffret li tchra f la borne wla 3la site",
        "Distinction entre les deux canaux, avec le même objet de vente.",
    ),
    "blocs-notes-retours-darija-latn": (
        "Ila lbloc mkhssous b chi tssmiya, ma kayrje3ch wakha plastique ba9i msdoud.",
        "Ila zado smiya wla ktaba 3la 7sab talab dyalk, lbloc ma kayrje3ch, wakha plastique ba9i msdoud.",
        "Formulation concrète de la personnalisation, avec la même exception sous film intact.",
    ),
    "stylos-retours-mix": (
        "À distance : tsewwel canal commande qbel ma tdeposer.",
        "Vente à distance : khassek takhod l’accord dyal canal de commande qbel ma tdeposer.",
        "L’accord du canal de commande doit précéder le dépôt, comme dans les trois autres registres.",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(document):
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()


def finalize(archive):
    EVIDENCE.mkdir(exist_ok=True)
    changes, diffs, writes = [], [], {}
    with zipfile.ZipFile(archive) as original:
        old_manifest = original.read((RELATIVE / "manifest.json").as_posix())
        if sha(old_manifest) != BEFORE:
            raise ValueError("Manifeste de départ différent de Draft-2 revu.")
        manifest = json.loads(old_manifest)
        for doc in manifest["documents"]:
            stem = doc["source"]
            name = f"{stem}@{doc['revision']}.md"
            target = OUTPUT / name
            current = target.read_bytes()
            need_delay = doc["language"] == "darija-latn" and doc["kind"] == "returns" and doc["revision"] == "r2"
            if not need_delay and not (stem in EDITS and doc["revision"] == "r2"):
                if sha(current) != doc["original_sha256"]:
                    raise ValueError("Modification hors du périmètre éditorial.")
            else:
                raw = original.read((RELATIVE / name).as_posix())
                if sha(raw) != doc["original_sha256"]:
                    raise ValueError("Empreinte originale invalide.")
                text = revised = raw.decode()
                edits = []
                if need_delay:
                    hit, = DELAY.finditer(revised)
                    replacement = ("Talab dyal retour, khassk t9eddmo f " + hit[1] +
                                   " nhar mn nhar li tsellemt fih lproduit. Kat7seb ga3 lyam, 7ta l3otla.")
                    edits.append((hit[0], replacement, "Tournure naturelle pour le même délai en jours calendaires."))
                if stem in EDITS:
                    edits.append(EDITS[stem])
                for before, after, reason in edits:
                    if revised.count(before) != 1:
                        raise ValueError("Passage ciblé introuvable ou non unique.")
                    revised = revised.replace(before, after, 1)
                    changes.append({"file": name, "before": before, "after": after, "reason": reason})
                final = revised.encode()
                if current not in (raw, final):
                    raise ValueError("Le document comporte une modification inattendue.")
                if current != final:
                    writes[target] = final
                doc["original_sha256"] = doc["canonical_sha256"] = sha(final)
                diffs.extend(difflib.unified_diff(text.splitlines(keepends=True), revised.splitlines(keepends=True),
                                                 fromfile=name, tofile=name))
            if doc["kind"] in {"faq", "notice", "catalog"}:
                doc["policy_ref"] = {"source": f"{doc['family']}-retours-fr", "revision": "r2"}
        manifest.update(schema_version=2, version="draft-2-final")
        final_manifest = json_bytes(manifest)
        path = OUTPUT / "manifest.json"
        if path.read_bytes() not in (old_manifest, final_manifest):
            raise ValueError("Le manifeste comporte une modification inattendue.")
        for target, raw in writes.items():
            target.write_bytes(raw)
        if path.read_bytes() != final_manifest:
            path.write_bytes(final_manifest)
        (EVIDENCE / "EDITORIAL_CHANGES.json").write_bytes(json_bytes(changes))
        (EVIDENCE / "documents.diff").write_bytes("".join(diffs).encode())
        print(json.dumps({"edits": len(changes), "documents_changed": len({e["file"] for e in changes}),
                          "manifest_file_sha256": sha(final_manifest), "approval": "draft"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    finalize(parser.parse_args().archive)
