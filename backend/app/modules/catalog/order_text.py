"""Extract explicit draft lines from text entered by an operator."""

from dataclasses import dataclass
from decimal import Decimal
import re

from app.modules.catalog.match_text import PACKS, WORDS, fold, packaging_unit

PACK_FORMS = sorted({word for canonical in PACKS for word in (canonical, *WORDS[canonical].split())} |
                    {"boîte", "boîtes", "pièce", "pièces", "unité", "unités"}, key=lambda word: (-len(word), word))
PACK_PATTERN = "|".join(map(re.escape, PACK_FORMS))
QUANTITY = r"\d{1,9}(?:[.,\u066b]\d{1,6})?"
START = re.compile(rf"(?<![\w+.,٫−-])(?:و\s*)?(?P<amount>{QUANTITY})\s+(?P<unit>{PACK_PATTERN})(?!\w)", re.I)
LEADING_NUMBER = re.compile(rf"^(?P<amount>{QUANTITY})\s+(?!pages?\b|صفحات?\b|saf7a\b)", re.I)
INTRO = re.compile(r"^(?:bonjour[,.! ]*|salut[,.! ]*|je (?:veux|voudrais|souhaite)\s+|bghit\s+|بغيت\s+)+", re.I)
SEPARATE = re.compile(r"[;؛\n]+|\s+(?:et|o|w|و)\s+(?!\d)|\s*,\s*(?!\d)", re.I)


@dataclass(frozen=True)
class DraftLine:
    original: str
    description: str
    quantity: Decimal | None
    packaging: str | None
    issues: tuple[str, ...]


def parse_message(message: str) -> list[DraftLine]:
    if len(message) > 4000:
        raise ValueError("La commande de travail dépasse 4 000 caractères.")
    answer = []
    for fragment in SEPARATE.split(INTRO.sub("", message.strip())):
        cursor = 0
        hits = list(START.finditer(fragment))
        if hits and (prefix := fragment[:hits[0].start()].strip(" ,.!")):
            answer.append(draft(prefix))
        for index, hit in enumerate(hits):
            end = hits[index + 1].start() if index + 1 < len(hits) else len(fragment)
            description = re.sub(r"\s+(?:et|o|w|و)$", "", fragment[hit.end():end].strip(" ,.!"), flags=re.I)
            description = re.sub(r"^(?:des? |du |d[’']|من )", "", description, flags=re.I)
            answer.append(draft(fragment[hit.start():end].strip(), description, hit["amount"], packaging_unit(hit["unit"])))
            cursor = end
        if cursor == 0 and (value := fragment.strip(" ,.!")):
            amount = LEADING_NUMBER.match(value)
            answer.append(draft(value, value[amount.end():] if amount else value, amount["amount"] if amount else None))
    if len(answer) > 30:
        raise ValueError("La commande de travail dépasse 30 lignes.")
    return answer


def draft(original, description=None, amount=None, packaging=None):
    description = original if description is None else description.strip()
    quantity = Decimal(fold(amount).replace(",", ".").replace("٫", ".")) if amount else None
    issues = []
    if quantity is None or quantity <= 0:
        issues.append("missing_or_invalid_quantity")
    if not packaging:
        issues.append("missing_packaging")
    if not description:
        issues.append("missing_description")
    return DraftLine(original, description, quantity if quantity and quantity > 0 else None, packaging, tuple(issues))
