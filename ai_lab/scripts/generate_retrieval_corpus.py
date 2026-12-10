"""Generate the frozen lexical, semantic and synthetic visual retrieval challenge."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from uuid import NAMESPACE_URL, uuid5

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

TARGET = Path(__file__).resolve().parents[1] / "datasets/synthetic/catalog-retrieval-v1"

# Commercial identities and independent catalogue descriptions.
# The last three fields describe the synthetic reference object only.
PRODUCTS = (
    ("N96G", "Cahier grands carreaux 96 pages A4", "Papeterie Nord", "Cahier scolaire à réglure Seyès, grand format", "CARTON BOX PIECE", "notebook", "#315eab", "96"),
    ("N48G", "Cahier grands carreaux 48 pages A4", "Papeterie Nord", "Cahier scolaire à réglure Seyès, grand format", "BOX PIECE", "notebook", "#315eab", "48"),
    ("N96P", "Cahier petits carreaux 96 pages A4", "Papeterie Nord", "Cahier à grille fine de 5 mm", "BOX PIECE", "notebook", "#315eab", "5 MM"),
    ("N96A", "Cahier grands carreaux 96 pages A5", "Papeterie Nord", "Cahier scolaire à réglure Seyès, petit format", "CARTON BOX", "notebook", "#315eab", "A5"),
    ("N96R", "Cahier grands carreaux 96 pages A4", "Atlasis", "Cahier scolaire rouge à réglure Seyès", "BOX PIECE", "notebook", "#bc393e", "96"),
    ("SBLUE", "Stylo bille bleu", "Atlasis", "Stylo à bille à encre bleue, pointe moyenne", "BOX CARTON", "pen", "#2853af", "0.7"),
    ("SBLACK", "Stylo bille noir", "Atlasis", "Stylo à bille à encre noire, pointe moyenne", "BOX", "pen", "#2f3441", "0.7"),
    ("SRED", "Stylo bille rouge", "Atlasis", "Stylo à bille à encre rouge, pointe moyenne", "BOX PACK", "pen", "#b82d3d", "0.7"),
    ("MARKY", "Surligneur jaune fluorescent", "Chromia", "Marqueur de texte jaune néon à pointe biseautée", "BOX PIECE", "marker", "#e2c139", "NEON"),
    ("MARKG", "Surligneur vert fluorescent", "Chromia", "Marqueur de texte vert néon à pointe biseautée", "BOX PIECE", "marker", "#72ad47", "NEON"),
    ("PA4", "Papier blanc A4 210x297 mm 80g", "Papeterie Nord", "Feuilles blanches pour imprimante et photocopieur", "REAM CARTON", "paper", "#d9e0f0", "A4"),
    ("PA5", "Papier blanc A5 148x210 mm 80g", "Papeterie Nord", "Feuilles blanches pour impression, demi-format", "REAM", "paper", "#d9e0f0", "A5"),
    ("ERASE", "Gomme blanche vinyle", "Chromia", "Accessoire pour effacer les marques du crayon sans abraser le papier", "BOX PACK PIECE", "eraser", "#eee9d3", "SOFT"),
    ("ERASEB", "Gomme bicolore bleue et rouge", "Chromia", "Accessoire à deux extrémités pour effacer l'écriture", "BOX PACK", "eraser", "#b65970", "DUO"),
    ("TAPE", "Ruban adhésif transparent 19 mm", "Atlasis", "Rouleau transparent autocollant pour emballer et réparer", "BOX PIECE", "tape", "#d9cec1", "19"),
    ("TAPEB", "Ruban adhésif brun 48 mm", "Atlasis", "Ruban d'emballage brun pour fermeture des colis", "CARTON PACK", "tape", "#98674c", "48"),
    ("GLUE", "Colle en bâton 21 g", "Atlasis", "Bâton de colle solide pour papier et carton", "BOX PIECE", "glue", "#d4514d", "21"),
    ("GLUEL", "Colle liquide blanche 50 ml", "Atlasis", "Flacon de colle liquide destinée au papier et aux loisirs", "BOX PIECE", "glue", "#418b6e", "50"),
    ("STAP", "Agrafeuse de bureau 24/6", "Boreal", "Outil mécanique pour réunir les feuilles avec des agrafes", "BOX PIECE", "stapler", "#535c70", "24"),
    ("STAPM", "Mini agrafeuse 10", "Boreal", "Petite agrafeuse de poche pour agrafes de type 10", "BOX PIECE", "stapler", "#9c596d", "10"),
    ("SCIS", "Ciseaux écolier 13 cm bouts ronds", "Boreal", "Ciseaux courts à pointes arrondies pour travaux scolaires", "BOX PIECE", "scissors", "#397e60", "13"),
    ("SCISL", "Ciseaux de bureau 21 cm", "Boreal", "Ciseaux longs pour découpe de papier et usages de bureau", "BOX PIECE", "scissors", "#3d637c", "21"),
    ("FOLDER", "Chemise à élastiques A4", "Papeterie Nord", "Dossier de classement à trois rabats et élastiques", "PACK PIECE", "folder", "#a75036", "A4"),
    ("FOLDERA", "Chemise à élastiques A5", "Papeterie Nord", "Dossier de classement petit format à trois rabats", "PACK PIECE", "folder", "#23667d", "A5"),
)
SUPPLIERS = {"phase2b-atelier": "Atelier La Traverse", "phase2b-maison": "Maison Les Sillons"}
SCOPE = "phase2b-atelier"
ALIASES = (("SBLUE", "Jade à bille", SCOPE), ("SBLACK", "Jade à bille", "phase2b-maison"),
           ("N96G", "Solstice feuille quadrillée", None), ("N96R", "Solstice feuille quadrillée", None),
           ("MARKY", "Balise Fluo Citron", None), ("PA4", "Ramette Standard Copieur", None))

# Language, query wording, independently annotated identity/state, explicit packaging.
DEVELOPMENT = (
    ("fr", "Cahier Seyès 96 feuilles de cours A4 Atlasis", "N96R", "BOX"),
    ("fr", "Marqueur translucide fluo citron pour repères", "MARKY", "PIECE"),
    ("ar", "قلم حبر جاف أسود للكتابة", "SBLACK", "BOX"),
    ("ar", "أوراق بيضاء للطباعة A5", "PA5", "REAM"),
    ("darija", "stilo l7mer dyal lktaba", "SRED", "PACK"),
    ("darija", "daftar kbir 48 saf7a moraba3at A4", "N48G", "PIECE"),
    ("mixed", "Encre آلية bleu boîte", "SBLUE", "BOX"),
    ("mixed", "marker أخضر néon", "MARKG", "PIECE"),
    ("fr", "Connecteur réseau RJ45", "UNKNOWN", "BOX"),
    ("ar", "دفتر مربعات", "AMBIGUOUS", "BOX"),
    ("fr", "Stylo bille noir", "CONTRADICTORY", "CARTON"),
    ("darija", "daftar moraba3at 96 saf7a", "AMBIGUOUS", "BOX"),
)
VALIDATION = (
    ("fr", "Bloc pour prendre les notes de cours à réglure fine, format A4 96p", "N96P", "BOX"),
    ("ar", "أقلام حمراء بحبر جاف", "SRED", "PACK"),
    ("darija", "wara9 abyad dyal imprimante A4", "PA4", "REAM"),
    ("mixed", "Surligneur أصفر pour repérer le texte", "MARKY", "BOX"),
    ("fr", "Chiffon microfibre pour parquet", "UNKNOWN", "PIECE"),
    ("ar", "قلم حبر أزرق", "CONTRADICTORY", "REAM"),
)
CALIBRATION = (
    ("fr", "Carnet 96p A4 pour des notes", "AMBIGUOUS", "BOX"),
    ("ar", "قلم للكتابة لون أحمر ماركة Atlasis", "SRED", "PACK"),
    ("darija", "daftar sghir 96 safha A5", "N96A", "CARTON"),
    ("mixed", "Détecteur شمس", "UNKNOWN", "BOX"),
    ("fr", "Papier pour copieur A5 vendu en carton", "CONTRADICTORY", "CARTON"),
    ("ar", "محدد الكلمات بلون أخضر", "MARKG", "BOX"),
)
TEST = (
    ("fr", "Effaceur en vinyle blanc pour mine graphite", "ERASE", "PACK"),
    ("fr", "Efface-crayon à deux couleurs rouge et bleu", "ERASEB", "BOX"),
    ("fr", "Dévidoir et bande collante incolore de 19 mm", "TAPE", "PIECE"),
    ("fr", "Scotch marron large pour fermer un colis", "TAPEB", "CARTON"),
    ("fr", "Adhésif sec scolaire en stick 21 g", "GLUE", "PIECE"),
    ("fr", "Flacon d'adhésif blanc qui coule 50 ml", "GLUEL", "BOX"),
    ("fr", "Pince qui relie les feuilles avec des cavaliers 24/6", "STAP", "BOX"),
    ("fr", "Petite machine de poche à attacher le papier, type 10", "STAPM", "PIECE"),
    ("fr", "Instrument de découpage pour enfants à pointes arrondies 13 cm", "SCIS", "BOX"),
    ("fr", "Range-feuilles à trois volets avec fermeture élastique A5", "FOLDERA", "PACK"),
    ("fr", "Papler b1anc A4 210x297 pour 1mprimante", "PA4", "REAM"),
    ("fr", "Filtre à café conique synthétique", "UNKNOWN", "PACK"),
    ("fr", "Cahier 96p grands carreaux A4", "AMBIGUOUS", "BOX"),
    ("fr", "Cahier 48p grands carreaux A4", "CONTRADICTORY", "CARTON"),
    ("ar", "لاصق شفاف يلف حول بكرة وعرضه ١٩ مم", "TAPE", "PIECE"),
    ("ar", "شريط بني عريض لإغلاق الطرود", "TAPEB", "CARTON"),
    ("ar", "ممحاة بيضاء لأثر قلم الرصاص", "ERASE", "BOX"),
    ("ar", "ممحاة بلونين أزرق وأحمر", "ERASEB", "PACK"),
    ("ar", "دباسة مكتب تستخدم دبابيس ٢٤/٦", "STAP", "BOX"),
    ("ar", "قاطعة ورق بشفرتين طويلتين ٢١ سم", "SCISL", "PIECE"),
    ("ar", "غلاف يحفظ الوثائق بسدادة مطاطية A4", "FOLDER", "PACK"),
    ("ar", "عبوة صمغ سائل أبيض خمسون مل", "GLUEL", "BOX"),
    ("ar", "قلم تمييز الكلمات بلون أصفر فاقع", "MARKY", "PIECE"),
    ("ar", "أوراق للنسخ بحجم صغير A5 ولون أبيض", "PA5", "REAM"),
    ("ar", "غيار عجلة دراجة", "UNKNOWN", "PIECE"),
    ("ar", "دفتر بمربعات وصفحات ٩٦", "AMBIGUOUS", "BOX"),
    ("ar", "قلم أسود حبر جاف", "CONTRADICTORY", "CARTON"),
    ("darija", "m7aya byaDa katm7i lktaba dial rassas", "ERASE", "PIECE"),
    ("darija", "les9a dyal tsedd les colis qahwiya 48 mm", "TAPEB", "PACK"),
    ("darija", "9ar3a dyal l9lue katssil byaDa 50 ml", "GLUEL", "BOX"),
    ("darija", "dabbassa sghira dyal jib katakhod type 10", "STAPM", "BOX"),
    ("darija", "m9ass dyal skwila mdawer 13 cm", "SCIS", "PIECE"),
    ("darija", "dossier b jlida dyal l elastik grand A4", "FOLDER", "PACK"),
    ("darija", "stylo dyal lktaba zreq Atlasis", "SBLUE", "BOX"),
    ("darija", "daftar kbir 96 saf7a carreaux A5", "N96A", "CARTON"),
    ("darija", "fluo nkhder kay3ellem lkalimat Chromia", "MARKG", "PIECE"),
    ("darija", "scotch bla loun 19 mm", "TAPE", "PIECE"),
    ("darija", "moteur dyal tlaja", "UNKNOWN", "BOX"),
    ("darija", "daftar dyal madraça moraba3at", "AMBIGUOUS", "BOX"),
    ("darija", "stilo k7el", "CONTRADICTORY", "CARTON"),
    ("mixed", "M7aya vinyle بيضاء graphite", "ERASE", "PACK"),
    ("mixed", "Bobine صمغ adhésif شفاف 19 mm", "TAPE", "PIECE"),
    ("mixed", "Stylo قلم لكتابة rouge Atlasis", "SRED", "PACK"),
    ("mixed", "Seyès دفتر A4 96 feuilles bleu Papeterie Nord", "N96G", "BOX"),
    ("mixed", "Stick ديال صمغ sec 21g", "GLUE", "PIECE"),
    ("mixed", "Dabassa agrafes أوراق 24/6", "STAP", "BOX"),
    ("mixed", "Clip de classement élastique ملفات A5", "FOLDERA", "PACK"),
    ("mixed", "M9ass bureau طويل 21 cm", "SCISL", "PIECE"),
    ("mixed", "wra9 نسخ blanc A4 21x29,7 cm", "PA4", "REAM"),
    ("mixed", "إضاءة luminaire voiture", "UNKNOWN", "PIECE"),
    ("mixed", "Classement دفتر grands carreaux A4", "AMBIGUOUS", "BOX"),
    ("mixed", "Qalam bille أسود Atlasis", "CONTRADICTORY", "CARTON"),
)
MESSAGES = (
    ("fr", "Bonjour, je veux 2 boîtes de flacons de colle blanche 50 ml", "GLUEL", "BOX"),
    ("ar", "بغيت ٣ علب دباسة ٢٤/٦", "STAP", "BOX"),
    ("darija", "Bghit 2 karton cahier 96p", "AMBIGUOUS", "CARTON"),
    ("mixed", "٢ علب stylo bille أزرق", "SBLUE", "BOX"),
    ("fr", "1 pièce gramophone décoratif", "UNKNOWN", "PIECE"),
)
STATES = {"UNKNOWN", "AMBIGUOUS", "CONTRADICTORY"}


def uid(label):
    return str(uuid5(NAMESPACE_URL, "stockpilot-phase2b-synthetic/" + label))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def object_image(family, color, label, variant, nonce):
    random = Random(nonce)
    texture = Image.new("RGBA", (240, 240))
    draw = ImageDraw.Draw(texture)
    ink = "#22314c"
    if family in {"notebook", "paper", "folder"}:
        draw.rounded_rectangle((47, 24, 191, 218), 8, fill=color, outline=ink, width=3)
        draw.rectangle((53, 28, 64, 214), fill="#213e75")
        if family == "paper":
            draw.rectangle((70, 54, 188, 131), fill="#f5f6ef", outline="#8298af")
        if family == "folder":
            draw.line((169, 34, 91, 206), fill="#d1c553", width=6)
        draw.rounded_rectangle((81, 60, 180, 103), 4, fill="#f5ece2")
    elif family in {"pen", "marker"}:
        width = 36 if family == "pen" else 68
        x = (240 - width) // 2
        draw.rounded_rectangle((x, 35, x + width, 189), 10, fill=color, outline=ink, width=3)
        draw.rectangle((x, 31, x + width, 77), fill=ink)
        draw.polygon([(x + 3, 187), (x + width - 3, 187), (120, 212)], fill=ink)
    elif family == "tape":
        draw.ellipse((35, 35, 207, 207), fill=color, outline=ink, width=3)
        draw.ellipse((77, 76, 165, 165), fill="#685b52", outline=ink, width=5)
        draw.ellipse((93, 89, 150, 149), fill="#f6efe8")
    elif family == "glue":
        draw.rounded_rectangle((86, 66, 154, 207), 12, fill=color, outline=ink, width=3)
        draw.rounded_rectangle((96, 32, 144, 76), 8, fill="#ede9de", outline=ink, width=3)
    elif family == "stapler":
        draw.rounded_rectangle((28, 146, 212, 176), 12, fill=ink)
        draw.polygon([(30, 137), (51, 87), (205, 111), (210, 144)], fill=color, outline=ink, width=3)
    elif family == "scissors":
        draw.polygon([(102, 119), (58, 32), (134, 107), (169, 32), (152, 122)], fill="#a8b4c7", outline=ink)
        for x in (66, 123):
            draw.ellipse((x, 114, x + 56, 172), outline=color, width=13)
    else:
        draw.rounded_rectangle((46, 73, 195, 168), 16, fill=color, outline=ink, width=3)
        if label == "DUO":
            draw.rectangle((120, 79, 186, 158), fill="#4777bd")
    font = ImageFont.load_default(size=15)
    draw.text((120, 98 if family != "tape" else 64), label, font=font, fill=ink, anchor="mm", stroke_width=1, stroke_fill="#e8e9e5")
    background = (235, 235, 226) if variant == 0 else random.choice([(193, 168, 151), (166, 185, 179), (209, 200, 176)])
    board = Image.new("RGB", (288, 288), background)
    layer = Image.new("RGBA", board.size)
    angle = [0, 18, -28][variant]
    side = [225, 188, 152][variant]
    texture = texture.resize((side, side), Image.Resampling.LANCZOS).rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    x, y = (288 - texture.width) // 2, (288 - texture.height) // 2
    layer.alpha_composite(texture, (x + (5 if variant else 0), y - (12 if variant else 0)))
    board.paste(layer, mask=layer.getchannel("A"))
    if variant:
        board = ImageEnhance.Brightness(board).enhance(.84 if variant == 1 else 1.08)
        board = board.filter(ImageFilter.GaussianBlur(.65 if variant == 1 else .95))
    return board


def generate(target):
    target.mkdir(parents=True, exist_ok=True)
    images = target / "images"
    images.mkdir(exist_ok=True)
    catalogue = {"products": [{"id": uid(code), "key": code, "sku": "QA2B-" + code, "name": name, "brand": brand,
                               "description": description, "packs": packs.split(), "family": family}
                              for code, name, brand, description, packs, family, _, _ in PRODUCTS],
                 "suppliers": [{"id": uid(key), "key": key, "name": name} for key, name in SUPPLIERS.items()],
                 "aliases": [{"product_id": uid(code), "original": alias, "supplier_id": uid(supplier) if supplier else None}
                             for code, alias, supplier in ALIASES],
                 "references": [{"product_id": uid("SBLUE"), "supplier_id": uid(SCOPE), "reference": "2B-TRA-B01", "unit": "BOX"}],
                 "barcodes": [{"product_id": uid("N96G"), "value": "2B-QA-N96G", "unit": "BOX"}]}
    save(target / "catalogue.json", catalogue)
    by_id = {product["key"]: product for product in catalogue["products"]}
    families_seen = {by_id[code]["family"] for _, _, code, _ in DEVELOPMENT if code in by_id}
    products_seen = {code for _, _, code, _ in DEVELOPMENT if code in by_id}
    records = []
    batches = {"train": DEVELOPMENT, "validation": VALIDATION, "calibration": CALIBRATION,
               "test": TEST + MESSAGES}
    for split, cases in batches.items():
        for index, (language, query, code, pack) in enumerate(cases):
            message = split == "test" and index >= len(TEST)
            origin = "message" if message else "ocr_simulated" if split == "test" and query.startswith("Papler") else "annotation"
            amount = str((2, 3, 2, 2, 1)[index - len(TEST)]) if message else "3"
            evidence = "seen_product" if code in products_seen else "new_product" if code in by_id and by_id[code]["family"] in families_seen else "heldout_family" if code in by_id else None
            reference = {"Cahier 48p grands carreaux A4": "2B-QA-N96G", "Filtre à café conique synthétique": "Q-ABSENT-42",
                         "Stylo bille noir": "2B-TRA-B01"}.get(query)
            records.append({"id": f"{split}-{index + 1:03d}", "split": split, "language": language, "origin": origin,
                            "generalization": evidence, "description": query, "reference": reference, "packaging": pack,
                            "quantity": amount, "supplier_id": uid(SCOPE) if reference == "2B-TRA-B01" else None,
                            "expected": {"state": code if code in STATES else "IDENTIFIED",
                                         "product_id": None if code in STATES else uid(code), "quantity": amount, "packaging": pack}})
    save(target / "queries.json", records)
    visual = []
    for index, (code, _, _, _, _, family, color, label) in enumerate(PRODUCTS):
        variants = (0, 1, 2) if index % 2 == 0 or code.startswith("N") else (0, 1)
        for variant in variants:
            name = f"images/{code.lower()}-{variant}.jpg"
            path = target / name
            object_image(family, color, label, variant, 23124 + index * 37 + variant).save(path, quality=92, subsampling=0)
            visual.append({"product_id": uid(code), "path": name, "sha256": digest(path),
                           "role": "reference" if variant == 0 else "query", "variant": variant,
                           "split": "index" if variant == 0 else "train" if index < 5 else "test", "origin": "synthetic_render"})
    save(target / "visual.json", visual)
    save(target / "manifest.json", {"id": "stockpilot-catalog-retrieval-v1", "version": "1.0.0", "origin": "synthetic",
                                   "assets": {name: digest(target / name) for name in ("catalogue.json", "queries.json", "visual.json")}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    target = parser.parse_args().output.resolve()
    if target.parent == TARGET.parent and target != TARGET:
        parser.error("Les corpus précédents sont protégés.")
    generate(target)
