"""Generate an independent catalogue adaptation corpus and its frozen splits."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import re
from uuid import NAMESPACE_URL, uuid5

LAB = Path(__file__).resolve().parents[1]
TARGET = LAB / "datasets/synthetic/catalog-adaptation-v1"
SEED = 23187
LANGUAGES = ("fr", "ar", "darija_lat", "darija_ar", "mixed")
SPLITS = ("train", "validation", "calibration", "test")

# Official name, family, independent alternative terms and catalogue variants.
FAMILIES = (
    ("notebook", "Cahier", ("registre scolaire", "دفتر المدرسة", "korras d l9raya", "كراس ديال القراية", "bloc دفتر"),
     ("96 pages A4 grands carreaux Azura", "48 pages A4 grands carreaux Azura", "96 pages A5 grands carreaux Azura", "96 pages A4 petits carreaux Rivulis")),
    ("pen", "Stylo bille", ("bille pour écriture", "قلم حبر جاف", "stilo dyal lktaba", "ستيلو ديال الكتابة", "stylo قلم حبر"),
     ("bleu Azura", "noir Azura", "rouge Rivulis", "bleu Rivulis")),
    ("marker", "Surligneur", ("marqueur pour texte", "محدد النص", "fluo d klmat", "فلور ديال الكلمات", "fluo تمييز"),
     ("jaune Novella", "vert Novella", "rouge Azura", "jaune Rivulis")),
    ("paper", "Papier impression", ("feuilles pour photocopieuse", "ورق الطباعة", "wra9 d imprimante", "وراق ديال الطابعة", "papier وراق copie"),
     ("blanc A4 210x297 mm 80 g", "blanc A5 148x210 mm 80 g", "jaune A4 210x297 mm 80 g", "blanc A4 210x297 mm 120 g")),
    ("eraser", "Gomme vinyle", ("effaceur pour crayon graphité", "ممحاة للرصاص", "m7aya d lecrayon", "محاية ديال الرصاص", "effaceur ممحاة"),
     ("blanche 20x40 mm Azura", "bleue 20x40 mm Azura", "blanche 30x60 mm Novella", "bleue 30x60 mm Novella")),
    ("tape", "Ruban adhésif", ("bande autocollante en rouleau", "شريط لاصق", "scotch dyal lkoli", "سكوتش ديال الكولي", "scotch لاصق"),
     ("brun 20x40 mm Rivulis", "bleu 20x40 mm Rivulis", "brun 30x60 mm Azura", "bleu 30x60 mm Azura")),
    ("glue", "Colle", ("adhésif pour travaux manuels", "صمغ للأشغال", "l9lue dyal lwer9", "لݣلي ديال الورق", "stick صمغ"),
     ("bâton 21 g Novella", "bâton 40 g Novella", "liquide 50 ml Azura", "liquide 100 ml Azura")),
    ("stapler", "Agrafeuse", ("pince qui relie les feuilles", "دباسة للمكتب", "dabbassa d lwe9", "دباسة ديال الوراق", "agrafe مكتب"),
     ("24/6 noire Azura", "26/6 noire Azura", "24/6 bleue Novella", "10 bleue Novella")),
    ("scissors", "Ciseaux", ("outil à deux lames", "مقص للورق", "m9ass dyal l9et3", "مقص ديال التقطاع", "ciseaux مقص"),
     ("13x60 mm bleus Azura", "21x90 mm bleus Azura", "21x90 mm rouges Novella", "13x60 mm rouges Novella")),
    ("folder", "Chemise à rabats", ("pochette pour classement", "غلاف لحفظ الوثائق", "dossier b elastik", "دوسي ديال الوثائق", "chemise ملف"),
     ("A4 rouge Rivulis", "A5 rouge Rivulis", "A4 bleue Novella", "A5 bleue Novella")),
    ("ruler", "Règle graduée", ("graduation pour mesurer", "مسطرة للقياس", "mestar dyal l9yass", "مسطرة ديال القياس", "règle مسطرة"),
     ("15x150 mm verte Azura", "15x300 mm verte Azura", "15x150 mm bleue Novella", "15x300 mm bleue Novella")),
    ("notes", "Bloc repositionnable", ("petits pense-bêtes collants", "أوراق ملاحظات لاصقة", "postit dyal tfkir", "وراق ديال التفكار", "postit ملاحظات"),
     ("jaune 50x50 mm Azura", "vert 50x50 mm Azura", "jaune 75x75 mm Rivulis", "vert 75x75 mm Rivulis")),
)
BRANDS = ("Azura", "Novella", "Rivulis")
NEAR = ("notebook", "pen", "marker", "paper", "eraser", "tape", "glue", "stapler")
UNITS = {
    "BOX": ("boîtes", "علب", "boitat", "علب", "boîtes"),
    "CARTON": ("cartons", "كراتين", "kartonat", "كراتن", "cartons"),
    "PACK": ("paquets", "حزم", "pakiyat", "بكيات", "paquets"),
    "PIECE": ("pièces", "قطع", "pcs", "حبات", "pièces"),
    "REAM": ("rames", "رزم ورق", "rames", "رزم ديال الورق", "rames"),
}
FR_ATTRIBUTES = {"blanche": "blanc", "bleue": "bleu", "bleus": "bleu", "rouges": "rouge", "verte": "vert", "noire": "noir"}
ATTRIBUTE_TRANSLATION = {
    "pages": ("صفحة", "saf7a", "صفحات"), "grands carreaux": ("مربعات كبيرة", "moraba3at kbar", "مربعات كبار"),
    "petits carreaux": ("مربعات صغيرة", "moraba3at sghar", "مربعات صغار"), "bleu": ("أزرق", "zreq", "زرق"),
    "noir": ("أسود", "k7el", "كحل"), "rouge": ("أحمر", "7mer", "حمر"), "blanc": ("أبيض", "byed", "بيض"),
    "vert": ("أخضر", "khder", "خضر"), "jaune": ("أصفر", "sfer", "صفر"), "brun": ("بني", "qahwi", "قهوي"),
    "liquide": ("سائل", "sayl", "سايل"), "bâton": ("عصا", "stick", "ستيك"),
}
WITH_NUMBER = {
    "train": ("{n} {u} de {item}", "نحتاج {n} {u} {item}", "bghit {n} {u} {item}", "بغيت {n} {u} {item}", "besoin {n} {u} {item}"),
    "validation": ("Réserver {n} {u} pour {item}", "من فضلك {n} {u} من {item}", "khelli lia {n} {u} {item}", "خلي ليا {n} {u} {item}", "merci {n} {u} {item}"),
    "calibration": ("Pour lundi {n} {u} de {item}", "للتسليم {n} {u} {item}", "lla kan {n} {u} {item}", "إلا كان {n} {u} {item}", "dispo {n} {u} {item}"),
    "test": ("{item} — fournir {n} {u}", "{item} الكمية {n} {u}", "{item} 3tini {n} {u}", "{item} صيفط ليا {n} {u}", "{item} pour demain {n} {u}"),
}
GOLD_TYPES = ("UNKNOWN", "AMBIGUOUS", "CONTRADICTORY", "MISSING_QUANTITY", "AMBIGUOUS_QUANTITY", "MISSING_UNIT")


def uid(key):
    return str(uuid5(NAMESPACE_URL, "stockpilot-phase2c-synthetic/" + key))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def facts(description):
    base = description.lower()
    tokens = FR_ATTRIBUTES | {color: color for color in ("bleu", "noir", "rouge", "blanc", "vert", "jaune", "brun")}
    keys = {}
    for kind, pattern in (("pages", r"(\d+) pages"), ("format", r"\b(a[45])\b"), ("dimensions", r"(\d+x\d+) mm"),
                          ("grid", r"(grands|petits) carreaux"), ("weight", r"(\d+ g)\b"),
                          ("capacity", r"(\d+ ml)\b"), ("staple_type", r"\b(\d+/\d+)\b")):
        if found := re.search(pattern, base):
            keys[kind] = found[1]
    for word in base.split():
        if word in tokens:
            keys["color"] = tokens[word]
    return keys


def catalogue_rows():
    catalogue = []
    for family, official, alternatives, specifications in FAMILIES:
        for index, attributes in enumerate(specifications, 1):
            key = f"{family}-{index}"
            brand = next((item for item in BRANDS if item in attributes), "Azura")
            packs = (["REAM", "CARTON"] if family == "paper" else ["CARTON", "PACK"] if index % 4 == 0 else
                     ["BOX", "PIECE"] if index % 2 else ["BOX", "PACK"])
            catalogue.append({"id": uid(key), "key": key, "sku": "QA2C-" + key.upper(), "family": family,
                              "name": official + " " + attributes, "description": "Fourniture scolaire ou de bureau. " + official + " " + attributes,
                              "brand": brand, "attributes": facts(attributes), "specification": attributes,
                              "variants": alternatives, "packs": packs,
                              "trained_product": family in NEAR and index <= 3,
                              "supplier_reference": f"CA-27-{family[:3].upper()}{index:02}"})
    return catalogue


def translate(specification, language):
    words = specification
    for old, new in FR_ATTRIBUTES.items():
        words = re.sub(rf"\b{old}\b", new, words)
    if language == 0:
        return specification
    for source, alternatives in ATTRIBUTE_TRANSLATION.items():
        if language != 4:
            words = re.sub(rf"\b{source}\b", alternatives[language - 1], words)
    if language in (1, 3):
        words = words.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    return words


def phrase(product, split, lang, context):
    h = product["variants"][lang]
    spec = translate(product["specification"], lang)
    prefixes = {"train": ("Article", "صنف", "article", "سلعة", "modèle"),
                "validation": ("Option demandée", "الخيار المطلوب", "l option bddabt", "الاختيار بالضبط", "option طلب"),
                "calibration": ("Désignation prévue", "النوع المحدد", "had type", "هاد النوع", "type الصنف"),
                "test": ("Réassort", "للتزويد", "réassorti", "عاود عمر", "réassort مخزون")}
    prefix = prefixes[split][lang]
    if context == "catalogue":
        return f"{prefix} {h} {spec}" if split in {"train", "calibration"} else f"{spec} pour {h} ({prefix})"
    if context == "ocr_simulated":
        spec = spec.replace("pages", "p.").replace("carreaux", "carreax").replace("Rivulis", "RivuIis").replace("A4", "A 4")
        return f"{prefix} / {h} {spec}" if split == "train" else f"{spec} / {h} {prefix}"
    return f"{h} {spec}, {prefix}" if split == "train" else f"{prefix} {spec}, {h}"


def render(split, lang, item, number, unit, reference=None):
    template = WITH_NUMBER[split][lang]
    marked = template.format(n=f"\1{number}\1", u=f"\2{unit}\2", item=item)
    text, spans = "", {}
    for piece in re.split(r"(\x01[^\x01]*\x01|\x02[^\x02]*\x02)", marked):
        if piece.startswith(("\x01", "\x02")) and len(piece) > 2:
            label = "quantity" if piece[0] == "\x01" else "packaging"
            spans[label] = [len(text), len(text) + len(piece) - 2]
            text += piece[1:-1]
        elif not piece.startswith(("\x01", "\x02")):
            text += piece
    if reference:
        text += f" | réf {reference}"
    return text, spans


def prepare(target):
    target.mkdir(parents=True, exist_ok=True)
    rng = Random(SEED)
    products = catalogue_rows()
    known = [row for row in products if row["trained_product"]]
    validation_new = [row for row in products if row["key"] in {"notebook-4", "pen-4", "marker-4", "paper-4"}]
    calibration_new = [row for row in products if row["key"] in {"eraser-4", "tape-4", "glue-4", "stapler-4"}]
    heldout = [row for row in products if row["family"] not in NEAR]
    catalogue = {"products": products, "suppliers": [{"id": uid(label), "key": label, "name": name}
                 for label, name in (("2c-nord", "Quai Boreal Fictif"), ("2c-sud", "Atelier Cobalt Fictif"))],
                 "seed": SEED, "aliases": [], "barcodes": [],
                 "references": [{"product_id": row["id"], "supplier_id": uid("2c-nord"), "reference": row["supplier_reference"], "unit": row["packs"][0]}
                                for row in products]}
    save(target / "catalogue.json", catalogue)
    groups = {"train": (known, 3), "validation": (known[::2] + validation_new, 1),
              "calibration": (known[1::4] + calibration_new, 1), "test": (known + heldout, 1)}
    counters = {}
    for split, (items, multiplier) in groups.items():
        output = []
        pool = known if split == "train" else items
        for index, product in enumerate(items):
            for variant in range(multiplier):
                for lang, language in enumerate(LANGUAGES):
                    context = ("catalogue", "ocr_simulated", "message")[(index + lang + variant) % 3]
                    item = phrase(product, split, lang, context)
                    quantity = str(1 + (index * 3 + lang * 2 + variant * 5) % 18)
                    unit = product["packs"][(variant + lang) % len(product["packs"])]
                    displayed = quantity.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")) if lang in {1, 3} else quantity
                    display_unit = UNITS[unit][lang]
                    if context == "ocr_simulated" and (index + variant) % 3 == 0:
                        display_unit = {"BOX": "b0ites", "CARTON": "cart0ns", "PIECE": "p1eces", "PACK": "paquels", "REAM": "rarnes"}[unit] if lang in {0, 4} else display_unit
                    reference = product["supplier_reference"] if (index + lang * 2 + variant) % 13 == 0 and unit == product["packs"][0] else None
                    text, spans = render(split, lang, item, displayed, display_unit, reference)
                    near = [row["id"] for row in pool if row["family"] == product["family"] and row["id"] != product["id"]]
                    far = [row["id"] for row in pool if row["family"] != product["family"]]
                    rng.shuffle(near)
                    rng.shuffle(far)
                    category = "seen_product" if product["trained_product"] else "new_product" if product["family"] in NEAR else "heldout_family"
                    output.append({"id": f"{split}-{len(output)+1:04}", "language": language, "origin": context,
                                   "source_group": f"{split}/{context}/{language}/{variant}", "description": item, "text": text,
                                   "reference": reference, "supplier_id": uid("2c-nord") if reference else None, "cohort": category, "spans": spans,
                                   "expected": {"state": "IDENTIFIED", "product_id": product["id"], "quantity": quantity,
                                                "packaging": unit, "attributes": product["attributes"]},
                                   "negative_near": near, "negative_easy": far[:6] if split in {"train", "validation"} else []})
        if split != "train":
            for lang, language in enumerate(LANGUAGES):
                first = next(row for row in items if row["family"] == "notebook") if any(row["family"] == "notebook" for row in items) else items[0]
                for case in GOLD_TYPES:
                    item = phrase(first, split, lang, "message")
                    missing = case in {"MISSING_QUANTITY", "AMBIGUOUS_QUANTITY", "MISSING_UNIT"}
                    pack = "BOX" if case != "MISSING_UNIT" else None
                    quantity = "3" if case not in {"MISSING_QUANTITY", "AMBIGUOUS_QUANTITY"} else None
                    reference = first["supplier_reference"] if case == "CONTRADICTORY" else f"ABSENT-2C-{lang}" if case == "UNKNOWN" else None
                    if case == "UNKNOWN":
                        item = ("Filtre pour bassin", "مرشح بركة", "filtre dial l7awd", "فيلتر ديال الحوض", "filtre حوض")[lang] + " " + split
                    if case == "AMBIGUOUS":
                        item = first["variants"][lang] + f" ({split})"
                    if case == "CONTRADICTORY":
                        item = phrase(next(row for row in products if row["family"] == "pen"), split, lang, "message")
                        pack = "CARTON"
                    text, spans = render(split, lang, item, quantity or ("3 / 8" if case == "AMBIGUOUS_QUANTITY" else ""),
                                         UNITS[pack][lang] if pack else "", reference)
                    output.append({"id": f"{split}-{len(output)+1:04}", "language": language, "origin": "message",
                                   "source_group": f"{split}/edge/{language}/{case}", "description": item, "text": text,
                                   "reference": reference, "supplier_id": uid("2c-nord") if case == "CONTRADICTORY" else None,
                                   "cohort": "seen_product" if missing else None, "edge": case, "spans": spans,
                                   "expected": {"state": "IDENTIFIED" if missing else case, "product_id": first["id"] if missing else None,
                                                "quantity": quantity, "packaging": pack, "attributes": first["attributes"] if missing else {}},
                                   "negative_near": [row["id"] for row in items if missing and row["family"] == first["family"] and row["id"] != first["id"]],
                                   "negative_easy": []})
        path = target / f"{split}.jsonl"
        path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in output), encoding="utf-8", newline="\n")
        counters[split] = {"sha256": digest(path), "records": len(output), "index_product_ids": sorted({row["id"] for row in items})}
    save(target / "manifest.json", {"dataset": "stockpilot-catalog-adaptation-v1", "version": "1.0.0", "seed": SEED, "origin": "synthetic",
         "training_authorization": "synthetic_only", "catalogue_sha256": digest(target / "catalogue.json"), "splits": counters})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    directory = parser.parse_args().output.resolve()
    if any(directory.is_relative_to(TARGET.parent / name) for name in ("documents-v1", "documents-v2", "catalog-matching-v1", "catalog-retrieval-v1")):
        parser.error("Les jeux historiques restent préservés.")
    prepare(directory)
