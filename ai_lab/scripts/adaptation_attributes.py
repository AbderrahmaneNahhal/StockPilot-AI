"""Extract quantities, units and commercial attributes with source spans."""

from dataclasses import dataclass
from decimal import Decimal
import re

from app.modules.catalog.match_text import designation, fold, packaging_unit
from app.modules.catalog.order_text import PACK_FORMS, parse_message

UNIT_VARIANTS = {fold(form): packaging_unit(form) for form in PACK_FORMS}
UNIT_VARIANTS.update({fold(word): kind for kind, words in {
    "BOX": ("b0ites", "bo1tes"), "CARTON": ("كراتين", "cart0ns"),
    "PACK": ("بكيات", "pakiyat", "paquels"), "PIECE": ("p1eces",),
    "REAM": ("رزم ورق", "رزم ديال الورق", "rarnes"),
}.items() for word in words})
UNIT_VARIANTS = {word: unit for word, unit in UNIT_VARIANTS.items() if unit}
UNIT_PATTERN = "|".join(re.escape(word) for word in sorted(UNIT_VARIANTS, key=lambda word: (-len(word), word)))
UNIT = re.compile(rf"(?<!\w)(?:{UNIT_PATTERN})(?!\w)")
NUMBER = r"\d{1,8}(?:[.,٫]\d{1,6})?"
VALUE = re.compile(rf"(?<![\w.,٫+−-]){NUMBER}(?:\s*/\s*{NUMBER})?(?![\w.,٫+−-])")
ORDER_MARKER = re.compile(r"(?:^\s*|(?:fournir|quantite|reserver|3tini|besoin|merci|bghit|khelli lia|lla kan|dispo|"
                          r"الكمية|صيفط ليا|بغيت|نحتاج|خلي ليا|الا كان|للتسليم|من فضلك)\s+)$")
ATTR_MARKER = re.compile(r"^\s*(?:pages?\b|p\.|صفحات?\b|saf7a\b|mm\b|cm\b|ml\b|g\b|[x×])")
TRANSLATIONS = {
    "moraba3at kbar": "grands carreaux", "moraba3at sghar": "petits carreaux",
    "مربعات كبار": "grands carreaux", "مربعات صغار": "petits carreaux", "مربعات كبيرة": "grands carreaux",
    "مربعات صغيرة": "petits carreaux", "carreax": "carreaux", "khder": "vert", "sfer": "jaune", "صفر": "jaune",
    "زرق": "bleu", "كحل": "noir", "حمر": "rouge", "بيض": "blanc", "خضر": "vert", "قهوي": "brun", "qahwi": "brun",
    "بني": "brun", "byed": "blanc",
}


@dataclass(frozen=True)
class FieldExtraction:
    quantity: str | None
    packaging: str | None
    attributes: dict[str, str]
    quantity_span: tuple[int, int] | None = None
    packaging_span: tuple[int, int] | None = None


def number(value):
    return format(Decimal(value.replace("٫", ".").replace(",", ".")).normalize(), "f")


def normalized_designation(description):
    value = fold(description)
    for source, canonical in TRANSLATIONS.items():
        value = re.sub(rf"(?<!\w){re.escape(source)}(?!\w)", canonical, value)
    value = re.sub(r"(?<!\w)(\d+)\s*p\.(?!\w)", r"\1 pages", value)
    return value


def shape(attributes):
    expected = {}
    for key, values in attributes.items():
        if len(values) != 1 or key not in {"pages", "format", "dimensions", "grid", "color"}:
            continue
        value = next(iter(values))
        expected[key] = {"grand": "grands", "petit": "petits"}.get(value, value) if key == "grid" else value
    return expected


def improved_attributes(description):
    clean = normalized_designation(description)
    result = shape(designation(clean).attributes)
    for name, pattern in (("weight", r"\b(\d+\s*g)\b"), ("capacity", r"\b(\d+\s*ml)\b"),
                          ("staple_type", r"\b(\d+/\d+)\b"), ("color", r"\b(brun)\b")):
        values = set(re.findall(pattern, clean))
        if len(values) == 1:
            result[name] = re.sub(r"(\d)([a-z])", r"\1 \2", next(iter(values)))
    return result


def baseline_fields(text, description):
    drafts = parse_message(text)
    observed = [draft for draft in drafts if draft.quantity is not None or draft.packaging is not None]
    value = observed[0] if len(observed) == 1 else None
    return FieldExtraction(str(value.quantity) if value and value.quantity is not None else None,
                           value.packaging if value else None, shape(designation(description).attributes))


def lookup_offsets(text):
    clean = ""
    positions = []
    for index, char in enumerate(text.split(" | réf", 1)[0]):
        chars = fold(char)
        clean += chars
        positions.extend([index] * len(chars))
    return clean, positions


def evidence_spans(text):
    clean, positions = lookup_offsets(text)
    units = list(UNIT.finditer(clean))

    def original(begin, end):
        return positions[begin], positions[end - 1] + 1

    candidates = []
    for item in VALUE.finditer(clean):
        start, end = item.span()
        suffix = clean[end:]
        package = next((unit for unit in units if unit.start() >= end and not clean[end:unit.start()].strip()), None)
        marker = bool(ORDER_MARKER.search(clean[:start]))
        attribute = bool(ATTR_MARKER.search(suffix)) or (start and clean[start - 1] in "/x×") or "/" in item[0] and not marker and not package
        compatible = not attribute and bool(package or marker)
        ambiguous = "/" in item[0]
        value = number(item[0]) if not ambiguous else None
        if value is not None and Decimal(value) <= 0:
            compatible = False
        features = [float(package is not None), float(marker), float(bool(attribute)), float(ambiguous),
                    min(len(item[0]), 8) / 8, start / max(1, len(clean)), float(bool(package and marker)),
                    float(bool(re.search(r"(?:—|:|=)\s*$", clean[:start])))]
        candidates.append({"raw": item[0], "value": value, "eligible": compatible, "features": features,
                           "span": original(start, end), "unit": UNIT_VARIANTS[package[0]] if package else None,
                           "unit_span": original(*package.span()) if package else None})
    return candidates, [(UNIT_VARIANTS[item[0]], original(*item.span())) for item in units]


def improved_fields(text, description, scorer=None):
    candidates, units = evidence_spans(text)
    credible = [item for item in candidates if item["eligible"]]
    if scorer is not None and credible:
        credible = [item for item, accepted in zip(credible, scorer(credible), strict=True) if accepted]
    qty_values = {item["value"] for item in credible}
    pack_values = {kind for kind, _ in units}
    quantity = next(iter(qty_values)) if len(qty_values) == 1 and None not in qty_values else None
    packaging = next(iter(pack_values)) if len(pack_values) == 1 else None
    if quantity:
        proof = next(item["span"] for item in credible if item["value"] == quantity)
    else:
        proof = None
    return FieldExtraction(quantity, packaging, improved_attributes(description), proof,
                           next((span for kind, span in units if kind == packaging), None))
