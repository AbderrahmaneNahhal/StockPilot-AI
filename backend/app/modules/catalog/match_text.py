"""Conservative lexical normalization for commercial product descriptions."""

from dataclasses import dataclass
from decimal import Decimal
import re
import unicodedata


LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ـ": ""})
ARABIC = re.compile(r"[\u0600-\u06ff]")
WORD = re.compile(r"\d+(?:[.,]\d+)?\s*[x×]\s*\d+(?:[.,]\d+)?|[^\W_]+(?:[-/][^\W_]+)*", re.UNICODE)
DARIJA = frozenset("bghit daftar moraba3at mouraba3at saf7a safha kbir sghir zreq zraq 7mer k7el karton boitat wra9 9lam stilo".split())
FRENCH = frozenset("cahier cahiers pages page carreaux stylo stylos bleu boite carton format grands petits".split())

WORDS = {
    "cahier": "cah cahiers daftar دفتر دفاتر كراس كراريس",
    "damier": "carreau carreaux quadrille quadrilles quadrillee quadrillees moraba3at mouraba3at مربعات مربع",
    "grand": "grands grandes grande kbir كبيرة كبير كبار",
    "petit": "petits petites petite sghir صغيرة صغير صغار",
    "pages": "page saf7a safha صفحة صفحات",
    "stylo": "stylos stilo stilos 9lam قلم اقلام",
    "bleu": "bleue bleus bleues zreq zraq ازرق زرقاء زرق",
    "rouge": "rouges 7mer احمر حمراء حمر",
    "noir": "noire noirs noires k7el اسود سوداء سود",
    "vert": "verte verts vertes اخضر خضراء",
    "blanc": "blanche blancs blanches ابيض بيضاء",
    "jaune": "jaunes اصفر صفراء",
    "papier": "wra9 ورق اوراق",
    "ligne": "lignes lignees ligne مسطر مسطرة",
    "boite": "boites boita boitat box علبة علب بوطة",
    "carton": "cartons karton kartonat كرتون كراتن كرتونة",
    "pack": "packs paquet paquets حزمة حزم رزمة رزم",
    "rame": "rames ream رزمة-ورق",
    "piece": "pieces pcs pc unite unites حبة حبات قطعة قطع",
}
LEXICON = {word: label for label, forms in WORDS.items() for word in forms.split()}
PACKS = {key: value for key, value in zip(
    ("boite", "carton", "pack", "rame", "piece"), ("BOX", "CARTON", "PACK", "REAM", "PIECE"), strict=True
)}
COLORS = frozenset({"bleu", "rouge", "noir", "vert", "blanc", "jaune"})
STOP = frozenset("de des du le la les en a et o w و من في".split())


def fold(value: str) -> str:
    result = []
    for char in unicodedata.normalize("NFKD", value.casefold()).translate(LETTERS):
        if unicodedata.category(char).startswith("M") or unicodedata.category(char) == "Cf":
            continue
        result.append(str(unicodedata.decimal(char)) if char.isdecimal() else char)
    return "".join(result)


def reference_key(value: str | None) -> str:
    if not value:
        return ""
    return fold(value).strip().translate(str.maketrans({"–": "-", "—": "-", "−": "-"}))


def language_of(value: str) -> str:
    tokens = set(WORD.findall(fold(value)))
    ar = any(ARABIC.search(token) for token in tokens)
    latin_words = {token for token in tokens if token.isascii() and any(c.isalpha() for c in token)
                   and not re.fullmatch(r"(?:a[0-6]|\d+p)", token)}
    if ar:
        return "mixed" if latin_words else "ar"
    if tokens & DARIJA:
        return "darija" if not (tokens & FRENCH) else "mixed"
    return "fr" if latin_words else "und"


def packaging_unit(value: str | None) -> str | None:
    if not value:
        return None
    tokens = WORD.findall(fold(value))
    units = {PACKS[LEXICON.get(token, token)] for token in tokens if LEXICON.get(token, token) in PACKS}
    return next(iter(units)) if len(units) == 1 else None


@dataclass(frozen=True)
class Designation:
    original: str
    normalized: str
    language: str
    attributes: dict[str, frozenset[str]]

    @property
    def terms(self) -> frozenset[str]:
        return frozenset(self.normalized.split())


def designation(value: str | None) -> Designation:
    original = value or ""
    clean = fold(original)
    clean = re.sub(r"(?<!\w)(\d+)\s*p\b", r"\1 pages", clean)
    clean = re.sub(r"(?<!\w)a\s*([0-6])\b", r"a\1", clean)
    clean = re.sub(r"(?<!\w)(\d+)\s*mm\s*[x×]\s*(\d+)\s*mm\b", r"\1x\2 mm", clean)
    tokens = [LEXICON.get(token, token) for token in WORD.findall(clean)]
    attributes: dict[str, set[str]] = {}

    def add(kind: str, item: str):
        attributes.setdefault(kind, set()).add(item)

    normalized = []
    for index, token in enumerate(tokens):
        if token == "pages" and index > 0 and tokens[index - 1].isdigit():
            add("pages", str(int(tokens[index - 1])))
        if re.fullmatch(r"a[0-6]", token):
            add("format", token)
        if token in COLORS:
            add("color", token)
        if token in {"petit", "grand"} and "damier" in tokens:
            add("grid", token)
        if token in {"damier", "ligne"}:
            add("ruling", token)
        if token in {"cahier", "stylo", "papier"}:
            add("family", token)
        size = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)", token)
        if size:
            scale = Decimal(10) if index + 1 < len(tokens) and tokens[index + 1] == "cm" else Decimal(1)
            dims = sorted(Decimal(n.replace(",", ".")) * scale for n in size.groups())
            dimension = "x".join(format(number.normalize(), "f") for number in dims)
            add("dimensions", dimension)
            token = dimension
        if token not in STOP:
            normalized.append(token)
    return Designation(original, " ".join(normalized), language_of(original),
                       {key: frozenset(values) for key, values in attributes.items()})


def product_attributes(name: str, facts: dict[str, str], brand: str | None) -> dict[str, frozenset[str]]:
    attributes = dict(designation(name).attributes)
    fields = {"pages": "pages", "nombre de pages": "pages", "format": "format", "couleur": "color",
              "color": "color", "dimensions": "dimensions", "quadrillage": "grid", "carreaux": "grid",
              "reglure": "ruling"}
    context = {"pages": " pages", "grid": " damier"}
    for key, value in facts.items():
        kind = fields.get(fold(key))
        if kind and (parsed := designation(str(value) + context.get(kind, "")).attributes.get(kind)):
            attributes[kind] = attributes.get(kind, frozenset()) | parsed
    if brand and (key := designation(brand).normalized):
        attributes["brand"] = frozenset({key})
    return attributes
