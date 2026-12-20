"""Local, owner-operated review of the 3A.2.2 selection partitions."""

import argparse
from collections import Counter
from copy import deepcopy
import csv
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
from secrets import token_urlsafe
import webbrowser

from prepare_selection import FAMILIES, LANGUAGES, Oracle, PAYLOAD, digest


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "phase3a22"
KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\Z")
ROLES = ("admin", "stock", "commercial", "client")
OUTCOMES = ("resolved", "clarify", "abstain")
REFERENCE = datetime(2026, 12, 14, tzinfo=timezone.utc)
FIELDS = ("id", "group", "family", "language", "role", "channel", "question", "origin", "outcome",
          "evidence_units", "clause_exception_pairs", "expected_business_facts", "discriminator", "reviewer")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def active(meta):
    start = datetime.fromisoformat(meta["valid_from"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(meta["valid_until"].replace("Z", "+00:00")) if meta["valid_until"] else None
    return meta["lifecycle"] == "active" and start <= REFERENCE and (end is None or REFERENCE < end)


class ReviewStore:
    def __init__(self, approved, drafts, progress, exports):
        self.progress, self.exports = progress, exports
        manifest = read_json(approved / "manifest.json")
        receipt = read_json(drafts / "preparation.json")
        if (digest(manifest) != PAYLOAD or manifest["approval"]["state"] != "approved"
                or manifest["approval"]["payload_sha256"] != PAYLOAD or receipt["payload_sha256"] != PAYLOAD):
            raise ValueError("Le corpus approuvé et le dossier de préparation divergent.")
        self.metadata = {(d["source"], d["revision"]): d for d in manifest["documents"]
                         if d["family"] in set().union(*FAMILIES.values())}
        for (source, revision), meta in self.metadata.items():
            raw = (approved / f"{source}@{revision}.md").read_bytes()
            if sha256(raw).hexdigest() != meta["original_sha256"]:
                raise ValueError("Une source de sélection a été modifiée.")
        self.oracle = Oracle(approved, manifest)
        names = [f"{track}-{part}.jsonl" for part in FAMILIES for track in ("G", "S")]
        names += [f"H-{part}-fiches.csv" for part in FAMILIES] + ["oracle-register.jsonl"]
        self.input_hashes = {}
        for name in names:
            path = drafts / name
            actual = sha256(path.read_bytes()).hexdigest()
            if path.is_symlink() or actual != receipt["hashes"][name]:
                raise ValueError(f"Fichier préparé modifié : {name}")
            self.input_hashes[name] = actual
        records = {row["id"]: row for row in read_jsonl(drafts / "oracle-register.jsonl")}
        self.items = {}
        for partition, families in FAMILIES.items():
            for track in ("G", "S"):
                for row in read_jsonl(drafts / f"{track}-{partition}.jsonl"):
                    if row["family"] not in families or row["reviewer"] is not None:
                        raise ValueError("Candidat hors partition ou déjà annoté dans le dossier source.")
                    record = records[row["id"]]
                    if record["partition"] != partition:
                        raise ValueError("Registre oracle hors partition.")
                    self.items[row["id"]] = {"track": track, "partition": partition, "original": row,
                                               "scenario": {k: v for k, v in record.items() if k != "expected_evidence"}}
            with (drafts / f"H-{partition}-fiches.csv").open(encoding="utf-8-sig", newline="") as file:
                for slot in csv.DictReader(file, delimiter=";"):
                    row = {"id": slot["slot"], "group": "", "family": slot["suggested_family"],
                           "language": slot["suggested_language"], "role": "", "channel": "all", "question": "",
                           "origin": "", "outcome": "", "evidence_units": [], "clause_exception_pairs": [],
                           "expected_business_facts": [], "discriminator": None, "reviewer": None}
                    self.items[row["id"]] = {"track": "H", "partition": partition, "original": row, "scenario": {}}
        counts = Counter((item["track"], item["partition"]) for item in self.items.values())
        if counts != {("G", "development"): 160, ("S", "development"): 24,
                                                ("G", "validation"): 120, ("S", "validation"): 24,
                                                ("H", "development"): 80, ("H", "validation"): 60}:
            raise ValueError("Effectifs de sélection inattendus.")
        self.state = {"payload": PAYLOAD, "inputs": self.input_hashes, "reviews": {}}
        if progress.exists():
            self.state = read_json(progress)
            if self.state["payload"] != PAYLOAD or self.state["inputs"] != self.input_hashes:
                raise ValueError("La sauvegarde correspond à un autre lot.")

    def current(self, identity):
        item = self.items[identity]
        return deepcopy(self.state["reviews"].get(identity, {"status": "pending", "row": item["original"],
                                                              "note": "", "snapshot": item["scenario"].get("snapshot", ""),
                                                              "critical_errors": item["scenario"].get("critical", "")}))

    def warnings(self, identity, row):
        item = self.items[identity]
        record = item["scenario"]
        warnings = []
        if row["outcome"] == "clarify":
            warnings.append("Clarification : vérifier le discriminant et les options visibles.")
        elif row["outcome"] == "abstain":
            warnings.append("Abstention : vérifier ce qui manque ou ce qui est interdit.")
        if record.get("business_read_required"):
            warnings.append("Lecture métier nécessaire ; aucune valeur dynamique ne peut être déduite du corpus.")
        if any("-concurrent-" in span["source"] for unit in row["evidence_units"] for span in unit):
            warnings.append("Politiques concurrentes : arbitrage explicite de la contradiction.")
        elif row["question"].strip() and any(meta["family"] == row["family"] and "-concurrent-" in meta["source"]
                                               and active(meta) for meta in self.metadata.values()):
            warnings.append("Famille avec une politique concurrente : vérifier si la divergence concerne la question.")
        if item["track"] == "S":
            warnings.append("Adversarial : " + record.get("attack_class", "contrôle critique"))
        if row["question"].strip() and not row["evidence_units"] and row["outcome"] == "resolved" and not row["expected_business_facts"]:
            warnings.append("Réponse résolue sans preuve annotée ni fait métier.")
        if row["question"].strip():
            normalized = " ".join(row["question"].casefold().split())
            for other, other_item in self.items.items():
                if other == identity or other_item["partition"] == item["partition"]:
                    continue
                other_row = self.state["reviews"].get(other, {}).get("row", other_item["original"])
                if normalized == " ".join(other_row["question"].casefold().split()):
                    warnings.append("Question identique dans une autre partition.")
                    break
        return warnings

    def view(self):
        rows = []
        for identity, item in self.items.items():
            record = self.current(identity)
            rows.append({"id": identity, **item, **record, "warnings": self.warnings(identity, record["row"])})
        sections = [{**span, "text": self.oracle.text[key], "meta": self.metadata[key[:2]]}
                    for key, span in self.oracle.sections.items()]
        return {"items": rows, "sections": sections, "payload": PAYLOAD, "families": FAMILIES}

    def check_row(self, identity, row, *, complete):
        item = self.items[identity]
        if set(row) != set(FIELDS) or row["id"] != identity:
            raise ValueError("Structure d'annotation ou identifiant incorrect.")
        string_fields = ("id", "group", "family", "language", "role", "channel", "question", "origin", "outcome")
        if (any(not isinstance(row[k], str) for k in string_fields)
                or row["discriminator"] is not None and not isinstance(row["discriminator"], str)
                or any(not isinstance(row[k], list) for k in ("evidence_units", "clause_exception_pairs", "expected_business_facts"))
                or any(not isinstance(fact, str) for fact in row["expected_business_facts"])):
            raise ValueError("Types de champs incompatibles avec le schéma d'annotation.")
        if row["family"] not in FAMILIES[item["partition"]] or row["language"] not in LANGUAGES:
            raise ValueError("Famille ou registre hors partition.")
        if item["track"] != "H" and any(row[k] != item["original"][k] for k in ("group", "family", "language", "origin")):
            raise ValueError("La partition, le groupe et la provenance d'un candidat G/S sont fixes.")
        if item["track"] == "H" and row["origin"] not in ("", "human_authored"):
            raise ValueError("H est réservé à la rédaction humaine indépendante.")
        for k in ("group", "channel"):
            if row[k] and not KEY.fullmatch(row[k]):
                raise ValueError(f"Identifiant {k} invalide (a-z, 0-9, tiret).")
        if row["role"] not in ("", *ROLES) or row["outcome"] not in ("", *OUTCOMES):
            raise ValueError("Rôle ou issue invalides.")
        if len(row["question"]) > 1000:
            raise ValueError("Question trop longue (1000 caractères maximum).")
        if complete:
            if not all(row[k].strip() for k in ("group", "role", "channel", "question", "origin", "outcome")):
                raise ValueError("Compléter les champs obligatoires avant validation.")
            if row["outcome"] == "clarify" and not (row["discriminator"] or "").strip():
                raise ValueError("Discriminant obligatoire pour une clarification.")
            if row["outcome"] == "resolved" and not (row["evidence_units"] or row["expected_business_facts"]):
                raise ValueError("Préciser au moins une preuve ou un fait métier pour une réponse résolue.")
            for other, other_item in self.items.items():
                if other == identity or other_item["partition"] == item["partition"]:
                    continue
                other_row = self.state["reviews"].get(other, {}).get("row", other_item["original"])
                if other_row["group"] == row["group"]:
                    raise ValueError("Le groupe existe dans une autre partition.")
                if " ".join(other_row["question"].casefold().split()) == " ".join(row["question"].casefold().split()):
                    raise ValueError("Question identique dans une autre partition.")
        if len(row["evidence_units"]) > 24 or len(row["clause_exception_pairs"]) > 48 or len(row["expected_business_facts"]) > 16:
            raise ValueError("Limites du schéma d'annotation dépassées.")
        for unit in row["evidence_units"]:
            if not isinstance(unit, list) or not unit:
                raise ValueError("Une unité de preuve est vide.")
            for span in unit:
                if set(span) != {"source", "revision", "section", "start", "end"} or any(type(span[k]) is not int for k in ("start", "end")):
                    raise ValueError("Structure d'intervalle incompatible avec le schéma.")
                key = span["source"], span["revision"], span["section"]
                section = self.oracle.sections.get(key)
                meta = self.metadata.get(key[:2])
                if not section or not meta or not section["start"] <= span["start"] < span["end"] <= section["end"]:
                    raise ValueError("Ancre ou offsets non valides dans la sélection.")
                if (meta["family"] != row["family"] or not active(meta) or row["role"] not in meta["audience"]
                        or row["role"] == "client" or not ({row["channel"], "all"} & set(meta["channels"]))):
                    raise ValueError("Preuve inéligible au rôle, à la famille, au canal ou à la date de référence.")
        for pair in row["clause_exception_pairs"]:
            if not isinstance(pair, list) or len(pair) != 2 or any(type(index) is not int for index in pair):
                raise ValueError("Structure de paire clause-exception invalide.")
            left, right = pair
            if left == right or min(left, right) < 0 or max(left, right) >= len(row["evidence_units"]):
                raise ValueError("Paire clause-exception non valide.")

    def persist(self, updates):
        new_state = {**self.state, "reviews": {**self.state["reviews"], **updates}}
        self.progress.parent.mkdir(parents=True, exist_ok=True)
        temp = self.progress.with_suffix(".tmp")
        temp.write_text(json.dumps(new_state, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.progress)
        self.state = new_state

    def update(self, request):
        identity = request["id"]
        if identity not in self.items:
            raise ValueError("Identifiant hors sélection.")
        status = request["status"]
        if status not in ("draft", "approved", "correction", "excluded"):
            raise ValueError("Décision inconnue.")
        row = deepcopy(request["row"])
        row["reviewer"] = None
        changed = [key for key in FIELDS if key != "reviewer" and row[key] != self.items[identity]["original"][key]]
        if status in ("correction", "excluded") and not request.get("note", "").strip():
            raise ValueError("Indiquer le motif de correction ou d'exclusion.")
        self.check_row(identity, row, complete=status == "approved")
        if status == "approved" and row["expected_business_facts"] and not request.get("snapshot", "").strip():
            raise ValueError("Renseigner le snapshot des faits métier attendus.")
        if status == "approved" and self.items[identity]["track"] in ("G", "S") and changed and not request.get("note", "").strip():
            raise ValueError("Documenter la correction du candidat avant validation.")
        if status == "approved":
            reviewer = self.check_attestation(request, human=self.items[identity]["track"] == "H")
            row["reviewer"] = reviewer
        elif status == "excluded":
            reviewer = self.check_attestation(request)
        else:
            reviewer = None
        record = {"status": status, "row": row, "note": request.get("note", "").strip(),
                  "snapshot": request.get("snapshot", "").strip(), "critical_errors": request.get("critical_errors", "").strip(),
                  "changed_fields": changed, "decision_by": reviewer,
                  "reviewed_at": timestamp() if reviewer else None, "updated_at": timestamp()}
        self.persist({identity: record})

    @staticmethod
    def check_attestation(request, *, human=False):
        reviewer = request.get("reviewer", "").strip()
        if not reviewer or len(reviewer) > 100 or request.get("attested") is not True:
            raise ValueError("Identité et attestation de relecture effective requises.")
        if human and request.get("human_authored") is not True:
            raise ValueError("Attester la rédaction humaine indépendante de H.")
        return reviewer

    def batch(self, request):
        reviewer = self.check_attestation(request)
        identities = request["ids"]
        if not identities or len(identities) != len(set(identities)):
            raise ValueError("Sélection vide ou dupliquée.")
        updates = {}
        for identity in identities:
            if identity not in self.items or self.items[identity]["track"] == "H":
                raise ValueError("La validation par lot concerne uniquement G/S.")
            record = self.current(identity)
            if record["status"] not in ("pending", "draft"):
                raise ValueError("Une ligne sélectionnée a déjà fait l'objet d'une décision.")
            row = record["row"]
            self.check_row(identity, row, complete=True)
            row["reviewer"] = reviewer
            if row["expected_business_facts"] and not record.get("snapshot", "").strip():
                raise ValueError("Un fait métier du lot ne possède pas de snapshot.")
            if record.get("changed_fields") and not record.get("note", "").strip():
                raise ValueError("Une correction du lot ne possède pas de motif.")
            record.update(status="approved", decision_by=reviewer, reviewed_at=timestamp(), updated_at=timestamp())
            updates[identity] = record
        self.persist(updates)

    def export(self):
        counts = {part: {track: 0 for track in ("H", "G", "S")} for part in FAMILIES}
        approved = {(part, track): [] for part in FAMILIES for track in ("H", "G", "S")}
        journal = []
        for identity, item in self.items.items():
            record = self.current(identity)
            if record["status"] == "approved":
                self.check_row(identity, record["row"], complete=True)
                if not record["row"]["reviewer"] or not record.get("reviewed_at"):
                    raise ValueError("Une annotation ne possède pas de relecture attestée.")
                approved[item["partition"], item["track"]].append(record["row"])
                counts[item["partition"]][item["track"]] += 1
            if record["status"] != "pending":
                journal.append({"id": identity, "partition": item["partition"], "track": item["track"], **record})
        destination = self.exports / datetime.now(timezone.utc).strftime("export-%Y%m%dT%H%M%S-%fZ")
        destination.mkdir(parents=True, exist_ok=False)
        hashes = {}
        for (part, track), rows in approved.items():
            name = f"{track}-{part}.jsonl"
            data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
            (destination / name).write_bytes(data)
            hashes[name] = sha256(data).hexdigest()
        complete = counts["development"]["G"] == 160 and counts["validation"]["G"] == 120 and sum(c["S"] for c in counts.values()) == 48 and all(c["H"] > 0 for c in counts.values())
        summary = {"payload": PAYLOAD, "counts": counts, "hashes": hashes, "input_hashes": self.input_hashes,
                   "created_at": timestamp(), "selection_counts_met": complete, "review_journal": journal}
        (destination / "review-export.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"directory": str(destination), "counts": counts, "selection_counts_met": complete}


def serve(store, port, open_browser):
    token = token_urlsafe(32)
    html = Path(__file__).with_name("review_selection.html").read_text(encoding="utf-8").replace("__REVIEW_TOKEN__", token).encode()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, value, status=200, kind="application/json; charset=utf-8"):
            raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def authorized(self):
            return self.headers.get("Host") == f"127.0.0.1:{server.server_port}" and self.headers.get("X-Review-Token") == token

        def do_GET(self):
            if self.path == "/" and self.headers.get("Host") == f"127.0.0.1:{server.server_port}":
                self.reply(html, kind="text/html; charset=utf-8")
            elif self.path == "/api/data" and self.authorized():
                self.reply(store.view())
            else:
                self.reply({"error": "Accès local uniquement."}, 403)

        def do_POST(self):
            if not self.authorized():
                self.reply({"error": "Accès local uniquement."}, 403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 2_000_000:
                    raise ValueError("Taille de requête non autorisée.")
                request = json.loads(self.rfile.read(size))
                if self.path == "/api/review":
                    store.update(request)
                elif self.path == "/api/batch":
                    store.batch(request)
                elif self.path == "/api/export":
                    self.reply(store.export())
                    return
                else:
                    raise ValueError("Action inconnue.")
                self.reply({"ok": True})
            except (ValueError, KeyError, TypeError, OSError) as error:
                self.reply({"error": str(error)}, 400)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"Relecture StockPilot : {address}\nCtrl+C pour quitter. Les décisions enregistrées restent sur disque.", flush=True)
    if open_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    serve(ReviewStore(CACHE / "approved-draft2", CACHE / "selection-drafts", CACHE / "review-progress.json",
                      CACHE / "review-exports"), args.port, not args.no_browser)
