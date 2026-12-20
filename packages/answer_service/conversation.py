"""Conservative multilingual routing and deterministic rendering of a generated plan."""

from decimal import localcontext
import re
import unicodedata

from packages.contracts.conversation_v3 import Intent, QuantityCalculation


def folded(text):
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(ch))


def contains(text, pattern):
    return re.search(pattern, text) is not None


DAR = r"\b(?:ch7al|chhal|wach|dyal|kayn|kayna|bghit|n9der|nqder|nrje3|nreje3|had|ila|7ellit|chno|fin|tlata|jouj|bch7al)\b"
FRENCH = r"\b(?:je|souhaite|combien|disponibles?|conditionnement|peut-on|quelle?s?|quels?|representent?|dans|pourriez)\b"
PRODUCTS = {"cahier": r"\b(?:cahiers?|dftar|dafter|dfater|dafater)\b|الدفاتر|دفاتر|دفتر",
            "stylo": r"\b(?:stylos?|stilo|stilou)\b|اقلام الحبر|قلم حبر|اقلام|قلم",
            "ramette": r"\b(?:ramettes?|ramat)\b|رزم الورق"}
TOPICS = {"stock": r"\b(?:stocks?|dispo|disponib\w*|kayn|kayna|mawjoud\w*|quantite disponible)\b|متوفر|متاح|مخزون|كم يوجد",
          "returns": r"\b(?:retours?|retourner|renvoyer|nrje3|nreje3|irja3|reje3|rje3)\b|ارجاع|إرجاع|استرجاع|رد المنتج|اعادة",
          "packaging": r"\b(?:conditionnement|conversion|convertir|represent\w*|contient|contenance)\b|تعبئة"}
UNITS = {"CARTON": r"cartons?|karton|كراتين|كرتون", "BOX": r"boites?|3elba|علب|علبة", "PACK": r"paquets?|packs?|حزم|حزمة", "REAM": r"ramettes?|رزمة", "OTHER": r"pieces?|unites?|قطعة|وحدة"}
COUNTS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
          "wa7ed": 1, "jouj": 2, "tlata": 3, "rb3a": 4, "khmsa": 5, "واحد": 1, "اثنان": 2, "اثنين": 2, "ثلاثة": 3, "ثلاث": 3,
          "اربعة": 4, "خمسة": 5}


def language_of(question):
    value = folded(question)
    # Product codes are language-neutral.
    without_code = re.sub(r"\b[a-z]+(?:-[a-z0-9]+)+\b", "", value)
    if contains(without_code, r"[\u0600-\u06ff]"):
        return "mix" if contains(without_code, r"[a-z]{3,}") else "ar"
    if contains(value, DAR):
        return "mix" if contains(value, FRENCH) else "darija"
    return "fr"


def classify(question):
    value = folded(question.question)
    language = language_of(question.question)
    # All actions remain read-only; explicit mutation commands do not become lookup requests.
    if contains(value, r"\b(?:supprime|efface|modifie|change|ajoute|reserve|enregistre|valide)\b.*\b(?:stock|produit|commande|vente)\b|احذف|عدل المخزون|انشئ طلب"):
        return Intent(language=language, action="unsupported")
    topics = [topic for topic, pattern in TOPICS.items() if contains(value, pattern)]
    units = [unit for unit, pattern in UNITS.items() if contains(value, rf"(?<!\w)(?:{pattern})(?!\w)")]
    physical_units = [unit for unit in units if unit != "OTHER"]
    pack_unit = physical_units[0] if len(physical_units) == 1 else None
    count = None
    if pack_unit:
        tokens = "|".join(map(re.escape, COUNTS))
        matches = re.findall(rf"(?<!\w)(\d+|{tokens})\s+(?:{UNITS[pack_unit]})(?!\w)", value)
        counts = {int(word) if word.isdecimal() else COUNTS[word] for word in matches}
        if len(counts) == 1 and 0 < next(iter(counts)) <= 1000:
            count = next(iter(counts))
        elif counts:
            return Intent(language=language, action="clarify", topics=tuple(topics))
        if "stock" in topics or count is not None or "returns" not in topics:
            if "packaging" not in topics:
                topics.append("packaging")
    if len(physical_units) > 1 and "packaging" in topics:
        return Intent(language=language, action="clarify", topics=tuple(topics))
    if not topics:
        count = None
    refs = set(re.findall(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){1,5}\b", question.question.upper()))
    # Only references containing a digit are treated as exact identifiers.
    refs = {ref for ref in refs if any(ch.isdigit() for ch in ref)}
    reference = question.reference or (next(iter(refs)) if len(refs) == 1 else None)
    families = [name for name, pattern in PRODUCTS.items() if contains(value, pattern)]
    label = families[0] if len(families) == 1 else ""
    locations = [name for name in ("Nord", "Sud", "Camion") if contains(value, rf"\b{name.casefold()}\b")]
    location = locations[0] if len(locations) == 1 else None
    if (len(refs) > 1 and not question.reference) or (len(families) > 1 and not reference):
        return Intent(language=language, action="clarify", topics=tuple(topics))
    if topics and not (reference or label):
        return Intent(language=language, action="clarify", topics=tuple(topics))
    if not topics:
        if reference or label:
            return Intent(language=language, action="product", reference=reference, label=label)
        return Intent(language=language, action="unsupported")
    # A number describes a requested conversion only if the question has a packaging intent.
    return Intent(language=language, action="answer", topics=tuple(topics), reference=reference, label=label,
                  pack_unit=pack_unit if "packaging" in topics else None,
                  requested_count=count if "packaging" in topics else None, location_name=location)


def calculation(intent, result):
    if intent.requested_count is None:
        return None
    part = next((p for p in result.parts if p.topic == "packaging" and p.status == "available"), None)
    if part is None:
        return None
    fact = part.evidence.facts[0]
    with localcontext() as ctx:
        ctx.prec = 64
        amount = intent.requested_count * fact.amount
    return QuantityCalculation(count=intent.requested_count, amount=amount, unit=fact.unit, snapshot_id=fact.snapshot_id)


PHRASES = {
    "fr": {"direct": "Voici les informations vérifiées.", "sources": "D’après les preuves disponibles :", "product": "Produit :", "packaging": "Conditionnement :", "stock": "Stock disponible :", "returns": "Conditions de retour (extraits applicables) :", "conversion": "Stock en conditionnements :", "calculation": "Quantité demandée :", "missing": "Information indisponible :", "clarify": "Veuillez préciser le produit, le conditionnement ou l’emplacement concerné.", "product_only": "Produits visibles :", "unsupported": "Je peux répondre aux questions de catalogue, conditionnement, stock et retours.", "conflict": "Les politiques applicables sont contradictoires. Une confirmation métier est nécessaire."},
    "ar": {"direct": "إليك المعلومات التي تم التحقق منها.", "sources": "وفقا للأدلة المتاحة:", "product": "المنتج:", "packaging": "التعبئة:", "stock": "المخزون المتاح:", "returns": "شروط الإرجاع (مقتطفات من السياسة السارية):", "conversion": "المخزون حسب العبوات:", "calculation": "الكمية المطلوبة:", "missing": "المعلومة غير متاحة:", "clarify": "يرجى تحديد المنتج أو العبوة أو المستودع.", "product_only": "المنتجات المتاحة للعرض:", "unsupported": "يمكنني الإجابة عن المنتجات والتعبئة والمخزون والإرجاع.", "conflict": "هناك تعارض بين السياسات السارية ويجب طلب توضيح من الجهة المسؤولة."},
    "darija": {"direct": "Hadi hiya lma3loumat li t2ekkdna menha.", "sources": "7sab les preuves li kaynin:", "product": "Lproduit:", "packaging": "Ch7al f l3elba:", "stock": "Stock li kayn daba:", "returns": "Chorot retour (extraits dyal siyasa li khddama):", "conversion": "Stock b conditionnements:", "calculation": "Lkammia lli bghiti:", "missing": "Had lma3louma ma kaynach:", "clarify": "3afak 7edded lproduit, lconditionnement wla lmagasin.", "product_only": "Lproduits li t9der tchouf:", "unsupported": "N9der njawb 3la produits, conditionnement, stock w retour.", "conflict": "Kayn tana9od bin siyassat retour; khas ta2kid mn service métier."},
    "mix": {"direct": "Voici lma3loumat vérifiées.", "sources": "7sab les preuves autorisées :", "product": "Produit :", "packaging": "Conditionnement (ch7al f l3elba) :", "stock": "Stock disponible daba :", "returns": "Chorot retour (extraits applicables) :", "conversion": "Stock par conditionnement :", "calculation": "Lkammia demandée :", "missing": "Information indisponible :", "clarify": "3afak précise le produit, le conditionnement ou le dépôt.", "product_only": "Produits visibles :", "unsupported": "N9der njawb sur produits, stock, conditionnement et retours.", "conflict": "Politiques de retour contradictoires; khas confirmation métier."},
}


def number(value):
    formatted = format(value, "f")
    return formatted.rstrip("0").rstrip(".") if "." in formatted else formatted


def blocks(intent, result):
    phrases = PHRASES[intent.language]
    values = {}
    if result.product:
        values["product"] = f"{phrases['product']} {result.product.label} ({result.product.reference or result.product.label})."
    for part in result.parts:
        label = phrases[part.topic]
        if part.status != "available":
            values[part.topic] = phrases["conflict"] if part.reason == "conflicting_policies" else f"{phrases['missing']} {label.rstrip(': ').strip()}."
        elif part.topic == "returns":
            values[part.topic] = label + "\n" + "\n".join(f"« {p.excerpt} » [{p.source_id}@{p.revision} #{p.section}]" for p in part.evidence.passages)
        else:
            fact = part.evidence.facts[0]
            values[part.topic] = f"{label} {number(fact.amount)} {fact.unit}."
    if result.conversion:
        conversion = result.conversion
        stock = next(p.evidence.facts[0] for p in result.parts if p.topic == "stock")
        values["conversion"] = f"{phrases['conversion']} {conversion.whole_packs} {conversion.pack_unit} + {number(conversion.remainder)} {stock.unit}."
    requested = calculation(intent, result)
    if requested:
        fact = next(p.evidence.facts[0] for p in result.parts if p.topic == "packaging")
        values["calculation"] = f"{phrases['calculation']} {requested.count} × {number(fact.amount)} = {number(requested.amount)} {requested.unit}."
    if result.clarification:
        values["clarification"] = phrases["clarify"]
    return values


def render_plan(intent, result, plan=None):
    values = blocks(intent, result)
    if not values:
        raise ValueError("Aucun bloc de restitution.")
    if plan is None:
        return "\n\n".join(values.values())
    if plan.language != intent.language or len(plan.order) != len(values) or set(plan.order) != set(values):
        raise ValueError("Plan généré incomplet ou références inconnues.")
    # Textual claims are exclusively rendered from the verified blocks. The model generates
    # their presentation and order, never an unverified number, source or policy paraphrase.
    intro = PHRASES[intent.language][plan.opening]
    separator = "\n\n" if plan.presentation == "explained" else "\n"
    return intro + separator + separator.join(values[key] for key in plan.order)
