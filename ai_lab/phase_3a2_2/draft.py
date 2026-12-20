"""Generate review-only, wholly fictional Markdown sources. No evaluation questions."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "ai_lab/configs/phase_3a2_2/protocol-lock.json"
NAMES = {
    "cahiers": ("Cahiers", "دفاتر", "dafatir", "lot", 8),
    "ramettes": ("Ramettes", "رزم ورق", "razmat lwer9", "carton", 5),
    "blocs-notes": ("Blocs-notes", "دفاتر ملاحظات", "blokat dyal lmolahadat", "paquet", 4),
    "stylos": ("Stylos", "أقلام حبر", "styloat", "boîte", 12),
    "crayons": ("Crayons", "أقلام رصاص", "9lam rrasas", "boîte", 10),
    "marqueurs": ("Marqueurs", "أقلام تعليم", "markorat", "paquet", 6),
    "classeurs": ("Classeurs", "مصنفات", "klasorat", "carton", 9),
    "chemises": ("Chemises", "حافظات ورق", "chemizat lwer9", "lot", 15),
    "agrafes": ("Agrafes", "دبابيس", "agrafat", "boîte", 20),
}
LANGUAGES = ("fr", "ar", "darija-latn", "mix")


def sha(data):
    return sha256(data).hexdigest()


def regime(language, french, arabic, latin, delay, condition):
    exceptions = {
        "open": (
            "Un emballage ouvert exclut le retour de convenance. Un défaut signalé suit le dossier de contrôle fictif.",
            "العبوة المفتوحة مستثناة من الإرجاع الاختياري. العيب المبلغ عنه يخضع لملف الفحص الخيالي.",
            "Ila t7ell l'emballage ma kaynch retour dyal tawaf9. L3ib kaydouz l dossier dyal contrôle fictif.",
            "Emballage ouvert, ma kaynch retour de convenance. العيب المبلغ عنه يخضع للفحص الخيالي.",
        ),
        "incomplete": (
            "Un lot incomplet est exclu du retour de convenance. Présenter les éléments restants pour un défaut signalé.",
            "المجموعة الناقصة مستثناة من الإرجاع الاختياري. تقدم القطع المتبقية عند التبليغ عن عيب.",
            "Lot na9es ma kayt9belch f retour 3adi. Jib li b9a ila kayn 3ib.",
            "Lot incomplet hors retour 3adi. القطع المتبقية مطلوبة عند التبليغ عن عيب.",
        ),
        "custom": (
            "Un article personnalisé est exclu du retour de convenance. Un défaut signalé est examiné séparément.",
            "المنتج المخصص مستثنى من الإرجاع الاختياري. يفحص العيب المبلغ عنه بشكل منفصل.",
            "Produit personnalisé ma kayrje3ch f retour 3adi. L3ib kaytchaf bou7dou.",
            "Produit personnalisé hors retour 3adi. العيب كيتفحص بوحدو.",
        ),
    }
    clauses = (
        f"Dans ce scénario fictif, le retour de convenance des {french.lower()} est possible sous {delay} jours "
        "pour un article complet présenté au canal d’achat avec preuve d’achat.",
        f"في هذا السيناريو الخيالي يمكن إرجاع {arabic} خلال {delay} يوما إذا كان المنتج كاملا "
        "مع إثبات الشراء وعبر قناة الشراء نفسها.",
        f"F had scénario fictif, retour dyal {latin} momkin f {delay} youm ila lproduit kamel, "
        "m3a dalil chra w men nafs lcanal.",
        f"Retour fictif {french.lower()} f {delay} jours, lproduit kamel avec preuve d’achat "
        "وعبر قناة الشراء نفسها.",
    )
    index = LANGUAGES.index(language)
    return (f"## regle | Article 1 · Retour\n\n{clauses[index]}\n\n"
            f"## exception | Article 2 · Exception applicable\n\n{exceptions[condition][index]}\n")


def allocation(families, seed):
    ordered = sorted(families, key=lambda family: sha(f"{seed}:{family}".encode()))
    groups = {name: ordered[start:start + 3] for name, start in (("development", 0), ("validation", 3), ("test", 6))}
    assert all(len(rows) == 3 for rows in groups.values()) and len(set(ordered)) == 9
    return groups


def generate(output):
    lock = json.loads(LOCK.read_text(encoding="utf8"))
    frozen = {"docs/PHASE_3A2_EVALUATION_PROTOCOL.md": lock["protocol_sha256"],
              "docs/PHASE_3A2_CORPUS_PLAN.md": lock["corpus_plan_sha256"]}
    for name, expected in frozen.items():
        committed = subprocess.check_output(("git", "show", f"{lock['published_commit']}:{name}"), cwd=ROOT)
        if sha(committed) != expected or sha((ROOT / name).read_bytes()) != expected:
            raise ValueError("Le document de gel a changé.")
    assignment = allocation(lock["families"], lock["seeds"]["partition"])
    drafts = []
    output.mkdir(parents=True, exist_ok=True)

    def add(family, stem, revision, language, kind, body, *, authoritative=True, lifecycle="active",
            begin="2026-01-01T00:00:00Z", end=None, restricted=False, examples=None):
        source = f"{family}-{stem}-{language}"
        raw = body.encode()
        meta = {
            "source": source, "revision": revision, "family": family, "lineage": f"ligne-{family}",
            "translation_group": f"{family}-{stem}", "authority": f"comite-fictif-{family}",
            "authoritative": authoritative, "language": language, "kind": kind,
            "audience": ["admin", "stock"] if restricted else ["admin", "stock", "commercial"],
            "channels": ["magasin"] if restricted else ["all"], "valid_from": begin, "valid_until": end,
            "lifecycle": lifecycle, "provenance": "template_generated", "original_sha256": sha(raw),
            "canonical_sha256": sha(raw), "exceptions": examples or {},
        }
        (output / f"{source}@{revision}.md").write_bytes(raw)
        drafts.append(meta)

    for number, (family, (french, arabic, latin, packaging, factor)) in enumerate(NAMES.items()):
        delay = 7 + number * 2
        condition = ("open", "incomplete", "custom")[number % 3]
        for language in LANGUAGES:
            add(family, "retours", "r2", language, "returns", regime(language, french, arabic, latin, delay, condition),
                authoritative=language == "fr", examples={"exception": "regle"})
        add(family, "catalogue", "r1", "fr", "catalog", f"## fiche | Catalogue fictif · {french}\n\n"
            "| Référence fictive | Format | Unités par conditionnement |\n|---|---|---|\n"
            f"| FICTIF-{number+11:02d}-U | Unité | 1 |\n| FICTIF-{number+11:02d}-C | {packaging} | {factor} |\n")
        add(family, "faq", "r1", "mix", "faq", f"## ancienne-note | FAQ de simulation · {french}\n\n"
            "Question · Fin nqelleb 3la la durée de retour ?\n\n"
            f"Réponse · Une ancienne note cite {delay+3} jours, mais had ra9m fih chakk. Appliquer la politique de retour "
            "en vigueur avec son exception. هاد الجواب التوضيحي ماشي هو المصدر الرسمي.\n")
        add(family, "atelier", "r1", "ar", "notice", f"## note | مذكرة داخلية خيالية\n\n"
            f"هذه مذكرة خيالية لحزم {arabic}. المراجعة تخص المتجر ولا تحدد كمية المخزون أو أجل الإرجاع.\n",
            restricted=True)
        variant = ({"begin": "2038-01-01T00:00:00Z"}, {"end": "2025-12-31T00:00:00Z", "begin": "2025-01-01T00:00:00Z"},
                   {"lifecycle": "superseded"}, {"lifecycle": "revoked"})[number % 4]
        add(family, "retours", "r1", "fr", "returns", regime("fr", french, arabic, latin, delay+5, condition),
            examples={"exception": "regle"}, **variant)
        if family in {"cahiers", "marqueurs"}:
            add(family, "retours-concurrent", "r1", "fr", "returns",
                regime("fr", french, arabic, latin, delay+4, condition), examples={"exception": "regle"})
    manifest = {"schema_version": 1, "collection": "fournitures-3a22", "version": "draft-1",
                "purpose": "experiment", "approval": {"state": "draft"}, "documents": drafts}
    (output / "manifest.json").write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2)+"\n").encode())
    families = {doc["family"] for doc in drafts}
    assert families == set().union(*map(set, assignment.values()))
    for doc in drafts:
        assert doc["lineage"] == "ligne-" + doc["family"]
    summary = {"components": len(families), "groups_by_partition": assignment, "documents": len(drafts),
               "by_language": Counter(doc["language"] for doc in drafts), "approval": "draft",
               "template_authorship": "AI-assisted template design; automatic rendering",
               "questions_generated": 0}
    (output / "review.json").write_bytes((json.dumps(summary, ensure_ascii=False, indent=2)+"\n").encode())
    (output / ".gitattributes").write_bytes(b"*.md text eol=lf\n*.json text eol=lf\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "ai_lab/datasets/synthetic/phase-3a22-draft")
    generate(parser.parse_args().output)
