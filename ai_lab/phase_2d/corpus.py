"""Build the frozen synthetic catalogue and the three provenance-disjoint splits."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from uuid import NAMESPACE_URL, uuid5

from ai_lab.scripts.calibration_integrity import normalized, validate

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "ai_lab/datasets/synthetic/selective-orders-v1"
SPLITS = {"development": (28, 211), "calibration": (36, 467), "test": (44, 853)}
LANGUAGES = ("fr", "ar", "ary-latn", "mixed")
UNITS = {
    "BOX": ("boîtes", "علب", "boitat", "boîtes"),
    "CARTON": ("cartons", "كراتن", "kartonat", "كراتن"),
    "PACK": ("paquets", "حزم", "packs", "paquets"),
    "PIECE": ("pièces", "قطع", "pcs", "قطع"),
    "REAM": ("rames", "رزمة-ورق", "rames", "rames"),
}
VARIANTS = {
    "color": (
        ("bleu", "أزرق", "zreq", "أزرق"),
        ("rouge", "أحمر", "7mer", "rouge"),
        ("noir", "أسود", "k7el", "أسود"),
        ("vert", "أخضر", "khder", "vert"),
    ),
    "format": (
        ("A3", "أ٣", "A3", "A3"), ("A4", "أ٤", "A4", "A4"),
        ("A5", "أ٥", "A5", "A5"), ("A6", "أ٦", "A6", "A6"),
    ),
    "pages": (
        ("40 pages", "٤٠ صفحة", "40 saf7a", "40 صفحة"),
        ("60 pages", "٦٠ صفحة", "60 saf7a", "60 p"),
        ("80 pages", "٨٠ صفحة", "80 saf7a", "80 صفحة"),
        ("120 pages", "١٢٠ صفحة", "120 saf7a", "120 p"),
    ),
    "size": (
        ("8 mm", "٨ ملم", "8 mm", "8 ملم"),
        ("12 mm", "١٢ ملم", "12 mm", "12 ملم"),
        ("18 mm", "١٨ ملم", "18 mm", "18 ملم"),
        ("24 mm", "٢٤ ملم", "24 mm", "24 ملم"),
    ),
}
# Product vocabulary is authored independently of the query renderers. Each tuple
# gives the French, Arabic, Latin Darija and mixed designation, then an abbreviation.
FAMILIES = (
    ("Stylo gel", "قلم جل", "stilo jell", "stylo جل", "st. gel", "color", ("BOX", "CARTON", "PIECE")),
    ("Feutre pinceau", "قلم فرشاة", "feutre dyal rasm", "feutre فرشاة", "ftr pinc.", "color", ("BOX", "PIECE")),
    ("Craie grasse", "طبشور زيتي", "tbachir zit", "craie زيتية", "cr. gras.", "color", ("BOX", "PACK")),
    ("Peinture gouache", "ألوان غواش", "sbaga gouach", "gouache للرسم", "p. gouach.", "color", ("BOX", "PACK")),
    ("Étiquette adhésive", "ملصق لاصق", "etiketa las9a", "étiquette لاصقة", "étiq. adh.", "format", ("PACK", "CARTON")),
    ("Pochette kraft", "حافظة كرافت", "pochita kraft", "pochette كرافت", "poch. kft", "format", ("PACK", "PIECE")),
    ("Papier vélin", "ورق ناعم فاخر", "wra9 velin", "papier ناعم vélin", "pap. vel.", "format", ("REAM", "CARTON")),
    ("Intercalaire à onglets", "فاصل تبويب", "fasel onglet", "intercalaire تبويب", "interc. ong.", "format", ("PACK", "BOX")),
    ("Carnet aquarelle", "دفتر ألوان مائية", "daftar dyal lma", "carnet ألوان مائية", "carn. aqua", "pages", ("PIECE", "CARTON")),
    ("Cahier pointillé", "دفتر تنقيط", "daftar b no9at", "cahier تنقيط", "cah. point.", "pages", ("PIECE", "PACK", "CARTON")),
    ("Bloc sténographie", "دفتر اختزال", "blok ikhtizal", "bloc اختزال", "bl. sténo", "pages", ("PACK", "CARTON")),
    ("Registre inventaire", "سجل الجرد", "sijil dyal jerd", "registre الجرد", "reg. inv.", "pages", ("PIECE", "BOX")),
    ("Pince à dessin", "مشبك رسم", "pinssa rasm", "pince للرسم", "pinc. dess.", "size", ("BOX", "PIECE")),
    ("Ruban masquage", "شريط تغطية", "ruban dyal taghtiya", "ruban تغطية", "rub. masq.", "size", ("PACK", "CARTON")),
    ("Perforatrice ronde", "مثقاب دائري", "mte9ba mdawra", "perforatrice دائرية", "perf. rd.", "size", ("PIECE", "BOX")),
    ("Bâton colle", "عصا غراء", "stick dyal lghra", "bâton غراء", "bat. col.", "size", ("BOX", "CARTON", "PIECE")),
)

OPENINGS = {
    "development": (
        ("Bonjour, {item}", "Je voudrais {item}", "{item}"),
        ("بغيت {item}", "{item}", "{item}"),
        ("bghit {item}", "{item}", "{item}"),
        ("Salut, {item}", "{item}", "{item}"),
    ),
    "calibration": (
        ("{item} merci", "Salut {item}", "{item} pour jeudi"),
        ("{item} لو سمحت", "{item} للتسليم غدا", "{item} فقط"),
        ("{item} 3afak", "{item} lghdda", "bghit {item} daba"),
        ("{item} svp", "{item} للغد", "{item} ila momkin"),
    ),
    "test": (
        ("{item} à livrer", "{item} pour le comptoir", "Bonjour ! {item} dès lundi"),
        ("{item} للمكتبة", "{item} عند الاستلام", "{item} صباح الاثنين"),
        ("{item} l mektaba", "{item} nhar tnin", "bghit {item} bla retard"),
        ("{item} l magasin", "{item} pour livraison غدا", "{item} للمحل svp"),
    ),
}
CASES = (
    "designation", "exact_ref", "regional", "typo", "abbreviation", "designation",
    "quantity_last", "regional", "exact_ref", "multiline", "partial_ref", "designation",
    "ambiguous_family", "unknown_near", "missing_quantity", "missing_packaging",
    "conflicting_packaging", "conflicting_quantity", "multiline", "incompatible_pack",
    "unknown_other", "invalid_quantity", "quantity_last", "multiline", "regional",
    "designation", "typography", "multiline", "exact_ref", "regional",
    "abbreviation", "missing_packaging", "partial_ref", "designation", "typo", "multiline",
    "regional", "designation", "ambiguous_family", "exact_ref", "missing_quantity", "typography",
    "designation", "multiline",
)
UNRESOLVABLE = {
    "ambiguous_family": "ambiguous", "partial_ref": "ambiguous_reference",
    "unknown_near": "not_in_catalog", "unknown_other": "not_in_catalog",
    "missing_quantity": "missing_quantity", "missing_packaging": "missing_packaging",
    "conflicting_quantity": "contradictory_quantity", "conflicting_packaging": "contradictory_packaging",
    "incompatible_pack": "incompatible_packaging", "invalid_quantity": "invalid_quantity",
}
EASY = {"designation", "exact_ref"}
HARD = UNRESOLVABLE.keys() | {"quantity_last", "multiline"}


def fingerprint(data):
    return sha256(data).hexdigest()


def stable_id(name):
    return str(uuid5(NAMESPACE_URL, f"stockpilot-phase2d/{name}"))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def catalogue():
    products, aliases = [], []
    for index, (*names, attribute, packs) in enumerate(FAMILIES, 1):
        for variant, values in enumerate(VARIANTS[attribute], 1):
            sku = f"P2D-{index:02d}{variant}"
            # The shared catalogue is frozen public context. Language aliases are
            # defined by the fictitious supplier, independently of order lines.
            alias_forms = [f"{names[language]} {values[language]}" for language in (1, 2, 3)]
            product_id = stable_id(sku)
            products.append({
                "id": product_id, "sku": sku, "name": f"{names[0]} {values[0]}",
                "description": f"Collection fictive Nacrel. {names[0]} {values[0]}. "
                               f"Conditionnements disponibles {' / '.join(packs)}.",
                "brand": "Nacrel", "packs": packs,
            })
            aliases.extend({"original": alias, "product_id": product_id, "supplier_id": None}
                           for alias in dict.fromkeys(alias_forms))
    return {"products": products, "aliases": aliases, "suppliers": [], "barcodes": [], "references": []}


def amount_text(amount, language):
    return str(amount).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")) if language == 1 else str(amount)


def render_line(rng, product, case, language, style):
    sku = product["sku"]
    family = FAMILIES[int(sku[4:6]) - 1]
    names, attribute = family[:5], family[5]
    values = VARIANTS[attribute][int(sku[-1]) - 1]
    description = f"{names[language]} {values[language]}"
    quantity = rng.choice((1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 20, 24, 30, 36, 48))
    pack = rng.choice(product["packs"])
    if case == "regional":
        description = rng.choice((f"{names[language]} modèle {values[language]}",
                                  f"{values[language]} {names[language]}")) if language == 0 else (
                                      f"{values[language]} {names[language]}")
    elif case == "typo":
        description = description[0] + description[2:] if len(names[language]) >= 5 else description + "?"
    elif case == "abbreviation":
        short = names[-1] if language in (0, 3) else names[language].split()[0]
        description = f"{short} {values[language]}"
    elif case == "typography":
        description = f"{names[language].upper()}  {values[language]}!"
    elif case == "exact_ref":
        description = sku if style == 0 else f"{description} ({sku})"
    elif case == "partial_ref":
        description = f"{names[language]} ({sku[:-1]})"
    elif case == "ambiguous_family":
        description = names[language]
    elif case == "unknown_near":
        description = f"{names[language]} " + (
            "édition phosphorescente", "إصدار فسفوري", "edition li katdwi", "édition فسفورية")[language]
    elif case == "unknown_other":
        description = (
            ("Compass de marine étanche", "بوصلة بحرية مقاومة للماء", "boussola dyal lbhar", "boussole بحرية"),
            ("Torchon à vaisselle", "منشفة أطباق", "fota dyal lma3en", "torchon للأطباق"),
            ("Serre-câble de jardin", "رباط حديقة", "rbat dyal jnina", "collier للحديقة"),
        )[style][language]
    elif case == "incompatible_pack":
        pack = rng.choice(sorted(UNITS.keys() - set(product["packs"])))

    qty = amount_text(quantity, language)
    unit = UNITS[pack][language]
    connector = ("de ", "من ", "dyal ", "de ")[language]
    source = (f"{qty} {unit} {description}", f"{qty} {unit} {connector}{description}",
              f"{qty} {unit} {description}")[style]
    if case == "quantity_last":
        source = (f"{description} x {qty} {unit}", f"{description} : {qty} {unit}",
                  f"{description} ({qty} {unit})")[style]
    elif case == "missing_quantity":
        source = f"{description} {unit}" if style else f"{unit} {description}"
        quantity = None
    elif case == "missing_packaging":
        source = f"{qty} {description}"
        pack = None
    elif case == "conflicting_quantity":
        alternative = amount_text(quantity + 3, language)
        source = f"{qty}/{alternative} {unit} {description}"
        quantity = None
    elif case == "conflicting_packaging":
        alternative = UNITS[rng.choice(sorted(UNITS.keys() - {pack}))][language]
        source = f"{qty} {unit}/{alternative} {description}"
        pack = None
    elif case == "invalid_quantity":
        source = f"{amount_text(0, language)} {unit} {description}"
        quantity = None

    state = UNRESOLVABLE.get(case, "resolved")
    # Remove the fabricated SKU when the text is insufficient to identify it.
    expected_sku = None if state in {"ambiguous", "ambiguous_reference", "not_in_catalog"} else sku
    gold = {"sku": expected_sku, "quantity": str(quantity) if quantity is not None else None,
            "packaging": pack, "status": state, "scenario": case}
    return source, gold


def orders(products, split, count, seed):
    rng = Random(seed)
    rows = []
    for language, name in enumerate(LANGUAGES):
        draw = rng.sample(products, len(products))
        cases = list(CASES[:count])
        rng.shuffle(cases)
        for index, case in enumerate(cases):
            style = index % 3
            focal_case = ("regional", "designation", "exact_ref")[style] if case == "multiline" else case
            items = [render_line(rng, draw[index], focal_case, language, style)]
            if case == "multiline":
                other_case = ("designation", "missing_packaging", "quantity_last", "regional")[index % 4]
                items.append(render_line(rng, draw[(index + 21) % len(draw)], other_case, language, style))
            raw, lines = "", []
            for position, (source, gold) in enumerate(items):
                if position:
                    raw += ("\n", " ; ", " ؛ ")[style]
                rendered = OPENINGS[split][language][style].format(item=source) if not position else source
                start = len(raw) + rendered.index(source)
                lines.append({"start": start, "end": start + len(source), "text": source, **gold})
                raw += rendered
            identifier = f"{split}-{name}-{index + 1:02d}"
            rows.append({
                "id": identifier, "group": identifier, "split": split, "synthetic_fixture": True,
                "origin": f"{split}/{name}", "formulation_family": f"{split}/{name}/{style}",
                "language": name, "difficulty": "hard" if case in HARD else "easy" if case in EASY else "medium",
                "scenario": case, "text": raw, "original_sha256": fingerprint(raw.encode("utf-8")),
                "lines": lines,
            })
    return rows


def inspect(rows, products):
    # Reuse the Phase 2C.1 provenance and character-shingle controls. Its
    # confirmation label is only a schema convention here.
    validate([{**row, "split": "confirmation"} if row["split"] == "test" else row for row in rows])
    if len({row["group"] for row in rows}) != len(rows):
        raise ValueError("Le pilote attend une seule commande par groupe.")
    families = {}
    seen = set()
    known = {item["sku"]: item["packs"] for item in products}
    for row in rows:
        if row.get("synthetic_fixture") is not True:
            raise ValueError("Provenance synthétique requise.")
        family, split = row["formulation_family"], row["split"]
        if families.setdefault(family, split) != split:
            raise ValueError("Famille de formulation réutilisée entre partitions.")
        clean = normalized(row["text"])
        if clean in seen or fingerprint(row["text"].encode("utf-8")) != row["original_sha256"]:
            raise ValueError("Copie normalisée ou empreinte invalide.")
        seen.add(clean)
        ends = 0
        for line in row["lines"]:
            if line["start"] < ends or row["text"][line["start"]:line["end"]] != line["text"]:
                raise ValueError("Preuve source invalide.")
            ends = line["end"]
            if line["status"] == "resolved" and (line["sku"] not in known or
                    line["packaging"] not in known[line["sku"]] or int(line["quantity"]) < 1):
                raise ValueError("Triplet résolu incompatible avec le catalogue.")


def distribution(rows):
    lines = [line for row in rows for line in row["lines"]]
    return {"groups": len(rows), "orders": len(rows), "lines": len(lines),
            "multiline_orders": sum(len(row["lines"]) > 1 for row in rows),
            "unresolvable_orders": sum(any(line["status"] != "resolved" for line in row["lines"]) for row in rows),
            **{field: dict(Counter(row[field] for row in rows)) for field in
               ("origin", "language", "difficulty", "scenario", "formulation_family")},
            "line_status": dict(Counter(line["status"] for line in lines)),
            "packaging": dict(Counter(line["packaging"] or "missing" for line in lines))}


def build(folder):
    catalog = catalogue()
    parts = {split: orders(catalog["products"], split, *settings) for split, settings in SPLITS.items()}
    inspect([row for rows in parts.values() for row in rows], catalog["products"])
    artifacts = {"catalogue.json": json_bytes(catalog)}
    artifacts.update({f"{split}.jsonl": "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                                               for row in rows).encode("utf-8") for split, rows in parts.items()})
    manifest = {
        "dataset": "stockpilot-selective-orders-v1", "origin": "synthetic", "schema": 1,
        "catalogue_skus": len(catalog["products"]), "fixed_catalogue_context": True,
        "split_seeds": {split: seed for split, (_, seed) in SPLITS.items()},
        "partitions": {split: distribution(rows) for split, rows in parts.items()},
        "sha256": {name: fingerprint(data) for name, data in artifacts.items()},
        "deduplication": "NFKC normalized order text and cross-split character 5-gram Jaccard >= 0.85",
        "annotation": "Deterministic scenario truth, Unicode offsets [start,end), no independent adjudication",
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in {**artifacts, "manifest.json": json_bytes(manifest)}.items():
        path = folder / name
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError(f"Le corpus existant diffère pour {name}. Utiliser une nouvelle version.")
        else:
            with path.open("xb") as stream:
                stream.write(data)
    return manifest


if __name__ == "__main__":
    print(json.dumps(build(CORPUS)["partitions"], ensure_ascii=True))
