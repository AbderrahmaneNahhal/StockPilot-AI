import re
import unicodedata
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from app.core.domain import normalize_name
from app.modules.documents.engines import TextPage, Token, envelope, token_groups, token_text
from app.modules.documents.schemas import (
    Evidence, ExtractedField, Extraction, HeaderValues, LineValues, MAX_LINES, PageInfo,
)

HEADER_LABELS = {
    "supplier": ("fournisseur", "المورد", "الممون"),
    "number": ("numero", "n°", "nº", "رقم", "رقم الوثيقة", "n° facture", "n° bl"),
    "date": ("date", "التاريخ", "تاريخ"),
    "currency": ("devise", "العملة", "عملة"),
    "total_excl_tax": ("total ht", "montant ht", "sous-total ht", "المجموع دون الضريبة", "المجموع قبل الضريبة"),
    "tax": ("tva", "montant tva", "الضريبة", "ضريبة"),
    "total_incl_tax": ("total ttc", "net a payer", "المجموع مع الضريبة", "المجموع الشامل", "الإجمالي"),
}
LINE_LABELS = {
    "reference": ("reference", "ref", "sku", "code", "المرجع", "مرجع", "الرمز"),
    "description": ("designation", "description", "article", "البيان", "الوصف", "المنتج"),
    "quantity": ("quantite", "qte", "qty", "الكمية", "كمية", "عدد"),
    "packaging": ("conditionnement", "unite", "cond", "un", "الوحدة", "وحدة", "التعبئة"),
    "unit_price": ("prix unitaire", "prix", "pu", "p.u", "السعر", "سعر الوحدة"),
    "discount": ("remise", "remise %", "rem %", "خصم", "الخصم"),
    "amount": ("montant", "montant ht", "total", "المبلغ", "مبلغ"),
}
UNITS = {
    "BOX": ("boite", "boites", "bte", "box", "علبة", "علب"),
    "CARTON": ("carton", "cartons", "ctn", "كرتون", "كرتونة", "صندوق", "صناديق"),
    "PIECE": ("piece", "pieces", "pcs", "pc", "قطعة", "قطع"),
    "PACK": ("pack", "paquet", "paquets", "حزمة", "رزمة"),
    "REAM": ("rame", "rames", "ramette", "ramettes"),
}
DECIMAL_KEYS = {"quantity", "unit_price", "discount", "amount", "total_excl_tax", "tax", "total_incl_tax"}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬٪−", "01234567890123456789.,%-")
ABSENT = {"", "-", "—", "–", "…"}


def clean(text: str) -> str:
    return " ".join(
        "".join(char for char in unicodedata.normalize("NFKC", text).translate(DIGITS) if char.isprintable()).split()
    )


def key(text: str) -> str:
    return normalize_name(clean(text)).strip(" .:|-")


def number(text: str) -> Decimal:
    text = clean(text)
    text = re.sub(r"\s*(?:MAD|EUR|USD|DH|د\.?م\.?|%)$", "", text, flags=re.IGNORECASE)
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?: [0-9]{3})+)(?:[,.][0-9]+)*", text):
        raise ValueError
    text = text.replace(" ", "")
    if "," in text and "." in text:
        decimal_position = max(text.rfind(","), text.rfind("."))
        grouping = text[decimal_position - 4:decimal_position - 3]
        signless = text[:decimal_position].lstrip("+-")
        if grouping == text[decimal_position] or not re.fullmatch(r"[0-9]{1,3}(?:[.,][0-9]{3})+", signless):
            raise ValueError
        text = text[:decimal_position].replace(",", "").replace(".", "") + "." + text[decimal_position + 1:]
    elif text.count(",") + text.count(".") > 1:
        if not re.fullmatch(r"[+-]?[0-9]{1,3}(?:,[0-9]{3}){2,}|[+-]?[0-9]{1,3}(?:\.[0-9]{3}){2,}", text):
            raise ValueError
        text = text.replace(",", "").replace(".", "")
    return Decimal(text.replace(",", "."))


def unit(text: str) -> str:
    label = key(text)
    return next((value for value, aliases in UNITS.items() if label in (value.lower(), *aliases)), text)


def normalize(field: str, raw: str) -> str:
    value = clean(raw)
    if field in DECIMAL_KEYS:
        value = number(value)
    elif field == "date":
        match = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", value)
        iso = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", value)
        if match:
            value = date(int(match[3]), int(match[2]), int(match[1]))
        elif iso:
            value = date(*(int(part) for part in iso.groups()))
        else:
            raise ValueError
    elif field == "currency":
        value = {"DH": "MAD", "DHS": "MAD", "د.م": "MAD", "درهم": "MAD", "€": "EUR", "$US": "USD"}.get(value.upper(), value.upper())
    elif field == "packaging":
        if re.search(r"[/؟?]|\bou\b|\bأو\b", value, re.IGNORECASE):
            raise ValueError
        value = unit(value)
    schema = HeaderValues if field in HeaderValues.model_fields else LineValues
    normalized = getattr(schema(**{field: value}), field)
    return format(normalized.normalize(), "f") if isinstance(normalized, Decimal) else str(normalized)


def evidence(page: TextPage, tokens: list[Token]) -> Evidence:
    scores = [token.confidence for token in tokens if token.confidence is not None]
    return Evidence(
        page=page.page, text=token_text(tokens)[:700], box=envelope(tokens), engine=page.engine,
        confidence=min(scores) if scores else None,
    )


def field_value(field: str, raw: str, proof: Evidence) -> ExtractedField:
    if clean(raw) in ABSENT:
        return ExtractedField(raw=raw[:250] or None, evidence=[proof])
    try:
        return ExtractedField(state="FOUND", raw=raw[:250], value=normalize(field, raw), evidence=[proof])
    except (ValueError, ValidationError):
        return ExtractedField(state="AMBIGUOUS", raw=raw[:250], evidence=[proof])


def merge(current: ExtractedField, candidate: ExtractedField) -> ExtractedField:
    if current.raw is None and not current.evidence:
        return candidate
    if candidate.state == "MISSING":
        return current
    if current.state == "MISSING":
        return candidate
    same = current.value == candidate.value and current.state == candidate.state == "FOUND"
    return ExtractedField(
        state="FOUND" if same else "AMBIGUOUS", value=current.value if same else None,
        raw=current.raw, evidence=(current.evidence + candidate.evidence)[:5],
    )


def type_on_row(text: str) -> str | None:
    value = key(text)
    for kind, pattern in (
        ("INVOICE", r"(?:^|\|\s*)(?:facture\b(?!\s+(?:n[°o]|pro\s*forma))|فاتورة\b)"),
        ("DELIVERY_NOTE", r"(?:^|\|\s*)(?:bon de livraison\b|وصل التسليم\b|سند التسليم\b)"),
    ):
        if re.search(pattern, value) or re.search(pattern.replace("(?:^|\\|\\s*)", "\\b"), value) and len(value) < 45:
            return kind
    return None


def labeled_values(text: str, groups: list[list[Token]]):
    for field, labels in HEADER_LABELS.items():
        for label in sorted(labels, key=len, reverse=True):
            # The colon can follow the label (FR) or precede it (RTL layout).
            normalized = normalize_name(clean(text))
            forward = re.fullmatch(rf"{re.escape(label)}\s*[:=]\s*(.*)", normalized)
            backward = re.fullmatch(rf"(.*?)\s*[:=]\s*{re.escape(label)}", normalized)
            if forward:
                yield field, re.split(r"[:=]", text, maxsplit=1)[-1].strip()
                break
            if backward:
                yield field, re.split(r"[:=]", text, maxsplit=1)[0].strip()
                break
            # Simple separated label and value, e.g. TOTAL HT 50,00.
            match = re.match(rf"^{re.escape(label)}\s+([\d][^:]*|[A-Z]{{3}})$", normalized, re.IGNORECASE)
            if match and field in DECIMAL_KEYS | {"date", "number", "currency"}:
                yield field, " ".join(text.split()[len(label.split()):])
                break
        else:
            labels_on_row = [token_text(group) for group in groups if group]
            if len(labels_on_row) == 2:
                for position, label in enumerate(labels_on_row):
                    if key(label) in labels:
                        yield field, labels_on_row[1 - position].strip(":= ")
                        break


def table_header(groups: list[list[Token]]) -> list[tuple[str, float]]:
    result = []
    for group in filter(None, groups):
        label = key(token_text(group))
        for field, aliases in LINE_LABELS.items():
            if label in aliases:
                left, _, right, _ = envelope(group)
                result.append((field, (left + right) / 2))
                break
    fields = {field for field, _ in result}
    identifying = fields & {"reference", "description"}
    valid = len(fields) >= 3 and ("quantity" in fields and identifying or {"reference", "description", "packaging"} <= fields)
    return result if valid else []


def parse_line(page: TextPage, row: list[Token], groups: list[list[Token]], columns: list[tuple[str, float]]):
    slots: dict[str, list[Token]] = {}
    if any(token.text == "|" for token in row) and len(groups) == len(columns):
        slots = {name: group for (name, _), group in zip(columns, groups) if group}
    else:
        for group in filter(None, groups):
            left, _, right, _ = envelope(group)
            near = [column for column in columns if left <= column[1] <= right]
            # Some OCR blocks run adjacent values together. Keep phrases in one
            # cell unless the group spans the actual centers of several columns.
            for segment in ([[word] for word in group] if len(near) > 1 else [group]):
                begin, _, end, _ = envelope(segment)
                name, _ = min(columns, key=lambda column: abs((begin + end) / 2 - column[1]))
                slots.setdefault(name, []).extend(segment)
    if not ({"reference", "description"} & slots.keys()) or len(slots) < 2:
        return None
    if not (slots.keys() & {"quantity", "packaging", "unit_price", "amount"}):
        return None
    return {
        name: field_value(name, token_text(slots[name]), evidence(page, slots[name])) if name in slots else ExtractedField()
        for name in LineValues.model_fields
    }


class StructuredExtractor:
    def __init__(self):
        self.result = Extraction(header={key: ExtractedField() for key in HeaderValues.model_fields}, lines=[], pages=[])

    def add(self, page: TextPage, seconds: float) -> None:
        self.result.pages.append(PageInfo(page=page.page, engine=page.engine, width=page.image.width, height=page.image.height, seconds=seconds))
        columns = []
        for row in page.rows():
            groups = token_groups(row)
            text = " ".join(token_text(group) for group in groups if group)
            document_type = type_on_row(text)
            labels = list(labeled_values(text, groups))
            if document_type:
                item = ExtractedField(state="FOUND", raw=text[:250], value=document_type, evidence=[evidence(page, row)])
                self.result.header["document_type"] = merge(self.result.header["document_type"], item)
            if labels:
                for name, value in labels:
                    self.result.header[name] = merge(self.result.header[name], field_value(name, value, evidence(page, row)))
                if any(name in {"total_excl_tax", "tax", "total_incl_tax"} for name, _ in labels):
                    columns = []
                continue
            detected = table_header(groups)
            if detected:
                columns = detected
            elif columns and not document_type:
                line = parse_line(page, row, groups, columns)
                if line and len(self.result.lines) < MAX_LINES:
                    self.result.lines.append(line)
                elif line:
                    self.result.truncated = True
